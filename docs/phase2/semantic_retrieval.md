# Semantic Retrieval Status (WP2.19)

**Status:** **Interface & Test Provider Implemented — Real Pretrained Embedding Model DEFERRED**

- Implemented pluggable `EmbeddingProvider` protocol and cosine similarity ranking (`src/researchforge/literature/semantic.py`).
- Implemented `DeterministicTestEmbeddingProvider` (`is_mock=True`) strictly for CI/unit testing. Results carry `is_mock_semantic=True` so they are **never** presented as real semantic retrieval.
- **Why Deferred:** Host has `4.50 GB` free RAM, no GPU/CUDA, and downloading any pretrained neural embedding model requires explicit user approval under Phase 2 constraints.
