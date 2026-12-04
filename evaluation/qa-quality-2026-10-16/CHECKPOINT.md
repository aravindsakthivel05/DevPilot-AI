# QA quality implementation checkpoint — 2026-10-17

**Completed on 2026-10-19.** Do not follow the historical resume command below. All 19/19 OpenSpec tasks are complete. After the development rejection, the user approved a locked diagnostic holdout run of predicate review. `holdout/REPORT.md` and `holdout/decision.json` publish the complete comparison: both variants cover 4/14 details and 0/2 fully adequate answers, with one correct live-state abstention each. The candidate is not promoted. Both runs and a post-run lock check preserve the backend/model/input hashes. Final verification: 306 tests passed, 1 skipped; Ruff passed. Review the change before archiving. The details below preserve the earlier interruption state for audit.

The OpenSpec change `improve-repository-qa-quality` is paused at the user's request. Do not archive it yet. Tasks 1.1–4.4 are checked off (15/19); tasks 5.1–5.4 remain open in `openspec/changes/improve-repository-qa-quality/tasks.md`.

## Saved state

- The combined development candidate uses `DEVPILOT_QA_DETAIL_PLAN=1` and `DEVPILOT_QA_PREDICATE_REVIEW=1`. Its NetworkX run was interrupted with Ctrl-C after one completed case. `combined-networkx/results.json` contains `networkx-easy`; the in-flight next case was not saved. `combined-source-review.json` has a review for `networkx-easy`. `combined-behavior/` already has its frozen questions and snapshots.
- The runner saves after each completed case and resumes from `results.json` when the questions and backend hashes match. Since this run is incomplete, `backend_unchanged` is not yet present. Do not edit backend Python files before resuming it.
- Paired development baseline and the individual detail-plan and predicate-review candidates have complete results, source reviews, summaries, comparisons, and decision records. Detail plan alone failed the quality gate. Predicate review improved quality but failed the declared latency gate. The combined interaction remains to be measured; no candidate is enabled by default.
- The new holdout is frozen and indexed but has not been run. Preserve it until the development gate selects and locks a candidate. Do not tune from holdout outcomes.
- The last full test suite before the latest comparison-script edits had 303 passed and 1 skipped, and Ruff passed. Focused decision tests passed after those edits. Rerun relevant verification before finalizing tasks 5.1–5.4.

## Resume

From the project root, resume the saved NetworkX run with the same model, snapshot, and flags:

```sh
env DEVPILOT_DATA=.devpilot/networkx-2026-10-06 DEVPILOT_LLM_BASE_URL=http://127.0.0.1:11434/v1 DEVPILOT_LLM_MODEL=qwen2.5-coder:14b DEVPILOT_VERIFY_MODEL=qwen2.5-coder:14b DEVPILOT_EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1 DEVPILOT_EMBEDDING_MODEL=nomic-embed-text:latest DEVPILOT_PROVIDER_TIMEOUT_SECONDS=180 DEVPILOT_VERIFY_CLAIMS=1 DEVPILOT_LANGGRAPH_ENABLED=0 DEVPILOT_LEGACY_EXECUTION=0 DEVPILOT_QA_DETAIL_PLAN=1 DEVPILOT_QA_PREDICATE_REVIEW=1 .venv/bin/python -m scripts.test_new_repositories run --output evaluation/qa-quality-2026-10-16/combined-networkx --split development
```

Then run the same command for Behavior with `DEVPILOT_DATA=.devpilot/behavior-2026-10-05` and output `evaluation/qa-quality-2026-10-16/combined-behavior`. Review the remaining combined answers against their source ranges, summarize and compare the candidate against `paired-baseline`, and apply the frozen development gate. If a candidate passes, lock its hashes before the one-time holdout baseline/candidate run and finish tasks 5.1–5.4. If none passes, retain the existing default and document that decision.

The working tree contains uncommitted changes, including the OpenSpec artifacts and evaluation outputs. Preserve these files when resuming.
