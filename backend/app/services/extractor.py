"""Ingest-time structured extraction of summary, decisions, action items, and open risks."""

from app.core.logging import get_logger
from app.domain.models import MeetingArtifacts, ParsedTranscript
from app.domain.protocols import LLMProvider

logger = get_logger(__name__)

_EXTRACTION_SYSTEM_PROMPT = (
    "You are an expert clinical and engineering meeting analyst. "
    "Extract a concise executive summary, key topics, decisions (distinguishing ratified "
    "decisions from rejected_proposal or superseded ones), concrete action items (with owner, "
    "due_date, priority, timestamp_label), and open risks from the transcript."
)


async def extract_meeting_artifacts(
    *,
    llm: LLMProvider,
    title: str,
    meeting_date: str,
    parsed: ParsedTranscript,
) -> MeetingArtifacts:
    """Extract Pydantic-validated MeetingArtifacts once on ingest, with safe fallback."""
    transcript_lines = "\n".join(
        f"[{u.timestamp_label}] {u.speaker}: {u.text}" for u in parsed.utterances
    )
    user_prompt = (
        f"Meeting Title: {title}\n"
        f"Meeting Date: {meeting_date}\n"
        f"Speakers: {', '.join(parsed.speakers)}\n\n"
        f"Transcript:\n{transcript_lines}"
    )

    try:
        return await llm.generate_json(
            system_prompt=_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=MeetingArtifacts,
        )
    except Exception as exc:
        logger.warning(
            "artifact_extraction_fallback",
            extra={"fields": {"error": str(exc), "utterance_count": len(parsed.utterances)}},
        )
        return MeetingArtifacts(
            summary=(
                f"Meeting '{title}' ({meeting_date}) with {', '.join(parsed.speakers)} "
                f"spanning {len(parsed.utterances)} speaker turns."
            ),
            topics=[],
            decisions=[],
            action_items=[],
            open_risks=[],
        )
