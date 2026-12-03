"""Tests for multi-format transcript parsing, validation, and ONCO-204 demo corpus."""

from pathlib import Path

import pytest

from app.domain.models import TranscriptValidationError
from app.domain.parser import compute_sha256_text, parse_transcript

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = REPO_ROOT / "data" / "demo_transcripts"


def test_parse_bracketed_hhmmss_and_multiline_continuation() -> None:
    raw = (
        "# Weekly Sync\n"
        "Date: 2026-03-01\n\n"
        "[00:01:05] Dr. Vance: Welcome everyone to the review.\n"
        "Please focus on safety first.\n"
        "[00:02:15] Marcus Chen: Sounds good, I benchmarked the API.\n"
    )
    parsed = parse_transcript(raw, filename="sync.txt")

    assert parsed.detected_format == "bracketed"
    assert len(parsed.utterances) == 2
    assert parsed.speakers == ["Dr. Vance", "Marcus Chen"]
    assert parsed.utterances[0].start_sec == 65
    assert parsed.utterances[0].end_sec == 135
    assert parsed.utterances[0].timestamp_label == "01:05"
    assert "Please focus on safety first." in parsed.utterances[0].text
    assert parsed.utterances[1].turn_index == 1


def test_parse_dash_and_parenthesized_formats() -> None:
    dash_raw = "00:10 - Alice: First point.\n01:25 - Bob: Second point.\n"
    dash_parsed = parse_transcript(dash_raw)
    assert dash_parsed.detected_format == "dash"
    assert [u.speaker for u in dash_parsed.utterances] == ["Alice", "Bob"]
    assert dash_parsed.utterances[1].start_sec == 85

    paren_raw = "Alice (00:10): First point.\nBob (01:02:05): Later point.\n"
    paren_parsed = parse_transcript(paren_raw)
    assert paren_parsed.detected_format == "paren"
    assert paren_parsed.utterances[1].start_sec == 3725
    assert paren_parsed.utterances[1].timestamp_label == "01:02:05"


def test_parse_webvtt_and_srt_formats() -> None:
    vtt_raw = (
        "WEBVTT\n\n"
        "00:00:02.000 --> 00:00:08.500\n"
        "<v Priya Nair>We must require HIPAA BAA sign-off.</v>\n\n"
        "00:00:09.000 --> 00:00:14.000\n"
        "Unlabeled narrator confirmation.\n"
    )
    vtt_parsed = parse_transcript(vtt_raw, filename="meeting.vtt")
    assert vtt_parsed.detected_format == "vtt"
    assert len(vtt_parsed.utterances) == 2
    assert vtt_parsed.utterances[0].speaker == "Priya Nair"
    assert vtt_parsed.utterances[0].start_sec == 2
    assert vtt_parsed.utterances[0].end_sec == 8
    assert vtt_parsed.utterances[1].speaker == "Speaker 1"

    srt_raw = (
        "1\n"
        "00:00:05,000 --> 00:00:11,000\n"
        "David Morales: Updating EDC specification today.\n\n"
        "2\n"
        "00:00:12,000 --> 00:00:18,000\n"
        "Marcus Chen: Confirmed.\n"
    )
    srt_parsed = parse_transcript(srt_raw, filename="meeting.srt")
    assert srt_parsed.detected_format == "srt"
    assert srt_parsed.speakers == ["David Morales", "Marcus Chen"]
    assert srt_parsed.utterances[0].start_sec == 5
    assert srt_parsed.utterances[1].end_sec == 18


@pytest.mark.parametrize(
    "bad_input",
    [
        "",
        "   \n\t  ",
        "This is just plain narrative prose with no timestamps or speaker labels.",
        (
            "Line one without timestamp\n"
            "Line two without timestamp\n"
            "[00:10] Alice: Only one valid line\n"
        ),
    ],
)
def test_parse_rejects_empty_or_malformed_transcripts(bad_input: str) -> None:
    with pytest.raises(TranscriptValidationError):
        parse_transcript(bad_input)


def test_sha256_normalizes_line_endings_and_outer_whitespace() -> None:
    crlf = "  [00:00] Alice: Hello\r\n[00:05] Bob: Hi there\r\n  "
    lf = "[00:00] Alice: Hello\n[00:05] Bob: Hi there"
    assert compute_sha256_text(crlf) == compute_sha256_text(lf)


def test_demo_transcripts_parse_cleanly_and_satisfy_eval_hygiene() -> None:
    expected_files = [
        ("01_onco204_kickoff_discovery_2026-03-03.txt", 4),
        ("02_onco204_compliance_arch_review_2026-03-10.txt", 4),
        ("03_onco204_pilot_readiness_2026-03-17.txt", 5),
    ]
    forbidden_terms = ("germany", "phase iii", "budget", "$")

    for filename, min_speakers in expected_files:
        path = DEMO_DIR / filename
        assert path.exists(), f"Missing demo transcript: {path}"
        raw = path.read_text(encoding="utf-8")
        lower_raw = raw.lower()
        for term in forbidden_terms:
            assert term not in lower_raw, (
                f"Forbidden negative-eval term {term!r} found in {filename}"
            )

        parsed = parse_transcript(raw, filename=filename)
        assert len(parsed.utterances) >= 38, f"{filename} only had {len(parsed.utterances)} turns"
        assert len(parsed.speakers) >= min_speakers
        timestamps = [u.start_sec for u in parsed.utterances]
        assert timestamps == sorted(timestamps), f"Non-monotonic timestamps in {filename}"
