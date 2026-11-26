import hashlib
import os
import tempfile
from collections.abc import Iterable, Iterator
from pathlib import Path

from app.object_storage import (
    ObjectConflictError,
    ObjectStorageError,
    StoredObject,
    content_digest,
    validated_chunks,
    validate_stream_metadata,
    validate_object_key,
    validate_object_prefix,
)


class LocalObjectStorage:
    """Immutable object storage rooted in one local directory."""

    def __init__(self, root: Path) -> None:
        self._root = root.expanduser().resolve()

    def inspect(self, key: str) -> StoredObject | None:
        normalized = validate_object_key(key)
        target = self._resolve(normalized)
        if not target.exists():
            return None
        if not target.is_file():
            raise ObjectConflictError(f"Object key is not a file: {normalized}")
        return StoredObject(
            key=normalized,
            size=target.stat().st_size,
            sha256=self._file_digest(target),
        )

    def list(self, prefix: str = "") -> list[StoredObject]:
        normalized_prefix = validate_object_prefix(prefix)
        if not self._root.exists():
            return []
        if not self._root.is_dir():
            raise ObjectStorageError("Object storage root is not a directory")
        objects: list[StoredObject] = []
        for path in sorted(self._root.rglob("*")):
            if path.is_symlink():
                raise ObjectStorageError(f"Symbolic links are not allowed: {path}")
            if not path.is_file() or path.name.startswith(".hfa-object-"):
                continue
            key = path.relative_to(self._root).as_posix()
            validate_object_key(key)
            if normalized_prefix and not (
                key == normalized_prefix or key.startswith(normalized_prefix + "/")
            ):
                continue
            objects.append(
                StoredObject(
                    key=key,
                    size=path.stat().st_size,
                    sha256=self._file_digest(path),
                )
            )
        return objects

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
        target = self._resolve(normalized)
        try:
            with target.open("rb") as source:
                while chunk := source.read(chunk_size):
                    yield chunk
        except FileNotFoundError as error:
            raise ObjectStorageError(f"Object does not exist: {normalized}") from error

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
        del content_type
        normalized = validate_object_key(key)
        validate_stream_metadata(size=size, sha256=sha256)
        existing = self.inspect(normalized)
        if existing is not None:
            if existing.sha256 == sha256 and existing.size == size:
                return existing
            raise ObjectConflictError(f"Object already exists with other content: {normalized}")

        target = self._resolve(normalized)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                prefix=".hfa-object-",
                dir=target.parent,
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                for chunk in validated_chunks(chunks, size=size, sha256=sha256):
                    temporary.write(chunk)
                temporary.flush()
                os.fsync(temporary.fileno())
            try:
                if os.name == "nt":
                    os.rename(temporary_path, target)
                    temporary_path = None
                else:
                    os.link(temporary_path, target)
            except OSError:
                raced = self.inspect(normalized)
                if (
                    raced is not None
                    and raced.sha256 == sha256
                    and raced.size == size
                ):
                    return raced
                if raced is not None:
                    raise ObjectConflictError(
                        f"Object appeared with other content: {normalized}"
                    )
                raise
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        return StoredObject(key=normalized, size=size, sha256=sha256)

    def delete(self, key: str) -> None:
        normalized = validate_object_key(key)
        self._resolve(normalized).unlink(missing_ok=True)

    def _resolve(self, key: str) -> Path:
        target = self._root.joinpath(*key.split("/")).resolve()
        if not target.is_relative_to(self._root):
            raise ObjectStorageError("Object target escaped the storage root")
        return target

    @staticmethod
    def _file_digest(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
