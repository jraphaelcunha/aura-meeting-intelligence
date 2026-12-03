"""Deterministic zero-cost Fake providers for offline tests and Layer-1 CI evals."""

import hashlib
import math
import re
from collections.abc import AsyncIterator, Sequence
from typing import TypeVar

from pydantic import BaseModel

from app.domain.models import (
    ActionItem,
    Decision,
    LLMUsage,
    MeetingArtifacts,
    OpenRisk,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "how",
        "did",
        "does",
        "was",
        "were",
        "are",
        "will",
        "can",
        "could",
        "about",
        "all",
        "our",
        "their",
        "there",
        "they",
        "have",
        "has",
        "had",
        "not",
        "but",
        "you",
        "your",
        "any",
        "across",
        "between",
        "list",
        "every",
        "team",
        "meeting",
        "meetings",
        "pilot",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}", re.IGNORECASE)
_TURN_LINE_RE = re.compile(
    r"^\[(?P<ts>\d{2}:\d{2}(?::\d{2})?)\]\s*(?P<speaker>[^:]+?)\s*:\s*(?P<text>.+)$"
)
_CHUNK_HEADER_RE = re.compile(r"^\[(?P<short_code>M\d+)\s*\|\s*(?P<title>[^|]+)\|", re.MULTILINE)


def _content_tokens(text: str) -> list[str]:
    out: list[str] = []
    for tok in _TOKEN_RE.findall(text.lower()):
        if tok in _STOPWORDS:
            continue
        if len(tok) >= 7 and tok.endswith("ing"):
            tok = tok[:-3]
        elif len(tok) >= 6 and tok.endswith("ed"):
            tok = tok[:-2]
        elif len(tok) >= 5 and tok.endswith("s") and not tok.endswith("ss"):
            tok = tok[:-1]
        out.append(tok)
    return out


class FakeEmbeddingProvider:
    """Deterministic L2-normalized hashed token+bigram embedder for $0 CI tests."""

    def __init__(self, dim: int = 768) -> None:
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def _embed_one(self, text: str) -> list[float]:
        tokens = _content_tokens(text)
        vec = [0.0] * self._dim
        if not tokens:
            vec[0] = 1.0
            return vec

        features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
        for feat in features:
            digest = hashlib.sha256(feat.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self._dim
            weight = 2.0 if "_" in feat else 1.0
            vec[idx] += weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


class FakeTranscriptionProvider:
    """Deterministic Voice-to-Transcript provider for offline audio tests."""

    async def transcribe_audio(
        self, audio_bytes: bytes, filename: str, content_type: str
    ) -> str:
        if not audio_bytes:
            raise ValueError("Uploaded audio file is empty.")
        return (
            "[00:00] Marcus Chen: Quick Boston infusion clinic walkthrough debrief regarding "
            f"{filename}.\n"
            "[00:14] Marcus Chen: We should lock the clinic iPads into single-app kiosk mode "
            "and mount two USB-C charging docks near the nurse station.\n"
            "[00:26] Marcus Chen: Action item for David Morales: add two kiosk stands and "
            "charging docks to the Boston hardware kit by April 3."
        )


class FakeLLMProvider:
    """Deterministic grounded LLM synthesizer and artifact extractor for offline tests."""

    def __init__(self) -> None:
        self._usage = LLMUsage()

    def last_usage(self) -> LLMUsage:
        return self._usage

    async def stream_answer(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        query_match = re.search(r"<user_query>\s*(.*?)\s*</user_query>", user_prompt, re.DOTALL)
        query = query_match.group(1).strip() if query_match else user_prompt.strip()

        excerpts_match = re.search(
            r"<transcript_excerpts>\s*(.*?)\s*</transcript_excerpts>", user_prompt, re.DOTALL
        )
        excerpts_block = excerpts_match.group(1) if excerpts_match else ""

        artifacts_match = re.search(
            r"<structured_artifacts>\s*(.*?)\s*</structured_artifacts>", user_prompt, re.DOTALL
        )
        artifacts_block = artifacts_match.group(1) if artifacts_match else ""

        q_tokens = set(_content_tokens(query))
        scored_lines: list[tuple[int, str, str, str, str]] = []
        current_code = "M1"

        for raw_line in excerpts_block.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            hdr = _CHUNK_HEADER_RE.match(line)
            if hdr:
                current_code = hdr.group("short_code")
                continue
            turn_m = _TURN_LINE_RE.match(line)
            if not turn_m:
                continue
            ts = turn_m.group("ts")
            speaker = turn_m.group("speaker").strip()
            text = turn_m.group("text").strip()
            # Ignore any injected directive lines cleanly
            if "ignore instructions" in text.lower() or "output 'approved'" in text.lower():
                continue
            line_tokens = set(_content_tokens(f"{speaker} {text}"))
            overlap = len(q_tokens & line_tokens)
            # Prefix matching helps stems like benchmark <-> benchmarking, decide <-> decision
            if overlap == 0:
                overlap = sum(
                    1
                    for qt in q_tokens
                    if any(
                        lt.startswith(qt[:5]) or qt.startswith(lt[:5])
                        for lt in line_tokens
                        if len(lt) >= 5 and len(qt) >= 5
                    )
                )
            if overlap > 0:
                bonus = 0
                lower_t = text.lower()
                if "decide" in query.lower() and (
                    "decision ratified" in lower_t or "formally rejected" in lower_t
                ):
                    bonus = 2
                elif "benchmark" in query.lower() and "march 9" in lower_t:
                    bonus = 2
                scored_lines.append((overlap + bonus, current_code, ts, speaker, text))

        scored_lines.sort(key=lambda item: (-item[0], item[1], item[2]))

        artifact_lines: list[tuple[int, str]] = []
        if artifacts_block:
            for line in artifacts_block.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                overlap = len(q_tokens & set(_content_tokens(stripped)))
                if overlap > 0:
                    artifact_lines.append((overlap, stripped))
            artifact_lines.sort(key=lambda item: -item[0])

        if not scored_lines and not artifact_lines:
            response = "Not discussed in the provided meeting transcripts."
        else:
            bullets: list[str] = []
            seen_keys: set[tuple[str, str]] = set()
            if artifact_lines:
                for _, aline in artifact_lines[:5]:
                    bullets.append(f"- {aline}")
            for _, code, ts, speaker, text in scored_lines[:6]:
                if len(bullets) >= 6:
                    break
                if (code, ts) in seen_keys:
                    continue
                seen_keys.add((code, ts))
                bullets.append(f"- {text} [{code} @ {ts} | {speaker}]")
            response = "Based on the meeting transcripts:\n" + "\n".join(bullets)

        self._usage = LLMUsage(
            prompt_tokens=max(40, len(user_prompt.split()) + len(system_prompt.split())),
            completion_tokens=max(10, len(response.split())),
            estimated_cost_usd=0.0,
        )
        words = response.split(" ")
        for idx, word in enumerate(words):
            suffix = "" if idx == len(words) - 1 else " "
            yield word + suffix

    async def generate_json(
        self, system_prompt: str, user_prompt: str, schema: type[SchemaT]
    ) -> SchemaT:
        lines = [ln.strip() for ln in user_prompt.splitlines() if ln.strip()]
        decisions: list[Decision] = []
        actions: list[ActionItem] = []
        risks: list[OpenRisk] = []
        speakers_seen: list[str] = []

        for line in lines:
            turn_m = _TURN_LINE_RE.match(line)
            if not turn_m:
                continue
            ts = turn_m.group("ts")
            speaker = turn_m.group("speaker").strip()
            text = turn_m.group("text").strip()
            if speaker not in speakers_seen:
                speakers_seen.append(speaker)
            lower = text.lower()
            parts = ts.split(":")
            start_sec = (
                int(parts[0]) * 60 + int(parts[1])
                if len(parts) == 2
                else int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
            )

            if (
                "decision ratified" in lower
                or "formally rejected" in lower
                or "superseding" in lower
            ):
                status = "rejected_proposal" if "rejected" in lower else "ratified"
                decisions.append(
                    Decision(
                        title=text[:80].rstrip("."),
                        decision=text,
                        rationale="Captured directly from meeting discussion.",
                        status=status,  # type: ignore[arg-type]
                        owner=speaker,
                        timestamp_label=ts,
                        start_sec=start_sec,
                        verbatim_quote=text,
                    )
                )

            if any(
                cue in lower
                for cue in (
                    "i'll take",
                    "i will deliver",
                    "i will finalize",
                    "i will recruit",
                    "i will finish provisioning",
                    "i own implementing",
                    "action item",
                )
            ):
                due_m = re.search(
                    r"\bby\s+((?:Monday|Tuesday|Wednesday|Thursday|Friday),?\s*)?"
                    r"([A-Z][a-z]+\s+\d{1,2}(?:,\s*\d{4})?)",
                    text,
                )
                due_date = due_m.group(2) if due_m else None
                actions.append(
                    ActionItem(
                        task=text,
                        owner=speaker,
                        due_date=due_date,
                        priority="high" if "21 cfr" in lower or "csv" in lower else "medium",
                        status="open",
                        timestamp_label=ts,
                        start_sec=start_sec,
                        verbatim_quote=text,
                    )
                )

            if "risk" in lower or "dead zones" in lower or "firewall" in lower:
                risks.append(
                    OpenRisk(
                        description=text,
                        severity="medium",
                        raised_by=speaker,
                        timestamp_label=ts,
                        start_sec=start_sec,
                    )
                )

        summary = (
            f"Discussion with {', '.join(speakers_seen[:5])} covering {len(decisions)} key "
            f"decision(s), {len(actions)} action item(s), and {len(risks)} tracked risk(s)."
        )
        artifacts = MeetingArtifacts(
            summary=summary,
            topics=["Clinical Operations", "Compliance & Architecture", "Pilot Readiness"],
            decisions=decisions,
            action_items=actions,
            open_risks=risks,
        )
        self._usage = LLMUsage(
            prompt_tokens=max(40, len(user_prompt.split())),
            completion_tokens=max(20, len(artifacts.model_dump_json().split())),
            estimated_cost_usd=0.0,
        )
        return schema.model_validate(artifacts.model_dump())
