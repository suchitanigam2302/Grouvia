"""The only module that talks to Gemini."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Protocol

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.models.preference import EMBEDDING_DIMENSIONS

# A constant, not a setting: vectors from different models cannot be compared.
# Changing it means embedding every stored memory again.
EMBEDDING_MODEL = "gemini-embedding-2"


# The only text about an LLM failure that users may see
UNAVAILABLE_MESSAGE = "The AI service could not answer. Please try again."


class LLMError(Exception):
    """Gemini could not be reached, or its answer did not match the schema.

    The message may quote the answer, including private memories. Log it, but never show it.
    """


class StructuredLLM(Protocol):
    """What agents need from an LLM. Tests provide a fake with the same method."""

    def generate[T: BaseModel](self, system: str, prompt: str, output_type: type[T]) -> T: ...


class Embedder(Protocol):
    """Turns text into vectors, so texts with similar meaning are close together."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_queries(self, texts: list[str]) -> list[list[float]]: ...


class GeminiLLM:
    def __init__(self, api_key: str, model: str) -> None:
        self._model = model
        self._client = _create_client(api_key)

    def generate[T: BaseModel](self, system: str, prompt: str, output_type: type[T]) -> T:
        with _translate_errors():
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_schema=output_type,
                ),
            )

        try:
            return output_type.model_validate_json(response.text or "")
        except ValidationError as exc:
            raise LLMError(f"Gemini returned an invalid answer: {exc}") from exc


class GeminiEmbedder:
    def __init__(self, api_key: str) -> None:
        self._client = _create_client(api_key)

    # The model expects these prefixes: a stored text and a search query play different roles.
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed([f"title: none | text: {text}" for text in texts])

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self._embed([f"task: search result | query: {text}" for text in texts])

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with _translate_errors():
            response = self._client.models.embed_content(
                model=EMBEDDING_MODEL,
                # One Content per text. A plain list of strings could be merged into one vector.
                contents=[types.Content(parts=[types.Part(text=text)]) for text in texts],
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSIONS),
            )
        vectors = [item.values or [] for item in response.embeddings or []]
        if len(vectors) != len(texts) or any(len(v) != EMBEDDING_DIMENSIONS for v in vectors):
            raise LLMError("Gemini returned unexpected embeddings")
        return vectors


@lru_cache
def get_llm() -> StructuredLLM:
    return GeminiLLM(_require_api_key(), get_settings().gemini_model)


@lru_cache
def get_embedder() -> Embedder:
    return GeminiEmbedder(_require_api_key())


def _create_client(api_key: str) -> genai.Client:
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=60_000,  # milliseconds
            # Busy (503) and rate-limit (429) errors are often temporary.
            retry_options=types.HttpRetryOptions(
                attempts=5,
                initial_delay=2,
                max_delay=30,
                http_status_codes=[429, 500, 502, 503, 504],
            ),
        ),
    )


@contextmanager
def _translate_errors() -> Iterator[None]:
    """Turn Gemini and network errors into one error type for the rest of the app."""
    try:
        yield
    except errors.APIError as exc:
        raise LLMError(f"Gemini request failed with status {exc.code}: {exc.message}") from exc
    except httpx2.TransportError as exc:
        raise LLMError("Could not reach Gemini") from exc


def _require_api_key() -> str:
    key = get_settings().gemini_api_key
    if key is None or not key.get_secret_value().strip():
        raise LLMError("Set GEMINI_API_KEY in .env")
    return key.get_secret_value().strip()
