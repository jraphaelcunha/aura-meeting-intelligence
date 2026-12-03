"""Gemini streaming & structured JSON LLM adapter with transient retry hygiene."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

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


def _is_transient_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(code in msg for code in ("429", "503", "504", "unavailable", "rate", "timeout"))


class GeminiLLMProvider:
    """Google GenAI SDK wrapper using standard env-configured model IDs."""

    def __init__(self, *, api_key: str, model: str) -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini.")
        self._client = genai.Client(api_key=api_key.strip())
        self._model = model.strip()
        self._last_usage = LLMUsage()

    def last_usage(self) -> LLMUsage:
        return self._last_usage

    async def stream_answer(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        prompt_tokens = 0
        completion_tokens = 0
        last_exc: Exception | None = None

        for attempt in range(3):
            try:
                stream = await self._client.aio.models.generate_content_stream(
                    model=self._model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.1,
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
                if attempt < 2 and _is_transient_error(exc):
                    await asyncio.sleep(0.8 * (2**attempt))
                    continue
                raise RuntimeError(sanitize_error_message(str(exc))) from exc

        if last_exc is not None:
            raise RuntimeError(sanitize_error_message(str(last_exc))) from last_exc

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
                        response_mime_type="application/json",
                        response_schema=schema,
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
                if attempt < 2 and _is_transient_error(exc):
                    await asyncio.sleep(0.8 * (2**attempt))
                    continue
                raise RuntimeError(sanitize_error_message(str(exc))) from exc

        raise RuntimeError(sanitize_error_message(str(last_exc)))
