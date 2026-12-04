# Aura Meeting Intelligence

Fullstack AI **Meeting Intelligence System** (Option 3) that ingests speaker-labeled, timestamped meeting transcripts (plus audio recordings via Voice-to-Transcript), extracts structured **Decisions**, **Action Items**, and **Open Risks** at ingest time, and serves grounded, citation-verified conversational Q&A with an inline execution trace.

**Key Documentation:** [Architecture & Production Blueprint](docs/ARCHITECTURE.md) · [Product Specification](docs/SPEC.md) · [Test & Eval Strategy](docs/TESTS.md) · [Evaluator Defense Notes](docs/DEFENSE_NOTES.md)

---

## Screenshots (Real Browser Smoke Run — Zero-Key Demo Mode)

### 1. Grounded Q&A, Clickable Citations & Synchronized Transcript Inspector
![Grounded answer with clickable citation pills and synchronized transcript inspector](docs/screenshots/01_grounded_citation_inspector.png)

### 2. Out-of-Scope Abstention (`Not Discussed`) & Execution Trace Drawer
![Out-of-scope abstention response and execution trace drawer](docs/screenshots/02_abstention_and_trace.png)

---

## Quickstart (From Zero)

Choose either **Mode A (Zero-Key Demo — Simulated Providers, No API Keys)** to inspect the full UI and RAG pipeline immediately, or **Mode B (Real Gemini + PostgreSQL `pgvector`)** for live LLM/embedding inference.

### Prerequisites
- **Python 3.12** (tested with `3.12.12`)
- **Node.js 20+** and `npm` (uses `frontend/package-lock.json`)
- **Docker Compose** (optional — required only for the PostgreSQL `pgvector` stack)

---

### Mode A: Zero-Key Local Demo (Simulated Providers + SQLite)

> **Important:** This mode uses deterministic `FakeLLMProvider`, `FakeEmbeddingProvider`, and `FakeTranscriptionProvider` backed by a local SQLite file. It requires **no API keys and no Docker**, and automatically seeds 3 chronological synthetic clinical-trial meetings (`M1`–`M3`, Project `ONCO-204`).

**1. Start the backend (Terminal 1):**

```bash
# macOS / Linux
python3.12 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -e "./backend[dev]"

cd backend
LLM_PROVIDER=fake \
EMBEDDING_PROVIDER=fake \
STT_PROVIDER=fake \
DATABASE_URL="sqlite+pysqlite:///./aura_demo.db" \
SEED_DEMO_DATA=true \
RAG_MIN_COSINE_SCORE=0.16 \
RAG_MIN_RRF_SCORE=0.008 \
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Windows PowerShell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e "./backend[dev]"

cd backend
$env:LLM_PROVIDER="fake"
$env:EMBEDDING_PROVIDER="fake"
$env:STT_PROVIDER="fake"
$env:DATABASE_URL="sqlite+pysqlite:///./aura_demo.db"
$env:SEED_DEMO_DATA="true"
$env:RAG_MIN_COSINE_SCORE="0.16"
$env:RAG_MIN_RRF_SCORE="0.008"
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**2. Start the frontend (Terminal 2):**

```bash
cd frontend
npm ci
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run dev
```

In Windows PowerShell, replace the inline environment assignment above with
`$env:NEXT_PUBLIC_API_URL="http://127.0.0.1:8000"` on its own line, then run `npm run dev`.

Open **`http://localhost:3000`** (API docs at `http://127.0.0.1:8000/docs`).

---

### Mode B: Real Gemini Mode (Docker Compose + PostgreSQL 16 `pgvector`)

1. Copy `.env.example` to `.env` and set your credentials:
   - `GEMINI_API_KEY`: supports both Gemini Developer API keys and Vertex AI Express Mode keys (`AQ.*`, auto-detected via `GEMINI_VERTEXAI=auto`).
   - `DEEPGRAM_API_KEY` *(optional)*: enables primary **Deepgram Nova-3** diarized audio transcription (`STT_PROVIDER=auto` falls back to Gemini Multimodal Audio when omitted).
2. Start PostgreSQL (`pgvector:pg16`), FastAPI (with Alembic migrations), and Next.js:

```bash
cp .env.example .env
# Edit .env and add GEMINI_API_KEY
docker compose up --build
```

- **Frontend Workbench:** `http://localhost:3000`
- **Backend API & OpenAPI:** `http://localhost:8000/docs`

*(You can also run Mode B without Docker by setting `DATABASE_URL=sqlite+pysqlite:///./aura_local.db`, `LLM_PROVIDER=gemini`, `EMBEDDING_PROVIDER=gemini`, and `GEMINI_API_KEY=...` in Terminal 1 above.)*

---

### Suggested Questions to Try First

1. **Cross-meeting decision evolution:** `How did the pilot launch date change from March 3 to March 17?` — then click an inline citation pill (e.g., `[M3 @ ...]` or `[M2 @ ...]`) to jump directly to that transcript turn in the right-hand Inspector.
2. **Scoped meeting aggregation:** Select **M1** in the left sidebar and ask `List all action items` — verify only M1 evidence and structured artifacts are returned.
3. **Out-of-scope abstention:** Switch back to **All Meetings** and ask `What budget was approved for Germany?` — verify the `Not Discussed` badge and abstention guardrail.

---

## System Flow

```mermaid
flowchart LR
    U["Upload Transcript / Audio"] --> P["Deterministic Parser\n(.txt/.md/.vtt/.srt + 422 validation)"]
    P --> C["Turn-Aware Chunker\n(380-450 tok, 2-turn overlap)"]
    P --> E["Ingest-Time Extractor\n(Pydantic v2: Summary, Decisions, Actions, Risks)"]
    C --> IDX["Embed + Index\n(PostgreSQL pgvector + TSVECTOR / SQLite)"]
    E --> IDX
    Q["POST /api/chat (SSE)\n(scope: meeting_id, speaker)"] --> R["3-Mode Router + Prefiltered Hybrid Search\n(WITH prefiltered CTE + RRF k=60)"]
    IDX --> R
    R --> G["Dual Relevance Gate\n(min_cosine & min_rrf)"]
    G -->|Fail| AB["Not Discussed Abstention"]
    G -->|Pass| CTX["Scoped Context Assembly\n(XML boundaries, speaker-only turns,\nverifiable artifacts, filtered history omitted)"]
    CTX --> LLM["Streaming LLM"]
    LLM --> V["Post-Gen Citation Verifier\n+ Execution Trace"]
```

---

## Architecture Choices, Alternatives & Guardrails

| Component | Chosen Design | Alternatives Considered | Why / Trade-offs |
|---|---|---|---|
| **Chunking** | Speaker-turn-aware windows (target 380, max 450 tokens, 2-utterance overlap, never split mid-turn) + contextual header (`Meeting \| Speakers \| start-end`) | Fixed-character splitting; single-utterance indexing | Preserves Q→A coreference across turns and exact timestamps without bloating context windows. |
| **Embeddings** | `gemini-embedding-001` (768-d) via `EmbeddingProvider` protocol; deterministic `FakeEmbeddingProvider` for `$0` offline CI | Local PyTorch `sentence-transformers`; OpenAI embeddings | Keeps Docker images lean (no GPU/PyTorch weights) and aligns with single-vendor Gemini setup. |
| **LLM** | `gemini-3.5-flash` (configurable via `GEMINI_LLM_MODEL`, Vertex AI Express & Developer API support) + `FakeLLMProvider` | OpenAI / Anthropic; local vLLM | Low streaming latency with structured JSON mode for ingest-time extraction. |
| **Database** | PostgreSQL 16 + `pgvector` (HNSW cosine) + `TSVECTOR` GIN; SQLAlchemy `.with_variant(..., "sqlite")` for offline parity | Dedicated vector DB (Pinecone/Qdrant) + separate RDBMS | Single transactional store for relational artifacts, metadata prefiltering, full-text, and vectors. |
| **Retrieval** | Prefiltered hybrid search (`WITH prefiltered AS (...)` CTE) combining lexical (`ts_rank_cd` / Okapi BM25) + cosine vector via RRF (`k=60`), per-meeting diversity cap, chronological sort | Vector-only ANN; post-filtering after ANN | Avoids metadata starvation on small scopes, preserves exact acronyms (`21 CFR Part 11`, `FHIR R4`), and orders cross-meeting evolution chronologically. |
| **Orchestration** | Linear inspectable pipeline + deterministic 3-mode router (`qa_lookup`, `cross_meeting_synthesis`, `structured_aggregation`) | Multi-agent / LangGraph supervisor loops | Predictable latency, simpler debugging, and transparent stage-by-stage trace output. |
| **Context Assembly** | Scoped `<transcript_excerpts>` + `<structured_artifacts>` wrapped in XML tags; `±1` neighbor expansion (disabled across other speakers when `speaker` filter is active); verifiable speaker attribution for artifacts (never confusing `action_item.owner` with speaker); client `history` omitted on filtered queries | Dumping all artifacts globally; trusting client history across scope switches | Prevents cross-meeting and cross-speaker context leakage; preserves global aggregation when unfiltered. |
| **Guardrails** | Dual relevance gate (`min_cosine` + `min_rrf`), XML untrusted-data framing, post-generation `verify_citations` regex/range/speaker check | Prompt-only instructions; BM25-only threshold | Blocks common-word BM25 false positives and strips fabricated or out-of-range citation tags. |
| **Evaluation** | 2-layer harness (`evals/runner.py`, `E1`–`E8`): Layer 1 deterministic `$0` CI + Layer 2 `--live` Gemini E2E | Manual spot checks only | Tracks `Recall@5`, `MRR`, chunk leakage, abstention accuracy, and citation validity automatically. |
| **Observability** | `X-Request-ID` middleware, structured JSON logs (zero raw transcript bodies), PII/secret redactor, `query_traces` table + `/api/metrics`, inline UI trace drawer | Unstructured print logs | Gives evaluators per-query visibility into retrieval scores, latency breakdown, and token/cost estimates. |

### Important Limitation of Citation Verification
> **Validating a citation reference does not prove that the cited excerpt semantically supports every claim in the answer.**  
> `verify_citations` deterministically confirms that each `[M# @ MM:SS | Speaker]` tag maps to a retrieved chunk, a nearby timestamp (±45 s), and a matching speaker (strictly matching the filtered speaker when a speaker filter is active). Detecting subtle claim-level unsupported extrapolations (semantic entailment / NLI) would require an additional LLM-as-judge or NLI verification pass.

---

## Verification Commands & Test Scope

```bash
# 1. Backend lint (Python 3.12 clean venv)
ruff check backend evals

# 2. Offline unit, API, scope-isolation, and security tests ($0, SQLite + Fake*)
cd backend
pytest tests -m "not live_pg and not live_eval" -v

# 3. Deterministic Layer-1 RAG evaluation harness ($0, SQLite + Fake*)
cd ..
PYTHONPATH=backend python -m evals.runner --strict

# 4. Live Gemini Layer-2 RAG evaluation (requires GEMINI_API_KEY; runs on SQLite in-memory)
PYTHONPATH=backend python -m evals.runner --live --strict

# 5. Live PostgreSQL + pgvector integration test (requires Docker Postgres running)
(cd backend && pytest tests -m "live_pg" -v)

# 6. Frontend clean install, typecheck, and production build
cd frontend
npm ci
npx tsc --noEmit
npm run build
```

---

### What was verified on this delivery

- GitHub Actions: backend lint and offline tests, deterministic RAG evaluation, frontend install/typecheck/build, and Docker Compose **image build**.
- Local delivery checks: browser smoke with SQLite and simulated providers (upload, citations, trace, abstention); a separate Gemini run reported 8/8 cases using SQLite. The checked-in eval report is the deterministic run. Chunk leakage is a retrieval metric; the additional scope regression tests inspect the assembled prompt.
- Not verified in this delivery: running the Compose stack with PostgreSQL/pgvector end to end, or rerunning live Deepgram. The demo is not an authorization or compliance boundary.

## Productionization Plan (Hyperscaler Blueprint)

Detailed in [docs/ARCHITECTURE.md (Section 6)](docs/ARCHITECTURE.md#6-hyperscaler-productionization-plan-reference-blueprint-for-readmemd). Key requirements before handling real customer or clinical data:

- **Authentication & Tenant Isolation:** Current `meeting_id` and `speaker` filters are **query UX filters, not access-control boundaries**. Production requires OIDC/SSO (Okta/Auth0), server-derived `tenant_id` and per-meeting ACLs enforced inside `WITH prefiltered AS (...)` and PostgreSQL Row-Level Security (RLS), plus server-persisted conversation threads (removing trust in client-supplied `history`).
- **Secrets & Compliance:** Store API keys and DB credentials in AWS Secrets Manager / GCP Secret Manager with KMS CMK encryption at rest, execute signed BAAs with LLM/STT vendors (Vertex AI / AWS Bedrock + HIPAA-eligible STT), enforce retention/deletion policies, and prohibit real PHI ingestion without full HIPAA / 21 CFR Part 11 controls.
- **Scaling & Async Ingestion:** Deploy Next.js on Vercel/CloudFront and FastAPI on ECS Fargate or Cloud Run behind WAF/ALB. Move audio transcription and extraction to presigned S3/GCS uploads + queue workers (SQS / Cloud Tasks) with SSE/WebSocket progress. Scale search with Aurora/Cloud SQL `pgvector` read replicas (or OpenSearch hybrid k-NN + BM25 beyond ~5M chunks).
- **Monitoring & Continuous Evals:** Export OpenTelemetry traces to Datadog/Cloud Trace/Langfuse, alert on p95 latency, abstention spikes, and stripped-citation rates, and gate prompt/model upgrades on automated regression evals in CI.

---

## Engineering Standards, Non-Goals & Next Steps

- **Standards followed:** Strict Clean Architecture (`api/` → `services/` → `domain/` ← `adapters/`) enforced by import tests (`test_domain_layer_has_zero_forbidden_imports`), Pydantic v2 contract validation, pinned compatible Python 3.12 dependency bounds (`backend/pyproject.toml`) + frontend `package-lock.json`, CI workflow (`.github/workflows/ci.yml`), and zero-transcript-body structured logging.
- **Consciously left out (Non-Goals):** Login/RBAC/multi-tenant billing, distributed task queues (Celery/Kafka), LangGraph multi-agent orchestration, local GPU diarization weights, and live cloud deployment.
- **Next steps:** Add server-side chat sessions, live `pgvector` CI service container, semantic entailment checks for citations, and optional background ingestion for multi-hour recordings.

---

## AI-Assisted Development Record (Verifiable Artifacts)

- **Repository workflows & specs:** Development followed the spec-driven contracts in [AGENTS.md](AGENTS.md), [docs/SPEC.md](docs/SPEC.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/TESTS.md](docs/TESTS.md), and [docs/ai-workflows/](docs/ai-workflows/).
- **Audit-driven hardening (this PR):** An audit of commit `be356fd` identified a scope-isolation defect in `qa_service.py` (`structured_aggregation` loading global artifacts even when `meeting_id`/`speaker` was set) and unpinned Python 3.12 dependency ranges. Both were fixed with synthetic regression tests (`backend/tests/test_scope_isolation.py`), frontend/backend history isolation, pinned compatible dependency bounds, and real headless-browser smoke screenshots.

### Author's Personal Reflection

For this submission, I prioritized a demo that a reviewer can run without credentials over a hosted deployment. I kept the demo and live-provider paths separate: the first makes the workflow easy to inspect, and the second is needed to evaluate how a real model answers on new transcripts.

I used Antigravity and Codex to implement, review, and test the application. I asked for the delivery fixes on a separate branch so the original work stayed intact, and asked for evidence I could review: a specific commit, test results, and screenshots. One lesson from the audit was that checking only the retrieved chunks missed another source of context: structured decisions and action items could still come from outside the selected meeting. The regression tests now inspect what reaches the model as well as what appears in the API.

With more time, I would run the same cases against PostgreSQL in CI, move conversation history to the server, and grade whether each citation supports its claim, not just whether its timestamp and speaker exist.
