# Development evidence experiment

All ten frozen development questions were run once with Qwen 2.5 Coder 14B as generator and reviewer, Nomic embeddings, the same pinned repository snapshots, temperature zero, two generation attempts, and the same source context budget. The cross-file flag is the only intended behavior change between the original baseline and read variant. The retrieved source-ID sets match for each answerable case. The backend file hash differs because the baseline predates the experiment hook, so these results are diagnostic and will be rerun under one final code hash before a promotion decision.

| Measure | Original baseline | Bounded cross-file read | Reviewed-source oracle |
| --- | ---: | ---: | ---: |
| Required source ranges indexed | 51/51 | 51/51 | 51/51 |
| Initially retrieved | 49/51 | 49/51 | Supplied, not retrieved |
| Source selection retained | 49/51 | 49/51 | Supplied, not selected |
| Read | 50/51 | 49/51 | 51/51 supplied |
| Generation context includes range | 42/51 | 42/51 | 43/51 |
| Covered answer details | 27/43 | 27/43 | 28/43 |
| Fully adequate answers | 1/7 | 1/7 | 2/7 |
| Unsupported claims | 4 | 4 | 4 |
| Correct guard abstentions | 3/3 | 3/3 | 3/3 |
| Answerable end-to-end p50 | 151.785 s | 129.276 s | 118.701 s |
| Answerable end-to-end p95 | 401.785 s | 324.054 s | 182.013 s |
| Provider-reported total tokens, seven answerable cases | 91,652 | 82,937 | 50,289 |

The cross-file variant adds bounded reads but does not increase labelled context coverage or answer adequacy. Its one additional omission at the read stage is visible in the source trace; original context packing also drops nine labelled ranges. The oracle hands the generator reviewed source definitions without reference answers or detail labels. Its 2/7 adequate answers show an upstream source-use ceiling on these cases, not a deployable retrieval score. It still leaves eight labelled ranges outside serialized context and produces wrong conditions in `topological_generations` and `get_path`. This supports testing both detail planning and narrower claim review.

The original baseline and cross-file runs each include a complete ten-case schedule. The case-level stage, quality, latency, and token deltas are in `crossfile-comparison.json`; the raw model outputs and human-readable reviews are adjacent. Source review was performed by Codex against pinned files, without independent human answer grading. One run per case and only three development repositories leave sampling and language uncertainty. The predeclared development gate rejects the cross-file variant because neither detail coverage nor fully adequate answer count rises; the lower median latency alone cannot promote it.
