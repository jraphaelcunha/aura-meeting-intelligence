# Workflow: RAG & Prompt Evaluation Loop

Use this workflow whenever modifying chunking sizes/overlap, RRF weights, relevance thresholds, system prompts, or citation verification logic.

1. **State the Hypothesis**
   - Write down the single metric or failure mode you are targeting (e.g., improving `E2` multi-turn coreference or `E7` negative abstention accuracy).
2. **Capture Baseline Scorecard**
   - Run `python -m evals.runner` (and `--live` if evaluating prompt/LLM changes) and note baseline `recall_at_5`, `mrr`, `abstention_accuracy`, and `citation_validity_rate`.
3. **Make One Controlled Change**
   - Avoid changing chunk size, retrieval thresholds, and prompt wording simultaneously so regressions remain attributable.
4. **Re-Run & Compare**
   - Re-run `python -m evals.runner` (plus `pytest backend/tests/test_guardrails.py`).
   - Accept the change ONLY if target metrics improve without regressing `cross_meeting_leakage_pct` (`0%`) or `citation_validity_rate` (`100%`).
5. **Document Trade-Offs**
   - Record meaningful findings (e.g., threshold tuning between recall and abstention) in `README.md` / `docs/ARCHITECTURE.md`.
