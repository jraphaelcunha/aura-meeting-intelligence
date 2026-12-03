"""Integration tests for SSE /api/chat, scope isolation, abstention, health, and metrics."""

import json

from fastapi.testclient import TestClient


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


def test_health_and_seeded_onco204_meetings(seeded_client: TestClient) -> None:
    assert seeded_client.get("/healthz").status_code == 200
    ready = seeded_client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"

    meetings = seeded_client.get("/api/meetings").json()
    assert len(meetings) == 3
    assert [m["short_code"] for m in meetings] == ["M1", "M2", "M3"]


def test_chat_sse_streaming_scope_isolation_and_metrics(seeded_client: TestClient) -> None:
    meetings = seeded_client.get("/api/meetings").json()
    m1_id = meetings[0]["id"]

    resp = seeded_client.post(
        "/api/chat",
        json={
            "query": "Why did Priya push back on unstructured voice symptom diaries?",
            "meeting_id": m1_id,
        },
    )
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert "token" in names
    assert names[-1] == "done"

    meta = events[0][1]
    assert all(c["meeting_id"] == m1_id for c in meta["retrieved_chunks"])  # type: ignore[index]

    done = events[-1][1]
    assert "samd" in str(done["answer"]).lower()
    assert done["groundedness"] in ("grounded", "partial")
    assert done["trace"]["refusal_triggered"] is False  # type: ignore[index]

    metrics = seeded_client.get("/api/metrics")
    assert metrics.status_code == 200
    assert metrics.json()["total_queries"] >= 1


def test_chat_out_of_scope_question_triggers_abstention(seeded_client: TestClient) -> None:
    resp = seeded_client.post(
        "/api/chat",
        json={
            "query": (
                "What total dollar budget did Veridian Therapeutics approve "
                "for Phase III expansion in Germany?"
            ),
        },
    )
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    done = events[-1][1]
    assert done["groundedness"] == "not_discussed"
    assert done["trace"]["refusal_triggered"] is True  # type: ignore[index]
    assert done["verified_citations"] == []
