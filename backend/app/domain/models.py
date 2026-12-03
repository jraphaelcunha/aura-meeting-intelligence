"""Strict Pydantic v2 domain models and API Data Transfer Objects."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class TranscriptValidationError(ValueError):
    """Raised when an uploaded or pasted transcript fails structural validation."""


SourceType = Literal["text", "audio"]
DecisionStatus = Literal["ratified", "rejected_proposal", "superseded"]
Priority = Literal["high", "medium", "low"]
RiskSeverity = Literal["high", "medium", "low"]
QueryMode = Literal["qa_lookup", "cross_meeting_synthesis", "structured_aggregation"]
GroundednessStatus = Literal["grounded", "partial", "not_discussed"]


class PiiWarning(BaseModel):
    """Non-blocking privacy warning metadata detected on upload without raw values."""

    category: Literal["email", "phone", "ssn", "mrn"]
    count: int = Field(ge=1)
    message: str = Field(min_length=1)


class Utterance(BaseModel):
    """Canonical single speaker turn inside a meeting transcript."""

    turn_index: int = Field(ge=0)
    speaker: str = Field(min_length=1, max_length=120)
    start_sec: int = Field(ge=0)
    end_sec: int = Field(ge=0)
    timestamp_label: str = Field(min_length=4, max_length=16)
    text: str = Field(min_length=1)

    @field_validator("speaker", "text", mode="before")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value


class ParsedTranscript(BaseModel):
    """Normalized transcript output produced by the multi-format domain parser."""

    utterances: list[Utterance] = Field(min_length=1)
    speakers: list[str] = Field(min_length=1)
    duration_sec: int = Field(ge=0)
    content_sha256: str = Field(min_length=64, max_length=64)
    detected_format: str = Field(min_length=1)


class TranscriptChunk(BaseModel):
    """Speaker-turn-aware chunk ready for embedding, lexical indexing, and retrieval."""

    chunk_index: int = Field(ge=0)
    content: str = Field(min_length=1)
    embedded_text: str = Field(min_length=1)
    content_sha256: str = Field(min_length=64, max_length=64)
    speakers: list[str] = Field(min_length=1)
    start_sec: int = Field(ge=0)
    end_sec: int = Field(ge=0)
    timestamp_label: str = Field(min_length=4, max_length=32)
    utterance_start_idx: int = Field(ge=0)
    utterance_end_idx: int = Field(ge=0)
    token_count: int = Field(ge=1)


class Decision(BaseModel):
    """Structured decision record extracted from a meeting transcript."""

    id: str | None = None
    title: str = Field(min_length=1)
    decision: str = Field(min_length=1)
    rationale: str = ""
    status: DecisionStatus = "ratified"
    owner: str = ""
    timestamp_label: str = "00:00"
    start_sec: int = Field(default=0, ge=0)
    verbatim_quote: str = ""


class ActionItem(BaseModel):
    """Structured action item with owner, deadline, and provenance timestamp."""

    id: str | None = None
    task: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    due_date: str | None = None
    priority: Priority = "medium"
    status: str = "open"
    timestamp_label: str = "00:00"
    start_sec: int = Field(default=0, ge=0)
    verbatim_quote: str = ""


class OpenRisk(BaseModel):
    """Open risk or unresolved question surfaced in a meeting."""

    id: str | None = None
    description: str = Field(min_length=1)
    severity: RiskSeverity = "medium"
    raised_by: str = ""
    timestamp_label: str = "00:00"
    start_sec: int = Field(default=0, ge=0)


class MeetingArtifacts(BaseModel):
    """Complete structured artifact bundle persisted at ingest time."""

    summary: str = Field(min_length=1)
    topics: list[str] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    open_risks: list[OpenRisk] = Field(default_factory=list)


class MeetingCreateRequest(BaseModel):
    """JSON payload for creating a meeting from raw pasted transcript text."""

    title: str = Field(min_length=1, max_length=200)
    meeting_date: str | None = None
    raw_transcript: str = Field(min_length=1)


class MeetingListItem(BaseModel):
    """Compact meeting summary item for library listing."""

    id: str
    short_code: str
    title: str
    meeting_date: str
    source_type: SourceType
    speakers: list[str]
    utterance_count: int = Field(ge=0)
    decision_count: int = Field(ge=0)
    action_item_count: int = Field(ge=0)
    pii_warnings: list[PiiWarning] = Field(default_factory=list)
    created_at: datetime


class MeetingDetail(MeetingListItem):
    """Full meeting payload including transcript utterances and extracted artifacts."""

    filename: str | None = None
    duration_sec: int = Field(default=0, ge=0)
    summary: str = ""
    topics: list[str] = Field(default_factory=list)
    utterances: list[Utterance] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    open_risks: list[OpenRisk] = Field(default_factory=list)
    deduplicated: bool = False


class ChatMessage(BaseModel):
    """Single historical message turn passed by the chat UI."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    """Conversational Q&A request scoped to all meetings or a single meeting/speaker."""

    query: str = Field(min_length=1, max_length=2000)
    meeting_id: str | None = None
    speaker: str | None = None
    history: list[ChatMessage] = Field(default_factory=list)


class Citation(BaseModel):
    """Verified clickable citation pointing back to a specific meeting turn."""

    code: str
    meeting_id: str
    short_code: str
    timestamp_label: str
    start_sec: int = Field(ge=0)
    speaker: str
    turn_index: int = Field(ge=0)


class RetrievedChunk(BaseModel):
    """Chunk retrieved by hybrid search along with ranking telemetry."""

    chunk_id: str
    meeting_id: str
    short_code: str
    meeting_title: str = ""
    meeting_date: str = ""
    timestamp_label: str
    start_sec: int = Field(default=0, ge=0)
    end_sec: int = Field(default=0, ge=0)
    utterance_start_idx: int = Field(default=0, ge=0)
    utterance_end_idx: int = Field(default=0, ge=0)
    speakers: list[str] = Field(default_factory=list)
    bm25_score: float = 0.0
    vector_score: float = 0.0
    rrf_score: float = 0.0
    excerpt: str


class ExecutionTrace(BaseModel):
    """Per-query latency, token, cost, and guardrail execution trace."""

    request_id: str = "-"
    query_mode: QueryMode
    retrieval_ms: float = Field(ge=0.0)
    llm_ttft_ms: float = Field(ge=0.0)
    llm_ms: float = Field(ge=0.0)
    total_ms: float = Field(ge=0.0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0.0)
    refusal_triggered: bool = False


class ChatMetaPayload(BaseModel):
    """Initial SSE `meta` payload emitted before token streaming begins."""

    request_id: str
    query_mode: QueryMode
    groundedness: GroundednessStatus
    citations: list[Citation] = Field(default_factory=list)
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)


class ChatDonePayload(BaseModel):
    """Final SSE `done` payload emitted after citation verification completes."""

    answer: str
    groundedness: GroundednessStatus
    verified_citations: list[Citation] = Field(default_factory=list)
    unverified_citations_stripped: int = Field(default=0, ge=0)
    trace: ExecutionTrace


class LLMUsage(BaseModel):
    """Token accounting and estimated USD spend from a single LLM call."""

    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)


class LLMGenerationResult(BaseModel):
    """Non-streaming LLM completion text paired with usage metrics."""

    text: str
    usage: LLMUsage = Field(default_factory=LLMUsage)
