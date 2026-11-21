import os
import tempfile
from pathlib import Path

from app.object_storage import (
    ObjectConflictError,
    ObjectStorageError,
    StoredObject,
    content_digest,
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
        content = target.read_bytes()
        return StoredObject(
            key=normalized,
            size=len(content),
            sha256=content_digest(content),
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
            content = path.read_bytes()
            objects.append(
                StoredObject(
                    key=key,
                    size=len(content),
                    sha256=content_digest(content),
                )
            )
        return objects

    def read(self, key: str) -> bytes:
        normalized = validate_object_key(key)
        target = self._resolve(normalized)
        try:
            return target.read_bytes()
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
        del content_type
        normalized = validate_object_key(key)
        digest = content_digest(content)
        if expected_sha256 is not None and digest != expected_sha256:
            raise ObjectStorageError(
                f"Object content does not match expected SHA-256: {normalized}"
            )
        existing = self.inspect(normalized)
        if existing is not None:
            if existing.sha256 == digest and existing.size == len(content):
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
                temporary.write(content)
            try:
                if os.name == "nt":
                    os.rename(temporary_path, target)
                    temporary_path = None
                else:
                    os.link(temporary_path, target)
            except OSError:
                raced = self.inspect(normalized)
                if raced is not None and raced.sha256 == digest:
                    return raced
                if raced is not None:
                    raise ObjectConflictError(
                        f"Object appeared with other content: {normalized}"
                    )
                raise
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        return StoredObject(key=normalized, size=len(content), sha256=digest)

    def delete(self, key: str) -> None:
        normalized = validate_object_key(key)
        self._resolve(normalized).unlink(missing_ok=True)

    def _resolve(self, key: str) -> Path:
        target = self._root.joinpath(*key.split("/")).resolve()
        if not target.is_relative_to(self._root):
            raise ObjectStorageError("Object target escaped the storage root")
        return target
