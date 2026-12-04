"""Unit tests for STT/LLM adapter resilience, Deepgram keyterms, fallback, and key redaction."""

import asyncio

import httpx
import pytest

from app.adapters.deepgram_stt import DeepgramSTTProvider, parse_deepgram_keyterms
from app.adapters.factory import FallbackTranscriptionProvider, build_transcription_provider
from app.adapters.gemini_llm import GeminiLLMProvider, is_transient_error
from app.core.config import Settings
from app.core.security import sanitize_error_message


def test_parse_deepgram_keyterms_deduplicates_and_normalizes() -> None:
    terms = parse_deepgram_keyterms("  pgvector , Deepgram Nova-3, pgvector, ,  RRF  k=60 ")
    assert terms == ("pgvector", "Deepgram Nova-3", "RRF k=60")
    assert parse_deepgram_keyterms(None) == ()


def test_sanitize_error_message_redacts_aq_and_explicit_api_key() -> None:
    fake_aq = "AQ.Ab8RN6L_test_vertex_express_key_1234567890"
    msg = f"Request failed with key {fake_aq} and custom secret_xyz_999"
    cleaned = sanitize_error_message(msg, api_key="secret_xyz_999")
    assert fake_aq not in cleaned
    assert "secret_xyz_999" not in cleaned
    assert "[REDACTED_API_KEY]" in cleaned


def test_is_transient_error_covers_extended_codes_and_markers() -> None:
    assert is_transient_error(RuntimeError("HTTP 500 Internal Server Error"))
    assert is_transient_error(RuntimeError("502 Bad Gateway"))
    assert is_transient_error(RuntimeError("RESOURCE_EXHAUSTED: quota"))
    assert is_transient_error(RuntimeError("DEADLINE_EXCEEDED"))
    assert not is_transient_error(ValueError("Invalid argument 400"))


def test_deepgram_stt_sends_keyterms_and_retries_transient_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_params: list[tuple[str, str]] = []
    attempts = 0

    class FakeResponse:
        def __init__(self, status_code: int, payload: dict | None = None) -> None:
            self.status_code = status_code
            self._payload = payload or {}
            self.request = httpx.Request("POST", "https://api.deepgram.com/v1/listen")

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(
                    f"HTTP {self.status_code}", request=self.request, response=self
                )

        def json(self) -> dict:
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> "FakeAsyncClient":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(
            self, url: str, *, params: list[tuple[str, str]], headers: dict, content: bytes
        ) -> FakeResponse:
            nonlocal attempts
            attempts += 1
            captured_params.extend(params)
            if attempts == 1:
                return FakeResponse(503)
            return FakeResponse(
                200,
                {
                    "results": {
                        "utterances": [
                            {"start": 0.0, "speaker": 0, "transcript": "pgvector RRF is live."}
                        ]
                    }
                },
            )

    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("app.adapters.deepgram_stt.asyncio.sleep", no_sleep)

    provider = DeepgramSTTProvider(
        api_key="dg_test_key_12345",
        keyterms="pgvector, RRF",
    )
    transcript = asyncio.run(
        provider.transcribe_audio(b"RIFF" + b"\x00" * 100, "test.wav", "audio/wav")
    )

    assert attempts == 2
    assert transcript == "[00:00] Speaker 1: pgvector RRF is live."
    assert ("keyterm", "pgvector") in captured_params
    assert ("keyterm", "RRF") in captured_params


def test_deepgram_stt_rejects_too_short_audio() -> None:
    provider = DeepgramSTTProvider(api_key="dg_test_key_12345")
    with pytest.raises(ValueError, match="too short"):
        asyncio.run(provider.transcribe_audio(b"tiny", "tiny.wav", "audio/wav"))


def test_fallback_transcription_provider_falls_back_on_runtime_error() -> None:
    class FailingPrimary:
        async def transcribe_audio(
            self, audio_bytes: bytes, filename: str, content_type: str
        ) -> str:
            raise RuntimeError("Deepgram 503")

    class WorkingFallback:
        async def transcribe_audio(
            self, audio_bytes: bytes, filename: str, content_type: str
        ) -> str:
            return "[00:00] Speaker 1: Fallback worked."

    composite = FallbackTranscriptionProvider(
        primary=FailingPrimary(),
        fallback=WorkingFallback(),
    )
    out = asyncio.run(composite.transcribe_audio(b"x" * 100, "a.wav", "audio/wav"))
    assert out == "[00:00] Speaker 1: Fallback worked."


def test_build_transcription_provider_auto_uses_composite_when_both_keys_set() -> None:
    settings = Settings(
        _env_file=None,
        stt_provider="auto",
        deepgram_api_key="dg_key_123",
        gemini_api_key="AIzaSyDummyKey123456789012345",
        deepgram_keyterms="Aura, pgvector",
    )
    provider = build_transcription_provider(settings)
    assert isinstance(provider, FallbackTranscriptionProvider)


def test_gemini_llm_stream_answer_closes_stream_quietly() -> None:
    closed = False

    class FakeChunk:
        text = "Hello"
        usage_metadata = None

    class FakeStream:
        def __aiter__(self) -> "FakeStream":
            self._done = False
            return self

        async def __anext__(self) -> FakeChunk:
            if self._done:
                raise StopAsyncIteration
            self._done = True
            return FakeChunk()

        async def aclose(self) -> None:
            nonlocal closed
            closed = True

    class FakeModels:
        async def generate_content_stream(self, **kwargs: object) -> FakeStream:
            return FakeStream()

    class FakeAio:
        models = FakeModels()

    class FakeClient:
        aio = FakeAio()

    provider = GeminiLLMProvider(api_key="AIzaSyDummyKey123456789012345", model="gemini-2.5-flash")
    provider._client = FakeClient()  # type: ignore[assignment]

    async def _collect() -> list[str]:
        return [c async for c in provider.stream_answer("sys", "usr")]

    chunks = asyncio.run(_collect())
    assert chunks == ["Hello"]
    assert closed is True
