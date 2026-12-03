"""Idempotent SHA-256 meeting indexer and ORM <-> Domain mappers."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    ActionItemORM,
    DecisionORM,
    MeetingORM,
    OpenRiskORM,
    TranscriptChunkORM,
    UtteranceORM,
)
from app.domain.models import (
    ActionItem,
    Decision,
    MeetingArtifacts,
    MeetingDetail,
    MeetingListItem,
    OpenRisk,
    ParsedTranscript,
    PiiWarning,
    SourceType,
    TranscriptChunk,
    Utterance,
)


def next_short_code(db: Session) -> str:
    """Assign the next sequential short code (`M1`, `M2`, ...)."""
    codes = db.scalars(select(MeetingORM.short_code)).all()
    max_num = 0
    for code in codes:
        if code.startswith("M") and code[1:].isdigit():
            max_num = max(max_num, int(code[1:]))
    return f"M{max_num + 1}"


def to_meeting_list_item(row: MeetingORM) -> MeetingListItem:
    """Convert a MeetingORM instance into a MeetingListItem DTO."""
    warnings = [PiiWarning.model_validate(item) for item in (row.pii_warnings or [])]
    return MeetingListItem(
        id=row.id,
        short_code=row.short_code,
        title=row.title,
        meeting_date=row.meeting_date,
        source_type=row.source_type,  # type: ignore[arg-type]
        speakers=list(row.speakers or []),
        utterance_count=len(row.utterances),
        decision_count=len(row.decisions),
        action_item_count=len(row.action_items),
        pii_warnings=warnings,
        created_at=row.created_at,
    )


def to_meeting_detail(row: MeetingORM, *, deduplicated: bool = False) -> MeetingDetail:
    """Convert a fully loaded MeetingORM into a MeetingDetail DTO."""
    base = to_meeting_list_item(row)
    return MeetingDetail(
        **base.model_dump(),
        filename=row.filename,
        duration_sec=row.duration_sec,
        summary=row.summary,
        topics=list(row.topics or []),
        utterances=[
            Utterance(
                turn_index=u.turn_index,
                speaker=u.speaker,
                start_sec=u.start_sec,
                end_sec=u.end_sec,
                timestamp_label=u.timestamp_label,
                text=u.text,
            )
            for u in sorted(row.utterances, key=lambda x: x.turn_index)
        ],
        decisions=[
            Decision(
                id=d.id,
                title=d.title,
                decision=d.decision,
                rationale=d.rationale,
                status=d.status,  # type: ignore[arg-type]
                owner=d.owner,
                timestamp_label=d.timestamp_label,
                start_sec=d.start_sec,
                verbatim_quote=d.verbatim_quote,
            )
            for d in sorted(row.decisions, key=lambda x: x.start_sec)
        ],
        action_items=[
            ActionItem(
                id=a.id,
                task=a.task,
                owner=a.owner,
                due_date=a.due_date,
                priority=a.priority,  # type: ignore[arg-type]
                status=a.status,
                timestamp_label=a.timestamp_label,
                start_sec=a.start_sec,
                verbatim_quote=a.verbatim_quote,
            )
            for a in sorted(row.action_items, key=lambda x: x.start_sec)
        ],
        open_risks=[
            OpenRisk(
                id=r.id,
                description=r.description,
                severity=r.severity,  # type: ignore[arg-type]
                raised_by=r.raised_by,
                timestamp_label=r.timestamp_label,
                start_sec=r.start_sec,
            )
            for r in sorted(row.open_risks, key=lambda x: x.start_sec)
        ],
        deduplicated=deduplicated,
    )


class MeetingIndexer:
    """Persists parsed meetings, chunks, embeddings, and artifacts atomically."""

    def get_by_sha256(self, db: Session, content_sha256: str) -> MeetingORM | None:
        stmt = (
            select(MeetingORM)
            .where(MeetingORM.content_sha256 == content_sha256)
            .options(
                selectinload(MeetingORM.utterances),
                selectinload(MeetingORM.decisions),
                selectinload(MeetingORM.action_items),
                selectinload(MeetingORM.open_risks),
            )
        )
        return db.scalar(stmt)

    def get_by_id(self, db: Session, meeting_id: str) -> MeetingORM | None:
        stmt = (
            select(MeetingORM)
            .where(MeetingORM.id == meeting_id)
            .options(
                selectinload(MeetingORM.utterances),
                selectinload(MeetingORM.decisions),
                selectinload(MeetingORM.action_items),
                selectinload(MeetingORM.open_risks),
            )
        )
        return db.scalar(stmt)

    def list_meetings(self, db: Session) -> list[MeetingORM]:
        stmt = (
            select(MeetingORM)
            .order_by(MeetingORM.meeting_date.asc(), MeetingORM.created_at.asc())
            .options(
                selectinload(MeetingORM.utterances),
                selectinload(MeetingORM.decisions),
                selectinload(MeetingORM.action_items),
            )
        )
        return list(db.scalars(stmt).all())

    def persist_meeting(
        self,
        db: Session,
        *,
        title: str,
        meeting_date: str,
        source_type: SourceType,
        filename: str | None,
        parsed: ParsedTranscript,
        chunks: Sequence[TranscriptChunk],
        embeddings: Sequence[Sequence[float]],
        artifacts: MeetingArtifacts,
        pii_warnings: Sequence[PiiWarning],
    ) -> MeetingORM:
        if len(chunks) != len(embeddings):
            raise ValueError("Chunk count and embedding count must match.")

        meeting_id = str(uuid.uuid4())
        meeting_orm = MeetingORM(
            id=meeting_id,
            short_code=next_short_code(db),
            title=title,
            meeting_date=meeting_date,
            source_type=source_type,
            filename=filename,
            content_sha256=parsed.content_sha256,
            duration_sec=parsed.duration_sec,
            speakers=list(parsed.speakers),
            summary=artifacts.summary,
            topics=list(artifacts.topics),
            pii_warnings=[w.model_dump() for w in pii_warnings],
            created_at=datetime.now(UTC),
        )
        db.add(meeting_orm)

        for utt in parsed.utterances:
            db.add(
                UtteranceORM(
                    id=str(uuid.uuid4()),
                    meeting_id=meeting_id,
                    turn_index=utt.turn_index,
                    speaker=utt.speaker,
                    start_sec=utt.start_sec,
                    end_sec=utt.end_sec,
                    timestamp_label=utt.timestamp_label,
                    text=utt.text,
                )
            )

        for chunk, emb in zip(chunks, embeddings, strict=True):
            db.add(
                TranscriptChunkORM(
                    id=str(uuid.uuid4()),
                    meeting_id=meeting_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    embedded_text=chunk.embedded_text,
                    content_sha256=chunk.content_sha256,
                    speakers=list(chunk.speakers),
                    start_sec=chunk.start_sec,
                    end_sec=chunk.end_sec,
                    timestamp_label=chunk.timestamp_label,
                    utterance_start_idx=chunk.utterance_start_idx,
                    utterance_end_idx=chunk.utterance_end_idx,
                    token_count=chunk.token_count,
                    embedding=[float(x) for x in emb],
                )
            )

        for dec in artifacts.decisions:
            db.add(
                DecisionORM(
                    id=str(uuid.uuid4()),
                    meeting_id=meeting_id,
                    title=dec.title,
                    decision=dec.decision,
                    rationale=dec.rationale,
                    status=dec.status,
                    owner=dec.owner,
                    timestamp_label=dec.timestamp_label,
                    start_sec=dec.start_sec,
                    verbatim_quote=dec.verbatim_quote,
                )
            )

        for item in artifacts.action_items:
            db.add(
                ActionItemORM(
                    id=str(uuid.uuid4()),
                    meeting_id=meeting_id,
                    task=item.task,
                    owner=item.owner,
                    due_date=item.due_date,
                    priority=item.priority,
                    status=item.status,
                    timestamp_label=item.timestamp_label,
                    start_sec=item.start_sec,
                    verbatim_quote=item.verbatim_quote,
                )
            )

        for risk in artifacts.open_risks:
            db.add(
                OpenRiskORM(
                    id=str(uuid.uuid4()),
                    meeting_id=meeting_id,
                    description=risk.description,
                    severity=risk.severity,
                    raised_by=risk.raised_by,
                    timestamp_label=risk.timestamp_label,
                    start_sec=risk.start_sec,
                )
            )

        db.commit()
        loaded = self.get_by_id(db, meeting_id)
        assert loaded is not None
        return loaded
