"""The only module that talks to Gemini."""

from functools import lru_cache
from typing import Protocol

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings


class LLMError(Exception):
    """Gemini could not be reached, or its answer did not match the schema."""


class StructuredLLM(Protocol):
    """What agents need from an LLM. Tests provide a fake with the same method."""

    def generate[T: BaseModel](self, system: str, prompt: str, output_type: type[T]) -> T: ...


class GeminiLLM:
    def __init__(self, api_key: str, model: str) -> None:
        self._model = model
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=60_000,  # milliseconds
                # Busy (503) and rate-limit (429) errors are often temporary.
                retry_options=types.HttpRetryOptions(
                    attempts=4,
                    initial_delay=2,
                    max_delay=20,
                    http_status_codes=[429, 500, 502, 503, 504],
                ),
            ),
        )

    def generate[T: BaseModel](self, system: str, prompt: str, output_type: type[T]) -> T:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_schema=output_type,
                ),
            )
        except errors.APIError as exc:
            raise LLMError(f"Gemini request failed with status {exc.code}") from exc
        except httpx2.TransportError as exc:
            raise LLMError("Could not reach Gemini") from exc

        try:
            return output_type.model_validate_json(response.text or "")
        except ValidationError as exc:
            raise LLMError(f"Gemini returned an invalid answer: {exc}") from exc


@lru_cache
def get_llm() -> StructuredLLM:
    settings = get_settings()
    key = settings.gemini_api_key.get_secret_value().strip() if settings.gemini_api_key else ""
    if not key:
        raise LLMError("Set GEMINI_API_KEY in .env")
    return GeminiLLM(key, settings.gemini_model)
