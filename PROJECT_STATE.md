# PROJECT_STATE.md — Aura Meeting Intelligence

> **Mission:** Build a clean, production-grade Fullstack AI **Meeting Intelligence System** (Option 3) with speaker-labeled timestamped transcript RAG, ingest-time structured decision/action-item extraction, Voice-to-Transcript bonus, inline execution trace observability, and a 2-layer eval harness.  
> **Last Updated:** 2026-12-04

---

## 1. Phase Status Dashboard

| Phase | Scope | Status | Exit Gate |
|---|---|---|---|
| **Phase 0** | SDD Foundation (`AGENTS.md`, `PROJECT_STATE.md`, `docs/SPEC.md`, `docs/ARCHITECTURE.md`, `docs/TESTS.md`, `docs/ai-workflows/*`, `.gitignore`, `.env.example`) | `DONE` | Clean git status, zero leakage, full contracts locked |
| **Phase 1** | Infra, DB Schema, Hybrid RAG & Provider Adapters (`docker-compose.yml`, `backend/Dockerfile`, `backend/pyproject.toml`, Alembic dual-dialect migrations, `core/*`, `db/*`, `rag/*`, `adapters/*`) | `DONE` | `ruff check backend evals` exit 0; Alembic SQLite round-trip + PG `--sql` DDL verified |
| **Phase 2** | Domain, Services & FastAPI SSE (`domain/*`, `services/*`, `api/*`, `main.py`, `data/demo_transcripts/*` `ONCO-204` corpus) | `DONE` | `pytest tests -m "not live_pg and not live_eval" -v`: **31 passed** (`Fake*` + SQLite) |
| **Phase 3** | Next.js 15 3-Panel FDE Workbench UI (`frontend/**` — Sidebar, Upload/Mic modal, Streaming Chat + Citation pills + Execution Trace drawer, Synchronized Inspector + MD/JSON export) | `DONE` | `npx tsc --noEmit` & `npm run build` exit code 0 (`Next.js 15.5.29`) |
| **Phase 4** | Offline & Live QA, 8-Case Eval Harness, Vertex AI Express Mode, Latency Optimization & Didactic UI (`backend/tests/*`, `evals/*`, `.github/workflows/ci.yml`, `frontend/src/components/*`) | `DONE` | All CI + Live gates **PASS**: `ruff check backend evals` (0 errors); `pytest -m "not live_pg and not live_eval"`: **53 passed**; `pytest -m "live_eval"` (Deepgram Nova-3 live): **1 passed**; `evals.runner --live --strict` (Vertex AI `gemini-3.5-flash` + `ThinkingLevel.MINIMAL`): **8/8 PASS** (`Recall@5: 1.0`, `MRR: 0.8929`, `Leakage: 0.0%`, `Abstention: 1.0`, `Citation Validity: 1.0`, avg **`2.99 s`** — 8.4× faster); `frontend` `tsc --noEmit` & `npm run build` exit 0. Remaining optional checks on Docker host: `docker compose up --build` + `live_pg`. |

---

## 2. Locked Architectural Decisions (`AD-01`..`AD-10`)

| ID | Decision | Rationale |
|---|---|---|
| **AD-01** | Linear inspectable RAG + deterministic 3-mode router (`qa_lookup`, `cross_meeting_synthesis`, `structured_aggregation`) | Predictable latency, full trace visibility, avoids fragile multi-agent orchestration overhead |
| **AD-02** | PostgreSQL 16 + `pgvector` (HNSW cosine `m=16, ef_construction=64`) + `TSVECTOR` GIN + SQLite dual-dialect variant | Real production hybrid search in Docker; `$0` zero-Docker unit testing via SQLAlchemy `.with_variant` |
| **AD-03** | `WITH prefiltered AS (...)` CTE before lexical/vector ranking + RRF (`k=60`) + stratified diversity + chronological context sort | Eliminates cross-meeting/speaker leakage; preserves temporal decision evolution |
| **AD-04** | Speaker-turn-aware chunking (300–450 tokens, 1–2 utterance overlap, contextual header, ±1 neighbor expansion) + SHA-256 idempotency | Preserves Q→A speaker coreference and exact timestamp provenance |
| **AD-05** | Ingest-time Pydantic v2 structured extraction (`Summary`, `Decisions`, `ActionItems`, `OpenRisks`) | Prevents top-k truncation on global aggregation queries |
| **AD-06** | Protocol-based providers (`Gemini` LLM/Embeddings, `Deepgram Nova-3` primary + `Gemini` fallback STT, `Fake*` CI providers) | High-accuracy speaker-diarized audio with zero-friction 1-key fallback and offline CI |
| **AD-07** | Dual cosine + RRF relevance gate + XML `<transcript_excerpts>` isolation + post-generation Citation Verifier | Fixes lexical BM25 false-positive abstention failures and blocks prompt injection/hallucinated citations |
| **AD-08** | Structured JSON logging (`X-Request-ID`), monotonic stage timers, token/cost tracking, PII/secret redactor, `/api/metrics` | Proves production observability & healthcare privacy hygiene without transcript log leaks |
| **AD-09** | Single-command `docker compose up --build` (`postgres`, `backend`, `frontend`) + `/healthz` & `/readyz` | Zero-friction reviewer startup |
| **AD-10** | Lean API-backed Docker containers (no PyTorch/sentence-transformers) + standard env-configured model IDs | Fast builds, clean portability, zero legacy debt |
