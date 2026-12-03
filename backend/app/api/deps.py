"""FastAPI dependency providers for settings, DB sessions, and AI adapters."""

from collections.abc import Iterator
from typing import cast

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.factory import (
    build_embedding_provider,
    build_llm_provider,
    build_transcription_provider,
)
from app.core.config import Settings, get_settings
from app.domain.protocols import EmbeddingProvider, LLMProvider, TranscriptionProvider


def get_app_settings(request: Request) -> Settings:
    override = getattr(request.app.state, "settings", None)
    if isinstance(override, Settings):
        return override
    return get_settings()


def get_db(request: Request) -> Iterator[Session]:
    factory = cast(sessionmaker[Session], request.app.state.session_factory)
    db = factory()
    try:
        yield db
    finally:
        db.close()


def get_llm_provider(
    request: Request,
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> LLMProvider:
    override = getattr(request.app.state, "llm_provider", None)
    if override is not None:
        return cast(LLMProvider, override)
    return build_llm_provider(settings)


def get_embedding_provider(
    request: Request,
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> EmbeddingProvider:
    override = getattr(request.app.state, "embedding_provider", None)
    if override is not None:
        return cast(EmbeddingProvider, override)
    return build_embedding_provider(settings)


def get_transcription_provider(
    request: Request,
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> TranscriptionProvider:
    override = getattr(request.app.state, "transcription_provider", None)
    if override is not None:
        return cast(TranscriptionProvider, override)
    return build_transcription_provider(settings)
