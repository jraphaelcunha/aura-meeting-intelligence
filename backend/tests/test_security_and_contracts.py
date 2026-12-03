"""Tests for security hygiene, Pydantic contracts, config, and Clean Architecture boundaries."""

import ast
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import JsonFormatter, request_id_var
from app.core.security import sanitize_error_message, scan_pii_warnings
from app.domain.models import (
    ChatDonePayload,
    ChatMetaPayload,
    ChatRequest,
    ExecutionTrace,
    MeetingDetail,
)

DOMAIN_DIR = Path(__file__).resolve().parents[1] / "app" / "domain"

FORBIDDEN_DOMAIN_PREFIXES = (
    "fastapi",
    "sqlalchemy",
    "alembic",
    "httpx",
    "google",
    "deepgram",
    "psycopg",
    "pgvector",
    "pydantic_settings",
    "app.core",
    "app.db",
    "app.rag",
    "app.adapters",
    "app.services",
    "app.api",
)


def test_domain_layer_has_zero_forbidden_imports() -> None:
    """Enforce Clean Architecture: domain/ depends only on Python stdlib and pydantic."""
    domain_files = sorted(DOMAIN_DIR.glob("*.py"))
    assert len(domain_files) >= 4

    violations: list[str] = []
    for py_file in domain_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith(FORBIDDEN_DOMAIN_PREFIXES):
                        violations.append(f"{py_file.name}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith(FORBIDDEN_DOMAIN_PREFIXES):
                    violations.append(f"{py_file.name}: from {node.module} import ...")

    assert violations == [], f"Clean Architecture violation(s) in domain/: {violations}"


def test_settings_defaults_and_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("STT_PROVIDER", "deepgram")
    monkeypatch.setenv("RRF_K", "45")
    settings = Settings(_env_file=None)

    assert settings.llm_provider == "fake"
    assert settings.stt_provider == "deepgram"
    assert settings.rrf_k == 45
    assert settings.gemini_llm_model == "gemini-2.5-flash"
    assert settings.rag_min_cosine_score == 0.35


def test_pii_scanner_detects_patterns_without_echoing_raw_values() -> None:
    raw = (
        "[00:10] Nurse: Contact patient@example.org or +1-555-234-5678.\n"
        "[00:25] Coord: SSN 123-45-6789 and MRN-9876543 verified.\n"
    )
    warnings = scan_pii_warnings(raw)
    categories = {w.category: w for w in warnings}

    assert set(categories.keys()) == {"email", "phone", "ssn", "mrn"}
    for w in warnings:
        assert w.count == 1
        assert "patient@example.org" not in w.message
        assert "555-234-5678" not in w.message
        assert "123-45-6789" not in w.message
        assert "9876543" not in w.message


def test_error_sanitizer_and_json_logger_redact_secrets() -> None:
    raw_err = (
        "Upstream failed api_key=supersecret123 "
        "token AIzaSyDummyTestKey123456789012345 "
        "Authorization: Bearer abcdefghij123456"
    )
    cleaned = sanitize_error_message(raw_err)
    assert "supersecret123" not in cleaned
    assert "AIzaSyDummyTestKey" not in cleaned
    assert "abcdefghij123456" not in cleaned

    formatter = JsonFormatter()
    token = request_id_var.set("req-123")
    try:
        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="chat_completed key=secret999",
            args=(),
            exc_info=None,
        )
        record.fields = {"detail": "Bearer verysecretbearer999", "latency_ms": 12.4}
        rendered = json.loads(formatter.format(record))
        assert rendered["request_id"] == "req-123"
        assert "secret999" not in rendered["event"]
        assert "verysecretbearer999" not in rendered["detail"]
        assert rendered["latency_ms"] == 12.4
    finally:
        request_id_var.reset(token)


def test_api_dto_contracts_validate_strictly() -> None:
    with pytest.raises(ValidationError):
        ChatRequest(query="")

    meta = ChatMetaPayload(
        request_id="req-1",
        query_mode="qa_lookup",
        groundedness="grounded",
    )
    done = ChatDonePayload(
        answer="Confirmed [M1 @ 04:55 | Priya Nair].",
        groundedness="grounded",
        trace=ExecutionTrace(
            request_id="req-1",
            query_mode="qa_lookup",
            retrieval_ms=12.5,
            llm_ttft_ms=110.0,
            llm_ms=320.0,
            total_ms=340.0,
            prompt_tokens=800,
            completion_tokens=45,
            estimated_cost_usd=0.00012,
            refusal_triggered=False,
        ),
    )
    detail = MeetingDetail(
        id="m-1",
        short_code="M1",
        title="Kickoff",
        meeting_date="2026-03-03",
        source_type="text",
        speakers=["Dr. Elena Vance"],
        utterance_count=40,
        decision_count=2,
        action_item_count=3,
        created_at=datetime.now(UTC),
    )

    assert meta.query_mode == "qa_lookup"
    assert done.trace.total_ms == 340.0
    assert detail.short_code == "M1"
