from io import BytesIO
from pathlib import Path

import pytest

from app.adapters.local_object_storage import LocalObjectStorage
from app.adapters.s3_object_storage import S3ObjectStorage
from app.object_storage import (
    InvalidObjectKeyError,
    ObjectConflictError,
    ObjectStorageError,
    content_digest,
)


class FakeS3Error(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict] = {}

    def head_object(self, *, Bucket: str, Key: str):
        try:
            stored = self.objects[(Bucket, Key)]
        except KeyError as error:
            raise FakeS3Error("NoSuchKey") from error
        return {
            "ContentLength": len(stored["content"]),
            "Metadata": stored["metadata"],
        }

    def get_object(self, *, Bucket: str, Key: str):
        try:
            stored = self.objects[(Bucket, Key)]
        except KeyError as error:
            raise FakeS3Error("NoSuchKey") from error
        return {"Body": BytesIO(stored["content"])}

    def put_object(self, **kwargs):
        identity = (kwargs["Bucket"], kwargs["Key"])
        if kwargs.get("IfNoneMatch") == "*" and identity in self.objects:
            raise FakeS3Error("PreconditionFailed")
        self.objects[identity] = {
            "content": bytes(kwargs["Body"]),
            "metadata": dict(kwargs["Metadata"]),
            "content_type": kwargs["ContentType"],
        }
        return {}

    def delete_object(self, *, Bucket: str, Key: str):
        self.objects.pop((Bucket, Key), None)
        return {}


def test_local_object_storage_is_immutable_and_idempotent(tmp_path: Path) -> None:
    storage = LocalObjectStorage(tmp_path / "objects")
    content = b"research data"
    digest = content_digest(content)

    first = storage.write(
        "project/data.csv",
        content,
        content_type="text/csv",
        expected_sha256=digest,
    )
    repeated = storage.write("project/data.csv", content)

    assert first == repeated
    assert storage.inspect("project/data.csv") == first
    assert storage.read("project/data.csv") == content
    with pytest.raises(ObjectConflictError):
        storage.write("project/data.csv", b"different")
    with pytest.raises(ObjectStorageError, match="expected SHA-256"):
        storage.write("project/other.csv", content, expected_sha256="0" * 64)
    with pytest.raises(InvalidObjectKeyError):
        storage.read("../outside.csv")

    storage.delete("project/data.csv")
    assert storage.inspect("project/data.csv") is None


def test_s3_object_storage_uses_prefix_hash_metadata_and_conditional_write() -> None:
    client = FakeS3Client()
    storage = S3ObjectStorage(client, "research", prefix="human-factors/uploads")
    content = b"%PDF-1.7\nfixture"

    stored = storage.write(
        "project/paper.pdf",
        content,
        content_type="application/pdf",
    )
    repeated = storage.write("project/paper.pdf", content)

    remote = client.objects[(
        "research",
        "human-factors/uploads/project/paper.pdf",
    )]
    assert repeated == stored
    assert remote["metadata"] == {"sha256": content_digest(content)}
    assert remote["content_type"] == "application/pdf"
    assert storage.read("project/paper.pdf") == content
    with pytest.raises(ObjectConflictError):
        storage.write("project/paper.pdf", b"different")

    storage.delete("project/paper.pdf")
    assert storage.inspect("project/paper.pdf") is None


def test_s3_inspection_hashes_legacy_object_without_metadata() -> None:
    client = FakeS3Client()
    client.objects[("research", "legacy/data.csv")] = {
        "content": b"id,value\n1,4\n",
        "metadata": {},
        "content_type": "text/csv",
    }
    storage = S3ObjectStorage(client, "research")

    inspected = storage.inspect("legacy/data.csv")

    assert inspected is not None
    assert inspected.sha256 == content_digest(b"id,value\n1,4\n")
    assert inspected.size == 13
