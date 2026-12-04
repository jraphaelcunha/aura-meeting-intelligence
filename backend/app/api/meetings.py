"""Meetings CRUD, text/audio ingestion, and Markdown/JSON export endpoints."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import (
    get_db,
    get_embedding_provider,
    get_llm_provider,
    get_transcription_provider,
)
from app.core.security import sanitize_error_message
from app.domain.models import (
    MeetingCreateRequest,
    MeetingDetail,
    MeetingListItem,
    TranscriptValidationError,
)
from app.domain.protocols import EmbeddingProvider, LLMProvider, TranscriptionProvider
from app.rag.indexer import MeetingIndexer, to_meeting_detail, to_meeting_list_item
from app.services.ingestion import ingest_audio_transcript, ingest_text_transcript

router = APIRouter(prefix="/api/meetings", tags=["meetings"])

_ALLOWED_TEXT_EXTS = (".txt", ".md", ".vtt", ".srt")
_ALLOWED_AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".webm", ".ogg", ".mp4")
_MAX_AUDIO_BYTES = 25 * 1024 * 1024


@router.get("", response_model=list[MeetingListItem])
def list_meetings(db: Annotated[Session, Depends(get_db)]) -> list[MeetingListItem]:
    indexer = MeetingIndexer()
    return [to_meeting_list_item(row) for row in indexer.list_meetings(db)]


@router.get("/{meeting_id}", response_model=MeetingDetail)
def get_meeting(meeting_id: str, db: Annotated[Session, Depends(get_db)]) -> MeetingDetail:
    indexer = MeetingIndexer()
    row = indexer.get_by_id(db, meeting_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found.")
    return to_meeting_detail(row)


@router.post("", response_model=MeetingDetail)
async def create_meeting(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> JSONResponse:
    content_type = (request.headers.get("content-type") or "").lower()
    title: str | None = None
    meeting_date: str | None = None
    filename: str | None = None
    raw_transcript = ""

    if "multipart/form-data" in content_type:
        form = await request.form()
        title = str(form.get("title") or "").strip() or None
        meeting_date = str(form.get("meeting_date") or "").strip() or None
        upload = form.get("file")
        if upload is not None and hasattr(upload, "read"):
            filename = getattr(upload, "filename", None) or "transcript.txt"
            if not filename.lower().endswith(_ALLOWED_TEXT_EXTS):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Unsupported transcript file extension. Allowed: {_ALLOWED_TEXT_EXTS}",
                )
            raw_bytes = await upload.read()
            try:
                raw_transcript = raw_bytes.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Uploaded transcript must be UTF-8 encoded text.",
                ) from exc
        else:
            raw_transcript = str(form.get("raw_transcript") or "")
    else:
        try:
            body = await request.json()
            payload = MeetingCreateRequest.model_validate(body)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid meeting payload: {sanitize_error_message(str(exc))}",
            ) from exc
        title = payload.title
        meeting_date = payload.meeting_date
        raw_transcript = payload.raw_transcript

    try:
        detail = await ingest_text_transcript(
            db,
            raw_text=raw_transcript,
            title=title,
            meeting_date=meeting_date,
            filename=filename,
            source_type="text",
            embedder=embedder,
            llm=llm,
        )
    except TranscriptValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    code = status.HTTP_200_OK if detail.deduplicated else status.HTTP_201_CREATED
    return JSONResponse(status_code=code, content=detail.model_dump(mode="json"))


@router.post("/transcribe", response_model=MeetingDetail)
async def transcribe_and_ingest_audio(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    stt: Annotated[TranscriptionProvider, Depends(get_transcription_provider)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> JSONResponse:
    form = await request.form()
    upload = form.get("audio_file") or form.get("file")
    if upload is None or not hasattr(upload, "read"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Missing multipart 'audio_file' upload.",
        )

    filename = getattr(upload, "filename", None) or "recording.webm"
    if not filename.lower().endswith(_ALLOWED_AUDIO_EXTS):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported audio format. Allowed: {_ALLOWED_AUDIO_EXTS}",
        )

    audio_bytes = await upload.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded audio file is empty.",
        )
    if len(audio_bytes) > _MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Audio file exceeds the 25 MB limit.",
        )

    title = str(form.get("title") or "").strip() or None
    meeting_date = str(form.get("meeting_date") or "").strip() or None
    audio_mime = getattr(upload, "content_type", None) or "audio/webm"

    try:
        detail = await ingest_audio_transcript(
            db,
            audio_bytes=audio_bytes,
            filename=filename,
            content_type=audio_mime,
            title=title,
            meeting_date=meeting_date,
            stt=stt,
            embedder=embedder,
            llm=llm,
        )
    except TranscriptValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=sanitize_error_message(str(exc)),
        ) from exc

    code = status.HTTP_200_OK if detail.deduplicated else status.HTTP_201_CREATED
    return JSONResponse(status_code=code, content=detail.model_dump(mode="json"))


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meeting(meeting_id: str, db: Annotated[Session, Depends(get_db)]) -> Response:
    indexer = MeetingIndexer()
    row = indexer.get_by_id(db, meeting_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found.")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{meeting_id}/export")
def export_meeting_artifacts(
    meeting_id: str,
    db: Annotated[Session, Depends(get_db)],
    format: Annotated[str, Query(pattern="^(md|json)$")] = "md",
) -> Response:
    indexer = MeetingIndexer()
    if meeting_id == "all":
        rows = indexer.list_meetings(db)
        details = [to_meeting_detail(indexer.get_by_id(db, r.id) or r) for r in rows]
        slug = "all_meetings"
    else:
        row = indexer.get_by_id(db, meeting_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found.")
        details = [to_meeting_detail(row)]
        slug = row.short_code.lower()

    if format == "json":
        payload = [
            {
                "short_code": d.short_code,
                "title": d.title,
                "meeting_date": d.meeting_date,
                "summary": d.summary,
                "decisions": [item.model_dump() for item in d.decisions],
                "action_items": [item.model_dump() for item in d.action_items],
                "open_risks": [item.model_dump() for item in d.open_risks],
            }
            for d in details
        ]
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{slug}_artifacts.json"'},
        )

    lines: list[str] = ["# Aura Meeting Intelligence — Decisions & Action Items", ""]
    for d in details:
        lines.extend([f"## {d.short_code}: {d.title} ({d.meeting_date})", "", d.summary, ""])
        lines.append("### Decisions")
        if d.decisions:
            for dec in d.decisions:
                lines.append(
                    f"- **[{dec.status}]** {dec.decision} "
                    f"(`{d.short_code} @ {dec.timestamp_label}`)"
                )
        else:
            lines.append("- None recorded.")
        lines.append("")
        lines.append("### Action Items")
        if d.action_items:
            for act in d.action_items:
                due = f" — Due: {act.due_date}" if act.due_date else ""
                lines.append(
                    f"- **{act.owner}** ({act.priority}){due}: {act.task} "
                    f"(`{d.short_code} @ {act.timestamp_label}`)"
                )
        else:
            lines.append("- None recorded.")
        lines.append("")
        lines.append("### Open Risks")
        if d.open_risks:
            for risk in d.open_risks:
                lines.append(
                    f"- **[{risk.severity}]** {risk.description} "
                    f"(`{d.short_code} @ {risk.timestamp_label}`)"
                )
        else:
            lines.append("- None recorded.")
        lines.append("")

    return Response(
        content="\n".join(lines),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{slug}_artifacts.md"'},
    )
