"""Tests for speaker-turn-aware chunking, overlap continuity, and contextual headers."""

from pathlib import Path

import pytest

from app.domain.chunker import chunk_utterances
from app.domain.models import Utterance
from app.domain.parser import format_timestamp, parse_transcript

DEMO_DIR = Path(__file__).resolve().parents[2] / "data" / "demo_transcripts"


def _make_utterances(count: int, words_per_turn: int = 35) -> list[Utterance]:
    speakers = ["Dr. Vance", "Marcus Chen", "Priya Nair", "David Morales"]
    utterances: list[Utterance] = []
    for idx in range(count):
        start_sec = idx * 20
        body = " ".join(f"word{idx}_{w}" for w in range(words_per_turn))
        utterances.append(
            Utterance(
                turn_index=idx,
                speaker=speakers[idx % len(speakers)],
                start_sec=start_sec,
                end_sec=start_sec + 18,
                timestamp_label=format_timestamp(start_sec),
                text=body,
            )
        )
    return utterances


def test_chunk_utterances_respects_turn_boundaries_and_overlap() -> None:
    utterances = _make_utterances(18, words_per_turn=45)
    chunks = chunk_utterances(
        utterances,
        meeting_title="ONCO-204 Kickoff",
        meeting_date="2026-03-03",
        target_tokens=300,
        max_tokens=450,
        overlap_utterances=2,
    )

    assert len(chunks) >= 3
    for idx, chunk in enumerate(chunks):
        assert chunk.chunk_index == idx
        assert chunk.token_count <= 450
        assert chunk.embedded_text.startswith(
            "Meeting: ONCO-204 Kickoff (2026-03-03) | Speakers: "
        )
        assert chunk.utterance_start_idx <= chunk.utterance_end_idx
        # Every line inside content must map to an intact utterance
        lines = chunk.content.splitlines()
        assert len(lines) == (chunk.utterance_end_idx - chunk.utterance_start_idx + 1)

    # Verify sliding overlap preserves adjacent Q->A utterances across consecutive chunks
    for prev_chunk, next_chunk in zip(chunks[:-1], chunks[1:], strict=True):
        overlap_count = prev_chunk.utterance_end_idx - next_chunk.utterance_start_idx + 1
        assert overlap_count == 2
        assert next_chunk.utterance_start_idx > prev_chunk.utterance_start_idx

    # Final chunk must cover the very last utterance
    assert chunks[-1].utterance_end_idx == len(utterances) - 1


def test_chunk_utterances_handles_single_oversized_utterance_without_splitting() -> None:
    huge_text = " ".join(f"token{i}" for i in range(600))
    utterances = [
        Utterance(
            turn_index=0,
            speaker="Marcus Chen",
            start_sec=0,
            end_sec=90,
            timestamp_label="00:00",
            text=huge_text,
        ),
        Utterance(
            turn_index=1,
            speaker="Priya Nair",
            start_sec=90,
            end_sec=100,
            timestamp_label="01:30",
            text="Acknowledged.",
        ),
    ]
    chunks = chunk_utterances(
        utterances,
        meeting_title="Edge Test",
        meeting_date="2026-03-03",
        target_tokens=350,
        max_tokens=450,
        overlap_utterances=1,
    )
    assert len(chunks) == 2
    assert huge_text in chunks[0].content
    assert chunks[1].utterance_end_idx == 1


def test_chunk_utterances_validation_and_determinism() -> None:
    with pytest.raises(ValueError):
        chunk_utterances([], meeting_title="Empty", meeting_date="2026-03-03")

    utterances = _make_utterances(10, words_per_turn=30)
    run_a = chunk_utterances(utterances, meeting_title="Test", meeting_date="2026-03-03")
    run_b = chunk_utterances(utterances, meeting_title="Test", meeting_date="2026-03-03")
    assert [c.content_sha256 for c in run_a] == [c.content_sha256 for c in run_b]


def test_chunk_all_onco204_demo_transcripts() -> None:
    for path in sorted(DEMO_DIR.glob("*.txt")):
        parsed = parse_transcript(path.read_text(encoding="utf-8"), filename=path.name)
        chunks = chunk_utterances(
            parsed.utterances,
            meeting_title=path.stem,
            meeting_date="2026-03-10",
        )
        assert len(chunks) >= 3
        assert chunks[0].utterance_start_idx == 0
        assert chunks[-1].utterance_end_idx == len(parsed.utterances) - 1
