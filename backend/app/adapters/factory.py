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
    )


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "fake":
        return FakeEmbeddingProvider(dim=settings.embedding_dim)
    return GeminiEmbeddingProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_embedding_model,
        dim=settings.embedding_dim,
    )


def build_transcription_provider(settings: Settings) -> TranscriptionProvider:
    mode = settings.stt_provider
    if mode == "fake":
        return FakeTranscriptionProvider()
    if mode == "deepgram":
        return DeepgramSTTProvider(
            api_key=settings.deepgram_api_key,
            model=settings.deepgram_model,
            language=settings.deepgram_language,
        )
    if mode == "gemini":
        return GeminiSTTProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_llm_model,
        )
    # "auto": Deepgram Nova-3 diarized primary -> Gemini multimodal fallback -> Fake if offline
    if settings.deepgram_api_key.strip():
        return DeepgramSTTProvider(
            api_key=settings.deepgram_api_key,
            model=settings.deepgram_model,
            language=settings.deepgram_language,
        )
    if settings.gemini_api_key.strip():
        return GeminiSTTProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_llm_model,
        )
    return FakeTranscriptionProvider()
