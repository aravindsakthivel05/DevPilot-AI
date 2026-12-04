# Development candidate decision — 2026-10-19

**Follow-up:** after this development decision, the user approved a diagnostic holdout assessment of the unchanged predicate-review candidate. See `holdout/REPORT.md` and `holdout/assessment-lock.json`. The original development rejection below remains binding; the diagnostic assessment also found no adequacy/detail gain and did not promote the candidate.

The paired development comparison used the same ten frozen questions (seven answerable, three live-state guards), repository snapshots, Qwen 14B generator/reviewer, Nomic embeddings, one run per case, review rubric, and final backend hash. `paired-baseline-*` is the baseline under that hash. `detail-plan` and `predicate-review` each enable one intervention; `combined` tests their interaction. The comparison files check identical case/settings hashes and initial retrieved pools, and preserve per-case detail, claim, evidence-stage, latency, and token differences.

| Variant | Covered details | Fully adequate | Unsupported claims | Correct guard abstentions | Answerable p50 | Total model tokens | Development gate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Paired baseline | 26/43 | 0/7 | 4 | 3/3 | 145.178 s | 91,652 | Reference |
| Detail plan | 25/43 | 0/7 | 3 | 3/3 | 122.200 s | 65,986 | Reject: no adequacy or detail gain |
| Predicate review | 28/43 | 1/7 | 2 | 3/3 | 230.182 s | 99,363 | Reject: 1.586× median latency, above 1.2× limit |
| Combined | 25/43 | 0/7 | 4 | 3/3 | 153.991 s | 83,460 | Reject: no adequacy or detail gain |

The source reviews are direct Codex readings of pinned source, not independent human grading. One run per case leaves sampling noise unresolved, and ten published development questions do not establish generalization. The combined run initially recorded two `Operation not permitted` local-model failures under the sandbox. That failed attempt is preserved as `combined-networkx/failed-sandbox-attempt.json`; those two cases were rerun with local Ollama access before scoring. Every final run reports `backend_unchanged: true`.

The combined answer improved `networkx-medium` from one to four covered details, but its RuntimeError wording was too broad. It added wrong conditions in `networkx-hard` (an invalid input method of `unweighted`) and `boltons-path` (integer fallback after a missing key rather than after `TypeError`), and called Tenacity's iterative cause traversal recursive. The paired case differences and exact reviewed claims are in `combined-comparison.json` and `combined-source-review.json`.

No variant passes the frozen development gate. `development-decision.json` records all rejections and leaves the promotion candidate and lock null. At that decision point the attrs holdout was unopened; the later user-approved diagnostic selection and lock are recorded separately in `holdout/assessment-lock.json`. The diagnostic result did not qualify the candidate for promotion. The opt-in flags `DEVPILOT_QA_DETAIL_PLAN`, `DEVPILOT_QA_PREDICATE_REVIEW`, and `DEVPILOT_QA_CROSSFILE_READS` default to `0`; leaving them unset reproduces the baseline path. A future improvement cycle needs a revised candidate, a new paired development comparison, and a new unseen repository holdout.
