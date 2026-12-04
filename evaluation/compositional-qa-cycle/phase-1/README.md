# Compositional QA improvement cycle — Phase 1

This directory prepares the benchmark for `improve-compositional-qa-coverage`.
Phase 1 authors and reviews source labels, indexes pinned snapshots, and freezes
inputs and the future comparison. It runs **zero baseline or candidate QA answer
trials**. Accuracy has not yet improved or been measured in this cycle.

## Dataset

| Role | Repositories | Answerable questions | Live-state guards | Atomic answer details |
| --- | --- | ---: | ---: | ---: |
| Development | click, werkzeug, pluggy | 12 | 3 | 92 |
| Fresh holdout | blinker, cachetools | 6 | 2 | 39 |
| Seen regression | attrs | 2 | 1 | 21 |

There are 26 questions, 152 answer details, and six separate abstention labels.
All snapshots have ready semantic indexes in the isolated
`.devpilot/compositional-qa-data/devpilot.sqlite3` database. Checkouts and the
database are local ignored artifacts; retain them to resume source validation.
`snapshots.json` pins commits, fingerprints, repository IDs and index status:

| Repository | Commit |
| --- | --- |
| click | `2247b35ea1c47c727d7a06e51fa280e12a863ff6` |
| werkzeug | `594452f6a4fe4de38a544962fbf04bfc9d37fbc2` |
| pluggy | `60b15251ee18560f781c557b6b9ef3de4d786bee` |
| blinker | `c3364059663df1ddce32799d6b1922af89a345f6` |
| cachetools | `eba200635273fe45b67e669b84cb45f995b27c24` |
| attrs | `ee66e7274852438cc23d4240a1a9cd632fda8b52` |

The history inventory scanned 467 prior evaluation files and records repository
references and hashes from 250 of them. It conservatively counts even unscored
references as seen. Blinker and cachetools were absent from this recorded project
history; they are disjoint from development and regression repositories.
“Unseen” concerns this project's evaluated answer outputs, not model training
data. Holdout source and labels are reviewed now; holdout QA answers remain closed
until a candidate passes the development gate. Do not use holdout labels for
implementation choices, retrieval tuning, or inference prompts.

## Development coverage

| Pattern | Development repositories |
| --- | --- |
| Assignment configuration | click, pluggy, werkzeug |
| Composed hooks | click, pluggy |
| Helper argument/value flow | click, pluggy, werkzeug |
| Pass-through/no-op | click, pluggy, werkzeug |
| Alias/name mapping | click, pluggy, werkzeug |
| Exception translation | click, werkzeug |
| Constructor keyword expansion | click, werkzeug |

Ten of twelve answerable development questions use multiple definitions; six
span files. `coverage-matrix.json` is the machine-readable validation result.

## Source labels and compatibility

`case-definitions.json` is the authored source rubric. Materialized v2 case files
attach source ownership, line coordinates, and exact numbered-line hashes to
each fact. Independently omittable conditions, arguments, return paths, aliases,
and caught/raised exceptions have separate detail IDs. Evidence ranges retain
their structural context; executable witness lines omit comments, whitespace,
and actual Python docstrings. Some witnesses include an entire short definition.

`backend/qa_atomic.py` reports both exact-range and executable-witness presence.
Neither line presence nor a model's verdict proves semantic support or execution.
Structural headers are source witnesses, not proof of runtime dispatch. The
existing v1 case validation/scorer remains unchanged.

The attrs questions and source fingerprints match the published assessment.
`regression-map.json` maps all 14 original detail IDs to 21 finer facts, preserving
the ten missing/four covered classification. Future reports must score both
rubrics, preserve the original four details and the valid TypeError outcome,
and keep attrs outside the new-development quality numerator. Twelve historical
input/result files are protected by `historical-input-lock.json`; the published
4/14 coverage and 0/2 adequate result has not been rescored or replaced.

Codex authored labels from pinned source. A separate local `gemma3:12b` model
reviews source witnesses and each proposed label without generated QA answers.
`independent-source-review.json` preserves verdicts, usage, model digest, and
superseded drafts. `source-adjudication.json` records source-based resolutions
of disagreements. This is separate model review, **not independent human
review**. Shared model biases, source interpretation errors, a small Python-only
sample, and untested dynamic behavior remain limitations.

## Frozen comparison

`freeze.json` hashes cases, witnesses, provenance, source/schema tools, settings,
gates, and the exact schedule. Validation rejects drift; never rebuild frozen
labels in place. Model digests are the installed Qwen2.5-Coder 14B generator and
answer reviewer, Nomic embeddings, and Gemma source-label reviewer in
`settings.json`. No model change or context-window increase is an intervention.

The common settings retain hybrid retrieval, limit 8, hops 2, temperature 0,
4,096 source tokens, and 8,192 context tokens. Composition gathering is bounded
to 12 sources, two hops, 6,000 estimated tokens, two extra searches and a
cooperative 1,000 ms deadline. Planned QA bounds are 600 seconds/question,
180 seconds/request, two generations, five provider calls including selection
and review, and one omission retry. These intervention switches and additional
enforcement are implemented in later phases; their presence in this manifest
does not mean the current backend implements them.

The exact `run-schedule.json` has:

- **216 case runs**: 18 development/regression cases × three repeats × baseline
  plus three separate interventions (composition, checklist, review/repair).
  This includes 168 answerable runs and 48 guards, with varied ordering.
- An optional interaction trial remains unscheduled. It requires a documented
  mechanism from the separate trials and an exact schedule before any extra
  answer. One such three-repeat trial would add 54 runs, 42 answerable.
- **16 gated holdout runs**: eight cases × baseline and the eligible locked
  candidate, once each (12 answerable). With no eligible candidate, run none.

All paired variants must use the same final backend/runner hashes, cases, rubric,
model digests and common settings. Phase 5 locks that final code after Phases 2–4;
Phase 1 freezes inputs, not code that has yet to be implemented. The runner must
reject ambient setting overrides, capture effective settings/cache state and
retain failed or unavailable scheduled outcomes. No best-of retries.

Development eligibility requires positive detail and adequacy gains, both in at
least two of three repeats; no worse unsupported claims, false abstentions or
false rejections; no lost correct abstentions; and answerable p50 latency at most
1.2× baseline. Both attrs answers must satisfy all 14 original details without
unsupported claims in at least two repeats, retain the original four, and avoid
false rejection of the correct TypeError claim. Holdout has the same quality and
latency direction gates, assessed once. Both stages must pass for promotion.
The exact rules are in `settings.json`; inconsistent small gains are inconclusive.

### Planned local cost

The previous attrs assessment had answerable medians around 195–234 seconds.
Applying that rough range to 168 answerable runs gives **about 9–11 hours** for
the main comparison, before output source review and other overhead. An optional
42-answer interaction adds roughly 2.3–2.7 hours; the gated 12-answer holdout
adds roughly 39–47 minutes. These are planning estimates from a tiny prior sample,
not performance promises. At the declared 600-second question ceiling, 168
answerable runs alone could consume 28 hours. Hardware load, model loading,
cache state and failures affect duration. Phase 1 does not run this schedule.

## Validate and resume

From the project root, with the existing local database retained:

```sh
.venv/bin/python -m scripts.validate_compositional_benchmark
.venv/bin/python -m scripts.freeze_compositional_benchmark
.venv/bin/python -m scripts.register_compositional_regressions
.venv/bin/python -m pytest -q
.venv/bin/ruff check backend scripts tests
openspec validate improve-compositional-qa-coverage --strict
```

The freeze command verifies an existing lock without replacing it. Authoring and
materialization scripts refuse to rebuild frozen labels. Indexing and label
review use a local provider, but the validation commands above do not request
model answers. The runner and live digest preflight for QA trials belong to
Phase 5.

See `CHECKPOINT.md` and `checkpoint.json` for completion evidence. The next
unfinished work is **Phase 2: bounded evidence gathering**. Resume in the Codex
chat with `$openspec-apply-change improve-compositional-qa-coverage` and request
Phase 2 only. Do not paste that skill invocation into zsh.
