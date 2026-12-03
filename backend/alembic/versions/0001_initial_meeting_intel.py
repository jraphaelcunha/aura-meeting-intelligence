"""Initial meeting intelligence schema with pgvector HNSW and TSVECTOR GIN.

Revision ID: 0001_initial_meeting_intel
Revises:
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_meeting_intel"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = postgresql.JSONB().with_variant(sa.JSON(), "sqlite")
TSV_TYPE = postgresql.TSVECTOR().with_variant(sa.Text(), "sqlite")
VECTOR_TYPE = Vector(768).with_variant(sa.JSON(), "sqlite")


def _is_postgres() -> bool:
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    if _is_postgres():
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "meetings",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("short_code", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("meeting_date", sa.String(length=32), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False, server_default="text"),
        sa.Column("filename", sa.String(length=255), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("duration_sec", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("speakers", JSON_TYPE, nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("topics", JSON_TYPE, nullable=False),
        sa.Column("pii_warnings", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("content_sha256", name="uq_meetings_sha256"),
    )
    op.create_index("ix_meetings_date", "meetings", ["meeting_date"])

    op.create_table(
        "utterances",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "meeting_id",
            sa.String(length=36),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(length=120), nullable=False),
        sa.Column("start_sec", sa.Integer(), nullable=False),
        sa.Column("end_sec", sa.Integer(), nullable=False),
        sa.Column("timestamp_label", sa.String(length=16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
    )
    op.create_index("ix_utterances_meeting_turn", "utterances", ["meeting_id", "turn_index"])

    op.create_table(
        "transcript_chunks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "meeting_id",
            sa.String(length=36),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedded_text", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("speakers", JSON_TYPE, nullable=False),
        sa.Column("start_sec", sa.Integer(), nullable=False),
        sa.Column("end_sec", sa.Integer(), nullable=False),
        sa.Column("timestamp_label", sa.String(length=32), nullable=False),
        sa.Column("utterance_start_idx", sa.Integer(), nullable=False),
        sa.Column("utterance_end_idx", sa.Integer(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("tsv", TSV_TYPE, nullable=True),
        sa.Column("embedding", VECTOR_TYPE, nullable=True),
    )
    op.create_index("ix_chunks_meeting", "transcript_chunks", ["meeting_id"])

    if _is_postgres():
        op.execute("CREATE INDEX ix_chunks_tsv_gin ON transcript_chunks USING GIN (tsv)")
        op.execute(
            "CREATE INDEX ix_chunks_embedding_hnsw ON transcript_chunks "
            "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
        )
        op.execute(
            """
            CREATE OR REPLACE FUNCTION sync_transcript_chunks_tsv() RETURNS trigger AS $$
            BEGIN
                NEW.tsv := to_tsvector('english', coalesce(NEW.embedded_text, ''));
                RETURN NEW;
            END
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_transcript_chunks_tsv
            BEFORE INSERT OR UPDATE OF embedded_text ON transcript_chunks
            FOR EACH ROW EXECUTE FUNCTION sync_transcript_chunks_tsv();
            """
        )

    op.create_table(
        "decisions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "meeting_id",
            sa.String(length=36),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ratified"),
        sa.Column("owner", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("timestamp_label", sa.String(length=16), nullable=False, server_default="00:00"),
        sa.Column("start_sec", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("verbatim_quote", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_decisions_meeting", "decisions", ["meeting_id"])

    op.create_table(
        "action_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "meeting_id",
            sa.String(length=36),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("task", sa.Text(), nullable=False),
        sa.Column("owner", sa.String(length=120), nullable=False),
        sa.Column("due_date", sa.String(length=64), nullable=True),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column("timestamp_label", sa.String(length=16), nullable=False, server_default="00:00"),
        sa.Column("start_sec", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("verbatim_quote", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_actions_meeting", "action_items", ["meeting_id"])
    op.create_index("ix_actions_owner", "action_items", ["owner"])

    op.create_table(
        "open_risks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "meeting_id",
            sa.String(length=36),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="medium"),
        sa.Column("raised_by", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("timestamp_label", sa.String(length=16), nullable=False, server_default="00:00"),
        sa.Column("start_sec", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_risks_meeting", "open_risks", ["meeting_id"])

    op.create_table(
        "query_traces",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("query_mode", sa.String(length=32), nullable=False),
        sa.Column("meeting_scope", sa.String(length=64), nullable=False),
        sa.Column("speaker_filter", sa.String(length=120), nullable=True),
        sa.Column("retrieval_ms", sa.Float(), nullable=False),
        sa.Column("llm_ttft_ms", sa.Float(), nullable=False),
        sa.Column("llm_ms", sa.Float(), nullable=False),
        sa.Column("total_ms", sa.Float(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("retrieved_count", sa.Integer(), nullable=False),
        sa.Column("groundedness_status", sa.String(length=32), nullable=False),
        sa.Column("refusal_triggered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_traces_created", "query_traces", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_traces_created", table_name="query_traces")
    op.drop_table("query_traces")
    op.drop_index("ix_risks_meeting", table_name="open_risks")
    op.drop_table("open_risks")
    op.drop_index("ix_actions_owner", table_name="action_items")
    op.drop_index("ix_actions_meeting", table_name="action_items")
    op.drop_table("action_items")
    op.drop_index("ix_decisions_meeting", table_name="decisions")
    op.drop_table("decisions")

    if _is_postgres():
        op.execute("DROP TRIGGER IF EXISTS trg_transcript_chunks_tsv ON transcript_chunks")
        op.execute("DROP FUNCTION IF EXISTS sync_transcript_chunks_tsv()")
        op.execute("DROP INDEX IF EXISTS ix_chunks_embedding_hnsw")
        op.execute("DROP INDEX IF EXISTS ix_chunks_tsv_gin")

    op.drop_index("ix_chunks_meeting", table_name="transcript_chunks")
    op.drop_table("transcript_chunks")
    op.drop_index("ix_utterances_meeting_turn", table_name="utterances")
    op.drop_table("utterances")
    op.drop_index("ix_meetings_date", table_name="meetings")
    op.drop_table("meetings")
