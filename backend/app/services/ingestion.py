"""Transcript & voice ingestion: parse, PII scan, dedupe, chunk, embed, extract."""

import asyncio
import re
import time
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.security import scan_pii_warnings
from app.domain.chunker import chunk_utterances
from app.domain.models import MeetingDetail, SourceType
from app.domain.parser import parse_transcript
from app.domain.protocols import EmbeddingProvider, LLMProvider, TranscriptionProvider
from app.rag.indexer import MeetingIndexer, to_meeting_detail
from app.services.extractor import extract_meeting_artifacts

logger = get_logger(__name__)

_DATE_HEADER_RE = re.compile(r"^#\s*Date:\s*(\d{4}-\d{2}-\d{2})\s*$", re.MULTILINE | re.IGNORECASE)
_TITLE_HEADER_RE = re.compile(r"^#\s*Meeting:\s*(.+?)\s*$", re.MULTILINE | re.IGNORECASE)


def infer_title_and_date(
    raw_text: str, *, title: str | None, meeting_date: str | None, filename: str | None
) -> tuple[str, str]:
    """Resolve meeting title and ISO date from explicit args, file headers, or clean defaults."""
    resolved_title = (title or "").strip()
    if not resolved_title:
        title_m = _TITLE_HEADER_RE.search(raw_text)
        if title_m:
            resolved_title = title_m.group(1).strip()
        elif filename:
            resolved_title = filename.rsplit(".", 1)[0].replace("_", " ").strip()
        else:
            resolved_title = "Untitled Meeting"

    resolved_date = (meeting_date or "").strip()
    if not resolved_date:
        date_m = _DATE_HEADER_RE.search(raw_text)
        if date_m:
            resolved_date = date_m.group(1).strip()
        else:
            resolved_date = datetime.now(UTC).strftime("%Y-%m-%d")

    return resolved_title, resolved_date


async def ingest_text_transcript(
    db: Session,
    *,
    raw_text: str,
    title: str | None,
    meeting_date: str | None,
    filename: str | None,
    source_type: SourceType = "text",
    embedder: EmbeddingProvider,
    llm: LLMProvider,
    indexer: MeetingIndexer | None = None,
) -> MeetingDetail:
    """Parse, validate, deduplicate, chunk, embed, extract, and persist a meeting transcript."""
    t0 = time.perf_counter()
    active_indexer = indexer or MeetingIndexer()

    parsed = parse_transcript(raw_text, filename=filename)
    existing = active_indexer.get_by_sha256(db, parsed.content_sha256)
    if existing is not None:
        logger.info(
            "meeting_ingest_deduplicated",
            extra={
                "fields": {
                    "meeting_id": existing.id,
                    "short_code": existing.short_code,
                    "utterance_count": len(existing.utterances),
                }
            },
        )
        return to_meeting_detail(existing, deduplicated=True)

    resolved_title, resolved_date = infer_title_and_date(
        raw_text, title=title, meeting_date=meeting_date, filename=filename
    )
    pii_warnings = scan_pii_warnings(raw_text)

    chunks = chunk_utterances(
        parsed.utterances,
        meeting_title=resolved_title,
        meeting_date=resolved_date,
    )
    embeddings, artifacts = await asyncio.gather(
        embedder.embed_texts([c.embedded_text for c in chunks]),
        extract_meeting_artifacts(
            llm=llm,
            title=resolved_title,
            meeting_date=resolved_date,
            parsed=parsed,
        ),
    )

    saved = active_indexer.persist_meeting(
        db,
        title=resolved_title,
        meeting_date=resolved_date,
        source_type=source_type,
        filename=filename,
        parsed=parsed,
        chunks=chunks,
        embeddings=embeddings,
        artifacts=artifacts,
        pii_warnings=pii_warnings,
    )

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    logger.info(
        "meeting_ingested",
        extra={
            "fields": {
                "meeting_id": saved.id,
                "short_code": saved.short_code,
                "source_type": source_type,
                "utterance_count": len(parsed.utterances),
                "chunk_count": len(chunks),
                "pii_warning_categories": [w.category for w in pii_warnings],
                "elapsed_ms": elapsed_ms,
            }
        },
    )
    return to_meeting_detail(saved, deduplicated=False)


async def ingest_audio_transcript(
    db: Session,
    *,
    audio_bytes: bytes,
    filename: str,
    content_type: str,
    title: str | None,
    meeting_date: str | None,
    stt: TranscriptionProvider,
    embedder: EmbeddingProvider,
    llm: LLMProvider,
    indexer: MeetingIndexer | None = None,
) -> MeetingDetail:
    """Transcribe audio via Voice-to-Transcript provider and run standard transcript ingest."""
    transcript_text = await stt.transcribe_audio(
        audio_bytes=audio_bytes,
        filename=filename,
        content_type=content_type,
    )
    return await ingest_text_transcript(
        db,
        raw_text=transcript_text,
        title=title,
        meeting_date=meeting_date,
        filename=filename,
        source_type="audio",
        embedder=embedder,
        llm=llm,
        indexer=indexer,
    )
