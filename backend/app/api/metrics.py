"""Observability metrics endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services.telemetry import get_metrics_summary

router = APIRouter(prefix="/api", tags=["metrics"])


@router.get("/metrics")
def read_metrics(db: Annotated[Session, Depends(get_db)]) -> dict[str, object]:
    """Return aggregated latency, token, cost, refusal, and groundedness metrics."""
    return get_metrics_summary(db)
