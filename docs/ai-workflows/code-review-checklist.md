# Workflow: Code Review & Anti-Slop Checklist

Run this audit before closing any sprint phase or opening a Pull Request.

- [ ] **Layer Isolation:** Does `domain/` remain 100% free of SQLAlchemy, FastAPI, and LLM SDK imports?
- [ ] **Hybrid Query Correctness:** Does PostgreSQL retrieval apply `meeting_id` and `speaker` filters inside `WITH prefiltered AS (...)` *before* `ts_rank_cd` and `<=>` vector ranking?
- [ ] **Abstention & Grounding:** Are both `RAG_MIN_COSINE_SCORE` and `RAG_MIN_RRF_SCORE` enforced so BM25 keyword matches on common words cannot bypass refusal?
- [ ] **Prompt-Injection Boundary:** Are all retrieved excerpts wrapped inside `<transcript_excerpts>` XML tags with untrusted-data framing?
- [ ] **Citation Integrity:** Does the post-generation citation verifier validate every emitted `[M# @ MM:SS | Speaker]` against retrieved context?
- [ ] **Privacy & Secret Hygiene:** Are logs strictly free of raw transcript text, PII/PHI, and API keys? Are error messages sanitized?
- [ ] **Restraint Check:** Zero dead code, zero unused dependencies (no PyTorch/`sentence-transformers`), zero `TODO` placeholders, and zero mocked/skipped tests claimed as full passes.
- [ ] **Live Verification:** If DB migrations or SQL changed, were they verified against a real Docker `pgvector/pgvector:pg16` container in addition to SQLite unit tests?
