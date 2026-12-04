"""Typed application configuration via pydantic-settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: Literal["gemini", "fake"] = "gemini"
    gemini_api_key: str = ""
    gemini_llm_model: str = "gemini-3.5-flash"
    gemini_vertexai: Literal["auto", "true", "false"] = "auto"

    embedding_provider: Literal["gemini", "fake"] = "gemini"
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = Field(default=768, ge=1)

    stt_provider: Literal["auto", "deepgram", "gemini", "fake"] = "auto"
    deepgram_api_key: str = ""
    deepgram_model: str = "nova-3"
    deepgram_language: str = "multi"
    deepgram_keyterms: str = ""

    database_url: str = (
        "postgresql+psycopg://meeting_intel:meeting_intel_dev@postgres:5432/meeting_intel"
    )

    rrf_k: int = Field(default=60, ge=1)
    rag_min_cosine_score: float = Field(default=0.35, ge=0.0, le=1.0)
    rag_min_rrf_score: float = Field(default=0.012, ge=0.0)

    seed_demo_data: bool = True
    log_level: str = "INFO"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime application settings."""
    return Settings()
