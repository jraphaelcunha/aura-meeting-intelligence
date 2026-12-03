# docs/ARCHITECTURE.md — System Architecture, Contracts & Locked Decisions

> **System:** Aura Meeting Intelligence  
> **Architecture Style:** Clean Architecture + Linear Inspectable Hybrid RAG + Dual-Dialect PostgreSQL/SQLite Persistence

---

## 1. End-to-End Architecture Diagram

```mermaid
flowchart LR
    UI["Next.js 14+ 3-Panel Workbench\n(Library | Analyst Chat + Trace | Inspector)"]
    UI -->|Upload .txt/.vtt/.srt or Audio/Mic| API["FastAPI Backend (REST + SSE)"]
    API --> STT["TranscriptionProvider\n(Deepgram Nova-3 -> Gemini Audio Fallback)"]
    STT --> Parser["Canonical Transcript Parser\n(Utterances + PII/PHI Hygiene Scan)"]
    API --> Parser
    Parser --> Chunker["Speaker-Turn-Aware Chunker\n(300-450 tokens, 1-2 turn overlap, SHA-256)"]
    Parser --> Extractor["Structured Artifact Extractor\n(Pydantic v2: Summary, Decisions, Actions, Risks)"]
    Chunker --> DB[("PostgreSQL 16 + pgvector\nHNSW Cosine + TSVECTOR GIN")]
    Extractor --> DB
    UI -->|POST /api/chat SSE| Router["3-Mode Query Router\n(qa_lookup | cross_meeting | structured_agg)"]
    Router --> Retriever["Prefiltered Hybrid Retriever\n(WITH prefiltered CTE + RRF k=60)"]
    DB --> Retriever
    Retriever --> Gate["Dual Relevance Gate\n(min_cosine & min_rrf)"]
    Gate -->|Pass| Prompt["XML-Delimited Prompt + Neighbor Expansion\n-> Gemini Streaming LLM"]
    Gate -->|Fail| Abstain["Grounded Abstention Response"]
    Prompt --> Verifier["Post-Gen Citation Verifier\n+ Telemetry & QueryTrace Persist"]
    Verifier -->|SSE meta / token / done| UI
    Abstain -->|SSE meta / token / done| UI
```

---

## 2. Target Repository Directory Tree

```text
.
├── .env.example
├── .gitignore
├── .github/
│   └── workflows/
│       └── ci.yml
├── AGENTS.md
├── PROJECT_STATE.md
├── README.md
├── docker-compose.yml
├── data/
│   └── demo_transcripts/
│       ├── 01_onco204_kickoff_discovery_2026-03-03.txt
│       ├── 02_onco204_compliance_arch_review_2026-03-10.txt
│       ├── 03_onco204_pilot_readiness_2026-03-17.txt
│       └── sample_debrief_script.md
├── docs/
│   ├── ARCHITECTURE.md
│   ├── SPEC.md
│   ├── TESTS.md
│   └── ai-workflows/
│       ├── code-review-checklist.md
│       ├── implement-feature.md
│       └── rag-eval-loop.md
├── evals/
│   ├── __init__.py
│   ├── dataset.json
│   └── runner.py
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       └── 0001_initial_meeting_intel.py
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   └── security.py
│   │   ├── domain/
│   │   │   ├── models.py
│   │   │   ├── parser.py
│   │   │   ├── chunker.py
│   │   │   └── protocols.py
│   │   ├── db/
│   │   │   ├── models.py
│   │   │   └── session.py
│   │   ├── rag/
│   │   │   ├── retriever.py
│   │   │   └── indexer.py
│   │   ├── adapters/
│   │   │   ├── gemini_llm.py
│   │   │   ├── gemini_embeddings.py
│   │   │   ├── deepgram_stt.py
│   │   │   ├── gemini_stt.py
│   │   │   └── fake_providers.py
│   │   ├── services/
│   │   │   ├── ingestion.py
│   │   │   ├── extractor.py
│   │   │   ├── qa_service.py
│   │   │   ├── guardrails.py
│   │   │   ├── telemetry.py
│   │   │   └── seed.py
│   │   └── api/
│   │       ├── deps.py
│   │       ├── health.py
│   │       ├── meetings.py
│   │       ├── chat.py
│   │       └── metrics.py
│   └── tests/
│       ├── conftest.py
│       ├── test_parser.py
│       ├── test_chunker.py
│       ├── test_hybrid_rag_sql.py
│       ├── test_guardrails.py
│       ├── test_api_meetings.py
│       ├── test_api_chat.py
│       └── test_pgvector_live.py
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── tsconfig.json
    ├── next.config.ts
    ├── tailwind.config.ts
    └── src/
        ├── app/
        │   ├── layout.tsx
        │   ├── page.tsx
        │   └── globals.css
        ├── lib/
        │   ├── api.ts
        │   └── types.ts
        └── components/
            ├── MeetingSidebar.tsx
            ├── UploadModal.tsx
            ├── AudioRecorder.tsx
            ├── ChatWorkbench.tsx
            ├── CitationPill.tsx
            ├── ExecutionTraceDrawer.tsx
            └── InspectorPanel.tsx
```

---

## 3. Locked Architectural Decisions (`AD-01`..`AD-10`)

- **AD-01 — Linear Inspectable RAG + Deterministic 3-Mode Router:** Route incoming queries deterministically via lightweight rule/intent classification into `qa_lookup` (specific facts/quotes), `cross_meeting_synthesis` (enforcing multi-meeting stratified retrieval + chronological sort), or `structured_aggregation` (injecting persisted `decisions`/`action_items`/`open_risks` alongside retrieved chunks). Avoids opaque multi-agent loops.
- **AD-02 — Dual-Dialect PostgreSQL 16 (`pgvector`) + SQLite Testing Parity:** Production & Docker run PostgreSQL 16 with `pgvector` (`Vector(768)` HNSW `m=16, ef_construction=64, vector_cosine_ops`) + `TSVECTOR` GIN + PL/pgSQL `to_tsvector` sync trigger. ORM models use SQLAlchemy 2.0 `.with_variant(..., "sqlite")` so Alembic migrations and unit/integration tests run offline in milliseconds, backed by `test_pgvector_live.py` against the real Docker container.
- **AD-03 — Prefiltered Hybrid Retrieval & RRF (`k=60`):** Execute scope filtering (`meeting_id`, `speaker`) inside a `WITH prefiltered AS (...)` CTE *prior* to `websearch_to_tsquery`/`ts_rank_cd` lexical scoring and `<=>` cosine vector ranking, fusing via `FULL OUTER JOIN` RRF (`1/(k+lex_rank) + 1/(k+vec_rank)`). On `All Meetings`, cap chunks per meeting to prevent one verbose meeting from starving others, then sort selected chunks chronologically by `(meeting_date, start_sec)`.
- **AD-04 — Speaker-Turn-Aware Chunking & ±1 Neighbor Expansion:** Chunk contiguous `Utterance` sequences into 300–450 token windows with 1–2 utterance overlap (never splitting mid-turn). Prepend a contextual header (`Meeting: <title> (<date>) | Speakers: <speakers> | <start>-<end>`) to `embedded_text` while storing clean `content` and structured metadata. Expand assembled prompt chunks with ±1 adjacent utterance from the same meeting so Q→A commitment pairs stay intact. Compute SHA-256 content hashes for idempotency.
- **AD-05 — Ingest-Time Structured Extraction:** Extract `MeetingArtifacts` (`summary`, `decisions`, `action_items`, `open_risks`) once at ingest via Pydantic v2 JSON-mode LLM call (with deterministic fallback extractor when `LLM_PROVIDER=fake`).
- **AD-06 — Pluggable Provider Protocols:** Define `LLMProvider`, `EmbeddingProvider`, and `TranscriptionProvider` protocols. Default LLM/Embeddings use standard `google-genai` (`gemini-2.5-flash` + `gemini-embedding-001`, 768-d) with 429/503 exponential backoff and API-key sanitization. `STT_PROVIDER=auto` selects Deepgram Nova-3 (`diarize=true&utterances=true`) when `DEEPGRAM_API_KEY` is configured and falls back cleanly to Gemini Multimodal Audio when only `GEMINI_API_KEY` is present.
- **AD-07 — Dual Relevance Gate, XML Prompt Isolation & Citation Verifier:** Require both `max_vector_cosine >= RAG_MIN_COSINE_SCORE` and `max_rrf >= RAG_MIN_RRF_SCORE` (preventing pure BM25 common-word false positives on out-of-scope questions). Wrap transcript context in `<transcript_excerpts>...</transcript_excerpts>` XML tags with strict untrusted-data system instructions. Post-validate every `[M# @ MM:SS | Speaker]` citation against the retrieved `(meeting_id, start_sec..end_sec)` set.
- **AD-08 — Structured Observability & Privacy Hygiene:** FastAPI `X-Request-ID` correlation middleware, single-line JSON structured logs (`event`, `scope`, `retrieval_ms`, `llm_ttft_ms`, `llm_ms`, `total_ms`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `groundedness`, `refusal_triggered`), secret/PII regex redactor (`core/security.py`), zero raw transcript logging, and `query_traces` persistence exposed via `GET /api/metrics`.
- **AD-09 — Single-Command Docker Compose:** `docker compose up --build` starts `postgres` (`pgvector/pgvector:pg16` with `pg_isready` healthcheck), `backend` (runs `alembic upgrade head`, seeds `ONCO-204` demo transcripts if `SEED_DEMO_DATA=true`, starts `uvicorn`), and `frontend` (Next.js production/dev server).
- **AD-10 — Lean Container & Clean Config Discipline:** No PyTorch/`sentence-transformers` or `faster-whisper` weights inside Docker; zero hardcoded local paths; all models configurable via `.env`.

---

## 4. Relational + Vector Database Schema

| Table | Key Columns | Indexes / Constraints |
|---|---|---|
| `meetings` | `id (UUID PK)`, `short_code (M1, M2...)`, `title`, `meeting_date`, `source_type (text|audio)`, `filename`, `content_sha256 (UNIQUE)`, `duration_sec`, `speakers (JSONB/JSON)`, `summary`, `topics (JSONB/JSON)`, `pii_warnings (JSONB/JSON)`, `created_at` | `uq_meetings_sha256`, `ix_meetings_date` |
| `utterances` | `id (UUID PK)`, `meeting_id (FK CASCADE)`, `turn_index (INT)`, `speaker (TEXT)`, `start_sec (INT)`, `end_sec (INT)`, `timestamp_label (TEXT)`, `text (TEXT)` | `ix_utterances_meeting_turn (meeting_id, turn_index)` |
| `transcript_chunks` | `id (UUID PK)`, `meeting_id (FK CASCADE)`, `chunk_index (INT)`, `content (TEXT)`, `embedded_text (TEXT)`, `content_sha256 (TEXT)`, `speakers (JSONB/JSON)`, `start_sec (INT)`, `end_sec (INT)`, `timestamp_label (TEXT)`, `utterance_start_idx (INT)`, `utterance_end_idx (INT)`, `token_count (INT)`, `tsv (TSVECTOR/TEXT)`, `embedding (Vector(768)/JSON)` | `ix_chunks_meeting`, GIN on `tsv`, HNSW (`vector_cosine_ops`) on `embedding`, PG `BEFORE INSERT OR UPDATE` trigger syncing `tsv` |
| `decisions` | `id (UUID PK)`, `meeting_id (FK CASCADE)`, `title`, `decision`, `rationale`, `status (ratified|rejected_proposal|superseded)`, `owner`, `timestamp_label`, `start_sec (INT)`, `verbatim_quote` | `ix_decisions_meeting` |
| `action_items` | `id (UUID PK)`, `meeting_id (FK CASCADE)`, `task`, `owner`, `due_date`, `priority (high|medium|low)`, `status`, `timestamp_label`, `start_sec (INT)`, `verbatim_quote` | `ix_actions_meeting`, `ix_actions_owner` |
| `open_risks` | `id (UUID PK)`, `meeting_id (FK CASCADE)`, `description`, `severity`, `raised_by`, `timestamp_label`, `start_sec (INT)` | `ix_risks_meeting` |
| `query_traces` | `id (UUID PK)`, `request_id`, `query_mode`, `meeting_scope`, `speaker_filter`, `retrieval_ms`, `llm_ttft_ms`, `llm_ms`, `total_ms`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `retrieved_count`, `groundedness_status`, `refusal_triggered`, `created_at` | `ix_traces_created` |

---

## 5. FastAPI REST & SSE API Contract

### Health & Observability
- `GET /healthz` → `200 {"status": "ok"}`
- `GET /readyz` → `200 {"status": "ready", "database": "ok", "pgvector": true}` (or `503` if DB unreachable)
- `GET /api/metrics` → `200 { total_queries, avg_total_ms, p95_total_ms, avg_retrieval_ms, total_prompt_tokens, total_completion_tokens, total_estimated_cost_usd, refusal_rate, grounded_rate, recent_traces: [...] }`

### Meetings & Ingestion
- `GET /api/meetings` → `200 MeetingListItem[]` (`id`, `short_code`, `title`, `meeting_date`, `source_type`, `speakers`, `utterance_count`, `decision_count`, `action_item_count`, `pii_warnings`, `created_at`)
- `GET /api/meetings/{meeting_id}` → `200 MeetingDetail` (metadata + `summary`, `topics`, `utterances[]`, `decisions[]`, `action_items[]`, `open_risks[]`)
- `POST /api/meetings` (multipart `file` or JSON `{ title, meeting_date, raw_transcript }`) → `201 MeetingDetail` (or `200` with `deduplicated: true` if SHA-256 already exists; `422` on invalid transcript)
- `POST /api/meetings/transcribe` (multipart `audio_file`, `title`, `meeting_date`) → `201 MeetingDetail` (transcribes via `TranscriptionProvider` → parses → indexes → extracts artifacts)
- `DELETE /api/meetings/{meeting_id}` → `204 No Content`
- `GET /api/meetings/{meeting_id}/export?format=md|json` (also supports `meeting_id=all`) → downloadable Markdown or JSON report of Decisions, Action Items & Risks

### Conversational Q&A (SSE Streaming)
- `POST /api/chat`
  - **Request JSON:**
    ```json
    {
      "query": "How did the pilot launch date change?",
      "meeting_id": null,
      "speaker": null,
      "history": [{"role": "user", "content": "..."}]
    }
    ```
  - **SSE Stream Events (`text/event-stream`):**
    1. `event: meta` → `{"request_id": "...", "query_mode": "cross_meeting_synthesis", "groundedness": "grounded" | "partial" | "not_discussed", "citations": [{"code": "M1 @ 04:12 | Dr. Vance", "meeting_id": "...", "short_code": "M1", "timestamp_label": "04:12", "start_sec": 252, "speaker": "Dr. Vance", "turn_index": 12}], "retrieved_chunks": [{"chunk_id": "...", "meeting_id": "...", "short_code": "M1", "timestamp_label": "04:05-05:10", "speakers": ["Dr. Vance"], "bm25_score": 0.42, "vector_score": 0.81, "rrf_score": 0.031, "excerpt": "..."}]}`
    2. `event: token` → `{"delta": "The pilot launch shifted..."}`
    3. `event: done` → `{"answer": "...", "groundedness": "grounded", "verified_citations": [...], "unverified_citations_stripped": 0, "trace": {"retrieval_ms": 28.4, "llm_ttft_ms": 310.2, "llm_ms": 840.5, "total_ms": 872.1, "prompt_tokens": 1240, "completion_tokens": 185, "estimated_cost_usd": 0.00024, "refusal_triggered": false}}`
    4. `event: error` → `{"message": "Sanitized error description"}`

---

## 6. Hyperscaler Productionization Plan (Reference Blueprint for `README.md`)

To scale Aura Meeting Intelligence to multi-tenant enterprise / HIPAA-ready production on **AWS** (or GCP Cloud Run + Cloud SQL):
- **Compute & Edge:** Next.js on Vercel / CloudFront + S3; FastAPI API containers on **AWS ECS Fargate** (or GCP Cloud Run) behind ALB + WAF.
- **Async Ingestion Pipeline:** Offload large audio transcription & LLM extraction to **SQS + Worker containers** with S3 presigned uploads and SSE/WebSocket progress notifications.
- **Database & Hybrid Search:** **Amazon Aurora PostgreSQL (`pgvector`)** with read replicas (or **OpenSearch** hybrid k-NN + BM25 once corpus exceeds ~5M chunks).
- **Security & Compliance (HIPAA / 21 CFR Part 11):** VPC private subnets, **AWS KMS** CMK encryption at rest, signed **BAA** with LLM/STT vendors (e.g., Vertex AI / AWS Bedrock + Deepgram HIPAA tier), OIDC/SSO (Okta/Auth0), and tenant/ACL metadata prefiltering (`org_id`, `meeting_acl`) directly inside the `WITH prefiltered AS (...)` CTE.
- **Observability & Continuous Evals:** Export OpenTelemetry spans to Datadog/Langfuse, run nightly regression evals on sampled anonymized traces, and enforce prompt/model version pinning via CI eval gates.
