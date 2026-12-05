## ADDED Requirements

### Requirement: Paired generated-patch evaluation
The system SHALL compare retrieval and source-budget variants on pinned coding tasks, recording reviewed range recall before and after context selection, provider token counts where available, and offline test outcomes for generated patches.

#### Scenario: Paired coding attempts
- **WHEN** the same task runs under different retrieval modes or budgets
- **THEN** each attempt uses the same task prompt, model configuration, and independent grading tests, and the report exposes paired metric differences

#### Scenario: Unverified patch
- **WHEN** the baseline fails to reproduce the reviewed regression, the provider is unavailable, or tests cannot run
- **THEN** the report identifies the unavailable outcome and never counts it as a passing patch
