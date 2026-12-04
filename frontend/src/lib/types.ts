export type SourceType = "text" | "audio";
export type DecisionStatus = "ratified" | "rejected_proposal" | "superseded";
export type Priority = "high" | "medium" | "low";
export type RiskSeverity = "high" | "medium" | "low";
export type QueryMode =
  | "qa_lookup"
  | "cross_meeting_synthesis"
  | "structured_aggregation";
export type GroundednessStatus = "grounded" | "partial" | "not_discussed";

export interface PiiWarning {
  category: "email" | "phone" | "ssn" | "mrn";
  count: number;
  message: string;
}

export interface Utterance {
  turn_index: number;
  speaker: string;
  start_sec: number;
  end_sec: number;
  timestamp_label: string;
  text: string;
}

export interface Decision {
  id?: string | null;
  title: string;
  decision: string;
  rationale: string;
  status: DecisionStatus;
  owner: string;
  timestamp_label: string;
  start_sec: number;
  verbatim_quote: string;
}

export interface ActionItem {
  id?: string | null;
  task: string;
  owner: string;
  due_date?: string | null;
  priority: Priority;
  status: string;
  timestamp_label: string;
  start_sec: number;
  verbatim_quote: string;
}

export interface OpenRisk {
  id?: string | null;
  description: string;
  severity: RiskSeverity;
  raised_by: string;
  timestamp_label: string;
  start_sec: number;
}

export interface MeetingListItem {
  id: string;
  short_code: string;
  title: string;
  meeting_date: string;
  source_type: SourceType;
  speakers: string[];
  utterance_count: number;
  decision_count: number;
  action_item_count: number;
  pii_warnings: PiiWarning[];
  created_at: string;
}

export interface MeetingDetail extends MeetingListItem {
  filename?: string | null;
  duration_sec: number;
  summary: string;
  topics: string[];
  utterances: Utterance[];
  decisions: Decision[];
  action_items: ActionItem[];
  open_risks: OpenRisk[];
  deduplicated?: boolean;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatRequest {
  query: string;
  meeting_id?: string | null;
  speaker?: string | null;
  history?: ChatMessage[];
}

export interface Citation {
  code: string;
  meeting_id: string;
  short_code: string;
  timestamp_label: string;
  start_sec: number;
  speaker: string;
  turn_index: number;
}

export interface RetrievedChunk {
  chunk_id: string;
  meeting_id: string;
  short_code: string;
  meeting_title?: string;
  meeting_date?: string;
  timestamp_label: string;
  start_sec: number;
  end_sec: number;
  utterance_start_idx: number;
  utterance_end_idx: number;
  speakers: string[];
  bm25_score: number;
  vector_score: number;
  rrf_score: number;
  excerpt: string;
}

export interface ExecutionTrace {
  request_id: string;
  query_mode: QueryMode;
  retrieval_ms: number;
  llm_ttft_ms: number;
  llm_ms: number;
  total_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  refusal_triggered: boolean;
}

export interface ChatMetaPayload {
  request_id: string;
  query_mode: QueryMode;
  groundedness: GroundednessStatus;
  citations: Citation[];
  retrieved_chunks: RetrievedChunk[];
}

export interface ChatDonePayload {
  answer: string;
  groundedness: GroundednessStatus;
  verified_citations: Citation[];
  unverified_citations_stripped: number;
  trace: ExecutionTrace;
}

export interface RecentTraceItem {
  request_id?: string;
  query_mode?: QueryMode;
  meeting_scope?: string | null;
  speaker_filter?: string | null;
  total_ms?: number;
  estimated_cost_usd?: number;
  groundedness_status?: GroundednessStatus;
  refusal_triggered?: boolean;
  created_at?: string;
}

export interface MetricsSummary {
  total_queries: number;
  avg_total_ms: number;
  p95_total_ms: number;
  avg_retrieval_ms: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_estimated_cost_usd: number;
  refusal_rate: number;
  grounded_rate: number;
  recent_traces: RecentTraceItem[];
}

export interface UiChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  isStreaming?: boolean;
  queryMode?: QueryMode;
  groundedness?: GroundednessStatus;
  citations?: Citation[];
  retrievedChunks?: RetrievedChunk[];
  unverifiedCitationsStripped?: number;
  trace?: ExecutionTrace;
  error?: string;
  scopeKey?: string;
  createdAt: string;
}

export type InspectorTab = "transcript" | "decisions" | "actions" | "risks";

export interface HighlightedTurnTarget {
  meetingId: string;
  turnIndex?: number;
  startSec?: number;
  nonce: number;
}
