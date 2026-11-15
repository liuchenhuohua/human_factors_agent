from datetime import datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from app.domain.project import utc_now


class UserAccount(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    email: str
    is_admin: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class StoredIdentity(UserAccount):
    password_digest: str


class AuthCredentials(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        local, separator, domain = normalized.partition("@")
        if not separator or not local or "." not in domain:
            raise ValueError("Enter a valid email address")
        return normalized


class AuthSession(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserAccount


class StoredSession(BaseModel):
    token_digest: str
    user_id: UUID
    expires_at: datetime

