"""Gemini streaming & structured JSON LLM adapter with transient retry hygiene."""

import asyncio
import inspect
import json
from collections.abc import AsyncIterator
from typing import Any, TypeVar

from google.genai import types
from pydantic import BaseModel

from app.adapters.genai_client import VertexAIMode, build_genai_client
from app.core.security import sanitize_error_message
from app.domain.models import LLMUsage

SchemaT = TypeVar("SchemaT", bound=BaseModel)

# Approximate Flash pricing per 1M tokens for observability estimation
_INPUT_USD_PER_1M = 0.15
_OUTPUT_USD_PER_1M = 0.60


def _estimate_cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    return round(
        (prompt_tokens / 1_000_000) * _INPUT_USD_PER_1M
        + (completion_tokens / 1_000_000) * _OUTPUT_USD_PER_1M,
        6,
    )


_TRANSIENT_MARKERS: tuple[str, ...] = (
    "429",
    "500",
    "502",
    "503",
    "504",
    "unavailable",
    "high demand",
    "overloaded",
    "rate",
    "timeout",
    "resource_exhausted",
    "deadline_exceeded",
)


def is_transient_error(exc: Exception) -> bool:
    """Return True if a Gemini SDK exception represents a transient/retryable error."""
    code = getattr(exc, "code", None)
    if isinstance(code, int) and code in {429, 500, 502, 503, 504}:
        return True
    msg = str(exc).lower()
    return any(marker in msg for marker in _TRANSIENT_MARKERS)


async def _close_stream_quietly(stream_obj: Any) -> None:
    """Close an async/sync Gemini stream iterator without raising on cleanup."""
    aclose = getattr(stream_obj, "aclose", None)
    if callable(aclose):
        try:
            res = aclose()
            if inspect.isawaitable(res):
                await res
        except Exception:
            pass
        return
    close = getattr(stream_obj, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass


def _thinking_config_for_model(model: str) -> types.ThinkingConfig | None:
    """Minimize hidden thinking tokens on Flash models to keep RAG/extraction latency low."""
    low = model.lower()
    if "2.5" in low:
        return types.ThinkingConfig(thinking_budget=0)
    if "3." in low or "gemini-3" in low:
        return types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL)
    return None


class GeminiLLMProvider:
    """Google GenAI SDK wrapper using standard env-configured model IDs."""

    def __init__(
        self, *, api_key: str, model: str, vertexai_mode: VertexAIMode = "auto"
    ) -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini.")
        self._api_key = api_key.strip()
        self._client = build_genai_client(self._api_key, vertexai_mode=vertexai_mode)
        self._model = model.strip()
        self._last_usage = LLMUsage()

    def last_usage(self) -> LLMUsage:
        return self._last_usage

    async def stream_answer(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        prompt_tokens = 0
        completion_tokens = 0
        last_exc: Exception | None = None

        for attempt in range(3):
            stream: Any = None
            try:
                stream = await self._client.aio.models.generate_content_stream(
                    model=self._model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.1,
                        max_output_tokens=1024,
                        thinking_config=_thinking_config_for_model(self._model),
                    ),
                )
                async for chunk in stream:
                    usage = getattr(chunk, "usage_metadata", None)
                    if usage is not None:
                        prompt_tokens = getattr(usage, "prompt_token_count", None) or prompt_tokens
                        completion_tokens = (
                            getattr(usage, "candidates_token_count", None) or completion_tokens
                        )
                    text = getattr(chunk, "text", None)
                    if text:
                        yield text

                self._last_usage = LLMUsage(
                    prompt_tokens=int(prompt_tokens),
                    completion_tokens=int(completion_tokens),
                    estimated_cost_usd=_estimate_cost_usd(
                        int(prompt_tokens), int(completion_tokens)
                    ),
                )
                return
            except Exception as exc:
                last_exc = exc
                if attempt < 2 and is_transient_error(exc):
                    await asyncio.sleep(0.8 * (2**attempt))
                    continue
                raise RuntimeError(sanitize_error_message(str(exc), self._api_key)) from exc
            finally:
                if stream is not None:
                    await _close_stream_quietly(stream)

        if last_exc is not None:
            raise RuntimeError(sanitize_error_message(str(last_exc), self._api_key)) from last_exc

    async def generate_json(
        self, system_prompt: str, user_prompt: str, schema: type[SchemaT]
    ) -> SchemaT:
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.0,
                        max_output_tokens=2048,
                        response_mime_type="application/json",
                        response_schema=schema,
                        thinking_config=_thinking_config_for_model(self._model),
                    ),
                )
                usage = getattr(response, "usage_metadata", None)
                pt = int(getattr(usage, "prompt_token_count", 0) or 0)
                ct = int(getattr(usage, "candidates_token_count", 0) or 0)
                self._last_usage = LLMUsage(
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    estimated_cost_usd=_estimate_cost_usd(pt, ct),
                )
                parsed = getattr(response, "parsed", None)
                if isinstance(parsed, schema):
                    return parsed
                raw_text = (getattr(response, "text", None) or "").strip()
                return schema.model_validate(json.loads(raw_text))
            except Exception as exc:
                last_exc = exc
                if attempt < 2 and is_transient_error(exc):
                    await asyncio.sleep(0.8 * (2**attempt))
                    continue
                raise RuntimeError(sanitize_error_message(str(exc), self._api_key)) from exc

        raise RuntimeError(sanitize_error_message(str(last_exc), self._api_key))
