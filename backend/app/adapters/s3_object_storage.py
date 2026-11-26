import hashlib
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from typing import Any, Protocol

from app.object_storage import (
    ObjectConflictError,
    ObjectStorageError,
    StoredObject,
    content_digest,
    validated_chunks,
    validate_object_key,
    validate_object_prefix,
    validate_stream_metadata,
)


class S3Client(Protocol):
    def head_object(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def get_object(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def list_objects_v2(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def put_object(self, **kwargs: Any) -> Mapping[str, Any]: ...

    def delete_object(self, **kwargs: Any) -> Mapping[str, Any]: ...


class S3ObjectStorage:
    """S3-compatible immutable storage using an injected boto-style client."""

    def __init__(self, client: S3Client, bucket: str, prefix: str = "") -> None:
        if not bucket.strip():
            raise ValueError("S3 bucket is required")
        self._client = client
        self._bucket = bucket.strip()
        normalized_prefix = prefix.strip("/")
        self._prefix = (
            validate_object_key(normalized_prefix) if normalized_prefix else ""
        )

    def inspect(self, key: str) -> StoredObject | None:
        normalized = validate_object_key(key)
        try:
            response = self._client.head_object(
                Bucket=self._bucket,
                Key=self._remote_key(normalized),
            )
        except Exception as error:
            if _error_code(error) in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise ObjectStorageError(f"Could not inspect S3 object: {normalized}") from error
        size = int(response.get("ContentLength", 0))
        return StoredObject(
            key=normalized,
            size=size,
            sha256=self._stream_digest(normalized),
        )

    def read(self, key: str) -> bytes:
        return b"".join(self.iter_bytes(key))

    def iter_bytes(
        self,
        key: str,
        *,
        chunk_size: int = 1024 * 1024,
    ) -> Iterator[bytes]:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        normalized = validate_object_key(key)
        try:
            response = self._client.get_object(
                Bucket=self._bucket,
                Key=self._remote_key(normalized),
            )
            body = response["Body"]
            try:
                while chunk := body.read(chunk_size):
                    yield chunk
            finally:
                close = getattr(body, "close", None)
                if close is not None:
                    close()
        except ObjectStorageError:
            raise
        except Exception as error:
            raise ObjectStorageError(f"Could not read S3 object: {normalized}") from error

    def list(self, prefix: str = "") -> list[StoredObject]:
        normalized_prefix = validate_object_prefix(prefix)
        namespace = f"{self._prefix}/" if self._prefix else ""
        remote_prefix = namespace + normalized_prefix
        token: str | None = None
        seen_tokens: set[str] = set()
        keys: list[str] = []
        try:
            while True:
                request: dict[str, Any] = {
                    "Bucket": self._bucket,
                    "Prefix": remote_prefix,
                }
                if token is not None:
                    request["ContinuationToken"] = token
                response = self._client.list_objects_v2(**request)
                for item in response.get("Contents") or []:
                    remote_key = str(item["Key"])
                    if remote_key.endswith("/"):
                        continue
                    if namespace and not remote_key.startswith(namespace):
                        continue
                    key = remote_key[len(namespace) :] if namespace else remote_key
                    if not key:
                        continue
                    validate_object_key(key)
                    if normalized_prefix and not (
                        key == normalized_prefix
                        or key.startswith(normalized_prefix + "/")
                    ):
                        continue
                    keys.append(key)
                if not response.get("IsTruncated"):
                    break
                token_value = response.get("NextContinuationToken")
                if not token_value:
                    raise ObjectStorageError(
                        "S3 listing was truncated without a continuation token"
                    )
                token = str(token_value)
                if token in seen_tokens:
                    raise ObjectStorageError(
                        "S3 listing repeated a continuation token"
                    )
                seen_tokens.add(token)
        except ObjectStorageError:
            raise
        except Exception as error:
            raise ObjectStorageError("Could not list S3 objects") from error

        if len(keys) != len(set(keys)):
            raise ObjectStorageError("S3 listing returned duplicate object keys")
        objects: list[StoredObject] = []
        for key in sorted(keys):
            inspected = self.inspect(key)
            if inspected is None:
                raise ObjectStorageError(
                    f"S3 object disappeared while listing: {key}"
                )
            objects.append(inspected)
        return objects

    def write(
        self,
        key: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
        expected_sha256: str | None = None,
    ) -> StoredObject:
        digest = content_digest(content)
        if expected_sha256 is not None and digest != expected_sha256:
            raise ObjectStorageError(
                f"Object content does not match expected SHA-256: {key}"
            )
        return self.write_stream(
            key,
            (content,),
            size=len(content),
            sha256=digest,
            content_type=content_type,
        )

    def write_stream(
        self,
        key: str,
        chunks: Iterable[bytes],
        *,
        size: int,
        sha256: str,
        content_type: str = "application/octet-stream",
    ) -> StoredObject:
        normalized = validate_object_key(key)
        validate_stream_metadata(size=size, sha256=sha256)
        existing = self.inspect(normalized)
        if existing is not None:
            if existing.sha256 == sha256 and existing.size == size:
                return existing
            raise ObjectConflictError(f"Object already exists with other content: {normalized}")
        try:
            with tempfile.TemporaryFile() as body:
                for chunk in validated_chunks(chunks, size=size, sha256=sha256):
                    body.write(chunk)
                body.seek(0)
                self._client.put_object(
                    Bucket=self._bucket,
                    Key=self._remote_key(normalized),
                    Body=body,
                    ContentLength=size,
                    ContentType=content_type,
                    Metadata={"sha256": sha256},
                    IfNoneMatch="*",
                )
        except ObjectStorageError:
            raise
        except Exception as error:
            if _error_code(error) in {"409", "412", "ConditionalRequestConflict", "PreconditionFailed"}:
                raced = self.inspect(normalized)
                if (
                    raced is not None
                    and raced.sha256 == sha256
                    and raced.size == size
                ):
                    return raced
                raise ObjectConflictError(
                    f"Object appeared with other content: {normalized}"
                ) from error
            raise ObjectStorageError(f"Could not write S3 object: {normalized}") from error
        return StoredObject(key=normalized, size=size, sha256=sha256)

    def delete(self, key: str) -> None:
        normalized = validate_object_key(key)
        try:
            self._client.delete_object(
                Bucket=self._bucket,
                Key=self._remote_key(normalized),
            )
        except Exception as error:
            raise ObjectStorageError(f"Could not delete S3 object: {normalized}") from error

    def _remote_key(self, key: str) -> str:
        return f"{self._prefix}/{key}" if self._prefix else key

    def _stream_digest(self, key: str) -> str:
        digest = hashlib.sha256()
        for chunk in self.iter_bytes(key):
            digest.update(chunk)
        return digest.hexdigest()


def _error_code(error: Exception) -> str | None:
    response = getattr(error, "response", None)
    if not isinstance(response, Mapping):
        return None
    details = response.get("Error")
    if not isinstance(details, Mapping):
        return None
    code = details.get("Code")
    return str(code) if code is not None else None
