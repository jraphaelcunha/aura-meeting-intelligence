# docs/SPEC.md — Aura Meeting Intelligence Specification

> **Selected Option:** Option 3 — Meeting Intelligence System  
> **Working Name:** Aura Meeting Intelligence  
> **Target Audience:** Forward Deployed Engineers, Clinical Operations & Product Leaders

---

## 1. Product Vision

**Aura Meeting Intelligence** is a fullstack AI Meeting Intelligence workbench that ingests timestamped, speaker-labeled meeting transcripts (plus audio recordings via Voice-to-Transcript), extracts structured decisions, action items, and open risks at ingest time, and powers grounded, citation-verified conversational Q&A across single or multiple meetings with transparent execution telemetry.

---

## 2. Core Functional Capabilities

### 2.1 Multi-Format Transcript Ingestion & Validation
- Supports file upload (`.txt`, `.md`, `.vtt`, `.srt`) and raw text paste via UI/API.
- Normalizes common transcript formats into canonical `Utterance` records (`meeting_id`, `turn_index`, `speaker`, `start_sec`, `end_sec`, `timestamp_label`, `text`):
  - `[HH:MM:SS] Speaker: text` and `[MM:SS] Speaker: text`
  - `HH:MM:SS - Speaker: text` and `MM:SS - Speaker: text`
  - `Speaker (MM:SS): text`
  - Standard WebVTT (`.vtt`) and SubRip (`.srt`) cues
- Rejects malformed or empty inputs with explicit HTTP `422` diagnostic errors (never silently indexes garbage).
- Computes a SHA-256 content hash for idempotent re-ingestion so re-uploading the same transcript does not create duplicate meetings or waste embedding API calls.

### 2.2 Voice-to-Transcript Bonus (Audio Upload + Live Browser Mic)
- Accepts audio files (`.mp3`, `.wav`, `.m4a`, `.webm`, max 25 MB) and direct browser microphone recordings via `MediaRecorder`.
- Routes through a pluggable `TranscriptionProvider` (`STT_PROVIDER=auto`):
  - **Primary (High-Precision Diarization):** Deepgram Nova-3 (`diarize=true`, `utterances=true`, `smart_format=true`) producing real speaker-labeled timestamped utterances when `DEEPGRAM_API_KEY` is present.
  - **Seamless Fallback (Single-Key Frictionless Setup):** Gemini Multimodal Audio (`gemini-2.5-flash`) returning structured timestamped speaker turns when only `GEMINI_API_KEY` is configured.
  - **Offline CI Mode:** `FakeTranscriptionProvider` returning deterministic utterances for tests.
- Transcribed utterances feed into the **exact same** canonical parser, structured extractor, and Hybrid RAG pipeline as uploaded text transcripts.

### 2.3 Ingest-Time Structured Artifact Extraction
On every meeting ingest, a Pydantic v2 schema-validated extraction pass persists:
- **Executive Summary** (3–5 sentences + key topics)
- **Ratified Decisions**: `title`, `decision`, `rationale`, `status` (`ratified` vs. `rejected_proposal` vs. `superseded`), `owner`, `timestamp_label`, `verbatim_quote`
- **Action Items**: `task`, `owner`, `due_date`, `priority` (`high` | `medium` | `low`), `status`, `timestamp_label`, `verbatim_quote`
- **Open Risks & Questions**: `description`, `severity`, `raised_by`, `timestamp_label`

Persisting structured artifacts at ingest prevents `top-k` retrieval truncation on global aggregation queries (e.g., *"List every action item assigned to Priya across all meetings"*).

### 2.4 Grounded Conversational Q&A & Observability
- **Scoped Querying**: Filter by `All Meetings`, a single `meeting_id`, and/or `speaker`.
- **Streaming Answers (SSE)**: Real-time token streaming with inline clickable citation pills (`[M1 @ 04:12 | Dr. Vance]`).
- **Groundedness Traffic-Light Badge**: Every response displays `Grounded`, `Partial Evidence`, or `Not Discussed` (triggered by the dual cosine + RRF relevance gate and post-generation citation verifier).
- **Collapsible Execution Trace Drawer**: Per-answer inspection showing:
  - Retrieved chunks with `bm25_score`, `vector_score`, `rrf_score`, and source turn range
  - Latency breakdown (`retrieval_ms`, `llm_ttft_ms`, `llm_ms`, `total_ms`)
  - Token counts (`prompt_tokens`, `completion_tokens`) and estimated USD cost
  - Grounding & citation verification status (`citations_verified`, `unverified_stripped`, `abstention_triggered`)

### 2.5 Healthcare / Life Sciences Hygiene & Export
- **Lightweight PII/PHI Upload Scanner**: Scans uploaded text with regex detectors (email, phone, SSN, MRN-like IDs) and returns a non-blocking privacy warning metadata flag + UI badge so clinical/FDE reviewers see security hygiene upfront.
- **Zero-Transcript-Body Logging Policy**: Structured logs emit IDs, counts, latencies, and scores—never raw transcript text or user PII.
- **1-Click Export**: Export Decisions & Action Items per meeting (or across all meetings) as clean **Markdown** or **JSON**.

---

## 3. 3-Panel FDE Workbench UI Specification

```text
+------------------------+---------------------------------------+-----------------------------------+
| LEFT RAIL (280px)      | CENTER STAGE (Flexible)               | RIGHT INSPECTOR (380-440px)       |
|                        |                                       |                                   |
| [Aura Meeting Intel]   | Scope: [All Meetings v] [Speaker v]   | Tabs:                             |
|                        |                                       | [Transcript][Decisions][Actions]  |
| + Upload Transcript    | Starter Prompt Chips                  | [Risks & Summary]                 |
| + Upload / Record Audio|                                       |                                   |
|                        | Chat Thread:                          | - Synchronized to selected        |
| Search meetings...     |  - Streaming markdown answer          |   meeting or clicked citation     |
|                        |  - Clickable [M1 @ 04:12 | Dr. Vance] | - Clicking a citation pill opens  |
| Meeting List:          |  - Badge: [Grounded] / [Not Discussed]|   that meeting, switches to       |
|  * M1 Kickoff (Mar 03) |  - Collapsible [Execution Trace v]    |   Transcript tab, scrolls to turn |
|  * M2 Compliance (Mar10|                                       |   and highlights it temporarily   |
|  * M3 Readiness (Mar17)| [Ask about discussions, decisions...] | - Export MD / JSON buttons        |
+------------------------+---------------------------------------+-----------------------------------+
```

---

## 4. Pre-Seeded Demo Dataset (`data/demo_transcripts/`)

When `SEED_DEMO_DATA=true` on a fresh database, the backend idempotently seeds **3 chronological synthetic transcripts** from a realistic Digital Health / Life Sciences engagement (**Project Aura — Oncology ePRO Mobile Companion & Clinician Portal for Phase II Trial `ONCO-204`**, fictional sponsor **Veridian Therapeutics** — 100% synthetic, zero real PHI):

- **Recurring Cast**:
  - **Dr. Elena Vance** — VP of Clinical Operations (Sponsor)
  - **Marcus Chen** — Forward Deployed AI/Engineering Lead
  - **Priya Nair** — Regulatory & Quality Assurance Lead
  - **David Morales** — Clinical Data Manager
  - **Dr. Hannah Lindqvist** — Principal Investigator (Meeting 3)
- **3 Chronological Transcripts (~40–50 turns each)**:
  1. `01_onco204_kickoff_discovery_2026-03-03.txt` — Kickoff & Scope Discovery: sets initial May 15 (4-site) target; tentative nightly CSV vs. FHIR R4 spike assigned via 2-turn Q→A coreference to Marcus; rejected brainstorm of AI auto-diagnosis voice diary due to SaMD regulatory risk → ratified structured PRO-CTCAE questionnaires; Priya assigned 21 CFR Part 11 e-signature checklist due March 6.
  2. `02_onco204_compliance_arch_review_2026-03-10.txt` — Architecture & Compliance Review: Marcus reports FHIR R4 benchmark → ratified real-time **HL7 FHIR R4** + immutable audit ledger (superseding Meeting 1's tentative nightly CSV); Priya enforces hard **IRB amendment + signed HIPAA BAA** gate and zero-PHI logging; English + Spanish localization requested with David owning medical translation quotes due March 13.
  3. `03_onco204_pilot_readiness_2026-03-17.txt` — Clinical Site Readiness & Go-Live Gate: Dr. Lindqvist flags elderly oncology patient touch targets + offline symptom caching for infusion-center Wi-Fi dead zones; **superseding launch decision** moves go-live from **May 15 → June 2, 2026** with a phased **2-site initial rollout (Boston & Madrid)**; action items assigned across all 4 attendees (including Priya's CSV IQ/OQ validation protocol due March 27). **Deliberate omissions:** zero mention of dollar budgets, cloud pricing, or Phase III Germany expansion (used to prove negative abstention guardrails).
- **Bonus Audio Script**: `data/demo_transcripts/sample_debrief_script.md` (short 35s hallway debrief reference for testing/recording live Voice-to-Transcript).

---

## 5. Scope Boundaries

| Must-Have MVP | High-ROI Differentiators | Consciously Skipped (Documented for Phase 2) |
|---|---|---|
| Multi-format transcript parser + validation | Deepgram Nova-3 + Gemini Voice-to-Transcript | Login walls / RBAC / multi-tenant billing |
| Turn-aware chunker + Prefiltered Hybrid RRF | Split-pane 3-panel FDE workbench + citation jump | LangGraph multi-agent supervisor graphs |
| Ingest-time Decisions / Actions / Risks | Inline Execution Trace drawer (scores/tokens/cost) | Local GPU PyTorch / PyAnnote diarization |
| Dual relevance gate + XML boundary + Citation Verifier | 2-layer Eval Harness (CI deterministic + E2E live) | Kubernetes / Kafka / Celery worker fleets |
| Docker Compose + pytest + CI + Authorial README | Upload PII/PHI scanner + 1-click MD/JSON export | Standalone MCP server exposure |
