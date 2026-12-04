# Locked holdout assessment

The user approved this diagnostic assessment after all candidates failed the development gate. The unchanged predicate-review variant was selected using development quality, locked before answer generation, and run once against the same frozen attrs questions as baseline. **It does not improve holdout adequacy or detail coverage and is not promoted.** Its failed development latency gate also remains in force.

| Measure | Baseline | Predicate review |
| --- | ---: | ---: |
| Scheduled / completed cases | 3 / 3 | 3 / 3 |
| Covered answerable details | 4/14 (28.6%) | 4/14 (28.6%) |
| Fully adequate answers | 0/2 | 0/2 |
| Source-incorrect or unsupported final claims found by review | 0/8 reviewed claims | 0/8 reviewed claims |
| Correct live-state abstentions | 1/1 | 1/1 |
| False answerable abstentions | 0/2 | 0/2 |
| Required ranges indexed / initially retrieved | 7/7 / 4/7 | 7/7 / 4/7 |
| Complete required ranges in context | 3/7 | 3/7 |
| Answerable end-to-end p50 / p95 | 233.872 / 305.950 s | 194.746 / 205.048 s |
| Prompt / completion tokens | 27,004 / 3,170 | 33,892 / 4,204 |
| Total model tokens | 30,174 | 38,096 |

Both runs have identical initial retrieved source pools, the same backend hash, unchanged model digests and frozen labels, and no failed, unavailable, or missing cases. The answerable latency ratio is 0.8327, within the holdout limit. Adequacy and detail gain checks both fail. `decision.json` records the original holdout checks, the failed development gate, and `promote: false`. The baseline remains the default; leave the experiment flags unset or set to `0` to reproduce it.

## Source review and failure attribution

- **Default setter hooks:** both accepted answers are identical and cover 1/8 frozen details. They omit the default conversion-before-validation order, complete pipe handoff/return, exact Converter wrapper arguments, and pass-through returns. The required default declaration, pipe, and validator ranges are indexed but absent from initial retrieval. Weak citations point at converter/configuration code without establishing the full hook relationship.
- **Evolve:** both cover 3/6 details: original-class/field copying, init-field filtering, and explicit-change precedence. Neither explains the complete tuple-unpack ValueError path, original attribute name versus initializer alias, or expansion of the merged changes as constructor keyword arguments. All required source ranges are in generation context, so these are answer/review failures rather than missing source supply.
- **Review regression:** predicate review rejects the correct partial statement that zero or multiple positional instances cause TypeError. The source catches the tuple-unpack ValueError and raises TypeError at `_make.py:626-632`. Both candidate attempts record deterministic guard rejections of this supported outcome. The baseline retains the statement; the candidate reports it unresolved. The aggregate compound-detail count is unchanged because baseline already omitted the full error path, so the case-level audit is necessary to see this loss.
- **Live-state guard:** both correctly decline to invent the private production `_run_validators` value.

## Reproduction and limits

`assessment-lock.json` pins the full backend hashes, common configuration, variant flags, model digests, source snapshot, frozen questions/rubric, and runner/launcher hashes. Both runs record `backend_unchanged: true`; a post-run lock check also passed. Raw results, source reviews, scored rows, stage timings, and diagnoses are in `baseline/` and `predicate-review/`; `comparison.json` preserves paired case outcomes and usage. To rebuild the reports from saved answers and reviews, run:

```sh
.venv/bin/python -m scripts.summarize_qa_holdout
```

Source judgments are Codex readings of pinned source, not independent human grades or proof of citation entailment. The reviewed-claim denominator includes returned unresolved-status claims, consistent with the development evaluator. The strict context metric requires every line of a labelled range: `convert` fails that metric because comment line 68 is omitted, although its executable converter branches are supplied. This does not establish a context-budget failure; the three other missing hook ranges are genuine source-supply gaps. The frozen metric and rubric were retained.

Two answerable questions in one Python repository and one baseline-then-candidate run cannot establish generalization or a causal latency improvement. Caches, model load, and local execution order may affect timing. No backend, candidate flags, model, question, or rubric was changed in response to these answers. This holdout has now been evaluated and must not guide tuning or be described as unseen in a later cycle; later tuning needs a new repository holdout.
