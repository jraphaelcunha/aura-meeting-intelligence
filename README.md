# Aura Meeting Intelligence

Fullstack AI **Meeting Intelligence System** that ingests speaker-labeled, timestamped meeting transcripts (and audio recordings via **Voice-to-Transcript**), extracts structured decisions, action items, and open risks at ingest time, and powers grounded, citation-verified conversational Q&A with transparent execution telemetry.

---

## Core Capabilities

- **Multi-Format Transcript Ingestion (`.txt`, `.md`, `.vtt`, `.srt` + raw paste)**: Normalizes `[HH:MM:SS]`, `[MM:SS]`, `MM:SS - Speaker`, `Speaker (MM:SS)`, WebVTT, and SubRip cues into canonical `Utterance` records with strict `422` validation, SHA-256 deduplication, and lightweight upload PII/PHI regex warnings (without logging raw transcript bodies or PII).
- **Voice-to-Transcript Bonus (Audio Upload + Live Browser Mic)**: Supports `.mp3`, `.wav`, `.m4a`, `.webm`, `.ogg`, `.mp4` uploads and live browser microphone recording via `MediaRecorder`, routed through **Deepgram Nova-3** diarized STT (`DEEPGRAM_API_KEY`) with seamless fallback to **Gemini Multimodal Audio** (`GEMINI_API_KEY`). Transcribed turns enter the exact same extraction and Hybrid RAG pipeline.
- **Ingest-Time Structured Artifact Extraction**: Runs a Pydantic v2 schema-validated extraction pass concurrently with chunk embedding (`asyncio.gather`) to persist **Executive Summary**, **Ratified / Rejected / Superseded Decisions**, **Action Items** (owner, due date, priority, timestamp), and **Open Risks** — preventing top-k truncation on global aggregation queries.
- **Prefiltered Hybrid RAG + Reciprocal Rank Fusion (`pgvector` + `tsvector`)**: Applies `meeting_id` and `speaker` metadata filters inside a `WITH prefiltered AS (...)` CTE *before* lexical (`websearch_to_tsquery` / `ts_rank_cd`) and cosine vector (`<=>`) ranking, fused via RRF (`k=60`) with per-meeting diversity caps and chronological context sorting.
- **Defense-in-Depth Grounding & Observability**:
  - XML-delimited `<transcript_excerpts>` isolation resisting indirect prompt injection.
  - Dual relevance gate (`RAG_MIN_COSINE_SCORE` + `RAG_MIN_RRF_SCORE`) to abstain cleanly (`Not Discussed`) on out-of-scope queries.
  - Post-generation **Citation Verifier** validating every `[M# @ MM:SS | Speaker]` reference against retrieved context.
  - Inline **Response Details & Trace** drawer showing query strategy, safety checks, visual latency breakdown (`Retrieval`, `TTFT`, `LLM Total`), token/cost estimates, and ranked evidence cards.
- **3-Panel Clinical FDE Workbench (`Next.js 15` + `React 19`)**: Left meeting library & scope filters, center streaming analyst chat with clickable citation pills, and right synchronized inspector (`Transcript`, `Decisions`, `Action`, `Risks`) with 1-click **Markdown** and **JSON** export.

---

## Architecture Overview

Aura enforces strict Clean Architecture (`api/` → `services/` → `domain/` ← `adapters/`) with zero I/O imports in `domain/` and Protocol-based provider adapters:

```text
backend/
  app/
    api/        # FastAPI routes (CRUD, SSE /api/chat, /transcribe, /export, /metrics, /healthz, /readyz)
    services/   # Ingestion, structured extractor, Q&A orchestration, guardrails, telemetry, demo seeder
    domain/     # Pure Pydantic v2 contracts, multi-format parser, turn-aware chunker, protocols (zero I/O)
    rag/        # MeetingIndexer & Prefiltered HybridRetriever (PostgreSQL pgvector + SQLite parity)
    adapters/   # Gemini LLM/Embeddings/STT (Vertex AI Express & Developer API), Deepgram Nova-3, Fake CI
    db/         # SQLAlchemy 2.0 dual-dialect models & Alembic migrations
frontend/
  src/
    app/        # Next.js 15 App Router workbench
    components/ # MeetingSidebar, ChatWorkbench, ExecutionTraceDrawer, InspectorPanel, UploadModal, AudioRecorder
data/
  demo_transcripts/  # 3 chronological synthetic ONCO-204 clinical trial transcripts (M1–M3)
evals/
  dataset.json       # 8-case golden RAG & guardrail benchmark (E1–E8)
  runner.py          # Deterministic ($0 CI) and --live evaluation runner
```

---

## Empirical Evaluation & Verification Results

Verified against the seeded `ONCO-204` 3-meeting corpus (`evals/latest_report.json`):

| Gate / Suite | Mode | Result | Key Metrics |
|---|---|---|---|
| **Golden RAG & Guardrail Evals (`E1`–`E8`)** | Live (`Vertex AI gemini-3.5-flash`) | **8 / 8 PASS** | `Recall@5: 1.0` · `MRR: 0.8929` · `Leakage: 0.0%` · `Abstention: 1.0` · `Citation Validity: 1.0` · **Avg `2.99 s`** |
| **Deterministic CI Evals (`E1`–`E8`)** | Offline (`$0`, `Fake*` + SQLite) | **8 / 8 PASS** | `Recall@5: 1.0` · `MRR: 0.8929` · `Leakage: 0.0%` · `Abstention: 1.0` · `Citation Validity: 1.0` |
| **Backend Unit, API, E2E & Perf Tests** | Offline (`pytest`) | **53 / 53 PASS** | `0 warnings` · Covers parsers, chunker, RRF SQL, guardrails, PII, multipart uploads, audio E2E, concurrency |
| **Live Voice-to-Transcript (Deepgram)** | Live (`pytest -m live_eval`) | **1 / 1 PASS** | Authenticated Deepgram Nova-3 + live diarized `.wav` transcription |
| **Backend Lint & Frontend Build** | `ruff` + `tsc` + `next build` | **Exit 0** | `0` lint errors · Clean `Next.js 15.5.29` production build |

---

## Quickstart (Docker Compose)

1. Copy `.env.example` to `.env` and configure your keys:
   - `GEMINI_API_KEY` — supports both **Vertex AI Express Mode** (`AQ.*` keys, auto-detected via `GEMINI_VERTEXAI=auto`) and **Gemini Developer API** keys.
   - `DEEPGRAM_API_KEY` — optional; enables primary **Deepgram Nova-3** speaker-diarized audio transcription (falls back to Gemini Multimodal Audio when omitted).
2. Launch PostgreSQL (`pgvector:pg16`), FastAPI backend, and Next.js frontend:

```bash
docker compose up --build
```

- **Frontend Workbench:** `http://localhost:3000`
- **Backend API & OpenAPI Docs:** `http://localhost:8000/docs`

---

## Local Development (Without Docker)

```bash
# Backend (point DATABASE_URL to sqlite+pysqlite:///./aura_local.db for zero-Docker local dev)
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev
```

---

## Running Tests & Evaluations

```bash
# Backend lint
ruff check backend evals

# Offline unit, API, E2E & performance suite ($0 cost)
cd backend
python -m pytest tests -m "not live_pg and not live_eval" -v

# Live Deepgram STT verification (requires DEEPGRAM_API_KEY)
python -m pytest tests -m "live_eval" -v

# Golden RAG Evaluation Suite (offline deterministic CI mode)
PYTHONPATH=backend python -m evals.runner --strict

# Golden RAG Evaluation Suite (live Gemini / Vertex AI)
PYTHONPATH=backend python -m evals.runner --live --strict

# Frontend typecheck & production build
cd frontend
npx tsc --noEmit && npm run build
```
