from pathlib import Path
from uuid import UUID

from app.adapters.local_object_storage import LocalObjectStorage
from app.object_storage import ObjectStorage

class ObjectDatasetStorage:
    """Map dataset semantics onto immutable object storage."""

    def __init__(self, objects: ObjectStorage) -> None:
        self._objects = objects

    def save(self, project_id: UUID, dataset_id: UUID, content: bytes) -> str:
        storage_key = f"{project_id}/{dataset_id}.csv"
        self._objects.write(storage_key, content, content_type="text/csv")
        return storage_key

    def read(self, storage_key: str) -> bytes:
        return self._objects.read(storage_key)


class LocalDatasetStorage(ObjectDatasetStorage):
    """Backward-compatible local adapter for source datasets."""

    def __init__(self, root: Path) -> None:
        super().__init__(LocalObjectStorage(root))
