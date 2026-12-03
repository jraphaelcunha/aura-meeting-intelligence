"""Database engine factory, session helper, and pgvector readiness probe."""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine supporting PostgreSQL (pgvector) and SQLite tests."""
    is_sqlite = database_url.startswith("sqlite")
    kwargs: dict[str, object] = {"future": True}

    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["connect_args"] = {"connect_timeout": 5}

    engine = create_engine(database_url, **kwargs)  # type: ignore[arg-type]

    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn: object, _record: object) -> None:
            cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def init_sqlite_schema(engine: Engine) -> None:
    """Create tables directly when running on an ephemeral SQLite test database."""
    Base.metadata.create_all(bind=engine)


def verify_database_ready(engine: Engine) -> tuple[bool, bool]:
    """Return (database_ok, pgvector_available) for /readyz probe."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            if engine.dialect.name == "postgresql":
                row = conn.execute(
                    text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                ).fetchone()
                return True, row is not None
            return True, False
    except Exception:
        return False, False


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a configured SQLAlchemy sessionmaker."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a database session ensuring clean close."""
    db = factory()
    try:
        yield db
    finally:
        db.close()
