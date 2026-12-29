# Scientific Verifier Evaluation Protocol — Phase 10.2.2

```mermaid
flowchart LR
    A["SciFact v1.0 (1,189 rows)"] --> B["Official Split Isolation"]
    B --> C["train: 868 -> dedup -> ~865"]
    B --> D["dev: 321 (HELD OUT; prior exposure noted)"]
    C --> E["Connected Claim-Doc Components (629, max=10)"]
    E --> F["5-Fold GroupKFold (0 claim / 0 doc CV overlap)"]
    F --> G["joint vs claim_only vs evidence_only"]
    G --> H["Final Refit -> dev eval -> Frozen 60-case check"]
```

- **Sentinel exclusion:** `doc_id == "none"` is excluded from bipartite graph edges so unlinked `INSUFFICIENT_EVIDENCE` claims do not collapse into one component.
- **Overlap transparency:** `0` claim overlap and `0` real doc overlap across CV folds; `110` real shared `doc_id`s exist between official `train` and official `dev` in the original SciFact release.
- **Safety metrics:** Primary metric `macro_f1`; mandatory safety metrics `false_support_rate`, `false_contradiction_rate`, and `insufficient_evidence_recall` via `compute_verifier_metrics`.
- **Hybrid precedence:** Learned Verifier **never** overrides deterministic numerical discrepancies, artifact-integrity failures, or missing source provenance.
