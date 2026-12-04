# Aura Meeting Intelligence

Fullstack AI Meeting Intelligence workbench for speaker-labeled timestamped transcripts, structured decision/action/risk extraction, and citation-verified hybrid RAG Q&A.

## Architecture Overview

Aura follows Clean Architecture (`api/` -> `services/` -> `domain/` <- `adapters/`) with strict Pydantic v2 contracts:

- **Backend (`backend/`)**: FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL (`pgvector` + `tsvector` GIN) for production/Docker, with automatic SQLite fallback for local offline smoke testing.
- **Hybrid Retrieval & RRF (`backend/app/rag/`)**: Prefiltered metadata CTE (`meeting_id`, `speaker`) executed *before* lexical (`websearch_to_tsquery` / `ts_rank_cd`) and cosine vector ranking, fused via Reciprocal Rank Fusion (`k=60`). Cross-meeting queries enforce per-meeting diversity caps and chronological ordering.
- **Defense-in-Depth Grounding (`backend/app/services/guardrails.py`)**:
  - XML-delimited `<transcript_excerpts>` prompt isolation against indirect prompt injection.
  - Dual relevance gate (`RAG_MIN_COSINE_SCORE` + `RAG_MIN_RRF_SCORE`) to abstain cleanly on out-of-scope questions.
  - Post-generation Citation Verifier validating every `[Meeting @ MM:SS | Speaker]` reference against retrieved evidence.
- **Voice & Transcript Ingestion (`backend/app/adapters/`)**: Multi-format parser (`.txt`, `.vtt`, `.srt`, `.json`) plus audio transcription via Deepgram Nova-3 (`DEEPGRAM_API_KEY`) or Gemini multimodal fallback (`GEMINI_API_KEY`).
- **Frontend (`frontend/`)**: Next.js 15 + React 19 + Tailwind CSS 3-panel clinical glassmorphism workbench (Meeting Library, Streaming Analyst Chat with clickable citation pills and Execution Trace drawer, and Timestamped Inspector with Markdown/JSON export).

## Quickstart (Docker Compose)

1. Copy `.env.example` to `.env` and set your keys:
   - `GEMINI_API_KEY` (with Generative Language API enabled)
   - `DEEPGRAM_API_KEY` (optional, for primary audio diarization)
2. Start PostgreSQL (`pgvector`), backend API, and Next.js frontend:

```bash
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend API & OpenAPI docs: `http://localhost:8000/docs`

## Local Development (Without Docker)

```bash
# Backend (uses local SQLite when DATABASE_URL is pointed to sqlite)
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev
```

## Testing & Evaluation Gates

```bash
# Lint
ruff check backend evals

# Unit & API tests (offline)
cd backend
python -m pytest tests -m "not live_pg and not live_eval" -v

# Golden RAG Evaluation Suite (offline deterministic mode)
python -m evals.runner --strict

# Live Gemini Evaluation Suite (requires active GEMINI_API_KEY)
python -m evals.runner --live --strict

# Frontend typecheck & production build
cd frontend
npx tsc --noEmit
npm run build
```
