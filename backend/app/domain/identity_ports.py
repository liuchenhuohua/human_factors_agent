from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain.identity import StoredIdentity, StoredSession, UserAccount


class IdentityStore(Protocol):
    def create_account(self, email: str, password_digest: str) -> StoredIdentity: ...

    def find_by_email(self, email: str) -> StoredIdentity | None: ...

    def get_account(self, user_id: UUID) -> UserAccount | None: ...

    def replace_password_and_delete_sessions(
        self,
        user_id: UUID,
        password_digest: str,
    ) -> None: ...

    def save_session(
        self,
        token_digest: str,
        user_id: UUID,
        expires_at: datetime,
    ) -> None: ...

    def get_session(self, token_digest: str) -> StoredSession | None: ...

    def delete_session(self, token_digest: str) -> None: ...

    def assign_project(self, project_id: UUID, user_id: UUID) -> None: ...

    def claim_project_if_unowned(self, project_id: UUID, user_id: UUID) -> bool: ...

    def project_ids(self, user_id: UUID) -> set[UUID]: ...

