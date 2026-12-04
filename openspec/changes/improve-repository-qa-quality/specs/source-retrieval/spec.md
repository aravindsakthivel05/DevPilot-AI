# Spec Delta

## ADDED Requirements

### Requirement: Cross-file evidence reads remain bounded and attributable
The system SHALL gather question-relevant source across files within configured read and context limits, retaining each source's snapshot identity, path, range, read reason, and any established relationship. It SHALL distinguish a possible identifier match from a proven call or dispatch relationship.

#### Scenario: Question spans caller and helper
- **WHEN** a question needs a caller condition and a helper result located in different indexed files
- **THEN** a bounded investigation can include both source ranges and show why each was read

#### Scenario: Ambiguous cross-file identifier
- **WHEN** an identifier has multiple plausible definitions and no established target
- **THEN** the evidence trace labels the match as ambiguous instead of reporting a proven call path

#### Scenario: Read budget exhausted
- **WHEN** relevant candidates exceed the configured read or context limit
- **THEN** the investigation stops within that limit and records that evidence was omitted by the budget

### Requirement: Evidence trace distinguishes candidate and supplied source
The system SHALL expose which snapshot sources were indexed, retrieved as candidates, selected for reading, and supplied to answer generation, including the reason a candidate was excluded when known.

#### Scenario: Retrieved source is not in the answer context
- **WHEN** a source is retrieved but dropped during source selection or context packing
- **THEN** the trace identifies the last stage that retained it and the applicable exclusion or budget reason
