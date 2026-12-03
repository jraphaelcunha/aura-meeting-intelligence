"""Abstract provider protocols keeping services decoupled from concrete SDKs."""

from collections.abc import AsyncIterator, Sequence
from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.domain.models import LLMUsage

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LLMProvider(Protocol):
    """Contract for streaming grounded Q&A and structured JSON extraction."""

    def stream_answer(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        """Yield incremental answer text chunks for SSE streaming."""
        ...

    async def generate_json(
        self, system_prompt: str, user_prompt: str, schema: type[SchemaT]
    ) -> SchemaT:
        """Generate structured output strictly validated against `schema`."""
        ...

    def last_usage(self) -> LLMUsage:
        """Return token and cost metadata from the most recent LLM invocation."""
        ...


class EmbeddingProvider(Protocol):
    """Contract for text embedding generation."""

    @property
    def dim(self) -> int:
        """Return embedding vector dimensionality."""
        ...

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of document/chunk strings."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """Embed a single search query string."""
        ...


class TranscriptionProvider(Protocol):
    """Contract for Voice-to-Transcript audio processing."""

    async def transcribe_audio(
        self, audio_bytes: bytes, filename: str, content_type: str
    ) -> str:
        """Convert audio bytes into canonical `[HH:MM:SS] Speaker: text` transcript text."""
        ...
