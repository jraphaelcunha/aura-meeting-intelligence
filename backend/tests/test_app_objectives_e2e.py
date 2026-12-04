"""End-to-end tests validating every core & bonus objective of Aura Meeting Intelligence."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.deepgram_stt import DeepgramSTTProvider


def _parse_sse(raw_text: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    current_event = "message"
    for line in raw_text.splitlines():
        if line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            payload = json.loads(line.split(":", 1)[1].strip())
            events.append((current_event, payload))
    return events


@pytest.mark.parametrize(
    ("filename", "content", "expected_speakers", "expected_utterances"),
    [
        (
            "standup.txt",
            (
                "[00:00] Alice: We discussed migrating the telemetry pipeline to OpenTelemetry.\n"
                "[00:18] Bob: Decision ratified: adopt OpenTelemetry for all backend services.\n"
                "[00:35] Alice: Action item: Bob will open the migration RFC by Friday.\n"
            ),
            {"Alice", "Bob"},
            3,
        ),
        (
            "notes.md",
            (
                "00:00 - Elena: Let's review the HIPAA BAA timeline.\n"
                "00:22 - Marcus: We agreed to require signed BAA before pilot onboarding.\n"
            ),
            {"Elena", "Marcus"},
            2,
        ),
        (
            "sync.vtt",
            (
                "WEBVTT\n\n"
                "00:00:01.000 --> 00:00:09.000\n"
                "<v Priya>Compliance review is mandatory before release.</v>\n\n"
                "00:00:10.000 --> 00:00:18.000\n"
                "<v David>I will deliver the Spanish localization quote by March 13.</v>\n"
            ),
            {"Priya", "David"},
            2,
        ),
        (
            "review.srt",
            (
                "1\n"
                "00:00:02,000 --> 00:00:10,000\n"
                "Dr. Vance: Let's move go-live to June 2 with two clinical sites.\n\n"
                "2\n"
                "00:00:11,000 --> 00:00:20,000\n"
                "Marcus: Confirmed, Boston and Madrid will be our phase one sites.\n"
            ),
            {"Dr. Vance", "Marcus"},
            2,
        ),
    ],
)
def test_multipart_text_file_upload_supports_all_transcript_formats(
    empty_client: TestClient,
    filename: str,
    content: str,
    expected_speakers: set[str],
    expected_utterances: int,
) -> None:
    files = {"file": (filename, content.encode("utf-8"), "text/plain")}
    data = {"title": f"Upload {filename}", "meeting_date": "2026-04-10"}
    resp = empty_client.post("/api/meetings", files=files, data=data)
    assert resp.status_code == 201
    body = resp.json()
    assert body["source_type"] == "text"
    assert body["utterance_count"] == expected_utterances
    assert expected_speakers.issubset(set(body["speakers"]))
    assert body["summary"]


def test_multipart_text_upload_rejects_unsupported_ext_and_invalid_utf8(
    empty_client: TestClient,
) -> None:
    bad_ext = empty_client.post(
        "/api/meetings",
        files={"file": ("notes.pdf", b"%PDF-1.4", "application/pdf")},
        data={"title": "Bad Ext"},
    )
    assert bad_ext.status_code == 422

    bad_utf8 = empty_client.post(
        "/api/meetings",
        files={"file": ("notes.txt", b"\xff\xfe\x00\x80", "text/plain")},
        data={"title": "Bad UTF8"},
    )
    assert bad_utf8.status_code == 422


def test_qa_covers_discussions_decisions_action_items_and_speaker_scope(
    seeded_client: TestClient,
) -> None:
    # 1. Discussion question
    disc_resp = seeded_client.post(
        "/api/chat",
        json={"query": "Why did Priya push back on unstructured voice symptom diaries?"},
    )
    assert disc_resp.status_code == 200
    disc_done = _parse_sse(disc_resp.text)[-1][1]
    assert disc_done["groundedness"] in ("grounded", "partial")
    assert "samd" in str(disc_done["answer"]).lower()

    # 2. Decision question (cross-meeting evolution)
    dec_resp = seeded_client.post(
        "/api/chat",
        json={"query": "What was decided about HL7 FHIR R4 versus nightly CSV sync?"},
    )
    assert dec_resp.status_code == 200
    dec_done = _parse_sse(dec_resp.text)[-1][1]
    assert dec_done["groundedness"] in ("grounded", "partial")
    assert "fhir" in str(dec_done["answer"]).lower()

    # 3. Action items question
    act_resp = seeded_client.post(
        "/api/chat",
        json={"query": "List every action item assigned to Priya Nair across all meetings."},
    )
    assert act_resp.status_code == 200
    act_done = _parse_sse(act_resp.text)[-1][1]
    assert act_done["groundedness"] in ("grounded", "partial")
    assert len(act_done["verified_citations"]) >= 1  # type: ignore[arg-type]

    # 4. Speaker-scoped filtering
    scoped_resp = seeded_client.post(
        "/api/chat",
        json={
            "query": "What did Priya Nair require regarding IRB amendment and HIPAA BAA?",
            "speaker": "Priya Nair",
        },
    )
    assert scoped_resp.status_code == 200
    scoped_events = _parse_sse(scoped_resp.text)
    scoped_meta = scoped_events[0][1]
    chunks = scoped_meta["retrieved_chunks"]
    assert len(chunks) >= 1  # type: ignore[arg-type]
    assert all("Priya Nair" in c["speakers"] for c in chunks)  # type: ignore[index]


def test_pii_warning_surfaced_without_leaking_values_and_export_works(
    empty_client: TestClient,
) -> None:
    raw = (
        "[00:00] Elena: Contact coordinator@veridian.test or +1-555-391-8842 for MRN-445566.\n"
        "[00:20] Marcus: Decision ratified: enforce zero-PHI logging across all services.\n"
        "[00:40] Priya: Action item: Marcus will add automated log redaction tests by Friday.\n"
    )
    resp = empty_client.post(
        "/api/meetings",
        json={
            "title": "Security & Privacy Review",
            "meeting_date": "2026-04-12",
            "raw_transcript": raw,
        },
    )
    assert resp.status_code == 201
    created = resp.json()
    categories = {w["category"] for w in created["pii_warnings"]}
    assert {"email", "phone", "mrn"}.issubset(categories)
    serialized_warnings = json.dumps(created["pii_warnings"])
    assert "coordinator@veridian.test" not in serialized_warnings
    assert "555-391-8842" not in serialized_warnings
    assert "445566" not in serialized_warnings

    md_export = empty_client.get(f"/api/meetings/{created['id']}/export?format=md")
    assert md_export.status_code == 200
    assert "Security & Privacy Review" in md_export.text
    assert "Decisions" in md_export.text
    assert "Action Items" in md_export.text


def test_voice_to_transcript_end_to_end_ingest_and_chat_query(
    empty_client: TestClient,
) -> None:
    resp = empty_client.post(
        "/api/meetings/transcribe",
        files={"audio_file": ("hallway_debrief.webm", b"WEBM_FAKE_AUDIO_BYTES_" * 8, "audio/webm")},
        data={"title": "Boston Debrief Audio", "meeting_date": "2026-04-15"},
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["source_type"] == "audio"
    assert created["utterance_count"] == 3
    assert created["summary"]
    assert len(created["action_items"]) >= 1

    # Query the newly transcribed audio meeting via /api/chat
    chat_resp = empty_client.post(
        "/api/chat",
        json={
            "query": "What did Marcus Chen and Priya Nair decide about Boston clinic rollout?",
            "meeting_id": created["id"],
        },
    )
    assert chat_resp.status_code == 200
    done = _parse_sse(chat_resp.text)[-1][1]
    assert done["groundedness"] in ("grounded", "partial")
    assert done["trace"]["refusal_triggered"] is False  # type: ignore[index]


def test_voice_to_transcript_validation_rejects_invalid_inputs(
    empty_client: TestClient,
) -> None:
    missing = empty_client.post("/api/meetings/transcribe", data={"title": "No File"})
    assert missing.status_code == 422

    bad_ext = empty_client.post(
        "/api/meetings/transcribe",
        files={"audio_file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 422

    empty_audio = empty_client.post(
        "/api/meetings/transcribe",
        files={"audio_file": ("empty.wav", b"", "audio/wav")},
    )
    assert empty_audio.status_code == 422


@pytest.mark.live_eval
def test_live_deepgram_api_key_and_transcription() -> None:
    api_key = os.environ.get("DEEPGRAM_API_KEY", "").strip()
    if not api_key:
        pytest.skip("DEEPGRAM_API_KEY is not set in environment.")

    async def _verify_deepgram() -> None:
        async with httpx.AsyncClient(timeout=15.0) as client:
            proj_resp = await client.get(
                "https://api.deepgram.com/v1/projects",
                headers={"Authorization": f"Token {api_key}"},
            )
            assert proj_resp.status_code == 200, (
                f"Deepgram auth failed: {proj_resp.status_code}"
            )
            projects = proj_resp.json().get("projects", [])
            assert len(projects) >= 1

        if sys.platform == "win32":
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                wav_path = Path(tmp.name)
            try:
                ps_cmd = (
                    "Add-Type -AssemblyName System.Speech; "
                    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    f"$s.SetOutputToWaveFile('{wav_path}'); "
                    "$s.Speak('We decided to launch the pilot on June second. "
                    "Marcus will benchmark the API.'); "
                    "$s.Dispose()"
                )
                subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=True)
                provider = DeepgramSTTProvider(
                    api_key=api_key,
                    model=os.environ.get("DEEPGRAM_MODEL", "nova-3"),
                    language=os.environ.get("DEEPGRAM_LANGUAGE", "multi"),
                )
                transcript = await provider.transcribe_audio(
                    wav_path.read_bytes(), wav_path.name, "audio/wav"
                )
                assert "[00:" in transcript
                assert "Speaker " in transcript
            finally:
                wav_path.unlink(missing_ok=True)

    asyncio.run(_verify_deepgram())
