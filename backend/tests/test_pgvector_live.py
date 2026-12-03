"""Live Docker PostgreSQL + pgvector integration test (run with `-m live_pg`)."""

import os
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text

from alembic import command
from app.adapters.fake_providers import FakeEmbeddingProvider
from app.db.session import create_db_engine, create_session_factory, verify_database_ready
from app.domain.chunker import chunk_utterances
from app.domain.models import MeetingArtifacts
from app.domain.parser import parse_transcript
from app.rag.indexer import MeetingIndexer
from app.rag.retriever import HybridRetriever

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.mark.live_pg
def test_live_pgvector_migration_trigger_and_prefiltered_rrf() -> None:
    dsn = os.environ.get(
        "LIVE_PG_URL",
        "postgresql+psycopg://meeting_intel:meeting_intel_dev@127.0.0.1:5432/meeting_intel",
    )
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", dsn)
    command.upgrade(cfg, "head")

    engine = create_db_engine(dsn)
    db_ok, pgvector_ok = verify_database_ready(engine)
    assert db_ok is True
    assert pgvector_ok is True

    SessionLocal = create_session_factory(engine)
    embedder = FakeEmbeddingProvider(dim=768)
    raw = (
        "[00:00] Marcus Chen: Real-time HL7 FHIR R4 ingestion benchmarked at 185ms.\n"
        "[00:25] Priya Nair: IRB amendment and HIPAA BAA are mandatory gates.\n"
    )
    parsed = parse_transcript(raw, filename="pg_live_test.txt")
    chunks = chunk_utterances(
        parsed.utterances, meeting_title="Live PG Test", meeting_date="2026-04-01"
    )
    vecs = [embedder._embed_one(c.embedded_text) for c in chunks]
    artifacts = MeetingArtifacts(summary="Live pgvector integration test.")

    with SessionLocal() as db:
        indexer = MeetingIndexer()
        existing = indexer.get_by_sha256(db, parsed.content_sha256)
        if existing is not None:
            db.delete(existing)
            db.commit()

        saved = indexer.persist_meeting(
            db,
            title="Live PG Test",
            meeting_date="2026-04-01",
            source_type="text",
            filename="pg_live_test.txt",
            parsed=parsed,
            chunks=chunks,
            embeddings=vecs,
            artifacts=artifacts,
            pii_warnings=[],
        )

        # Verify trigger populated TSVECTOR automatically
        tsv_row = db.execute(
            text("SELECT tsv IS NOT NULL FROM transcript_chunks WHERE meeting_id = :mid LIMIT 1"),
            {"mid": saved.id},
        ).scalar_one()
        assert tsv_row is True

        retriever = HybridRetriever()
        results = retriever.search(
            db,
            query="HL7 FHIR R4",
            query_embedding=embedder._embed_one("HL7 FHIR R4"),
            meeting_id=saved.id,
            speaker="Marcus Chen",
        )
        assert len(results) == 1
        assert results[0].meeting_id == saved.id

        db.delete(saved)
        db.commit()

    engine.dispose()
