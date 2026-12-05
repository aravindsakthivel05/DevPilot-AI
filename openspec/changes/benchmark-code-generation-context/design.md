## Context
DevPilot already retrieves repository evidence, validates model edits, and verifies patches in disposable containers.

## Decisions
- Use a CLI with snapshot fingerprints, reviewed source ranges, and separate grading tests.
- Reuse production retrieval and edit validation. Use one structured patch request with a fixed prompt template and a measured, bounded evidence list. Grading inputs remain outside the prompt.
- Compare lexical and hybrid retrieval at multiple source budgets. Report indexed ranges recovered, prompt ranges supplied, provider usage, and paired pass outcomes.
- Run trusted grading tests on an unchanged snapshot first. Grade generated code only in the offline runner.

## Risks
A fixture run establishes that the pipeline works and illustrates differences. Generalization requires more independent tasks and repeated runs.
