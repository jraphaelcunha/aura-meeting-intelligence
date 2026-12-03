"""Execution trace persistence and aggregated observability metrics."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import QueryTraceORM
from app.domain.models import ExecutionTrace, GroundednessStatus


def persist_query_trace(
    db: Session,
    *,
    trace: ExecutionTrace,
    meeting_scope: str,
    speaker_filter: str | None,
    retrieved_count: int,
    groundedness_status: GroundednessStatus,
) -> None:
    """Persist per-query execution telemetry (zero transcript content stored)."""
    row = QueryTraceORM(
        id=str(uuid.uuid4()),
        request_id=trace.request_id,
        query_mode=trace.query_mode,
        meeting_scope=meeting_scope,
        speaker_filter=speaker_filter,
        retrieval_ms=trace.retrieval_ms,
        llm_ttft_ms=trace.llm_ttft_ms,
        llm_ms=trace.llm_ms,
        total_ms=trace.total_ms,
        prompt_tokens=trace.prompt_tokens,
        completion_tokens=trace.completion_tokens,
        estimated_cost_usd=trace.estimated_cost_usd,
        retrieved_count=retrieved_count,
        groundedness_status=groundedness_status,
        refusal_triggered=trace.refusal_triggered,
        created_at=datetime.now(UTC),
    )
    db.add(row)
    db.commit()


def get_metrics_summary(db: Session, *, recent_limit: int = 20) -> dict[str, object]:
    """Compute aggregate latency, token, cost, refusal, and groundedness metrics."""
    rows = list(
        db.scalars(select(QueryTraceORM).order_by(QueryTraceORM.created_at.desc())).all()
    )
    total = len(rows)
    if total == 0:
        return {
            "total_queries": 0,
            "avg_total_ms": 0.0,
            "p95_total_ms": 0.0,
            "avg_retrieval_ms": 0.0,
            "total_prompt_tokens": 0,
            "total_completion_tokens": 0,
            "total_estimated_cost_usd": 0.0,
            "refusal_rate": 0.0,
            "grounded_rate": 0.0,
            "recent_traces": [],
        }

    sorted_totals = sorted(r.total_ms for r in rows)
    p95_idx = min(total - 1, max(0, int(0.95 * (total - 1))))

    recent_traces = [
        {
            "request_id": r.request_id,
            "query_mode": r.query_mode,
            "meeting_scope": r.meeting_scope,
            "speaker_filter": r.speaker_filter,
            "retrieval_ms": round(r.retrieval_ms, 2),
            "llm_ttft_ms": round(r.llm_ttft_ms, 2),
            "llm_ms": round(r.llm_ms, 2),
            "total_ms": round(r.total_ms, 2),
            "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens,
            "estimated_cost_usd": round(r.estimated_cost_usd, 6),
            "retrieved_count": r.retrieved_count,
            "groundedness_status": r.groundedness_status,
            "refusal_triggered": r.refusal_triggered,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows[:recent_limit]
    ]

    return {
        "total_queries": total,
        "avg_total_ms": round(sum(r.total_ms for r in rows) / total, 2),
        "p95_total_ms": round(sorted_totals[p95_idx], 2),
        "avg_retrieval_ms": round(sum(r.retrieval_ms for r in rows) / total, 2),
        "total_prompt_tokens": sum(r.prompt_tokens for r in rows),
        "total_completion_tokens": sum(r.completion_tokens for r in rows),
        "total_estimated_cost_usd": round(sum(r.estimated_cost_usd for r in rows), 6),
        "refusal_rate": round(sum(1 for r in rows if r.refusal_triggered) / total, 4),
        "grounded_rate": round(
            sum(1 for r in rows if r.groundedness_status == "grounded") / total, 4
        ),
        "recent_traces": recent_traces,
    }
