"""Tests for Alembic dual-dialect migrations and prefiltered Hybrid RRF SQL structure."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from alembic.config import Config
from sqlalchemy import inspect

from alembic import command
from app.db.session import create_db_engine
from app.rag.retriever import compile_pg_hybrid_sql, reciprocal_rank_fusion

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_alembic_sqlite_upgrade_downgrade_roundtrip(tmp_path: Path) -> None:
    db_path = tmp_path / "test_mig.sqlite3"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{db_path}")

    command.upgrade(cfg, "head")
    engine = create_db_engine(f"sqlite+pysqlite:///{db_path}")
    tables = set(inspect(engine).get_table_names())
    assert {
        "meetings",
        "utterances",
        "transcript_chunks",
        "decisions",
        "action_items",
        "open_risks",
        "query_traces",
    }.issubset(tables)
    engine.dispose()

    command.downgrade(cfg, "base")
    engine2 = create_db_engine(f"sqlite+pysqlite:///{db_path}")
    assert inspect(engine2).get_table_names() == ["alembic_version"]
    engine2.dispose()

    command.upgrade(cfg, "head")
    engine3 = create_db_engine(f"sqlite+pysqlite:///{db_path}")
    assert "transcript_chunks" in inspect(engine3).get_table_names()
    engine3.dispose()


def test_alembic_postgres_offline_ddl_includes_pgvector_hnsw_gin_trigger() -> None:
    buf = StringIO()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option(
        "sqlalchemy.url",
        "postgresql+psycopg://meeting_intel:meeting_intel_dev@127.0.0.1:5432/meeting_intel",
    )
    with redirect_stdout(buf):
        command.upgrade(cfg, "head", sql=True)

    ddl = buf.getvalue()
    assert "CREATE EXTENSION IF NOT EXISTS vector" in ddl
    assert "USING GIN (tsv)" in ddl
    assert "USING hnsw (embedding vector_cosine_ops)" in ddl
    assert "CREATE TRIGGER trg_transcript_chunks_tsv" in ddl


def test_pg_hybrid_sql_places_prefiltered_cte_before_lexical_and_vector() -> None:
    sql = compile_pg_hybrid_sql(has_meeting_filter=True, has_speaker_filter=True)
    idx_prefilter = sql.index("WITH prefiltered AS")
    idx_lexical = sql.index("lexical AS")
    idx_vector = sql.index("vector AS")
    idx_join = sql.index("FULL OUTER JOIN vector")

    assert idx_prefilter < idx_lexical < idx_vector < idx_join
    assert "c.meeting_id = %(meeting_id)s" in sql
    assert "c.speakers @> CAST(%(speaker_json)s AS jsonb)" in sql
    assert "websearch_to_tsquery('english', %(query)s)" in sql
    assert "p.embedding <=> CAST(%(query_vec)s AS vector)" in sql


def test_reciprocal_rank_fusion_combines_dual_signals_higher_than_single() -> None:
    scores = reciprocal_rank_fusion(
        lexical_ranks={"c1": 1, "c2": 2},
        vector_ranks={"c1": 2, "c3": 1},
        rrf_k=60,
    )
    assert scores["c1"] > scores["c2"]
    assert scores["c1"] > scores["c3"]
