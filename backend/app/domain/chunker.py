"""Pure speaker-turn-aware transcript chunking preserving timestamps and Q->A continuity."""

from collections.abc import Sequence

from app.domain.models import TranscriptChunk, Utterance
from app.domain.parser import compute_sha256_text, format_timestamp


def estimate_tokens(text: str) -> int:
    """Estimate token count with a deterministic whitespace multiplier (zero network/weights)."""
    words = text.split()
    if not words:
        return 0
    return max(1, int(round(len(words) * 1.33)))


def _format_utterance_line(utterance: Utterance) -> str:
    return f"[{utterance.timestamp_label}] {utterance.speaker}: {utterance.text}"


def chunk_utterances(
    utterances: Sequence[Utterance],
    *,
    meeting_title: str,
    meeting_date: str,
    target_tokens: int = 380,
    max_tokens: int = 450,
    overlap_utterances: int = 2,
) -> list[TranscriptChunk]:
    """Group contiguous speaker turns into bounded windows without splitting mid-utterance."""
    if not utterances:
        raise ValueError("Cannot chunk an empty utterance sequence.")
    if target_tokens <= 0 or max_tokens < target_tokens:
        raise ValueError("max_tokens must be >= target_tokens > 0.")
    if overlap_utterances < 0:
        raise ValueError("overlap_utterances must be >= 0.")

    chunks: list[TranscriptChunk] = []
    total = len(utterances)
    start_idx = 0

    while start_idx < total:
        selected: list[Utterance] = []
        running_tokens = 0
        end_idx = start_idx

        while end_idx < total:
            candidate = utterances[end_idx]
            candidate_tokens = estimate_tokens(_format_utterance_line(candidate))

            if selected and (
                running_tokens >= target_tokens or running_tokens + candidate_tokens > max_tokens
            ):
                break

            selected.append(candidate)
            running_tokens += candidate_tokens
            end_idx += 1

            if running_tokens >= max_tokens:
                break

        content = "\n".join(_format_utterance_line(u) for u in selected)
        speakers = list(dict.fromkeys(u.speaker for u in selected))
        start_sec = selected[0].start_sec
        end_sec = selected[-1].end_sec
        start_label = format_timestamp(start_sec)
        end_label = format_timestamp(end_sec)
        timestamp_range = f"{start_label}-{end_label}"

        header = (
            f"Meeting: {meeting_title} ({meeting_date}) | "
            f"Speakers: {', '.join(speakers)} | {timestamp_range}"
        )
        embedded_text = f"{header}\n{content}"

        chunks.append(
            TranscriptChunk(
                chunk_index=len(chunks),
                content=content,
                embedded_text=embedded_text,
                content_sha256=compute_sha256_text(embedded_text),
                speakers=speakers,
                start_sec=start_sec,
                end_sec=end_sec,
                timestamp_label=timestamp_range,
                utterance_start_idx=selected[0].turn_index,
                utterance_end_idx=selected[-1].turn_index,
                token_count=max(1, running_tokens),
            )
        )

        if end_idx >= total:
            break

        actual_overlap = min(overlap_utterances, len(selected) - 1)
        next_start = end_idx - actual_overlap
        start_idx = max(start_idx + 1, next_start)

    return chunks
