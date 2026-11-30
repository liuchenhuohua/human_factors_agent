import json
import re

import httpx
from pydantic import BaseModel

from app.adapters.llm_generator import (
    OutputModel,
    StructuredGenerationError,
    StructuredOutputMode,
    clean_openai_schema,
)

_CODE_FENCE_PATTERN = re.compile(
    r"```(?:json)?\s*\n?(.*?)\n?\s*```",
    re.DOTALL | re.IGNORECASE,
)


class OpenAIChatCompletionsGenerator:
    """Generate schema-validated artifacts through an OpenAI-compatible Chat Completions endpoint."""

    def __init__(
        self,
        api_key: str | None,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        structured_output_mode: StructuredOutputMode = "json_object",
        timeout_seconds: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        self.structured_output_mode = structured_output_mode
        self._owns_client = client is None
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = client or httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout_seconds,
        )

    def generate(
        self,
        output_type: type[OutputModel],
        schema_name: str,
        system_prompt: str,
        user_prompt: str,
    ) -> OutputModel:
        effective_system_prompt = self._build_system_prompt(
            system_prompt, output_type
        )
        messages: list[dict[str, str]] = [
            {"role": "system", "content": effective_system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        response_format = self._build_response_format(schema_name, output_type)

        for attempt in range(2):
            payload: dict = {"model": self.model, "messages": messages}
            if response_format is not None:
                payload["response_format"] = response_format

            try:
                response = self._client.post(
                    "/chat/completions", json=payload, headers=self._headers
                )
                response.raise_for_status()
                response_data = response.json()
                output_text = self._extract_output_text(response_data)
            except StructuredGenerationError:
                raise
            except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
                raise StructuredGenerationError(
                    f"Model generation failed: {error}"
                ) from error

            try:
                return output_type.model_validate_json(
                    self._strip_code_fence(output_text)
                )
            except ValueError as error:
                if attempt == 1:
                    raise StructuredGenerationError(
                        f"Model generation failed: {error}"
                    ) from error
                messages = [
                    *messages,
                    {"role": "assistant", "content": output_text},
                    {
                        "role": "user",
                        "content": (
                            "Validation error in your previous JSON response:\n"
                            f"{error}\n\n"
                            "Fix all issues and return only valid JSON matching the schema."
                        ),
                    },
                ]

        raise StructuredGenerationError("Model generation failed.")

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _build_system_prompt(
        self, system_prompt: str, output_type: type[BaseModel]
    ) -> str:
        if self.structured_output_mode == "json_schema":
            return system_prompt
        schema_text = json.dumps(output_type.model_json_schema(), ensure_ascii=False)
        return (
            f"{system_prompt}\n\n"
            "Return strictly valid JSON (no surrounding prose) matching this JSON Schema:\n"
            f"{schema_text}"
        )

    def _build_response_format(
        self, schema_name: str, output_type: type[BaseModel]
    ) -> dict | None:
        if self.structured_output_mode == "json_object":
            return {"type": "json_object"}
        if self.structured_output_mode == "json_schema":
            return {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": clean_openai_schema(output_type),
                },
            }
        return None

    @staticmethod
    def _extract_output_text(response_data: dict) -> str:
        choices = response_data.get("choices") or []
        if not choices:
            raise StructuredGenerationError("Model returned no choices.")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content
        raise StructuredGenerationError("Model returned empty message content.")

    @staticmethod
    def _strip_code_fence(text: str) -> str:
        match = _CODE_FENCE_PATTERN.search(text)
        return match.group(1).strip() if match else text.strip()
