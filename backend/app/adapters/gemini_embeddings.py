"""Gemini embedding adapter supporting batched document and query embeddings."""

import asyncio
from collections.abc import Sequence

from google.genai import types

from app.adapters.gemini_llm import is_transient_error
from app.adapters.genai_client import VertexAIMode, build_genai_client
from app.core.security import sanitize_error_message


class GeminiEmbeddingProvider:
    """Google GenAI embedding wrapper producing fixed-dimension normalized vectors."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dim: int = 768,
        vertexai_mode: VertexAIMode = "auto",
    ) -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required when EMBEDDING_PROVIDER=gemini.")
        self._api_key = api_key.strip()
        self._client = build_genai_client(self._api_key, vertexai_mode=vertexai_mode)
        self._model = model.strip()
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    async def _embed(self, contents: list[str], task_type: str) -> list[list[float]]:
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = await self._client.aio.models.embed_content(
                    model=self._model,
                    contents=contents,
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=self._dim,
                    ),
                )
                return [list(item.values) for item in response.embeddings]
            except Exception as exc:
                last_exc = exc
                if attempt < 2 and is_transient_error(exc):
                    await asyncio.sleep(0.8 * (2**attempt))
                    continue
                raise RuntimeError(sanitize_error_message(str(exc), self._api_key)) from exc
        raise RuntimeError(sanitize_error_message(str(last_exc), self._api_key))

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return await self._embed(list(texts), task_type="RETRIEVAL_DOCUMENT")

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self._embed([text], task_type="RETRIEVAL_QUERY")
        return vectors[0]
