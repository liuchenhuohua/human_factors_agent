from pathlib import Path

import pytest

from app.adapters.local_object_storage import LocalObjectStorage
from app.cli import create_migration_bundle
from app.config import Settings
from app.storage_runtime import (
    ObjectStorageConfigurationError,
    build_object_storage_runtime,
)


class FakeS3Error(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.puts: list[dict] = []
        self.closed = False

    def head_object(self, *, Bucket: str, Key: str):
        identity = (Bucket, Key)
        if identity not in self.objects:
            raise FakeS3Error("NoSuchKey")
        return {"ContentLength": len(self.objects[identity]), "Metadata": {}}

    def get_object(self, *, Bucket: str, Key: str):
        from io import BytesIO

        return {"Body": BytesIO(self.objects[(Bucket, Key)])}

    def put_object(self, **kwargs):
        self.puts.append(kwargs)
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = bytes(kwargs["Body"])
        return {}

    def delete_object(self, *, Bucket: str, Key: str):
        self.objects.pop((Bucket, Key), None)
        return {}

    def close(self) -> None:
        self.closed = True


def test_local_storage_runtime_is_lazy_and_uses_existing_paths(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    datasets = tmp_path / "datasets"

    runtime = build_object_storage_runtime(
        Settings(
            document_storage_path=documents,
            dataset_storage_path=datasets,
            _env_file=None,
        )
    )

    assert runtime.backend == "local"
    assert isinstance(runtime.documents, LocalObjectStorage)
    assert isinstance(runtime.datasets, LocalObjectStorage)
    assert not documents.exists()
    assert not datasets.exists()
    runtime.close()


def test_s3_storage_runtime_validates_required_configuration() -> None:
    with pytest.raises(ObjectStorageConfigurationError) as captured:
        build_object_storage_runtime(
            Settings(object_storage_backend="s3", _env_file=None)
        )

    rendered = str(captured.value)
    assert "HFA_S3_BUCKET" in rendered
    assert "HFA_S3_ACCESS_KEY_ID" in rendered
    assert "HFA_S3_SECRET_ACCESS_KEY" in rendered

    with pytest.raises(ObjectStorageConfigurationError, match="bucket name"):
        build_object_storage_runtime(
            Settings(
                object_storage_backend="s3",
                s3_bucket="not/a/bucket",
                s3_access_key_id="access",
                s3_secret_access_key="secret",
                _env_file=None,
            )
        )

    with pytest.raises(ObjectStorageConfigurationError, match="HTTPS"):
        build_object_storage_runtime(
            Settings(
                object_storage_backend="s3",
                s3_endpoint_url="http://127.0.0.1:9000",
                s3_bucket="research-bucket",
                s3_access_key_id="access",
                s3_secret_access_key="secret",
                _env_file=None,
            )
        )


def test_s3_storage_runtime_namespaces_objects_and_does_not_own_injected_client() -> None:
    client = FakeS3Client()
    runtime = build_object_storage_runtime(
        Settings(
            object_storage_backend="s3",
            s3_bucket="research",
            s3_prefix="team-a",
            s3_access_key_id="access",
            s3_secret_access_key="secret",
            _env_file=None,
        ),
        s3_client=client,
    )

    runtime.documents.write("project/paper.pdf", b"paper")
    runtime.datasets.write("project/study.csv", b"id,value\n1,4\n")
    runtime.close()

    assert runtime.backend == "s3"
    assert [request["Key"] for request in client.puts] == [
        "team-a/documents/project/paper.pdf",
        "team-a/datasets/project/study.csv",
    ]
    assert client.closed is False


def test_native_s3_runtime_is_lazy_and_masks_credentials() -> None:
    settings = Settings(
        object_storage_backend="s3",
        s3_bucket="research-bucket",
        s3_access_key_id="access-value",
        s3_secret_access_key="secret-value",
        _env_file=None,
    )

    runtime = build_object_storage_runtime(settings)

    assert runtime.backend == "s3"
    assert "access-value" not in repr(settings)
    assert "secret-value" not in repr(settings)
    runtime.close()


def test_bundle_creation_refuses_s3_until_streaming_export_exists(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        create_migration_bundle,
        "settings",
        Settings(
            object_storage_backend="s3",
            s3_bucket="research-bucket",
            s3_access_key_id="access",
            s3_secret_access_key="secret",
            _env_file=None,
        ),
    )
    output = tmp_path / "migration.zip"

    with pytest.raises(SystemExit) as captured:
        create_migration_bundle.main(["--output", str(output)])

    assert captured.value.code == 2
    assert not output.exists()
