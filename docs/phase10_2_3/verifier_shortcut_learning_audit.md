# Scientific Verifier Shortcut-Learning Audit — Phase 10.2.3

## **Critical Finding: Confirmed Dataset-Artifact Shortcut (`BLOCKED` From Promotion)**

Recomputed directly from persisted OOF predictions (`865` deduplicated official SciFact `train` records, `628` connected claim↔doc components, `5` folds, `0` duplicates):

| Mode | Winner | Fold-Mean Accuracy | Fold-Mean Macro F1 | Pooled Macro F1 | `INSUFFICIENT_EVIDENCE` Recall |
|---|---|---:|---:|---:|---:|
| **`evidence_only`** | `tfidf_logreg_c0.1` | **0.772254** | **0.740158** | **0.743678** | **1.000000** |
| **`joint`** | `tfidf_logreg_c0.1` | 0.764162 | 0.736382 | 0.738846 | 0.986799 |
| **`claim_only`** | `tfidf_logreg_c1` | 0.523700 | 0.493457 | 0.493812 | 0.768977 |

## Exact Measured Root Cause (`scifact_train.jsonl`)
| Label | Records | Mean Evidence Length (Chars) | Empty / Placeholder Evidence | `doc_id == "none"` |
|---|---:|---:|---:|---:|
| `INSUFFICIENT_EVIDENCE` | `303` | **`0.0`** | **`303` (100.0%)** | **`303` (100.0%)** |
| `SUPPORTED` | `369` | `1,539.0` | `0` | `0` |
| `CONTRADICTED` | `193` | `1,810.1` | `0` | `0` |

**Paired comparison (`tfidf_logreg_c0.1`, 865 matched examples):**
- Both correct: `656` | Both wrong: `192`
- `joint` correct & `evidence_only` wrong: **`5`**
- `evidence_only` correct & `joint` wrong: **`12`** (`accuracy delta = -0.008092`)

**Scientific conclusion:** The TF-IDF classifier trivially separates `INSUFFICIENT_EVIDENCE` by checking for empty evidence (`1.00` recall in `evidence_only`!). Adding claim tokens introduces noise rather than genuine claim–evidence verification. **Do NOT promote** any TF-IDF Verifier trained on empty-evidence `INSUFFICIENT_EVIDENCE` rows. Fix requires pairing `INSUFFICIENT_EVIDENCE` claims with **non-empty retrieved distractor abstracts** and evaluating a compact cross-encoder/transformer alongside a binary `SUPPORTED` vs `CONTRADICTED` check.
