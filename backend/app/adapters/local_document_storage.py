import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from app.adapters.local_object_storage import LocalObjectStorage
from app.domain.evidence import EvidenceDocument
from app.object_storage import ObjectStorage


class ObjectDocumentStorage:
    """Map evidence-document semantics onto immutable object storage."""

    def __init__(self, objects: ObjectStorage) -> None:
        self._objects = objects

    def save(
        self,
        project_id: UUID,
        candidate_id: UUID,
        filename: str,
        content_type: str,
        content: bytes,
        page_count: int,
    ) -> EvidenceDocument:
        document_id = uuid4()
        storage_key = f"{project_id}/{candidate_id}/{document_id}.pdf"
        digest = hashlib.sha256(content).hexdigest()
        self._objects.write(
            storage_key,
            content,
            content_type=content_type,
            expected_sha256=digest,
        )
        return EvidenceDocument(
            id=document_id,
            candidate_id=candidate_id,
            filename=Path(filename).name,
            content_type=content_type,
            byte_size=len(content),
            sha256=digest,
            storage_key=storage_key,
            page_count=page_count,
        )

    def read(self, storage_key: str) -> bytes:
        return self._objects.read(storage_key)

    def delete(self, storage_key: str) -> None:
        self._objects.delete(storage_key)


class LocalDocumentStorage(ObjectDocumentStorage):
    """Backward-compatible local adapter for evidence documents."""

    def __init__(self, root: Path) -> None:
        super().__init__(LocalObjectStorage(root))
