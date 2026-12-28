# Literature Domain Contracts (WP2.3)

Implemented in `src/researchforge/literature/contracts.py` (`DomainModel`, `extra="forbid"`, `frozen=True`, UTC timestamps, semver `schema_version`).

Includes: `LiteratureQuery`, `LiteratureSearchRequest`, `LiteratureSearchResult`, `ScientificPaper`, `PaperIdentifier`, `PaperAuthor`, `AuthorAffiliation`, `PublicationVenue`, `PublicationDate`, `PaperAbstract`, `LiteratureProvenance`, `CitationReference`, `CitationResolutionResult`, `DeduplicationDecision`, `DocumentReference`, `DocumentSection`, `DocumentChunk`, `EvidencePassage`, `RetrievalResult`, `ResearchCollection`, `KnowledgeGraphNode`, `KnowledgeGraphEdge`, `RetrievalFailure`, `ProviderResponseMetadata`, and `LiteratureResourceLimits`. Partial metadata is preserved cleanly without fabricating missing fields.
