import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from app.adapters.http_s3_client import HttpS3Client
from app.adapters.local_object_storage import LocalObjectStorage
from app.adapters.s3_object_storage import S3Client, S3ObjectStorage
from app.config import Settings
from app.object_storage import (
    InvalidObjectKeyError,
    ObjectStorage,
    validate_object_key,
)


class ObjectStorageConfigurationError(RuntimeError):
    pass


@dataclass
class ObjectStorageRuntime:
    backend: Literal["local", "s3"]
    documents: ObjectStorage
    datasets: ObjectStorage
    _close: Callable[[], None]

    def close(self) -> None:
        self._close()


def build_object_storage_runtime(
    app_settings: Settings,
    *,
    s3_client: S3Client | None = None,
) -> ObjectStorageRuntime:
    if app_settings.object_storage_backend == "local":
        return ObjectStorageRuntime(
            backend="local",
            documents=LocalObjectStorage(app_settings.document_storage_path),
            datasets=LocalObjectStorage(app_settings.dataset_storage_path),
            _close=lambda: None,
        )

    missing = [
        name
        for name, value in {
            "HFA_S3_BUCKET": app_settings.s3_bucket,
            "HFA_S3_ACCESS_KEY_ID": app_settings.s3_access_key_id,
            "HFA_S3_SECRET_ACCESS_KEY": app_settings.s3_secret_access_key,
        }.items()
        if value is None
    ]
    if missing:
        raise ObjectStorageConfigurationError(
            "S3 object storage is missing: " + ", ".join(missing)
        )
    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9.-]{1,61}[A-Za-z0-9]",
        app_settings.s3_bucket,
    ):
        raise ObjectStorageConfigurationError("S3 bucket name is invalid")
    prefix = app_settings.s3_prefix.strip("/")
    if prefix:
        try:
            validate_object_key(prefix)
        except InvalidObjectKeyError as error:
            raise ObjectStorageConfigurationError("S3 prefix is invalid") from error
    endpoint = app_settings.s3_endpoint_url or (
        f"https://s3.{app_settings.s3_region}.amazonaws.com"
    )
    owns_client = s3_client is None
    if s3_client is None:
        try:
            s3_client = HttpS3Client(
                endpoint_url=endpoint,
                region=app_settings.s3_region,
                access_key_id=app_settings.s3_access_key_id.get_secret_value(),
                secret_access_key=(
                    app_settings.s3_secret_access_key.get_secret_value()
                ),
                session_token=(
                    app_settings.s3_session_token.get_secret_value()
                    if app_settings.s3_session_token is not None
                    else None
                ),
                addressing_style=app_settings.s3_addressing_style,
                allow_insecure_http=app_settings.s3_allow_insecure_http,
                timeout_seconds=app_settings.s3_timeout_seconds,
            )
        except ValueError as error:
            raise ObjectStorageConfigurationError(str(error)) from error
    close = getattr(s3_client, "close", None)
    return ObjectStorageRuntime(
        backend="s3",
        documents=S3ObjectStorage(
            s3_client,
            app_settings.s3_bucket,
            _join_prefix(prefix, "documents"),
        ),
        datasets=S3ObjectStorage(
            s3_client,
            app_settings.s3_bucket,
            _join_prefix(prefix, "datasets"),
        ),
        _close=(close if owns_client and callable(close) else lambda: None),
    )


def _join_prefix(prefix: str, child: str) -> str:
    return f"{prefix}/{child}" if prefix else child
