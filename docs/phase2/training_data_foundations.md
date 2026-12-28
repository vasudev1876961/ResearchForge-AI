# Training Data Foundations (WP2.25–WP2.26)

Implemented contract definitions in `src/researchforge/literature/training_contracts.py`:
- `QueryDocumentRelevance` (grade `0..3`, provenance, annotator)
- `QueryPassageRelevance` (`is_positive`, `is_hard_negative`, provenance, annotator)
- `ClaimEvidenceTrainingExample` (claim, chunk, `VerificationOutcome`, provenance, license)

No models were trained, no relevance labels were fabricated, and no retrieved text is automatically promoted to supervised ground-truth training data.
