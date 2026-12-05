## Why
DevPilot can measure what a model reads, but existing comparisons stop at Q&A quality. A paired patch benchmark can measure how source coverage and token use relate to test outcomes.

## What Changes
- Compare retrieval modes and source budgets on the same pinned coding tasks.
- Record evidence coverage, provider token counts, and offline regression outcomes per attempt.
- Include a reproducible synthetic smoke dataset and run instructions.

## Capabilities
### Modified Capabilities
- `research-evaluation` adds paired measurement of generated patches.

## Impact
Adds an offline evaluation command, fixture metadata, and tests.
