# Approved diagnostic holdout assessment

The user approved continuing to the frozen holdout after the development rejection. Before generating any holdout answers, select the unchanged `predicate-review` variant because it achieved the best development quality (28/43 details, 1/7 fully adequate answers, two unsupported claims). Its 1.5855 latency ratio failed the development gate, and that decision remains binding for promotion.

`assessment-lock.json` records the backend, launcher and runner hashes, frozen questions/rubric, snapshot, model digests, exact common environment, variant flags, and baseline-then-candidate run order. `python -m scripts.prepare_qa_holdout lock` creates this lock; `run --variant baseline` and `run --variant predicate-review` validate it before using the existing evaluation runner. Each variant has one scheduled answer per case, with saved results used to resume interruptions. No candidate or rubric edits are allowed in response to holdout results.

The older runner's coarse symbol-anchor diagnostic represents `_DEFAULT_ON_SETATTR` using its enclosing module and represents several ranges using the same function. Final scoring uses all seven frozen exact source ranges in `qa-cases.json` through the evidence trace, rather than those ancillary anchor counts. Labels and answers receive source review; these are Codex judgments, not independent human grades. Two answerable cases in one repository provide limited evidence.

This assessment is authorized for measurement. Passing the holdout alone cannot promote a candidate that failed development. A later tuning cycle needs a new unseen repository holdout.
