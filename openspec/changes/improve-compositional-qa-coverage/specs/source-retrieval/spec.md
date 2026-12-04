# Spec Delta

## ADDED Requirements

### Requirement: Composed behavior evidence includes declaration witnesses
When a question names a configured or composed behavior, the system SHALL support bounded gathering of its assignment or registration declaration and relevant referenced helpers from the same snapshot. Each added range SHALL expose its read reason and relationship evidence. Unresolved names SHALL remain unresolved rather than acquiring an invented target.

#### Scenario: Named composition spans files
- **WHEN** a named assignment composes two imported helpers and the question asks about their order and returned values
- **THEN** the gathered evidence can include the assignment, composition wrapper, and relevant helpers, with their snapshot paths, original ranges, and reasons

#### Scenario: Shadowed helper name
- **WHEN** multiple definitions match a referenced helper and the source cannot establish a unique target
- **THEN** the trace records ambiguous candidates and does not claim a resolved call path

### Requirement: Composition gathering respects source and work limits
The system SHALL enforce configured source-count, relationship-hop, source-token, search-call, and elapsed-work limits for composition gathering. It SHALL record excluded evidence and budget exhaustion, and preserve the existing bounded generation-context limit.

#### Scenario: Nested composition exceeds the hop limit
- **WHEN** following another assigned helper would exceed the configured hop limit
- **THEN** gathering stops at that bound and records the unexpanded relationship

#### Scenario: Source exceeds the remaining context budget
- **WHEN** gathered source cannot fit in the generation context
- **THEN** the diagnostics distinguish gathered evidence from supplied evidence and record the exclusion without claiming complete evidence coverage

### Requirement: Declared composition does not establish runtime execution
The system SHALL distinguish an assignment, import, or hook registration from evidence that the hook executes. Source-based answers about execution SHALL require relevant caller or control-flow evidence; unavailable dynamic dispatch SHALL remain explicitly uncertain.

#### Scenario: Hook is registered but its invocation is unknown
- **WHEN** the available source only assigns a hook to a configuration value
- **THEN** the evidence describes the declared configuration and does not assert that the hook ran in a live process
