# Workflow: Implement Feature (SDD)

Use this workflow for every backend or frontend feature.

1. **Sync with Spec & Architecture**
   - Read `PROJECT_STATE.md`, `docs/SPEC.md`, and `docs/ARCHITECTURE.md` for the target module and API/DB contract.
2. **Define Contracts First**
   - Add or update Pydantic v2 schemas (`backend/app/domain/models.py`) or TypeScript types (`frontend/src/lib/types.ts`) before writing business logic.
3. **Write a Failing Test First (TDD)**
   - Add focused unit/integration test coverage in `backend/tests/` using `Fake*` providers and SQLite in-memory DB.
   - Confirm the new test fails for the expected reason before implementing.
4. **Implement Cleanly Within Layer Boundaries**
   - Keep `domain/` free of I/O, keep `services/` coupled only to `Protocol` interfaces, and avoid duplicating logic.
   - Never log raw transcript text, PII/PHI, or API keys.
5. **Verify End-to-End**
   - Backend: `ruff check backend evals` and `pytest backend/tests -m "not live_pg and not live_eval"`.
   - Frontend: `npx tsc --noEmit` and `npm run build`.
   - Update `PROJECT_STATE.md` only after real exit-code-0 output is observed.
