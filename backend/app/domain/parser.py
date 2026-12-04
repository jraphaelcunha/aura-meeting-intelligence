"""Pure multi-format speaker-labeled transcript parser and validator (zero I/O)."""

import hashlib
import re

from app.domain.models import ParsedTranscript, TranscriptValidationError, Utterance

_TS_CORE = r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?"

_BRACKET_RE = re.compile(
    rf"^\[(?P<ts>{_TS_CORE})\]\s*(?P<speaker>[^:\n]{{1,80}}?)\s*:\s*(?P<text>.+)$"
)
_DASH_RE = re.compile(
    rf"^(?P<ts>{_TS_CORE})\s*[-–—]\s*(?P<speaker>[^:\n]{{1,80}}?)\s*:\s*(?P<text>.+)$"
)
_DASH_HEADER_RE = re.compile(
    rf"^(?P<ts>{_TS_CORE})\s*[-–—]\s*(?P<speaker>[^:\n]{{1,80}})$"
)
_PAREN_RE = re.compile(
    rf"^(?P<speaker>[^(\n]{{1,80}}?)\s*\((?P<ts>{_TS_CORE})\)\s*:\s*(?P<text>.+)$"
)

_VTT_CUE_RE = re.compile(
    rf"^(?P<start>{_TS_CORE})\s*-->\s*(?P<end>{_TS_CORE})(?:\s+.*)?$"
)
_VTT_VOICE_TAG_RE = re.compile(r"^<v(?:\.[^>\s]+)?\s+([^>]+)>(.*)$")
_SPEAKER_PREFIX_RE = re.compile(r"^(?P<speaker>[A-Za-zÀ-ÿ0-9 ._\-']{1,60})\s*:\s*(?P<text>.+)$")
_HEADER_META_RE = re.compile(
    r"^(?:#|meeting\b|title\b|date\b|participants\b|attendees\b|---)",
    re.I,
)


def compute_sha256_text(raw_text: str) -> str:
    """Compute canonical SHA-256 hex digest normalizing line endings and outer whitespace."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def format_timestamp(seconds: int) -> str:
    """Format integer seconds into MM:SS or HH:MM:SS label."""
    safe_sec = max(0, int(seconds))
    hours, rem = divmod(safe_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def parse_timestamp_to_seconds(ts: str) -> int:
    """Parse MM:SS or HH:MM:SS (with optional ms) into integer seconds."""
    cleaned = ts.strip().split(",")[0].split(".")[0]
    parts = cleaned.split(":")
    if len(parts) == 2:
        minutes, secs = int(parts[0]), int(parts[1])
        if minutes < 0 or secs < 0 or secs >= 60:
            raise TranscriptValidationError(f"Invalid timestamp '{ts}'.")
        return minutes * 60 + secs
    if len(parts) == 3:
        hours, minutes, secs = int(parts[0]), int(parts[1]), int(parts[2])
        if hours < 0 or minutes < 0 or minutes >= 60 or secs < 0 or secs >= 60:
            raise TranscriptValidationError(f"Invalid timestamp '{ts}'.")
        return hours * 3600 + minutes * 60 + secs
    raise TranscriptValidationError(f"Unsupported timestamp format '{ts}'.")


def _extract_speaker_and_text(raw_body: str) -> tuple[str, str]:
    """Extract speaker label from VTT/SRT cue body, defaulting safely to Speaker 1."""
    collapsed = " ".join(part.strip() for part in raw_body.splitlines() if part.strip())
    voice_match = _VTT_VOICE_TAG_RE.match(collapsed)
    if voice_match:
        speaker = voice_match.group(1).strip() or "Speaker 1"
        text = re.sub(r"</?v[^>]*>", "", voice_match.group(2)).strip()
        return speaker, text

    cleaned = re.sub(r"</?[^>]+>", "", collapsed).strip()
    prefix_match = _SPEAKER_PREFIX_RE.match(cleaned)
    if prefix_match:
        return prefix_match.group("speaker").strip(), prefix_match.group("text").strip()
    return "Speaker 1", cleaned


def _parse_cue_blocks(lines: list[str], fmt: str) -> list[tuple[str, int, int, str]]:
    """Parse WebVTT or SubRip timestamp cue blocks."""
    raw_turns: list[tuple[str, int, int, str]] = []
    idx = 0
    total = len(lines)

    while idx < total:
        line = lines[idx].strip()
        if not line or line.upper().startswith("WEBVTT") or line.startswith(("NOTE", "STYLE")):
            idx += 1
            continue
        if (
            fmt == "srt"
            and line.isdigit()
            and idx + 1 < total
            and _VTT_CUE_RE.match(lines[idx + 1].strip())
        ):
            idx += 1
            line = lines[idx].strip()

        cue_match = _VTT_CUE_RE.match(line)
        if not cue_match:
            # Skip optional VTT cue identifier before timestamp line
            if idx + 1 < total and _VTT_CUE_RE.match(lines[idx + 1].strip()):
                idx += 1
                cue_match = _VTT_CUE_RE.match(lines[idx].strip())
            else:
                idx += 1
                continue

        start_sec = parse_timestamp_to_seconds(cue_match.group("start"))
        end_sec = max(start_sec, parse_timestamp_to_seconds(cue_match.group("end")))
        idx += 1

        body_lines: list[str] = []
        while idx < total and lines[idx].strip():
            body_lines.append(lines[idx])
            idx += 1

        if body_lines:
            speaker, text = _extract_speaker_and_text("\n".join(body_lines))
            if text:
                raw_turns.append((speaker, start_sec, end_sec, text))
        idx += 1

    return raw_turns


def _match_line_turn(line: str) -> tuple[str, int, str, str] | None:
    """Match a single timestamped speaker-labeled line format."""
    for fmt_name, pattern in (
        ("bracketed", _BRACKET_RE),
        ("dash", _DASH_RE),
        ("paren", _PAREN_RE),
    ):
        match = pattern.match(line)
        if match:
            start_sec = parse_timestamp_to_seconds(match.group("ts"))
            speaker = match.group("speaker").strip()
            text = match.group("text").strip()
            if speaker and text:
                return speaker, start_sec, text, fmt_name
    return None


def parse_transcript(raw_text: str, filename: str | None = None) -> ParsedTranscript:
    """Parse and validate a timestamped speaker-labeled transcript into canonical Utterances."""
    if not raw_text or not raw_text.strip():
        raise TranscriptValidationError("Transcript content is empty.")

    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    lines = normalized.splitlines()
    lower_name = (filename or "").lower()
    first_nonempty = next((ln.strip() for ln in lines if ln.strip()), "")

    is_vtt = lower_name.endswith(".vtt") or first_nonempty.upper().startswith("WEBVTT")
    has_cue_arrows = any(_VTT_CUE_RE.match(ln.strip()) for ln in lines[:40])
    is_srt = lower_name.endswith(".srt") or (not is_vtt and has_cue_arrows)

    utterances: list[Utterance] = []
    detected_format = ""

    if is_vtt or is_srt:
        detected_format = "vtt" if is_vtt else "srt"
        raw_cues = _parse_cue_blocks(lines, detected_format)
        if not raw_cues:
            raise TranscriptValidationError(
                f"No valid {detected_format.upper()} timestamp cues with text were found."
            )
        for idx, (speaker, start_sec, end_sec, text) in enumerate(raw_cues):
            utterances.append(
                Utterance(
                    turn_index=idx,
                    speaker=speaker,
                    start_sec=start_sec,
                    end_sec=end_sec,
                    timestamp_label=format_timestamp(start_sec),
                    text=text,
                )
            )
    else:
        parsed_rows: list[dict[str, object]] = []
        unmatched_non_meta = 0
        total_non_empty = 0
        formats_seen: set[str] = set()
        pending_header: tuple[str, int] | None = None

        for raw_line in lines:
            stripped = raw_line.strip()
            if not stripped:
                continue
            total_non_empty += 1

            matched = _match_line_turn(stripped)
            if matched is not None:
                pending_header = None
                speaker, start_sec, text, fmt_name = matched
                formats_seen.add(fmt_name)
                parsed_rows.append({"speaker": speaker, "start_sec": start_sec, "text": text})
            elif (header_match := _DASH_HEADER_RE.match(stripped)) is not None:
                speaker = header_match.group("speaker").strip()
                if speaker:
                    pending_header = (
                        speaker,
                        parse_timestamp_to_seconds(header_match.group("ts")),
                    )
            elif pending_header is not None:
                speaker, start_sec = pending_header
                pending_header = None
                formats_seen.add("dash_header")
                parsed_rows.append({"speaker": speaker, "start_sec": start_sec, "text": stripped})
            elif parsed_rows:
                # Continuation line belonging to the active utterance
                parsed_rows[-1]["text"] = f"{parsed_rows[-1]['text']} {stripped}"
            elif not _HEADER_META_RE.match(stripped):
                unmatched_non_meta += 1

        if not parsed_rows:
            raise TranscriptValidationError(
                "No valid speaker-labeled timestamped turns found. Expected formats like "
                "'[MM:SS] Speaker: text', 'MM:SS - Speaker: text', 'Speaker (MM:SS): text', "
                "WebVTT, or SRT."
            )

        if total_non_empty > 0 and (unmatched_non_meta / total_non_empty) > 0.5:
            raise TranscriptValidationError(
                "Transcript appears malformed: majority of leading lines lack "
                "speaker/timestamp markers."
            )

        detected_format = sorted(formats_seen)[0] if len(formats_seen) == 1 else "mixed_text"
        for idx, row in enumerate(parsed_rows):
            start_sec = int(row["start_sec"])  # type: ignore[arg-type]
            text = str(row["text"])
            fallback_end = start_sec + max(5, len(text.split()) // 2)
            if idx + 1 < len(parsed_rows):
                next_start = int(parsed_rows[idx + 1]["start_sec"])  # type: ignore[arg-type]
                end_sec = next_start if next_start >= start_sec else fallback_end
            else:
                end_sec = fallback_end

            utterances.append(
                Utterance(
                    turn_index=idx,
                    speaker=str(row["speaker"]),
                    start_sec=start_sec,
                    end_sec=end_sec,
                    timestamp_label=format_timestamp(start_sec),
                    text=text,
                )
            )

    speakers = list(dict.fromkeys(u.speaker for u in utterances))
    duration_sec = max((u.end_sec for u in utterances), default=0)
    return ParsedTranscript(
        utterances=utterances,
        speakers=speakers,
        duration_sec=duration_sec,
        content_sha256=compute_sha256_text(normalized),
        detected_format=detected_format,
    )
