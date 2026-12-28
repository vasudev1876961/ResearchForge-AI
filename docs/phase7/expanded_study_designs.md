# Expanded Optimization Benchmark Redesign (Gate 16 — NOT Executed)

Three bounded alternatives designed from measured Phase 6 pilot runtime (`6.42s`/trial mean wall time, `0.007s`/trial train time, `1` concurrent container):

| Design | Scope | Optimization Trials | Baseline + Final Evals + Repro | Total Runs | Est. Wall Time | Worst-Case Budget | Est. Artifacts |
|---|---|---|---|---|---|---|---|
| **Design A (Breadth-first)** | 3 datasets × 3 models × 2 strategies × 10 trials × 1 seed | `180` | `9 + 18 + 1 = 28` | `208` | ~`22 min` | `3.47 h` | ~`11 MB` |
| **Design B (Recommended — Repeated-study comparison)** | 2 datasets (`breast_cancer`, `digits`) × 2 models (`logistic_regression`, `svm`) × 2 strategies × 10 trials × **3 independent seeds** | `240` | `6 + 12 + 1 = 19` | `259` | ~`28 min` | `4.32 h` | ~`14 MB` |
| **Design C (Training-data collection)** | 4 datasets × 4 models × 1 strategy (`random_search`) × 15 trials | `240` | `0` | `240` | ~`26 min` | `4.00 h` | ~`13 MB` |

**Recommendation:** **Design B** provides valid repeated-study statistical pairing across 3 independent study seeds instead of treating correlated trials inside a single seed as independent replicates. **None of these designs are authorized for execution yet.**
