import hashlib
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Protocol


class ObjectStorageError(RuntimeError):
    pass


class ObjectConflictError(ObjectStorageError):
    pass


class InvalidObjectKeyError(ObjectStorageError):
    pass


@dataclass(frozen=True)
class StoredObject:
    key: str
    size: int
    sha256: str


class ObjectStorage(Protocol):
    """Immutable binary objects addressed by safe POSIX-style keys."""

    def inspect(self, key: str) -> StoredObject | None: ...

    def list(self, prefix: str = "") -> list[StoredObject]: ...

    def read(self, key: str) -> bytes: ...

    def write(
        self,
        key: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
        expected_sha256: str | None = None,
    ) -> StoredObject: ...

    def delete(self, key: str) -> None: ...


def validate_object_key(key: str) -> str:
    path = PurePosixPath(key)
    if (
        not key
        or "\\" in key
        or path.is_absolute()
        or ".." in path.parts
        or "." in path.parts
        or key.endswith("/")
    ):
        raise InvalidObjectKeyError(f"Invalid object key: {key!r}")
    normalized = path.as_posix()
    if normalized != key:
        raise InvalidObjectKeyError(f"Object key is not normalized: {key!r}")
    return normalized


def validate_object_prefix(prefix: str) -> str:
    if not prefix:
        return ""
    return validate_object_key(prefix)


def content_digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()
