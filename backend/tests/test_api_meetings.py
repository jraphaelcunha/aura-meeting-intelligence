"""Integration tests for FastAPI /api/meetings CRUD, deduplication, audio transcribe, and export."""

from fastapi.testclient import TestClient


def test_create_list_dedupe_export_and_delete_meeting(empty_client: TestClient) -> None:
    payload = {
        "title": "Architecture Sync",
        "meeting_date": "2026-04-01",
        "raw_transcript": (
            "[00:00] Marcus Chen: Let's ratify HL7 FHIR R4 integration. "
            "Decision ratified: use FHIR R4.\n"
            "[00:25] Priya Nair: I will deliver the compliance checklist by April 5.\n"
        ),
    }

    resp1 = empty_client.post("/api/meetings", json=payload)
    assert resp1.status_code == 201
    created = resp1.json()
    assert created["short_code"] == "M1"
    assert created["deduplicated"] is False
    assert len(created["utterances"]) == 2
    assert len(created["decisions"]) >= 1
    assert len(created["action_items"]) >= 1

    # Idempotent SHA-256 deduplication on re-upload
    resp2 = empty_client.post("/api/meetings", json=payload)
    assert resp2.status_code == 200
    assert resp2.json()["deduplicated"] is True
    assert resp2.json()["id"] == created["id"]

    # List & Get
    listed = empty_client.get("/api/meetings")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    detail = empty_client.get(f"/api/meetings/{created['id']}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Architecture Sync"

    # Export Markdown & JSON
    md_resp = empty_client.get(f"/api/meetings/{created['id']}/export?format=md")
    assert md_resp.status_code == 200
    assert "FHIR R4" in md_resp.text

    json_resp = empty_client.get("/api/meetings/all/export?format=json")
    assert json_resp.status_code == 200
    assert json_resp.json()[0]["short_code"] == "M1"

    # Delete
    del_resp = empty_client.delete(f"/api/meetings/{created['id']}")
    assert del_resp.status_code == 204
    assert empty_client.get(f"/api/meetings/{created['id']}").status_code == 404


def test_malformed_transcript_returns_422(empty_client: TestClient) -> None:
    resp = empty_client.post(
        "/api/meetings",
        json={"title": "Bad", "raw_transcript": "Just random prose with zero timestamps."},
    )
    assert resp.status_code == 422


def test_audio_transcribe_endpoint_ingests_voice_debrief(empty_client: TestClient) -> None:
    files = {"audio_file": ("boston_debrief.wav", b"RIFF0000WAVEfmt ", "audio/wav")}
    data = {"title": "Boston Clinic Debrief", "meeting_date": "2026-04-02"}
    resp = empty_client.post("/api/meetings/transcribe", files=files, data=data)
    assert resp.status_code == 201
    body = resp.json()
    assert body["source_type"] == "audio"
    assert body["utterance_count"] == 3
    assert "Marcus Chen" in body["speakers"]
