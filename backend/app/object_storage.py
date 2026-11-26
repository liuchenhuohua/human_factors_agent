import hashlib
import re
from collections.abc import Iterable, Iterator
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

    def iter_bytes(
        self,
        key: str,
        *,
        chunk_size: int = 1024 * 1024,
    ) -> Iterator[bytes]: ...

    def write(
        self,
        key: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
        expected_sha256: str | None = None,
    ) -> StoredObject: ...

    def write_stream(
        self,
        key: str,
        chunks: Iterable[bytes],
        *,
        size: int,
        sha256: str,
        content_type: str = "application/octet-stream",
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


def validate_stream_metadata(*, size: int, sha256: str) -> None:
    if size < 0:
        raise ObjectStorageError("Object size must not be negative")
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ObjectStorageError(
            "Object SHA-256 must be 64 lowercase hexadecimal characters"
        )


def validated_chunks(
    chunks: Iterable[bytes],
    *,
    size: int,
    sha256: str,
) -> Iterator[bytes]:
    """Yield non-empty chunks while enforcing the declared object identity."""

    validate_stream_metadata(size=size, sha256=sha256)
    digest = hashlib.sha256()
    consumed = 0
    for chunk in chunks:
        if not isinstance(chunk, bytes):
            raise ObjectStorageError("Object stream chunks must be bytes")
        if not chunk:
            continue
        consumed += len(chunk)
        if consumed > size:
            raise ObjectStorageError("Object stream exceeded its declared size")
        digest.update(chunk)
        yield chunk
    if consumed != size:
        raise ObjectStorageError(
            f"Object stream size mismatch: expected {size}, received {consumed}"
        )
    if digest.hexdigest() != sha256:
        raise ObjectStorageError("Object stream does not match expected SHA-256")
