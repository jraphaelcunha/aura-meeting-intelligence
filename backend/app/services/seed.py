"""Idempotent demo corpus seeder for the ONCO-204 digital health scenario."""

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import MeetingORM
from app.domain.protocols import EmbeddingProvider, LLMProvider
from app.services.ingestion import ingest_text_transcript

logger = get_logger(__name__)

DEMO_MEETINGS: tuple[tuple[str, str, str], ...] = (
    (
        "01_onco204_kickoff_discovery_2026-03-03.txt",
        "ONCO-204 Kickoff & Scope Discovery",
        "2026-03-03",
    ),
    (
        "02_onco204_compliance_arch_review_2026-03-10.txt",
        "ONCO-204 Architecture & Compliance Review",
        "2026-03-10",
    ),
    (
        "03_onco204_pilot_readiness_2026-03-17.txt",
        "ONCO-204 Pilot Readiness & Go-Live Gate",
        "2026-03-17",
    ),
)


def resolve_demo_dir() -> Path:
    """Locate data/demo_transcripts relative to repo root or Docker /workspace."""
    candidates = [
        Path(__file__).resolve().parents[3] / "data" / "demo_transcripts",
        Path("/workspace/data/demo_transcripts"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


async def seed_demo_meetings_if_empty(
    db: Session,
    *,
    embedder: EmbeddingProvider,
    llm: LLMProvider,
    demo_dir: Path | None = None,
) -> int:
    """Seed the 3 ONCO-204 demo meetings idempotently when the meetings table is empty."""
    existing_count = db.scalar(select(func.count()).select_from(MeetingORM)) or 0
    if existing_count > 0:
        return 0

    target_dir = demo_dir or resolve_demo_dir()
    if not target_dir.exists():
        logger.warning("demo_seed_dir_missing", extra={"fields": {"path": str(target_dir)}})
        return 0

    seeded = 0
    for filename, title, meeting_date in DEMO_MEETINGS:
        file_path = target_dir / filename
        if not file_path.exists():
            continue
        raw_text = file_path.read_text(encoding="utf-8")
        await ingest_text_transcript(
            db,
            raw_text=raw_text,
            title=title,
            meeting_date=meeting_date,
            filename=filename,
            source_type="text",
            embedder=embedder,
            llm=llm,
        )
        seeded += 1

    logger.info("demo_meetings_seeded", extra={"fields": {"count": seeded}})
    return seeded
