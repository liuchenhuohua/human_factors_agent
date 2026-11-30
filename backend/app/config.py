from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.adapters.llm_generator import StructuredOutputMode


class Settings(BaseSettings):
    app_name: str = "人因工程个人助手"
    database_path: Path = Path("human_factors.db")
    database_url: SecretStr | None = None
    checkpoint_database_path: Path = Path("workflow_checkpoints.sqlite")
    allowed_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-6-luna"
    llm_api_mode: Literal["responses", "chat_completions"] = "responses"
    llm_structured_output_mode: StructuredOutputMode = "json_object"
    llm_timeout_seconds: float = 60.0
    crossref_base_url: str = "https://api.crossref.org/v1"
    crossref_timeout_seconds: float = 30.0
    crossref_mailto: str | None = None
    document_storage_path: Path = Path("data/uploads")
    max_pdf_upload_mb: int = 25
    max_pdf_pages: int = 250
    dataset_storage_path: Path = Path("data/datasets")
    max_csv_upload_mb: int = 20
    object_storage_backend: Literal["local", "s3"] = "local"
    s3_endpoint_url: str | None = None
    s3_region: str = "us-east-1"
    s3_bucket: str | None = None
    s3_prefix: str = "human-factors"
    s3_addressing_style: Literal["path", "virtual"] = "virtual"
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_session_token: SecretStr | None = None
    s3_allow_insecure_http: bool = False
    s3_timeout_seconds: float = 30.0
    background_job_workers: int = 2
    background_job_lease_seconds: float = 30.0
    background_job_poll_seconds: float = 1.0
    migration_export_path: Path = Path("data/migrations")
    migration_orphan_grace_hours: float = 1.0
    migration_result_retention_days: float = 30.0
    session_hours: int = 168

    @field_validator(
        "llm_api_key",
        "database_url",
        "s3_access_key_id",
        "s3_secret_access_key",
        "s3_session_token",
        mode="before",
    )
    @classmethod
    def empty_secret_is_none(cls, value):
        if value is None:
            return None
        if isinstance(value, SecretStr):
            return value if value.get_secret_value().strip() else None
        return value if str(value).strip() else None

    @field_validator("s3_endpoint_url", "s3_bucket", mode="before")
    @classmethod
    def empty_text_is_none(cls, value):
        if value is None:
            return None
        normalized = str(value).strip()
        return normalized or None

    model_config = SettingsConfigDict(env_prefix="HFA_", env_file=".env")


settings = Settings()

