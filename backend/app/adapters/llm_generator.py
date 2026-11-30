from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel

OutputModel = TypeVar("OutputModel", bound=BaseModel)
StructuredOutputMode = Literal["json_object", "json_schema", "prompt_only"]


class StructuredGenerationError(RuntimeError):
    """Raised when a model cannot return a schema-valid artifact."""


class StructuredGenerator(Protocol):
    """Protocol for schema-validated structured LLM generation."""

    model: str

    def generate(
        self,
        output_type: type[OutputModel],
        schema_name: str,
        system_prompt: str,
        user_prompt: str,
    ) -> OutputModel: ...

    def close(self) -> None: ...


def clean_openai_schema(output_type: type[BaseModel]) -> dict:
    """Return a JSON schema stripped of unsupported strict-mode keywords."""

    def clean(value):
        if isinstance(value, dict):
            return {
                key: clean(item)
                for key, item in value.items()
                if key not in {"default", "minLength", "maxLength", "title"}
            }
        if isinstance(value, list):
            return [clean(item) for item in value]
        return value

    return clean(output_type.model_json_schema())
