# Repository QA quality benchmark

The October 6 answers are imported into `historical-cases.json`. Its 16 questions, including the two previously published holdout repositories, are regression material. The importer preserves their coarse `case_level_historical` links. `development-cases.json` contains the same ten published development questions with 51 exact source ranges manually linked to their 43 answerable details before candidate trials. The original questions and answer rubric remain fixed.

The new `holdout/qa-cases.json` contains two answerable and one live-state question from attrs at commit `ee66e7274852438cc23d4240a1a9cd632fda8b52`, indexed fingerprint `c4740f85104523b6a0acf907cfa32d2f2018a243eb2751635b8537b7bc16798b`. They were authored and checked before any candidate answer run. `holdout/independent-review.json` records a separate Gemma 12B source-only review. `holdout/review-adjudication.json` explains two false rejections by that reviewer using exact source lines. No independent human reviewed these labels. The holdout has one repository and is too small to establish generalization alone.

`case-freeze.json` pins question, detail, review, commit and snapshot hashes. `comparison-manifest.json` pins the model digests, common run settings and the decision gate. A candidate run must match those inputs and may differ from baseline only in its declared experimental variant. Do not use holdout outputs to tune a candidate or change its rubric. A later tuning cycle needs a new repository holdout.

From the project root, use the project virtual environment:

```sh
.venv/bin/python -m pytest -q tests/test_qa_cases.py
env DEVPILOT_DATA=.devpilot/qa-quality-data .venv/bin/python -m scripts.validate_qa_cases evaluation/qa-quality-2026-10-16/holdout/qa-cases.json evaluation/qa-quality-2026-10-16/holdout/snapshots.json
```

The isolated database and pinned source checkout live under ignored `.devpilot/qa-quality-data` and `.devpilot/qa-quality-checkouts/attrs`. Source and label validation establishes consistent identities and ranges; it does not certify that every interpretation is correct.

## Fresh development baseline

`baseline-networkx/results.json` and `baseline-behavior/results.json` are new runs over the fixed published development questions with the recorded Qwen 14B generator/reviewer and Nomic embeddings. Both runs record unchanged backend hashes. `baseline-source-review.json` contains a fresh source reading of every output; `baseline-summary.json` includes the scored case rows, stage diagnoses, run hashes, and recomputable aggregates. These are development regressions, not unseen holdout results.

Across seven answerable cases, the baseline covers **27/43 required details**, gives **1/7 fully adequate answers**, and retains **four unsupported claims** in two answers. All three live-state questions abstain. Required source ranges reach initial retrieval in **49/51** instances and generation context in **42/51**; only **2/7** answers receive every labelled range in context. These reviewed ranges improve diagnosis, but they may still omit useful source and do not prove entailment. Median answerable end-to-end time is **151.785 seconds** (p95 **401.785 seconds**). The same-model claim reviewer can still accept wrong conditions, as in `topological_generations` and `get_path`.

To verify the report's arithmetic from stored case rows:

```sh
.venv/bin/python -m pytest -q tests/test_qa_baseline_report.py
```

The source reviews here are Codex judgments, not independent human grades. Retrieval presence, citation validity, and model-supported confidence do not prove the answer correct. This baseline report predates the diagnostic holdout assessment described below.

## Evidence experiments

`evidence-experiment.md` compares the original baseline, bounded cross-file read variant, and a reviewed-source-only oracle on the same development questions. The cross-file run has full raw answers, source review, stage summary, and case-level deltas under `crossfile-*`; the oracle has corresponding `oracle-*` files. The cross-file variant covers the same 27/43 details and 1/7 fully adequate answers as the original baseline, so it fails the declared development gain requirement. The oracle supplies reviewed source definitions but still misses important conditions and returns. The original baseline predates the experiment hook, so a final promotion comparison requires a baseline rerun under the final backend hash.

## Paired development decision

The final-hash paired baseline and all scheduled single-change candidates are complete. The additional detail-plan/predicate-review interaction run is also complete. See `development-decision.md` for source-reviewed quality, latency, token cost, and per-case failures, and `development-decision.json` for the machine-readable gate outcome. No candidate passed every predeclared development check. The default answer path remains the baseline; leave the experimental quality flags unset (or set them to `0`) to reproduce it. A user-approved diagnostic holdout assessment followed, as recorded below; that approval did not relax the promotion rules.

## Approved diagnostic holdout follow-up

After the development rejection above, the user approved assessing the unchanged predicate-review candidate on the frozen attrs holdout. `holdout/assessment-lock.json` records the selection, hashes, configuration, and failed development gate before answer generation. `holdout/REPORT.md` publishes the complete paired assessment: both variants cover 4/14 details and 0/2 fully adequate answers, and both correctly abstain on the live-state case. Predicate review also rejects a source-supported partial TypeError claim. Neither promotion gate is relaxed and the baseline remains selected. The holdout has now been evaluated; later tuning requires a new unseen repository holdout.
