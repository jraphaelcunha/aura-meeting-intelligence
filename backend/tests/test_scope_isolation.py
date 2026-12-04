"""Synthetic regression tests verifying end-to-end meeting, speaker, and history scope isolation."""

import json
import re
from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.adapters.fake_providers import FakeEmbeddingProvider
from app.api.deps import get_app_settings, get_db, get_embedding_provider, get_llm_provider
from app.core.config import Settings
from app.db.models import (
    ActionItemORM,
    Base,
    DecisionORM,
    MeetingORM,
    OpenRiskORM,
    TranscriptChunkORM,
    UtteranceORM,
)
from app.domain.models import ChatMessage, ChatRequest, LLMUsage
from app.main import app
from app.services.qa_service import stream_chat_events


class SpyLLMProvider:
    """Captures exact system and user prompts sent to stream_answer."""

    def __init__(self, reply: str = "Synthetic answer [M1 @ 00:05 | Alice].") -> None:
        self.reply = reply
        self.calls: list[dict[str, str]] = []

    async def generate_json(self, system_prompt: str, user_prompt: str, schema):
        raise NotImplementedError

    async def stream_answer(
        self, system_prompt: str, user_prompt: str
    ) -> AsyncIterator[str]:
        self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
        yield self.reply

    def last_usage(self) -> LLMUsage:
        return LLMUsage(prompt_tokens=12, completion_tokens=6, estimated_cost_usd=0.0)


def _extract_xml_block(prompt: str, tag: str) -> str:
    match = re.search(rf"<{tag}>\n(.*?)\n</{tag}>", prompt, flags=re.DOTALL)
    return match.group(1) if match else ""


async def _seed_synthetic_corpus(
    db: Session, embedder: FakeEmbeddingProvider
) -> tuple[str, str]:
    m1_text = (
        "Meeting: Synthetic Kickoff M1 (2026-11-01) | Speakers: Alice, Carol | 00:05-00:20\n"
        "[00:05] Alice: Action items for M1: Alice will finalize the synthetic budget deck.\n"
        "[00:15] Carol: Alice should also audit the vendor contract, and Carol will send the notes."
    )
    m2_text = (
        "Meeting: Synthetic Security M2 (2026-11-02) | Speakers: Bob | 00:10-00:25\n"
        "[00:10] Bob: Action items for M2: Bob will rotate the sandbox keys "
        "and archive legacy logs."
    )
    vecs = [await embedder.embed_query(m1_text), await embedder.embed_query(m2_text)]

    m1 = MeetingORM(
        id="syn-m1-id",
        short_code="M1",
        title="Synthetic Kickoff M1",
        meeting_date="2026-11-01",
        source_type="text",
        content_sha256="sha-syn-m1",
        speakers=["Alice", "Carol"],
        summary="Synthetic M1 summary.",
        duration_sec=20,
    )
    m2 = MeetingORM(
        id="syn-m2-id",
        short_code="M2",
        title="Synthetic Security M2",
        meeting_date="2026-11-02",
        source_type="text",
        content_sha256="sha-syn-m2",
        speakers=["Bob"],
        summary="Synthetic M2 summary.",
        duration_sec=25,
    )
    db.add_all([m1, m2])
    db.flush()

    db.add_all(
        [
            UtteranceORM(
                id="utt-m1-0",
                meeting_id=m1.id,
                turn_index=0,
                speaker="Alice",
                start_sec=5,
                end_sec=14,
                timestamp_label="00:05",
                text="Action items for M1: Alice will finalize the synthetic budget deck.",
            ),
            UtteranceORM(
                id="utt-m1-1",
                meeting_id=m1.id,
                turn_index=1,
                speaker="Carol",
                start_sec=15,
                end_sec=20,
                timestamp_label="00:15",
                text="Alice should also audit the vendor contract, and Carol will send the notes.",
            ),
            UtteranceORM(
                id="utt-m2-0",
                meeting_id=m2.id,
                turn_index=0,
                speaker="Bob",
                start_sec=10,
                end_sec=25,
                timestamp_label="00:10",
                text=(
                    "Action items for M2: Bob will rotate the sandbox keys "
                    "and archive legacy logs."
                ),
            ),
        ]
    )

    db.add_all(
        [
            TranscriptChunkORM(
                id="chunk-m1-0",
                meeting_id=m1.id,
                chunk_index=0,
                start_sec=5,
                end_sec=20,
                timestamp_label="00:05",
                utterance_start_idx=0,
                utterance_end_idx=1,
                speakers=["Alice", "Carol"],
                content=(
                    "[00:05] Alice: Action items for M1: Alice will finalize "
                    "the synthetic budget deck.\n"
                    "[00:15] Carol: Alice should also audit the vendor contract, "
                    "and Carol will send the notes."
                ),
                embedded_text=m1_text,
                content_sha256="chunk-sha-m1-0",
                token_count=45,
                embedding=vecs[0],
            ),
            TranscriptChunkORM(
                id="chunk-m2-0",
                meeting_id=m2.id,
                chunk_index=0,
                start_sec=10,
                end_sec=25,
                timestamp_label="00:10",
                utterance_start_idx=0,
                utterance_end_idx=0,
                speakers=["Bob"],
                content=(
                    "[00:10] Bob: Action items for M2: Bob will rotate the sandbox keys "
                    "and archive legacy logs."
                ),
                embedded_text=m2_text,
                content_sha256="chunk-sha-m2-0",
                token_count=32,
                embedding=vecs[1],
            ),
        ]
    )

    db.add_all(
        [
            # Spoken by Alice at 00:05 and owned by Alice -> verifiable for Alice
            ActionItemORM(
                id="act-m1-alice-spoken",
                meeting_id=m1.id,
                task="Finalize synthetic budget deck",
                owner="Alice",
                due_date="2026-11-06",
                timestamp_label="00:05",
                start_sec=5,
                verbatim_quote="Alice will finalize the synthetic budget deck",
            ),
            # Owned by Alice, but SPOKEN by Carol at 00:15 -> MUST NOT appear under speaker=Alice
            ActionItemORM(
                id="act-m1-carol-assigned-to-alice",
                meeting_id=m1.id,
                task="Audit the vendor contract",
                owner="Alice",
                due_date="2026-11-07",
                timestamp_label="00:15",
                start_sec=15,
                verbatim_quote="Alice should also audit the vendor contract",
            ),
            # Unverifiable timestamp (no utterance at 00:00) -> MUST be omitted under speaker filter
            ActionItemORM(
                id="act-m1-unverifiable",
                meeting_id=m1.id,
                task="Unattributed follow-up task",
                owner="Alice",
                due_date=None,
                timestamp_label="00:00",
                start_sec=0,
                verbatim_quote="",
            ),
            # M2 artifacts -> MUST NOT leak into M1 scope
            ActionItemORM(
                id="act-m2-bob",
                meeting_id=m2.id,
                task="Rotate sandbox keys",
                owner="Bob",
                due_date="2026-11-08",
                timestamp_label="00:10",
                start_sec=10,
                verbatim_quote="Bob will rotate the sandbox keys",
            ),
            DecisionORM(
                id="dec-m2-bob",
                meeting_id=m2.id,
                title="Archive legacy logs",
                decision="Archive legacy M2 logs weekly",
                owner="Bob",
                status="ratified",
                timestamp_label="00:10",
                start_sec=10,
                verbatim_quote="archive legacy logs",
            ),
            OpenRiskORM(
                id="risk-m2-bob",
                meeting_id=m2.id,
                description="M2 sandbox key rotation delay",
                severity="high",
                raised_by="Bob",
                timestamp_label="00:10",
                start_sec=10,
            ),
        ]
    )
    db.commit()
    return m1.id, m2.id


@pytest.fixture()
def synthetic_env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    embedder = FakeEmbeddingProvider()
    settings = Settings(rag_min_cosine_score=0.0, rag_min_rrf_score=0.0)
    with session_local() as db:
        import asyncio

        m1_id, m2_id = asyncio.run(_seed_synthetic_corpus(db, embedder))
    yield session_local, embedder, settings, m1_id, m2_id
    engine.dispose()


@pytest.mark.asyncio
async def test_single_meeting_aggregation_isolates_excerpts_and_artifacts(synthetic_env) -> None:
    session_local, embedder, settings, m1_id, _ = synthetic_env
    spy = SpyLLMProvider()

    events = []
    with session_local() as db:
        req = ChatRequest(query="List all action items", meeting_id=m1_id)
        async for ev, data in stream_chat_events(
            db, request=req, settings=settings, embedder=embedder, llm=spy
        ):
            events.append((ev, data))

    meta = next(data for ev, data in events if ev == "meta")
    assert meta["query_mode"] == "structured_aggregation"
    assert [c["short_code"] for c in meta["retrieved_chunks"]] == ["M1"]

    user_prompt = spy.calls[0]["user_prompt"]
    excerpts = _extract_xml_block(user_prompt, "transcript_excerpts")
    artifacts = _extract_xml_block(user_prompt, "structured_artifacts")

    assert "M1" in excerpts
    assert "M2" not in excerpts and "Bob" not in excerpts
    assert "Finalize synthetic budget deck" in artifacts
    assert "M2" not in artifacts
    assert "Rotate sandbox keys" not in artifacts
    assert "Archive legacy M2 logs" not in artifacts


@pytest.mark.asyncio
async def test_global_aggregation_preserves_all_meetings_when_unfiltered(synthetic_env) -> None:
    session_local, embedder, settings, _, _ = synthetic_env
    spy = SpyLLMProvider()

    with session_local() as db:
        req = ChatRequest(
            query="List all action items",
            history=[ChatMessage(role="user", content="Prior global question")],
        )
        async for _ in stream_chat_events(
            db, request=req, settings=settings, embedder=embedder, llm=spy
        ):
            pass

    user_prompt = spy.calls[0]["user_prompt"]
    artifacts = _extract_xml_block(user_prompt, "structured_artifacts")
    history_block = _extract_xml_block(user_prompt, "conversation_history")

    assert "Finalize synthetic budget deck" in artifacts
    assert "Rotate sandbox keys" in artifacts
    assert "Prior global question" in history_block


@pytest.mark.asyncio
async def test_speaker_filter_only_sends_and_shows_speaker_utterances_and_verifiable_artifacts(
    synthetic_env,
) -> None:
    session_local, embedder, settings, m1_id, _ = synthetic_env
    spy = SpyLLMProvider()

    events = []
    with session_local() as db:
        req = ChatRequest(
            query="List all action items",
            meeting_id=m1_id,
            speaker="Alice",
        )
        async for ev, data in stream_chat_events(
            db, request=req, settings=settings, embedder=embedder, llm=spy
        ):
            events.append((ev, data))

    meta = next(data for ev, data in events if ev == "meta")
    assert len(meta["retrieved_chunks"]) == 1
    chunk = meta["retrieved_chunks"][0]
    assert chunk["speakers"] == ["Alice"]
    assert "Alice:" in chunk["excerpt"]
    assert "Carol:" not in chunk["excerpt"]
    assert all(c["speaker"] == "Alice" for c in meta["citations"])

    user_prompt = spy.calls[0]["user_prompt"]
    excerpts = _extract_xml_block(user_prompt, "transcript_excerpts")
    artifacts = _extract_xml_block(user_prompt, "structured_artifacts")

    # Excerpts must contain ONLY Alice's turn, never Carol's turn from the same chunk
    assert "Alice will finalize the synthetic budget deck" in excerpts
    assert "Carol" not in excerpts
    assert "vendor contract" not in excerpts

    # Structured artifacts: include Alice's verified utterance, omit Carol-spoken & unverifiable
    assert "Finalize synthetic budget deck" in artifacts
    assert "Audit the vendor contract" not in artifacts
    assert "Unattributed follow-up task" not in artifacts
    assert "Rotate sandbox keys" not in artifacts


def test_http_api_chat_enforces_scope_and_omits_client_history_when_filtered(
    synthetic_env,
) -> None:
    session_local, embedder, settings, m1_id, _ = synthetic_env
    spy = SpyLLMProvider()

    def _override_db():
        with session_local() as db:
            yield db

    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_embedding_provider] = lambda: embedder
    app.dependency_overrides[get_llm_provider] = lambda: spy

    try:
        client = TestClient(app)
        resp = client.post(
            "/api/chat",
            json={
                "query": "List all action items",
                "meeting_id": m1_id,
                "speaker": "Alice",
                "history": [
                    {
                        "role": "assistant",
                        "content": "In M2 Bob said he will rotate sandbox keys [M2 @ 00:10 | Bob].",
                    }
                ],
            },
        )
        assert resp.status_code == 200
        meta_payloads = [
            json.loads(line[len("data: ") :])
            for line in resp.text.splitlines()
            if line.startswith("data: ") and '"retrieved_chunks"' in line
        ]
        assert len(meta_payloads) == 1
        meta = meta_payloads[0]
        assert [c["short_code"] for c in meta["retrieved_chunks"]] == ["M1"]
        assert all("Carol:" not in c["excerpt"] for c in meta["retrieved_chunks"])
        assert all("Bob:" not in c["excerpt"] for c in meta["retrieved_chunks"])

        user_prompt = spy.calls[0]["user_prompt"]
        assert "<conversation_history>" not in user_prompt
        assert "rotate sandbox keys" not in user_prompt.lower()
        assert "M2" not in _extract_xml_block(user_prompt, "structured_artifacts")
    finally:
        app.dependency_overrides.clear()
