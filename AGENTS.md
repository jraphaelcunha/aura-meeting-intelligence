# AGENTS.md — Engineering Contract & AI-Assisted Development Rules

> **Project:** Aura Meeting Intelligence (Fullstack AI Meeting Intelligence System)  
> **Architecture Standard:** Clean Architecture + Spec-Driven Development (SDD)  
> **Last Updated:** 2026-12-03

---

## 1. Mandatory Reading Order Before Any Code Edit

Every contributor or autonomous agent MUST read these files before modifying code:
1. `PROJECT_STATE.md` — current phase status, locked decisions (`AD-01`..`AD-10`), and exit gates
2. `AGENTS.md` — non-negotiable engineering invariants and boundaries
3. `docs/SPEC.md` — product scope, 3-panel UI spec, demo dataset, and explicit non-goals
4. `docs/ARCHITECTURE.md` — module tree, DB schema, REST/SSE contracts, and `AD-01`..`AD-10`
5. `docs/TESTS.md` — 4-layer test & evaluation suite and CI gates

Follow the operational workflows in `docs/ai-workflows/`:
- `implement-feature.md` for all new features and endpoints
- `rag-eval-loop.md` for any change to chunking, retrieval, prompts, or thresholds
- `code-review-checklist.md` prior to marking any phase complete

---

## 2. Clean Architecture Layering Rules

Dependency direction MUST flow strictly inward:

```text
api/ (FastAPI routes, SSE, HTTP DTOs)
  └──► services/ (use-cases, RAG orchestration, extraction, guardrails, telemetry)
         └──► domain/ (pure Pydantic v2 models, transcript parsers, chunkers, business rules — ZERO I/O)
adapters/ (Postgres/pgvector repositories, Gemini, Deepgram, Fake CI providers)
  └──► implements protocols defined in domain/ or services/
```

- `domain/` MUST NEVER import FastAPI, SQLAlchemy, `google-genai`, `httpx`, or filesystem/env side effects.
- `services/` MUST depend on `Protocol` interfaces (`LLMProvider`, `EmbeddingProvider`, `TranscriptionProvider`, `MeetingRepository`), never concrete SDK clients.
- `core/` holds typed `pydantic-settings` configuration, structured JSON logging, and request-ID context.

---

## 3. Non-Negotiable Technical Invariants

1. **Strict Pydantic v2 Contracts**: Validate all API payloads, config, parsed utterances, extracted artifacts, and SSE frames with Pydantic v2. Never silently index malformed transcripts; return clear 422 validation errors.
2. **Speaker-Turn-Aware Chunking**: Group contiguous utterances into **300–450 token** windows with **1–2 utterance overlap**. NEVER split mid-utterance. Prepend a compact contextual header (`Meeting: <title> (<date>) | Speakers: <list> | <start>-<end>`) to the embedded chunk text while preserving structured metadata (`meeting_id`, `speakers[]`, `start_sec`, `end_sec`, `utterance_start_idx`, `utterance_end_idx`).
3. **Prefiltered Hybrid Retrieval (RRF)**: In PostgreSQL, ALWAYS apply `meeting_id` and `speaker` metadata filters inside a `WITH prefiltered AS (...)` CTE **before** `websearch_to_tsquery`/`ts_rank_cd` lexical scoring and `<=>` cosine vector ranking, then fuse via `FULL OUTER JOIN` Reciprocal Rank Fusion (`k=60`). For `All Meetings` queries, enforce per-meeting diversity caps and sort assembled context chronologically by `(meeting_date, start_sec)`.
4. **Defense-in-Depth Grounding & Guardrails**:
   - Wrap retrieved transcript context inside explicit `<transcript_excerpts>...</transcript_excerpts>` XML boundaries with strict system instructions treating excerpts as untrusted data.
   - Apply the dual relevance gate (`RAG_MIN_COSINE_SCORE` + `RAG_MIN_RRF_SCORE`) so lexical BM25 keyword noise cannot bypass abstention on out-of-scope questions.
   - Run the post-generation **Citation Verifier** to confirm every `[Meeting @ MM:SS | Speaker]` citation corresponds to an actually retrieved chunk/utterance; strip or flag unverified citations.
5. **Privacy & Security Hygiene**:
   - NEVER log raw transcript bodies, user PII/PHI, or API keys in structured logs or HTTP error responses.
   - Run the lightweight upload PII/PHI regex scanner on ingest and surface a non-blocking warning badge in the UI/API metadata.
   - Keep secrets strictly in `.env` (never committed, never exposed via `NEXT_PUBLIC_*`).
6. **No Over-Engineering**:
   - Do NOT introduce LangGraph supervisor/multi-agent graphs, Celery/Redis/Kafka, Kubernetes manifests, local GPU/PyTorch models (`sentence-transformers`, `pyannote`), or login/RBAC walls.
   - Keep Docker images lean and single-command (`docker compose up --build`).
7. **Zero-Excuse Verification Rule**:
   - Never report a task, test, or phase as passing unless you executed the exact verification command after your final edit and observed **exit code 0** with real output (`ruff`, `pytest`, `tsc --noEmit`, `npm run build`, and live Docker `pgvector` checks).
