"""SQLAlchemy 2.0 ORM models with dual-dialect PostgreSQL (pgvector) + SQLite parity."""

from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JSONType = JSONB().with_variant(JSON(), "sqlite")
TSVType = TSVECTOR().with_variant(Text(), "sqlite")
VectorType = Vector(768).with_variant(JSON(), "sqlite")


class Base(DeclarativeBase):
    """Declarative base for Aura Meeting Intelligence tables."""


class MeetingORM(Base):
    __tablename__ = "meetings"
    __table_args__ = (
        UniqueConstraint("content_sha256", name="uq_meetings_sha256"),
        Index("ix_meetings_date", "meeting_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    short_code: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    meeting_date: Mapped[str] = mapped_column(String(32), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False, default="text")
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    speakers: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    topics: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    pii_warnings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    utterances: Mapped[list["UtteranceORM"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="UtteranceORM.turn_index",
    )
    chunks: Mapped[list["TranscriptChunkORM"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="TranscriptChunkORM.chunk_index",
    )
    decisions: Mapped[list["DecisionORM"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="DecisionORM.start_sec",
    )
    action_items: Mapped[list["ActionItemORM"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="ActionItemORM.start_sec",
    )
    open_risks: Mapped[list["OpenRiskORM"]] = relationship(
        back_populates="meeting",
        cascade="all, delete-orphan",
        order_by="OpenRiskORM.start_sec",
    )


class UtteranceORM(Base):
    __tablename__ = "utterances"
    __table_args__ = (Index("ix_utterances_meeting_turn", "meeting_id", "turn_index"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(120), nullable=False)
    start_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    end_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_label: Mapped[str] = mapped_column(String(16), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    meeting: Mapped[MeetingORM] = relationship(back_populates="utterances")


class TranscriptChunkORM(Base):
    __tablename__ = "transcript_chunks"
    __table_args__ = (Index("ix_chunks_meeting", "meeting_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedded_text: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    speakers: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    start_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    end_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_label: Mapped[str] = mapped_column(String(32), nullable=False)
    utterance_start_idx: Mapped[int] = mapped_column(Integer, nullable=False)
    utterance_end_idx: Mapped[int] = mapped_column(Integer, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    tsv: Mapped[Any] = mapped_column(TSVType, nullable=True)
    embedding: Mapped[Any] = mapped_column(VectorType, nullable=True)

    meeting: Mapped[MeetingORM] = relationship(back_populates="chunks")


class DecisionORM(Base):
    __tablename__ = "decisions"
    __table_args__ = (Index("ix_decisions_meeting", "meeting_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ratified")
    owner: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    timestamp_label: Mapped[str] = mapped_column(String(16), nullable=False, default="00:00")
    start_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verbatim_quote: Mapped[str] = mapped_column(Text, nullable=False, default="")

    meeting: Mapped[MeetingORM] = relationship(back_populates="decisions")


class ActionItemORM(Base):
    __tablename__ = "action_items"
    __table_args__ = (
        Index("ix_actions_meeting", "meeting_id"),
        Index("ix_actions_owner", "owner"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    task: Mapped[str] = mapped_column(Text, nullable=False)
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    due_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    timestamp_label: Mapped[str] = mapped_column(String(16), nullable=False, default="00:00")
    start_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verbatim_quote: Mapped[str] = mapped_column(Text, nullable=False, default="")

    meeting: Mapped[MeetingORM] = relationship(back_populates="action_items")


class OpenRiskORM(Base):
    __tablename__ = "open_risks"
    __table_args__ = (Index("ix_risks_meeting", "meeting_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    raised_by: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    timestamp_label: Mapped[str] = mapped_column(String(16), nullable=False, default="00:00")
    start_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    meeting: Mapped[MeetingORM] = relationship(back_populates="open_risks")


class QueryTraceORM(Base):
    __tablename__ = "query_traces"
    __table_args__ = (Index("ix_traces_created", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    query_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    meeting_scope: Mapped[str] = mapped_column(String(64), nullable=False)
    speaker_filter: Mapped[str | None] = mapped_column(String(120), nullable=True)
    retrieval_ms: Mapped[float] = mapped_column(Float, nullable=False)
    llm_ttft_ms: Mapped[float] = mapped_column(Float, nullable=False)
    llm_ms: Mapped[float] = mapped_column(Float, nullable=False)
    total_ms: Mapped[float] = mapped_column(Float, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False)
    retrieved_count: Mapped[int] = mapped_column(Integer, nullable=False)
    groundedness_status: Mapped[str] = mapped_column(String(32), nullable=False)
    refusal_triggered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
