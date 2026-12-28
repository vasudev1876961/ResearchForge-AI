# Hybrid Retrieval Status (WP2.20)

Implemented in `src/researchforge/literature/hybrid.py`:
- `fuse_rrf()`: Reciprocal Rank Fusion (`k=60`) preserving per-strategy `lexical_score`, `semantic_score`, and `is_mock_semantic`.
- `fuse_weighted()`: Min-max normalized weighted linear fusion.
- **Honest Fallback:** When semantic results are empty, both functions return lexical results unchanged with `strategy=LEXICAL` (never mislabeling lexical-only results as `HYBRID`).
- Real hybrid quality evaluation remains **deferred** until a real pretrained embedding model is approved and installed.
