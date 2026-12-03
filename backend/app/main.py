"""FastAPI application entrypoint with CORS, X-Request-ID middleware, and startup seed."""

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.adapters.factory import (
    build_embedding_provider,
    build_llm_provider,
)
from app.api.chat import router as chat_router
from app.api.health import router as health_router
from app.api.meetings import router as meetings_router
from app.api.metrics import router as metrics_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger, request_id_var
from app.db.session import create_db_engine, create_session_factory, init_sqlite_schema
from app.domain.models import TranscriptValidationError
from app.domain.protocols import EmbeddingProvider, LLMProvider, TranscriptionProvider
from app.services.seed import seed_demo_meetings_if_empty

logger = get_logger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    llm_provider: LLMProvider | None = None,
    embedding_provider: EmbeddingProvider | None = None,
    transcription_provider: TranscriptionProvider | None = None,
) -> FastAPI:
    """Create configured FastAPI app instance with optional provider overrides for tests."""
    active_settings = settings or get_settings()
    configure_logging(active_settings.log_level)

    engine = create_db_engine(active_settings.database_url)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if active_settings.database_url.startswith("sqlite"):
            init_sqlite_schema(engine)

        if active_settings.seed_demo_data:
            active_embedder = (
                getattr(app.state, "embedding_provider", None)
                or build_embedding_provider(active_settings)
            )
            active_llm = (
                getattr(app.state, "llm_provider", None)
                or build_llm_provider(active_settings)
            )
            db = session_factory()
            try:
                await seed_demo_meetings_if_empty(
                    db,
                    embedder=active_embedder,
                    llm=active_llm,
                )
            except Exception as exc:
                logger.warning("startup_seed_skipped", extra={"fields": {"error": str(exc)}})
            finally:
                db.close()
        yield
        engine.dispose()

    app = FastAPI(
        title="Aura Meeting Intelligence API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = active_settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.llm_provider = llm_provider
    app.state.embedding_provider = embedding_provider
    app.state.transcription_provider = transcription_provider

    app.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def correlation_id_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_var.reset(token)

    @app.exception_handler(TranscriptValidationError)
    async def transcript_validation_handler(
        _request: Request, exc: TranscriptValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": str(exc)},
        )

    app.include_router(health_router)
    app.include_router(meetings_router)
    app.include_router(chat_router)
    app.include_router(metrics_router)

    return app


app = create_app()
