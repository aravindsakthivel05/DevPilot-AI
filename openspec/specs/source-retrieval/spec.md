# source-retrieval Specification

## Purpose

Source retrieval locates bounded, snapshot-specific evidence for repository questions and exposes enough provenance and diagnostics to inspect the result.

## Requirements

### Requirement: Retrieval offers distinct evidence modes
The system SHALL support lexical, semantic, graph, and hybrid retrieval over an indexed repository, returning ranked source entities with their stored identity and source locations.

#### Scenario: Hybrid evidence request
- **WHEN** a user retrieves evidence for a question from a ready repository in hybrid mode
- **THEN** the response contains ranked entities from the indexed snapshot with paths, symbol identities, and original source ranges

### Requirement: Embedding availability is explicit
The system SHALL report when semantic retrieval cannot run with a complete compatible embedding corpus and SHALL allow lexical or graph-backed retrieval to remain usable without embeddings.

#### Scenario: Semantic mode has no embeddings
- **WHEN** semantic-only retrieval is requested without a ready compatible embedding corpus
- **THEN** the request reports semantic unavailability rather than claiming semantic results

#### Scenario: Hybrid mode has no embeddings
- **WHEN** hybrid retrieval is requested without usable embeddings
- **THEN** available lexical and graph evidence can still be returned with a warning or indicator that semantic evidence was not used

### Requirement: Graph evidence is bounded and traceable
The system SHALL expand established repository relationships from selected seeds within the requested hop bound and expose the relationship path used for graph-derived evidence.

#### Scenario: Graph expansion
- **WHEN** a graph or hybrid request expands a retrieved seed
- **THEN** added evidence has a bounded path of stored relationships rather than an inferred runtime call chain

### Requirement: Retrieval diagnostics distinguish stages
The system SHALL expose retrieval settings, ranked candidates, scores or similarities, graph paths, and stage timings so users can inspect why evidence was selected.

#### Scenario: Inspect a retrieval trace
- **WHEN** a retrieval request records a trace
- **THEN** the trace separates lexical, semantic, graph, fusion, and reranking information where those stages ran
