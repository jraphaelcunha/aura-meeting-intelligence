"""Conversational Q&A streaming service with hybrid RAG, guardrails, and telemetry."""

import time
from collections.abc import AsyncIterator, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.logging import get_logger, request_id_var
from app.core.security import sanitize_error_message
from app.db.models import MeetingORM
from app.domain.models import (
    ChatDonePayload,
    ChatMetaPayload,
    ChatRequest,
    ExecutionTrace,
    RetrievedChunk,
    Utterance,
)
from app.domain.protocols import EmbeddingProvider, LLMProvider
from app.rag.retriever import HybridRetriever
from app.services.guardrails import (
    build_grounded_prompts,
    build_initial_citations,
    classify_query_mode,
    determine_groundedness,
    passes_relevance_gate,
    verify_citations,
)
from app.services.telemetry import persist_query_trace

logger = get_logger(__name__)


def _verified_artifact_speaker(
    utts: Sequence[Utterance],
    timestamp_label: str,
    verbatim_quote: str = "",
) -> str | None:
    """Return the exact transcript speaker if attribution at timestamp_label is unambiguous."""
    ts = timestamp_label.strip()
    if not ts:
        return None
    matches = [u for u in utts if u.timestamp_label.strip() == ts]
    if len(matches) != 1:
        return None
    utt = matches[0]
    quote = verbatim_quote.strip()
    if quote and quote.lower() not in utt.text.lower():
        return None
    return utt.speaker


def _load_utterances_and_artifacts(
    db: Session,
    meeting_ids: Sequence[str],
    *,
    load_artifacts: bool,
    scoped_meeting_id: str | None = None,
    speaker_filter: str | None = None,
) -> tuple[dict[str, list[Utterance]], str]:
    """Load utterance maps for neighbor expansion + strictly scoped structured artifact summary."""
    options = [selectinload(MeetingORM.utterances)]
    if load_artifacts:
        options.extend(
            [
                selectinload(MeetingORM.decisions),
                selectinload(MeetingORM.action_items),
                selectinload(MeetingORM.open_risks),
            ]
        )
    stmt = (
        select(MeetingORM)
        .options(*options)
        .order_by(MeetingORM.meeting_date.asc())
    )
    if scoped_meeting_id is not None:
        stmt = stmt.where(MeetingORM.id == scoped_meeting_id)
    elif not load_artifacts and meeting_ids:
        stmt = stmt.where(MeetingORM.id.in_(list(meeting_ids)))

    meetings = list(db.scalars(stmt).all())
    utterances_by_meeting: dict[str, list[Utterance]] = {}
    artifact_lines: list[str] = []
    speaker_norm = speaker_filter.strip().lower() if speaker_filter else None

    for m in meetings:
        utts = [
            Utterance(
                turn_index=u.turn_index,
                speaker=u.speaker,
                start_sec=u.start_sec,
                end_sec=u.end_sec,
                timestamp_label=u.timestamp_label,
                text=u.text,
            )
            for u in sorted(m.utterances, key=lambda x: x.turn_index)
        ]
        utterances_by_meeting[m.id] = utts

        if load_artifacts:
            for d in m.decisions:
                if speaker_norm is not None:
                    verified_speaker = _verified_artifact_speaker(
                        utts, d.timestamp_label, d.verbatim_quote
                    )
                    if (
                        verified_speaker is None
                        or verified_speaker.strip().lower() != speaker_norm
                    ):
                        continue
                    cite_speaker = verified_speaker
                else:
                    cite_speaker = d.owner or (m.speakers[0] if m.speakers else "Unknown")
                artifact_lines.append(
                    f"Decision ({d.status}): {d.decision} "
                    f"[{m.short_code} @ {d.timestamp_label} | {cite_speaker}]"
                )
            for a in m.action_items:
                due = f" (due {a.due_date})" if a.due_date else ""
                if speaker_norm is not None:
                    verified_speaker = _verified_artifact_speaker(
                        utts, a.timestamp_label, a.verbatim_quote
                    )
                    if (
                        verified_speaker is None
                        or verified_speaker.strip().lower() != speaker_norm
                    ):
                        continue
                    cite_speaker = verified_speaker
                else:
                    cite_speaker = a.owner
                artifact_lines.append(
                    f"Action Item: {a.owner} — {a.task}{due} "
                    f"[{m.short_code} @ {a.timestamp_label} | {cite_speaker}]"
                )
            for r in m.open_risks:
                if speaker_norm is not None:
                    verified_speaker = _verified_artifact_speaker(utts, r.timestamp_label)
                    if (
                        verified_speaker is None
                        or verified_speaker.strip().lower() != speaker_norm
                    ):
                        continue
                    cite_speaker = verified_speaker
                else:
                    cite_speaker = r.raised_by or (m.speakers[0] if m.speakers else "Unknown")
                artifact_lines.append(
                    f"Risk ({r.severity}): {r.description} "
                    f"[{m.short_code} @ {r.timestamp_label} | {cite_speaker}]"
                )

    return utterances_by_meeting, "\n".join(artifact_lines)


def _filter_chunks_for_speaker(
    chunks: Sequence[RetrievedChunk],
    utterances_by_meeting: dict[str, list[Utterance]],
    speaker: str,
) -> list[RetrievedChunk]:
    """Restrict retrieved chunk excerpts and metadata strictly to the filtered speaker's turns."""
    speaker_norm = speaker.strip().lower()
    filtered: list[RetrievedChunk] = []
    for chunk in chunks:
        utts = utterances_by_meeting.get(chunk.meeting_id, [])
        speaker_utts = [
            u
            for u in utts
            if chunk.utterance_start_idx <= u.turn_index <= chunk.utterance_end_idx
            and u.speaker.strip().lower() == speaker_norm
        ]
        if not speaker_utts:
            continue
        lines = [f"[{u.timestamp_label}] {u.speaker}: {u.text}" for u in speaker_utts]
        filtered.append(
            chunk.model_copy(
                update={
                    "speakers": [speaker_utts[0].speaker],
                    "timestamp_label": speaker_utts[0].timestamp_label,
                    "start_sec": speaker_utts[0].start_sec,
                    "end_sec": speaker_utts[-1].end_sec,
                    "utterance_start_idx": speaker_utts[0].turn_index,
                    "utterance_end_idx": speaker_utts[-1].turn_index,
                    "excerpt": "\n".join(lines),
                }
            )
        )
    return filtered


def _expand_neighbor_context(
    chunks: Sequence[RetrievedChunk],
    utterances_by_meeting: dict[str, list[Utterance]],
    *,
    speaker: str | None = None,
) -> dict[str, str]:
    """Expand each retrieved chunk by +-1 adjacent turn unless restricted to a single speaker."""
    speaker_norm = speaker.strip().lower() if speaker else None
    expanded: dict[str, str] = {}
    for chunk in chunks:
        utts = utterances_by_meeting.get(chunk.meeting_id, [])
        if not utts:
            expanded[chunk.chunk_id] = chunk.excerpt
            continue
        if speaker_norm is not None:
            lines = [
                f"[{u.timestamp_label}] {u.speaker}: {u.text}"
                for u in utts
                if chunk.utterance_start_idx <= u.turn_index <= chunk.utterance_end_idx
                and u.speaker.strip().lower() == speaker_norm
            ]
        else:
            lo = max(0, chunk.utterance_start_idx - 1)
            hi = min(len(utts) - 1, chunk.utterance_end_idx + 1)
            lines = [
                f"[{u.timestamp_label}] {u.speaker}: {u.text}"
                for u in utts
                if lo <= u.turn_index <= hi
            ]
        expanded[chunk.chunk_id] = "\n".join(lines) if lines else chunk.excerpt
    return expanded


async def stream_chat_events(
    db: Session,
    *,
    request: ChatRequest,
    settings: Settings,
    embedder: EmbeddingProvider,
    llm: LLMProvider,
    retriever: HybridRetriever | None = None,
) -> AsyncIterator[tuple[str, dict[str, object]]]:
    """Run RAG pipeline + guardrails and yield SSE `(event, payload)` frames."""
    req_id = request_id_var.get("-")
    t_total_start = time.perf_counter()
    active_retriever = retriever or HybridRetriever()

    query_mode = classify_query_mode(request.query, request.meeting_id)
    scope_label = request.meeting_id or "all"
    speaker_filter = (
        request.speaker.strip() if request.speaker and request.speaker.strip() else None
    )

    try:
        t_ret_start = time.perf_counter()
        query_vec = await embedder.embed_query(request.query)
        chunks = active_retriever.search(
            db,
            query=request.query,
            query_embedding=query_vec,
            meeting_id=request.meeting_id,
            speaker=speaker_filter,
            top_k=6,
            rrf_k=settings.rrf_k,
        )
        retrieval_ms = round((time.perf_counter() - t_ret_start) * 1000, 2)

        relevant = passes_relevance_gate(
            chunks,
            min_cosine=settings.rag_min_cosine_score,
            min_rrf=settings.rag_min_rrf_score,
        )

        utterances_by_meeting: dict[str, list[Utterance]] = {}
        structured_context = ""
        if relevant:
            meeting_ids = list({c.meeting_id for c in chunks})
            utterances_by_meeting, structured_context = _load_utterances_and_artifacts(
                db,
                meeting_ids,
                load_artifacts=(query_mode == "structured_aggregation"),
                scoped_meeting_id=request.meeting_id,
                speaker_filter=speaker_filter,
            )
            if speaker_filter is not None:
                chunks = _filter_chunks_for_speaker(
                    chunks, utterances_by_meeting, speaker_filter
                )
                if not chunks:
                    relevant = False

        if not relevant:
            abstention_msg = (
                "Not discussed in the provided meeting transcripts. "
                "The retrieved excerpts did not meet the grounding confidence threshold."
            )
            total_ms = round((time.perf_counter() - t_total_start) * 1000, 2)
            trace = ExecutionTrace(
                request_id=req_id,
                query_mode=query_mode,
                retrieval_ms=retrieval_ms,
                llm_ttft_ms=0.0,
                llm_ms=0.0,
                total_ms=total_ms,
                prompt_tokens=0,
                completion_tokens=0,
                estimated_cost_usd=0.0,
                refusal_triggered=True,
            )
            meta = ChatMetaPayload(
                request_id=req_id,
                query_mode=query_mode,
                groundedness="not_discussed",
                citations=[],
                retrieved_chunks=chunks,
            )
            yield "meta", meta.model_dump()
            yield "token", {"delta": abstention_msg}
            done = ChatDonePayload(
                answer=abstention_msg,
                groundedness="not_discussed",
                verified_citations=[],
                unverified_citations_stripped=0,
                trace=trace,
            )
            persist_query_trace(
                db,
                trace=trace,
                meeting_scope=scope_label,
                speaker_filter=request.speaker,
                retrieved_count=len(chunks),
                groundedness_status="not_discussed",
            )
            logger.info(
                "chat_abstained",
                extra={
                    "fields": {
                        "query_mode": query_mode,
                        "scope": scope_label,
                        "retrieval_ms": retrieval_ms,
                        "total_ms": total_ms,
                        "retrieved_count": len(chunks),
                        "refusal_triggered": True,
                    }
                },
            )
            yield "done", done.model_dump()
            return

        neighbor_excerpts = _expand_neighbor_context(
            chunks, utterances_by_meeting, speaker=speaker_filter
        )
        candidate_citations = build_initial_citations(
            chunks, utterances_by_meeting, speaker=speaker_filter
        )

        meta = ChatMetaPayload(
            request_id=req_id,
            query_mode=query_mode,
            groundedness="grounded",
            citations=candidate_citations,
            retrieved_chunks=chunks,
        )
        yield "meta", meta.model_dump()

        # Omit client-supplied history on filtered queries until server-side provenance exists.
        is_filtered_query = request.meeting_id is not None or speaker_filter is not None
        effective_history = [] if is_filtered_query else request.history

        system_prompt, user_prompt = build_grounded_prompts(
            query=request.query,
            chunks=chunks,
            neighbor_excerpts=neighbor_excerpts,
            structured_context=structured_context,
            history=effective_history,
        )

        t_llm_start = time.perf_counter()
        ttft_ms = 0.0
        parts: list[str] = []
        async for delta in llm.stream_answer(system_prompt, user_prompt):
            if not parts:
                ttft_ms = round((time.perf_counter() - t_llm_start) * 1000, 2)
            parts.append(delta)
            yield "token", {"delta": delta}

        llm_ms = round((time.perf_counter() - t_llm_start) * 1000, 2)
        total_ms = round((time.perf_counter() - t_total_start) * 1000, 2)
        raw_answer = "".join(parts).strip()
        usage = llm.last_usage()

        cleaned_answer, verified_citations, stripped_count = verify_citations(
            raw_answer, chunks, utterances_by_meeting, speaker=speaker_filter
        )
        refusal_triggered = (
            "not discussed in the provided meeting transcripts" in cleaned_answer.lower()
        )
        groundedness = determine_groundedness(
            refusal_triggered=refusal_triggered,
            verified_citations=verified_citations,
            stripped_count=stripped_count,
        )

        trace = ExecutionTrace(
            request_id=req_id,
            query_mode=query_mode,
            retrieval_ms=retrieval_ms,
            llm_ttft_ms=ttft_ms,
            llm_ms=llm_ms,
            total_ms=total_ms,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            estimated_cost_usd=usage.estimated_cost_usd,
            refusal_triggered=refusal_triggered,
        )
        done = ChatDonePayload(
            answer=cleaned_answer,
            groundedness=groundedness,
            verified_citations=verified_citations,
            unverified_citations_stripped=stripped_count,
            trace=trace,
        )
        persist_query_trace(
            db,
            trace=trace,
            meeting_scope=scope_label,
            speaker_filter=request.speaker,
            retrieved_count=len(chunks),
            groundedness_status=groundedness,
        )
        logger.info(
            "chat_completed",
            extra={
                "fields": {
                    "query_mode": query_mode,
                    "scope": scope_label,
                    "retrieval_ms": retrieval_ms,
                    "llm_ttft_ms": ttft_ms,
                    "llm_ms": llm_ms,
                    "total_ms": total_ms,
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "estimated_cost_usd": usage.estimated_cost_usd,
                    "groundedness": groundedness,
                    "refusal_triggered": refusal_triggered,
                }
            },
        )
        yield "done", done.model_dump()
    except Exception as exc:
        safe_msg = sanitize_error_message(str(exc)) or "Chat pipeline error."
        logger.error("chat_failed", extra={"fields": {"error": safe_msg}})
        yield "error", {"message": safe_msg}
