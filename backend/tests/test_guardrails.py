"""Tests for relevance gate, prompt-injection XML boundary, and citation verifier."""

from app.domain.models import RetrievedChunk, Utterance
from app.services.guardrails import (
    build_grounded_prompts,
    classify_query_mode,
    determine_groundedness,
    passes_relevance_gate,
    verify_citations,
)


def _sample_chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="c-1",
        meeting_id="m-1",
        short_code="M1",
        meeting_title="Kickoff",
        meeting_date="2026-03-03",
        timestamp_label="04:32-05:18",
        start_sec=272,
        end_sec=318,
        utterance_start_idx=15,
        utterance_end_idx=17,
        speakers=["David Morales", "Priya Nair"],
        bm25_score=3.2,
        vector_score=0.72,
        rrf_score=0.032,
        excerpt="[04:55] Priya Nair: Push back on SaMD risk.",
    )


def test_dual_relevance_gate_rejects_bm25_only_lexical_noise() -> None:
    lexical_only = RetrievedChunk(
        chunk_id="c-noise",
        meeting_id="m-1",
        short_code="M1",
        timestamp_label="00:00-00:30",
        speakers=["Dr. Elena Vance"],
        bm25_score=4.5,
        vector_score=0.08,
        rrf_score=0.016,
        excerpt="Phase II oncology pilot.",
    )
    assert not passes_relevance_gate([lexical_only], min_cosine=0.35, min_rrf=0.012)
    assert passes_relevance_gate([_sample_chunk()], min_cosine=0.35, min_rrf=0.012)


def test_query_mode_router_and_xml_prompt_isolation() -> None:
    assert (
        classify_query_mode("List all action items for Priya Nair", None)
        == "structured_aggregation"
    )
    assert (
        classify_query_mode(
            "How did the launch date change between March 3 and March 17?", None
        )
        == "cross_meeting_synthesis"
    )
    assert classify_query_mode("Why did Priya push back?", "m-1") == "qa_lookup"

    chunk = _sample_chunk()
    sys_p, user_p = build_grounded_prompts(
        query="Summarize pushback",
        chunks=[chunk],
        neighbor_excerpts={chunk.chunk_id: chunk.excerpt},
        structured_context="",
        history=[],
    )
    assert "UNTRUSTED DATA" in sys_p
    assert "<transcript_excerpts>" in user_p
    assert "</transcript_excerpts>" in user_p
    assert "<user_query>" in user_p


def test_citation_verifier_keeps_valid_and_strips_fabricated_citations() -> None:
    chunk = _sample_chunk()
    utts = {
        "m-1": [
            Utterance(
                turn_index=16,
                speaker="Priya Nair",
                start_sec=295,
                end_sec=318,
                timestamp_label="04:55",
                text="Push back on SaMD risk.",
            )
        ]
    }
    raw_answer = (
        "Priya objected due to SaMD risk [M1 @ 04:55 | Priya Nair]. "
        "Budget was approved [M9 @ 99:00 | Unknown CFO]."
    )
    cleaned, verified, stripped = verify_citations(raw_answer, [chunk], utts)
    assert len(verified) == 1
    assert verified[0].speaker == "Priya Nair"
    assert stripped == 1
    assert "M9 @ 99:00" not in cleaned
    assert determine_groundedness(
        refusal_triggered=False, verified_citations=verified, stripped_count=stripped
    ) == "partial"
