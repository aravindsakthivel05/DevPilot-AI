# Spec Delta

## ADDED Requirements

### Requirement: Behavior checklists bind requested details to source and claims
The system SHALL expose bounded checklist items for requested conditions, arguments, results, exception paths, and alternatives. Items SHALL have stable identifiers, snapshot-bound source references when available, and links to actual draft claims. Their state SHALL distinguish missing evidence, supported explanation, omitted explanation, and uncertain support without representing checklist coverage as proof.

#### Scenario: Helper call omits the returned value
- **WHEN** supplied source establishes a requested helper return but the draft only names the helper
- **THEN** its return item records an omitted explanation rather than being marked covered solely because the helper is cited

#### Scenario: Required source is unavailable
- **WHEN** a requested branch cannot be established from supplied source
- **THEN** the corresponding item records missing evidence and no source-backed answer is fabricated

### Requirement: Completeness review preserves sound partial claims
The system SHALL distinguish an individually supported claim from completeness of the requested explanation. It SHALL not discard a source-supported claim solely because another requested detail is missing or an equivalent source condition uses different wording. Rejected or uncertain claims SHALL retain inspectable reasons and source coordinates.

#### Scenario: Exception translation is paraphrased accurately
- **WHEN** source catches an unpacking failure and raises a different exception, and a draft correctly describes the arity error outcome
- **THEN** the review does not reject that outcome solely because the prose lacks the literal caught-exception identifier; missing translation details remain separate checklist gaps

#### Scenario: Broader predicate changes the meaning
- **WHEN** a claim extends an outcome beyond its source-supported condition
- **THEN** the review rejects or qualifies the claim and identifies the conflicting or missing source condition

### Requirement: Omission repair is source supported and bounded
The system SHALL permit at most one omission repair within two total generation attempts. Repair SHALL target requested gaps supported by available evidence, retain supported claims unless an explicit source-backed correction is approved, and stop at configured call, token, and time limits. Unsupported gaps SHALL remain unresolved.

#### Scenario: Repair adds a missing return value
- **WHEN** the first accepted draft omits a requested return value that supplied source establishes
- **THEN** one repair can add that cited explanation while retaining other supported claims

#### Scenario: Repair drops correct information
- **WHEN** a repair removes a supported condition without an approved source-backed correction
- **THEN** that repair does not silently replace the retained answer

#### Scenario: No repair budget remains
- **WHEN** the generation-attempt or remaining resource limit is reached
- **THEN** the answer returns retained supported claims with explicit unresolved checklist items and records the stopping reason
