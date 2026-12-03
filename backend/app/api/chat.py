"""SSE streaming conversational Q&A endpoint."""

import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import (
    get_app_settings,
    get_db,
    get_embedding_provider,
    get_llm_provider,
)
from app.core.config import Settings
from app.domain.models import ChatRequest
from app.domain.protocols import EmbeddingProvider, LLMProvider
from app.services.qa_service import stream_chat_events

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat")
async def chat_stream(
    payload: ChatRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> StreamingResponse:
    async def _event_generator() -> AsyncIterator[str]:
        async for event_name, data in stream_chat_events(
            db,
            request=payload,
            settings=settings,
            embedder=embedder,
            llm=llm,
        ):
            encoded = json.dumps(data, ensure_ascii=False)
            yield f"event: {event_name}\ndata: {encoded}\n\n"

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
