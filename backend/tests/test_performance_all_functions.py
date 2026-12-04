"""Comprehensive functional & latency verification across all core system functions."""

import asyncio
import json
import time

from fastapi.testclient import TestClient
from google.genai import types
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.adapters.fake_providers import FakeEmbeddingProvider, FakeLLMProvider
from app.adapters.gemini_llm import _thinking_config_for_model
from app.adapters.genai_client import should_use_vertexai
from app.core.security import scan_pii_warnings
from app.db.models import Base
from app.domain.chunker import chunk_utterances
from app.domain.models import MeetingArtifacts
from app.domain.parser import parse_transcript
from app.services.ingestion import ingest_text_transcript


def test_thinking_config_minimizes_latency_on_flash_models() -> None:
    cfg_35 = _thinking_config_for_model("gemini-3.5-flash")
    assert cfg_35 is not None
    assert cfg_35.thinking_level == types.ThinkingLevel.MINIMAL

    cfg_25 = _thinking_config_for_model("gemini-2.5-flash")
    assert cfg_25 is not None
    assert cfg_25.thinking_budget == 0


def test_vertexai_express_mode_autodetection() -> None:
    assert should_use_vertexai("AQ.Ab8RN6DummyVertexKey", "auto") is True
    assert should_use_vertexai("AIzaSyDummyDeveloperKey", "auto") is False
    assert should_use_vertexai("AIzaSyDummyDeveloperKey", "true") is True
    assert should_use_vertexai("AQ.Ab8RN6DummyVertexKey", "false") is False


def test_ingest_runs_embedding_and_extraction_concurrently() -> None:
    class SlowEmbedder(FakeEmbeddingProvider):
        async def embed_texts(self, texts: list[str]) -> list[list[float]]:
            await asyncio.sleep(0.12)
            return await super().embed_texts(texts)

    class SlowLLM(FakeLLMProvider):
        async def generate_json(
            self, system_prompt: str, user_prompt: str, schema: type[MeetingArtifacts]
        ) -> MeetingArtifacts:
            await asyncio.sleep(0.12)
            return await super().generate_json(system_prompt, user_prompt, schema)

    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    raw = (
        "[00:00] Elena: Let's finalize the pilot rollout schedule.\n"
        "[00:20] Marcus: Decision ratified: launch June 2 in Boston and Madrid.\n"
    )

    async def _run() -> float:
        with session_local() as db:
            t0 = time.perf_counter()
            await ingest_text_transcript(
                db,
                raw_text=raw,
                title="Concurrency Test",
                meeting_date="2026-04-20",
                filename="test.txt",
                embedder=SlowEmbedder(dim=768),
                llm=SlowLLM(),
            )
            return time.perf_counter() - t0

    elapsed = asyncio.run(_run())
    # Sequential would be >= 0.24s; concurrent asyncio.gather finishes near ~0.12s.
    assert elapsed < 0.21, f"Expected concurrent embed+extract (<0.21s), got {elapsed:.3f}s"


def test_large_transcript_parse_chunk_and_pii_scan_performance() -> None:
    lines = [
        f"[{i // 60:02d}:{i % 60:02d}] Speaker {(i % 4) + 1}: "
        f"Discussing protocol milestone {i} and clinical site readiness."
        for i in range(400)
    ]
    raw = "\n".join(lines)

    t0 = time.perf_counter()
    parsed = parse_transcript(raw, filename="large_meeting.txt")
    chunks = chunk_utterances(parsed.utterances, meeting_title="Large", meeting_date="2026-04-20")
    warnings = scan_pii_warnings(raw)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    assert len(parsed.utterances) == 400
    assert len(chunks) >= 10
    assert warnings == []
    assert elapsed_ms < 500.0, f"Parse+chunk+PII took {elapsed_ms:.1f}ms (expected <500ms)"


def test_all_api_functions_and_query_modes_end_to_end_fast(seeded_client: TestClient) -> None:
    t_all = time.perf_counter()

    # 1. Health & readiness
    assert seeded_client.get("/healthz").status_code == 200
    assert seeded_client.get("/readyz").status_code == 200

    # 2. List & Get meeting
    meetings = seeded_client.get("/api/meetings").json()
    assert len(meetings) == 3
    m1_id = meetings[0]["id"]
    assert seeded_client.get(f"/api/meetings/{m1_id}").status_code == 200

    # 3. Chat across all 3 query modes + speaker filter + abstention
    queries = [
        {
            "query": "Why did Priya push back on unstructured voice symptom diaries?",
            "meeting_id": m1_id,
        },
        {"query": "How did the pilot launch date change between March 3 and March 17?"},
        {"query": "List every action item assigned to Priya Nair across all meetings."},
        {"query": "What did Priya Nair require for HIPAA BAA?", "speaker": "Priya Nair"},
        {"query": "What dollar budget was approved for Germany Phase III?"},
    ]
    for payload in queries:
        resp = seeded_client.post("/api/chat", json=payload)
        assert resp.status_code == 200
        events = [
            json.loads(line.split(":", 1)[1].strip())
            for line in resp.text.splitlines()
            if line.startswith("data:")
        ]
        assert len(events) >= 2

    # 4. Voice-to-transcript ingest
    audio_resp = seeded_client.post(
        "/api/meetings/transcribe",
        files={"audio_file": ("debrief.wav", b"RIFF0000WAVEfmt " * 8, "audio/wav")},
        data={"title": "Speed Check Debrief", "meeting_date": "2026-04-21"},
    )
    assert audio_resp.status_code == 201
    audio_id = audio_resp.json()["id"]

    # 5. Export MD & JSON + Metrics + Delete
    assert seeded_client.get("/api/meetings/all/export?format=md").status_code == 200
    assert seeded_client.get("/api/meetings/all/export?format=json").status_code == 200
    assert seeded_client.get("/api/metrics").json()["total_queries"] >= 5
    assert seeded_client.delete(f"/api/meetings/{audio_id}").status_code == 204

    total_ms = (time.perf_counter() - t_all) * 1000
    assert total_ms < 2500.0, f"Full E2E API suite took {total_ms:.1f}ms (expected <2500ms)"
