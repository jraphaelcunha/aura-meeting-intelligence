"""Shared pytest fixtures for offline SQLite + Fake provider FastAPI tests."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.adapters.fake_providers import (
    FakeEmbeddingProvider,
    FakeLLMProvider,
    FakeTranscriptionProvider,
)
from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="fake",
        embedding_provider="fake",
        stt_provider="fake",
        database_url="sqlite+pysqlite:///:memory:",
        seed_demo_data=True,
        rag_min_cosine_score=0.16,
        rag_min_rrf_score=0.008,
    )


@pytest.fixture()
def seeded_client(test_settings: Settings) -> Iterator[TestClient]:
    app = create_app(
        settings=test_settings,
        llm_provider=FakeLLMProvider(),
        embedding_provider=FakeEmbeddingProvider(dim=768),
        transcription_provider=FakeTranscriptionProvider(),
    )
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def empty_client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        llm_provider="fake",
        embedding_provider="fake",
        stt_provider="fake",
        database_url="sqlite+pysqlite:///:memory:",
        seed_demo_data=False,
        rag_min_cosine_score=0.16,
        rag_min_rrf_score=0.008,
    )
    app = create_app(
        settings=settings,
        llm_provider=FakeLLMProvider(),
        embedding_provider=FakeEmbeddingProvider(dim=768),
        transcription_provider=FakeTranscriptionProvider(),
    )
    with TestClient(app) as client:
        yield client
