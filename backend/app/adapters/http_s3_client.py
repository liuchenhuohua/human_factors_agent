import hashlib
import hmac
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import datetime, timezone
from typing import Any, BinaryIO, Literal
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

import httpx


class HttpS3Error(RuntimeError):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.response = {"Error": {"Code": str(status_code)}}


class _HttpxStreamingBody:
    def __init__(self, response: httpx.Response) -> None:
        self._response = response
        self._chunks = response.iter_bytes(chunk_size=64 * 1024)
        self._buffer = bytearray()
        self._closed = False

    def read(self, size: int = -1) -> bytes:
        if self._closed:
            return b""
        if size < 0:
            result = bytes(self._buffer) + b"".join(self._chunks)
            self._buffer.clear()
            return result
        while len(self._buffer) < size:
            try:
                self._buffer.extend(next(self._chunks))
            except StopIteration:
                break
        result = bytes(self._buffer[:size])
        del self._buffer[:size]
        return result

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._response.close()


class HttpS3Client:
    """Minimal signed S3 client for the object operations used by this app."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        session_token: str | None = None,
        addressing_style: Literal["path", "virtual"] = "path",
        allow_insecure_http: bool = False,
        timeout_seconds: float = 30.0,
        client: httpx.Client | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        endpoint = endpoint_url.rstrip("/")
        parsed = urlsplit(endpoint)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("S3 endpoint must be an absolute HTTP(S) URL")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("S3 endpoint must not contain user information")
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            raise ValueError("S3 endpoint must not contain a path, query, or fragment")
        if parsed.scheme != "https" and not allow_insecure_http:
            raise ValueError("S3 endpoint must use HTTPS unless insecure HTTP is enabled")
        if not region.strip() or not access_key_id or not secret_access_key:
            raise ValueError("S3 region and credentials are required")
        self._endpoint = endpoint
        self._region = region.strip()
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key
        self._session_token = session_token
        self._addressing_style = addressing_style
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._owns_client = client is None
        self._now = now or (lambda: datetime.now(timezone.utc))

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def head_object(self, *, Bucket: str, Key: str) -> Mapping[str, Any]:
        response = self._request("HEAD", Bucket, Key)
        metadata = {
            name.removeprefix("x-amz-meta-"): value
            for name, value in response.headers.items()
            if name.lower().startswith("x-amz-meta-")
        }
        return {
            "ContentLength": int(response.headers.get("content-length", "0")),
            "Metadata": metadata,
        }

    def get_object(self, *, Bucket: str, Key: str) -> Mapping[str, Any]:
        url = self._object_url(Bucket, Key)
        headers = self._signed_headers("GET", url, b"", {})
        request = self._client.build_request("GET", url, headers=headers)
        response = self._client.send(request, stream=True)
        if response.status_code >= 300:
            response.close()
            raise HttpS3Error(
                response.status_code,
                f"S3 request failed with HTTP {response.status_code}",
            )
        return {"Body": _HttpxStreamingBody(response)}

    def list_objects_v2(self, **kwargs: Any) -> Mapping[str, Any]:
        query = {
            "list-type": "2",
            "prefix": str(kwargs.get("Prefix", "")),
        }
        if token := kwargs.get("ContinuationToken"):
            query["continuation-token"] = str(token)
        response = self._request(
            "GET",
            str(kwargs["Bucket"]),
            "",
            query=query,
        )
        try:
            root = ElementTree.fromstring(response.content)
        except ElementTree.ParseError as error:
            raise HttpS3Error(502, "S3 list response is not valid XML") from error
        contents = []
        for element in root.iter():
            if _xml_name(element.tag) != "Contents":
                continue
            key = next(
                (
                    child.text or ""
                    for child in element
                    if _xml_name(child.tag) == "Key"
                ),
                "",
            )
            contents.append({"Key": key})
        values = {
            _xml_name(element.tag): element.text or ""
            for element in root
            if _xml_name(element.tag) in {"IsTruncated", "NextContinuationToken"}
        }
        return {
            "Contents": contents,
            "IsTruncated": values.get("IsTruncated", "false").lower() == "true",
            "NextContinuationToken": values.get("NextContinuationToken") or None,
        }

    def put_object(self, **kwargs: Any) -> Mapping[str, Any]:
        body = kwargs["Body"]
        content_length = int(
            kwargs["ContentLength"]
            if "ContentLength" in kwargs
            else _body_length(body)
        )
        metadata = kwargs.get("Metadata") or {}
        metadata_digest = metadata.get("sha256")
        payload_hash = (
            str(metadata_digest)
            if isinstance(metadata_digest, str)
            and re.fullmatch(r"[0-9a-f]{64}", metadata_digest)
            else _body_digest(body)
        )
        headers = {
            "content-length": str(content_length),
            "content-type": str(
                kwargs.get("ContentType", "application/octet-stream")
            ),
        }
        if if_none_match := kwargs.get("IfNoneMatch"):
            headers["if-none-match"] = str(if_none_match)
        for name, value in metadata.items():
            headers[f"x-amz-meta-{str(name).lower()}"] = str(value)
        self._request(
            "PUT",
            str(kwargs["Bucket"]),
            str(kwargs["Key"]),
            body=_body_content(body),
            headers=headers,
            payload_hash=payload_hash,
        )
        return {}

    def delete_object(self, *, Bucket: str, Key: str) -> Mapping[str, Any]:
        self._request("DELETE", Bucket, Key)
        return {}

    def _request(
        self,
        method: str,
        bucket: str,
        key: str,
        *,
        body: bytes | Iterable[bytes] = b"",
        headers: Mapping[str, str] | None = None,
        query: Mapping[str, str] | None = None,
        payload_hash: str | None = None,
    ) -> httpx.Response:
        url = self._object_url(bucket, key)
        query_string = _canonical_query(query or {})
        if query_string:
            url = f"{url}?{query_string}"
        signed_headers = self._signed_headers(
            method,
            url,
            body if isinstance(body, bytes) else b"",
            dict(headers or {}),
            payload_hash=payload_hash,
        )
        response = self._client.request(
            method,
            url,
            content=body,
            headers=signed_headers,
        )
        if response.status_code >= 300:
            raise HttpS3Error(
                response.status_code,
                f"S3 request failed with HTTP {response.status_code}",
            )
        return response

    def _object_url(self, bucket: str, key: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{1,61}[A-Za-z0-9]", bucket):
            raise ValueError("Invalid S3 bucket")
        parsed = urlsplit(self._endpoint)
        encoded_key = quote(key, safe="/-_.~")
        if self._addressing_style == "virtual":
            return f"{parsed.scheme}://{bucket}.{parsed.netloc}/{encoded_key}"
        encoded_bucket = quote(bucket, safe="-_.~")
        return f"{self._endpoint}/{encoded_bucket}/{encoded_key}"

    def _signed_headers(
        self,
        method: str,
        url: str,
        body: bytes,
        headers: dict[str, str],
        *,
        payload_hash: str | None = None,
    ) -> dict[str, str]:
        timestamp = self._now().astimezone(timezone.utc)
        amz_date = timestamp.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = timestamp.strftime("%Y%m%d")
        parsed = urlsplit(url)
        payload_hash = payload_hash or hashlib.sha256(body).hexdigest()
        reserved = {
            "authorization",
            "host",
            "x-amz-content-sha256",
            "x-amz-date",
            "x-amz-security-token",
        }
        canonical: dict[str, str] = {
            name.lower(): " ".join(str(value).strip().split())
            for name, value in headers.items()
            if name.lower() not in reserved
        }
        canonical.update(
            {
                "host": parsed.netloc,
                "x-amz-content-sha256": payload_hash,
                "x-amz-date": amz_date,
            }
        )
        if self._session_token:
            canonical["x-amz-security-token"] = self._session_token
        signed_names = sorted(canonical)
        canonical_headers = "".join(
            f"{name}:{canonical[name]}\n" for name in signed_names
        )
        signed_headers = ";".join(signed_names)
        canonical_request = "\n".join(
            [
                method.upper(),
                parsed.path or "/",
                parsed.query,
                canonical_headers,
                signed_headers,
                payload_hash,
            ]
        )
        scope = f"{date_stamp}/{self._region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        signing_key = _signing_key(
            self._secret_access_key,
            date_stamp,
            self._region,
        )
        signature = hmac.new(
            signing_key,
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        canonical["authorization"] = (
            "AWS4-HMAC-SHA256 "
            f"Credential={self._access_key_id}/{scope},"
            f"SignedHeaders={signed_headers},"
            f"Signature={signature}"
        )
        return canonical


def _signing_key(secret: str, date_stamp: str, region: str) -> bytes:
    date_key = hmac.new(
        f"AWS4{secret}".encode("utf-8"),
        date_stamp.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    region_key = hmac.new(
        date_key,
        region.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    service_key = hmac.new(region_key, b"s3", hashlib.sha256).digest()
    return hmac.new(service_key, b"aws4_request", hashlib.sha256).digest()


def _body_length(body: bytes | BinaryIO) -> int:
    if isinstance(body, bytes):
        return len(body)
    position = body.tell()
    body.seek(0, 2)
    length = body.tell() - position
    body.seek(position)
    return length


def _body_digest(body: bytes | BinaryIO) -> str:
    if isinstance(body, bytes):
        return hashlib.sha256(body).hexdigest()
    position = body.tell()
    digest = hashlib.sha256()
    while chunk := body.read(1024 * 1024):
        digest.update(chunk)
    body.seek(position)
    return digest.hexdigest()


def _body_content(body: bytes | BinaryIO) -> bytes | Iterator[bytes]:
    if isinstance(body, bytes):
        return body

    def chunks() -> Iterator[bytes]:
        while chunk := body.read(1024 * 1024):
            yield chunk

    return chunks()


def _canonical_query(values: Mapping[str, str]) -> str:
    encoded = [
        (quote(str(name), safe="-_.~"), quote(str(value), safe="-_.~"))
        for name, value in values.items()
    ]
    return "&".join(f"{name}={value}" for name, value in sorted(encoded))


def _xml_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]
