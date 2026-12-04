"""Provider resolution factory wiring settings to concrete adapters."""

from app.adapters.deepgram_stt import DeepgramSTTProvider
from app.adapters.fake_providers import (
    FakeEmbeddingProvider,
    FakeLLMProvider,
    FakeTranscriptionProvider,
)
from app.adapters.gemini_embeddings import GeminiEmbeddingProvider
from app.adapters.gemini_llm import GeminiLLMProvider
from app.adapters.gemini_stt import GeminiSTTProvider
from app.core.config import Settings
from app.domain.protocols import EmbeddingProvider, LLMProvider, TranscriptionProvider


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "fake":
        return FakeLLMProvider()
    return GeminiLLMProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_llm_model,
        vertexai_mode=settings.gemini_vertexai,
    )


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "fake":
        return FakeEmbeddingProvider(dim=settings.embedding_dim)
    return GeminiEmbeddingProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_embedding_model,
        dim=settings.embedding_dim,
        vertexai_mode=settings.gemini_vertexai,
    )


class FallbackTranscriptionProvider:
    """Primary STT adapter with runtime fallback to secondary provider on upstream failure."""

    def __init__(
        self,
        *,
        primary: TranscriptionProvider,
        fallback: TranscriptionProvider,
    ) -> None:
        self._primary = primary
        self._fallback = fallback

    async def transcribe_audio(
        self, audio_bytes: bytes, filename: str, content_type: str
    ) -> str:
        try:
            return await self._primary.transcribe_audio(audio_bytes, filename, content_type)
        except RuntimeError:
            return await self._fallback.transcribe_audio(audio_bytes, filename, content_type)


def build_transcription_provider(settings: Settings) -> TranscriptionProvider:
    mode = settings.stt_provider
    if mode == "fake":
        return FakeTranscriptionProvider()
    if mode == "deepgram":
        return DeepgramSTTProvider(
            api_key=settings.deepgram_api_key,
            model=settings.deepgram_model,
            language=settings.deepgram_language,
            keyterms=settings.deepgram_keyterms,
        )
    if mode == "gemini":
        return GeminiSTTProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_llm_model,
            vertexai_mode=settings.gemini_vertexai,
        )
    # "auto": Deepgram Nova-3 primary -> Gemini multimodal fallback -> Fake if offline
    has_deepgram = bool(settings.deepgram_api_key.strip())
    has_gemini = bool(settings.gemini_api_key.strip())
    if has_deepgram and has_gemini:
        return FallbackTranscriptionProvider(
            primary=DeepgramSTTProvider(
                api_key=settings.deepgram_api_key,
                model=settings.deepgram_model,
                language=settings.deepgram_language,
                keyterms=settings.deepgram_keyterms,
            ),
            fallback=GeminiSTTProvider(
                api_key=settings.gemini_api_key,
                model=settings.gemini_llm_model,
                vertexai_mode=settings.gemini_vertexai,
            ),
        )
    if has_deepgram:
        return DeepgramSTTProvider(
            api_key=settings.deepgram_api_key,
            model=settings.deepgram_model,
            language=settings.deepgram_language,
            keyterms=settings.deepgram_keyterms,
        )
    if has_gemini:
        return GeminiSTTProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_llm_model,
            vertexai_mode=settings.gemini_vertexai,
        )
    return FakeTranscriptionProvider()
