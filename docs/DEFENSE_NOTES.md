# Aura Meeting Intelligence — Evaluator Defense Notes

> **Purpose:** Technical walkthrough and interview preparation guide for **Aura Meeting Intelligence** (NewPage Assignment — Option 3).  
> **Scope discipline:** Verifiable facts from the repository are explicitly separated from suggested talking points. No personal motivations or unconfirmed product choices are attributed to the author.

---

## 1. 60-Second Pitch (Suggested Script)

> **Suggested framing (adapt in your own words):**
> "Aura Meeting Intelligence is a fullstack meeting-analysis workbench built with FastAPI, Next.js 15, and PostgreSQL (`pgvector` + `tsvector`), with a zero-key SQLite/fake-provider mode for instant offline evaluation. When you upload a speaker-labeled transcript or audio recording, Aura parses and validates every turn deterministically, chunks along speaker turn boundaries, extracts structured Decisions, Action Items, and Open Risks at ingest time, and indexes each chunk for both lexical and vector search. When you ask a question—globally, for a single meeting, or filtered to one speaker—Aura prefilters metadata before running hybrid RRF retrieval, checks a dual relevance gate so out-of-scope questions abstain cleanly, streams a grounded answer with clickable `[M# @ MM:SS | Speaker]` citations that jump straight to the exact transcript turn, and exposes per-query retrieval scores, latency, and token/cost traces in an inline drawer."

---

## 2. Repository File Map (Verifiable Facts)

| Area | Path | Responsibility |
|---|---|---|
| **Domain (Zero I/O)** | `backend/app/domain/models.py` | Strict Pydantic v2 contracts (`Utterance`, `TranscriptChunk`, `MeetingArtifacts`, `ChatRequest`, `ExecutionTrace`, SSE payloads) |
| **Domain (Zero I/O)** | `backend/app/domain/parser.py` | Multi-format parser (`.txt`, `.md`, `.vtt`, `.srt`, bracket/dash/paren formats), SHA-256 normalization, `422` validation |
| **Domain (Zero I/O)** | `backend/app/domain/chunker.py` | Speaker-turn-aware chunker (target 380, max 450 tokens, 2-utterance overlap, contextual header) |
| **Domain (Zero I/O)** | `backend/app/domain/protocols.py` | `LLMProvider`, `EmbeddingProvider`, `TranscriptionProvider` structural protocols |
| **Persistence** | `backend/app/db/models.py` | SQLAlchemy 2.0 ORM (`meetings`, `utterances`, `transcript_chunks`, `decisions`, `action_items`, `open_risks`, `query_traces`) with PostgreSQL/SQLite `.with_variant` |
| **Persistence** | `backend/alembic/versions/0001_initial_meeting_intel.py` | Dual-dialect schema migration (HNSW cosine index, GIN `tsv` index, PL/pgSQL `tsv` sync trigger on PostgreSQL) |
| **Hybrid RAG** | `backend/app/rag/indexer.py` | Persists meetings, utterances, chunks, embeddings, and extracted artifacts |
| **Hybrid RAG** | `backend/app/rag/retriever.py` | Prefiltered Hybrid Retriever (`WITH prefiltered AS (...)` CTE + `ts_rank_cd` + `<=>` cosine + RRF `k=60` on Postgres; Okapi BM25 + NumPy cosine + RRF on SQLite) |
| **Services** | `backend/app/services/ingestion.py` | Orchestrates parse → PII scan → dedup → `asyncio.gather(embed, extract)` → index |
| **Services** | `backend/app/services/extractor.py` | Ingest-time Pydantic v2 JSON extraction of summary, decisions, action items, open risks |
| **Services** | `backend/app/services/qa_service.py` | End-to-end SSE Q&A pipeline, strict meeting/speaker/history scoping, neighbor expansion, telemetry persistence |
| **Services** | `backend/app/services/guardrails.py` | Deterministic 3-mode query router, dual cosine+RRF relevance gate, XML prompt isolation, post-generation citation verifier |
| **Providers** | `backend/app/adapters/` | `gemini_llm.py`, `gemini_embeddings.py`, `deepgram_stt.py`, `gemini_stt.py`, `fake_providers.py`, `factory.py`, `genai_client.py` |
| **API** | `backend/app/api/` | `meetings.py` (CRUD, upload, `/transcribe`, `/export`), `chat.py` (SSE `/api/chat`), `metrics.py`, `health.py`, `deps.py` |
| **Frontend** | `frontend/src/app/page.tsx` | 3-panel workbench state, scope isolation of chat history (`scopeKey`), inspector sync |
| **Frontend** | `frontend/src/components/` | `MeetingSidebar.tsx`, `ChatWorkbench.tsx`, `CitationPill.tsx`, `ExecutionTraceDrawer.tsx`, `InspectorPanel.tsx`, `UploadModal.tsx`, `AudioRecorder.tsx` |
| **Evals & Tests** | `evals/dataset.json`, `evals/runner.py`, `backend/tests/` | 8-case golden benchmark (`E1`–`E8`) + offline unit/API/scope-isolation test suite |

---

## 3. End-to-End Transcript Lifecycle: Upload → Grounded Answer

| Stage | Deterministic (Code / Rules) | Model-Dependent (LLM / Embeddings / STT) | Code Location |
|---|---|---|---|
| **1. Upload / Audio STT** | File extension, size limit, MIME check, multipart/JSON routing, SHA-256 deduplication, regex PII/PHI warning scan | Audio-only: Deepgram Nova-3 diarized transcription (primary) or Gemini Multimodal Audio (fallback); offline mode uses `FakeTranscriptionProvider` | `backend/app/api/meetings.py`, `backend/app/services/ingestion.py`, `backend/app/core/security.py`, `backend/app/adapters/factory.py` |
| **2. Parser** | 100% deterministic: regex/cue parsing (`[MM:SS]`, `MM:SS - Speaker`, `Speaker (MM:SS)`, `.vtt`, `.srt`), monotonic timestamp validation, `422` on malformed input | None | `backend/app/domain/parser.py` |
| **3. Chunks** | 100% deterministic: groups whole utterances into 380-token target / 450-token max windows with 2-utterance overlap, never splitting mid-turn; prepends contextual header (`Meeting \| Speakers \| start-end`) | None | `backend/app/domain/chunker.py` |
| **4. Embeddings, Extraction & Index** | SQLAlchemy persistence, SHA-256 idempotency, PostgreSQL `TSVECTOR` trigger / HNSW index updates | Embedding vectors (`gemini-embedding-001`, 768-d, or deterministic hash vectors in `FakeEmbeddingProvider`); structured artifact extraction (`MeetingArtifacts` JSON via `GeminiLLMProvider` or rule-based `FakeLLMProvider`) | `backend/app/services/ingestion.py`, `backend/app/services/extractor.py`, `backend/app/rag/indexer.py`, `backend/app/adapters/` |
| **5. Hybrid Search** | Query routing (`qa_lookup` / `cross_meeting_synthesis` / `structured_aggregation`), metadata prefiltering (`meeting_id`, `speaker`), lexical scoring (`ts_rank_cd` / Okapi BM25), cosine similarity math, RRF (`k=60`), per-meeting diversity cap, chronological sort, dual relevance gate | Query embedding vector (`embed_query`) | `backend/app/services/guardrails.py` (`classify_query_mode`, `passes_relevance_gate`), `backend/app/rag/retriever.py` |
| **6. Prompt Assembly** | Strict scope enforcement (`meeting_id` SQL filter, speaker-only utterance filtering in chunks and neighbor context, verifiable speaker-attribution check for structured artifacts, omitting client `history` on filtered queries), XML framing (`<structured_artifacts>`, `<transcript_excerpts>`) | None | `backend/app/services/qa_service.py`, `backend/app/services/guardrails.py` (`build_grounded_prompts`) |
| **7. Answer Streaming** | SSE framing (`meta` → `token` → `done`), latency/token/cost telemetry, error sanitization | Generated natural-language answer and inline `[M# @ MM:SS \| Speaker]` citations (`GeminiLLMProvider` or `FakeLLMProvider`) | `backend/app/api/chat.py`, `backend/app/services/qa_service.py`, `backend/app/adapters/gemini_llm.py` |
| **8. Citation Verification** | 100% deterministic regex extraction of `[M# @ MM:SS \| Speaker]`, check against retrieved chunk `(short_code, start_sec±30..end_sec+30)`, nearby utterance (±45s) and speaker match (strict speaker match when speaker-filtered); strips invalid citations and computes `grounded` / `partial` / `not_discussed` | None (note: verifies **reference provenance**, not semantic entailment of the claim) | `backend/app/services/guardrails.py` (`verify_citations`, `determine_groundedness`) |

---

## 4. Five Likely Evaluator Questions & Defense Points

### Q1. Why hybrid search instead of vector-only or keyword-only?
- **Verifiable facts in the repo:**
  - `backend/app/rag/retriever.py` combines lexical search (`websearch_to_tsquery` / `ts_rank_cd` on Postgres; Okapi BM25 on SQLite) with 768-d cosine vector similarity via Reciprocal Rank Fusion (`rrf_k=60`).
  - `evals/dataset.json` case `E5` explicitly tests exact acronym/regulatory recall (`21 CFR Part 11`, `HL7 FHIR R4`, `PRO-CTCAE`), where dense embeddings alone can blur exact alphanumeric codes, while semantic queries (`E4` — pilot launch date shift across meetings) benefit from vector similarity even when exact wording differs.
  - `passes_relevance_gate` requires **both** a vector cosine floor and an RRF floor so common-word BM25 hits alone cannot bypass abstention on out-of-scope questions (`E7`).
- **Suggested talking point:** Emphasize that RRF avoids fragile score-normalization weights between unbounded BM25 scores and `[0, 1]` cosine scores, while keeping retrieval single-query and inspectable in the trace drawer.

### Q2. What changes between SQLite (local/CI) and PostgreSQL + `pgvector` (Docker/production)?
- **Verifiable facts in the repo:**
  - Schema parity is achieved via SQLAlchemy `.with_variant(..., "sqlite")` in `backend/app/db/models.py` (`JSONB→JSON`, `TSVECTOR→Text`, `Vector(768)→JSON`).
  - On **PostgreSQL**, `backend/app/rag/retriever.py` executes a single SQL statement (`build_pg_hybrid_sql`) with a `WITH prefiltered AS (...)` CTE, `JSONB @>` speaker containment, native `TSVECTOR` GIN full-text index (`ts_rank_cd`), and `pgvector` HNSW cosine distance (`<=>`).
  - On **SQLite**, `_search_sqlite` loads prefiltered rows into Python and computes Okapi BM25 (`_bm25_scores`) and NumPy cosine similarity (`_cosine_similarity`) in memory, then applies the exact same `reciprocal_rank_fusion` and diversity/chronological sorting logic.
  - **Honest limitation to state clearly:** SQLite is a zero-Docker testing/demo fallback—it does not exercise the HNSW approximate index, PostgreSQL `to_tsvector('english', ...)` stemming, or concurrent multi-writer locking. `backend/tests/test_pgvector_live.py` exists specifically to validate the real PostgreSQL path when Docker is available.

### Q3. How was the meeting/speaker/history scope bug discovered and fixed?
- **Verifiable facts in the repo:**
  - **Root cause (commit `be356fd`):** In `qa_service.py`, when `query_mode == "structured_aggregation"` (e.g., *"List all action items"*), `_load_utterances_and_artifacts` skipped `MeetingORM.id.in_(...)` and loaded structured artifacts from **all meetings** into `<structured_artifacts>`, even when `request.meeting_id` or `request.speaker` was set. Multi-speaker chunks and `±1` neighbor expansion could also include other speakers' turns, and client-supplied `history` was forwarded across scope changes.
  - **Fix applied in this PR:**
    1. `_load_utterances_and_artifacts` now applies `WHERE MeetingORM.id == scoped_meeting_id` unconditionally whenever `request.meeting_id` is set, while preserving global cross-meeting aggregation when unfiltered.
    2. When `request.speaker` is set, `_filter_chunks_for_speaker` and `_expand_neighbor_context` strip all turns from other speakers in both API evidence (`meta.retrieved_chunks`, `meta.citations`) and `<transcript_excerpts>`. For `<structured_artifacts>`, `_verified_artifact_speaker` verifies the exact utterance at `timestamp_label` (and `verbatim_quote` if present) rather than treating `action_item.owner` as the speaker; unverifiable artifacts are omitted.
    3. On the frontend (`page.tsx`), messages carry a `scopeKey` and history is never reused across scopes; on the backend (`qa_service.py`), client-supplied `history` is omitted on filtered queries until server-side provenance exists.
    4. Verified by synthetic regression tests in `backend/tests/test_scope_isolation.py` inspecting both the assembled LLM prompt and the HTTP SSE payload.

### Q4. What do the tests and evals actually prove—and what do they NOT prove?
- **What they prove (verifiable):**
  - **Offline `pytest` suite (`57 passed`):** Parser multi-format correctness and `422` rejection, chunker turn boundaries and overlap, PostgreSQL CTE SQL structure (`compile_pg_hybrid_sql`), dual relevance gate and citation stripping, PII regex scanning and secret redaction, end-to-end scope isolation of prompts and SSE payloads (`test_scope_isolation.py`), and API CRUD/export/upload contracts.
  - **Deterministic Layer-1 evals (`evals/runner.py`, `8/8`):** Retrieval recall/MRR, zero chunk leakage across scoped cases, out-of-scope refusal (`E7`), and citation regex verification under `Fake*` providers + SQLite.
- **What they do NOT prove (important to volunteer proactively):**
  - Offline tests with `FakeLLMProvider` / `FakeEmbeddingProvider` do **not** measure real Gemini semantic retrieval quality, live prompt-injection resilience, or live STT diarization accuracy.
  - `verify_citations` proves that a `[M# @ MM:SS | Speaker]` tag maps to a retrieved chunk and nearby speaker turn; it does **not** prove semantic entailment (that the excerpt actually supports every word of the claim).
  - Running `evals/runner.py` uses in-memory SQLite, so it does not validate live `pgvector` HNSW recall or Docker networking.

### Q5. What would be required before putting this into real production (especially in healthcare / life sciences)?
- **Verifiable baseline already documented in `docs/ARCHITECTURE.md` (Section 6):**
  - **Authentication & Tenant Isolation:** Query filters (`meeting_id`, `speaker`) are **UX filters, not security boundaries**. Production requires OIDC/SSO (Okta/Auth0), server-derived `tenant_id` and per-meeting ACLs enforced inside the `WITH prefiltered AS (...)` CTE and PostgreSQL Row-Level Security (RLS), plus server-stored conversation sessions (eliminating trust in client-supplied `history`).
  - **Secrets & Compliance (HIPAA / 21 CFR Part 11):** KMS-managed secrets/encryption at rest, signed BAAs with LLM/STT vendors (e.g., Vertex AI / AWS Bedrock + HIPAA-eligible STT), retention/deletion policies, immutable audit logs, and data-residency controls before ingesting real PHI or real recordings.
  - **Async Ingestion & Scale:** Decouple large audio uploads and extraction into S3/GCS presigned uploads + queue/worker containers (SQS/Cloud Tasks + ECS Fargate/Cloud Run) with job status polling/SSE; scale search with Aurora/Cloud SQL `pgvector` read replicas (or OpenSearch hybrid k-NN + BM25 above ~5M chunks).
  - **Observability & Continuous Evals:** OpenTelemetry traces exported to Datadog/Cloud Trace/Langfuse, SLO alerts on latency/abstention/citation-strip rates, and version-pinned prompt/model regression gates in CI.
