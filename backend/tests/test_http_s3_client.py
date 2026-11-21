from datetime import datetime, timezone

import httpx
import pytest

from app.adapters.http_s3_client import HttpS3Client, HttpS3Error


FIXED_TIME = datetime(2013, 5, 24, tzinfo=timezone.utc)


def test_sigv4_matches_aws_documented_get_object_example() -> None:
    http_client = httpx.Client()
    client = HttpS3Client(
        endpoint_url="https://s3.amazonaws.com",
        region="us-east-1",
        access_key_id="AKIAIOSFODNN7EXAMPLE",
        secret_access_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        addressing_style="virtual",
        client=http_client,
        now=lambda: FIXED_TIME,
    )
    url = client._object_url("examplebucket", "test.txt")

    headers = client._signed_headers(
        "GET",
        url,
        b"",
        {"range": "bytes=0-9"},
    )

    assert url == "https://examplebucket.s3.amazonaws.com/test.txt"
    assert headers["authorization"] == (
        "AWS4-HMAC-SHA256 "
        "Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request,"
        "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date,"
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48d"
        "d91039c6036bdb41"
    )
    client.close()
    http_client.close()


def test_http_s3_client_signs_conditional_put_and_maps_responses() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "HEAD":
            return httpx.Response(
                200,
                headers={
                    "content-length": "7",
                    "x-amz-meta-sha256": "digest",
                },
            )
        if request.method == "GET":
            return httpx.Response(200, content=b"content")
        return httpx.Response(204 if request.method == "DELETE" else 200)

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = HttpS3Client(
        endpoint_url="https://objects.example.test",
        region="region-1",
        access_key_id="access-key",
        secret_access_key="secret-key",
        session_token="session-token",
        client=http_client,
        now=lambda: datetime(2026, 11, 17, tzinfo=timezone.utc),
    )

    client.put_object(
        Bucket="research",
        Key="folder/paper 1.pdf",
        Body=b"content",
        ContentLength=7,
        ContentType="application/pdf",
        Metadata={"sha256": "digest"},
        IfNoneMatch="*",
    )
    head = client.head_object(Bucket="research", Key="folder/paper 1.pdf")
    body = client.get_object(Bucket="research", Key="folder/paper 1.pdf")["Body"]
    client.delete_object(Bucket="research", Key="folder/paper 1.pdf")

    put = requests[0]
    assert str(put.url) == (
        "https://objects.example.test/research/folder/paper%201.pdf"
    )
    assert put.headers["if-none-match"] == "*"
    assert put.headers["x-amz-meta-sha256"] == "digest"
    assert put.headers["x-amz-security-token"] == "session-token"
    assert "secret-key" not in put.headers["authorization"]
    assert head == {"ContentLength": 7, "Metadata": {"sha256": "digest"}}
    assert body.read() == b"content"
    http_client.close()


def test_http_s3_client_rejects_plain_http_and_maps_http_errors() -> None:
    with pytest.raises(ValueError, match="HTTPS"):
        HttpS3Client(
            endpoint_url="http://localhost:9000",
            region="us-east-1",
            access_key_id="access",
            secret_access_key="secret",
        )

    http_client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(412))
    )
    client = HttpS3Client(
        endpoint_url="http://localhost:9000",
        region="us-east-1",
        access_key_id="access",
        secret_access_key="secret",
        allow_insecure_http=True,
        client=http_client,
    )
    with pytest.raises(HttpS3Error) as captured:
        client.put_object(Bucket="bucket", Key="key", Body=b"value")
    assert captured.value.response == {"Error": {"Code": "412"}}
    http_client.close()


def test_http_s3_client_lists_objects_with_canonical_pagination_query() -> None:
    observed: list[httpx.Request] = []
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
      <IsTruncated>true</IsTruncated>
      <Contents><Key>team a/paper.pdf</Key><Size>10</Size></Contents>
      <NextContinuationToken>next+token</NextContinuationToken>
    </ListBucketResult>"""

    def handler(request: httpx.Request) -> httpx.Response:
        observed.append(request)
        return httpx.Response(200, content=xml)

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = HttpS3Client(
        endpoint_url="https://objects.example.test",
        region="region-1",
        access_key_id="access",
        secret_access_key="secret",
        client=http_client,
        now=lambda: datetime(2026, 11, 17, tzinfo=timezone.utc),
    )

    result = client.list_objects_v2(
        Bucket="research",
        Prefix="team a/",
        ContinuationToken="before+token",
    )

    assert str(observed[0].url) == (
        "https://objects.example.test/research/?"
        "continuation-token=before%2Btoken&list-type=2&prefix=team%20a%2F"
    )
    assert result == {
        "Contents": [{"Key": "team a/paper.pdf"}],
        "IsTruncated": True,
        "NextContinuationToken": "next+token",
    }
    http_client.close()
