# Phase 10.3.1 — Shortcut Learning Investigation

## 1. Matched Paired Prediction Comparisons (`n = 564`)

Source: [`paired_comparison_report.json`](paired_comparison_report.json)

| Comparison (A vs B) | Agreement | Both Correct | Both Incorrect | A-only Correct | B-only Correct | Δ Acc (A − B) |
|---|---:|---:|---:|---:|---:|---:|
| `joint:tfidf_logreg_c0.1` vs `evidence_only:tfidf_logreg_c0.1` | **99.47%** | 363 | 198 | 1 | 2 | −0.001773 |
| `joint:tfidf_logreg_c0.1` vs `claim_only:tfidf_logreg_c0.1` | 76.06% | 294 | 135 | 70 | 65 | +0.008865 |
| `joint:tfidf_logreg_c0.1` vs `claim_only:tfidf_linsvm_c1` | 72.87% | 291 | 120 | 73 | 80 | −0.012411 |
| `joint:tfidf_logreg_c0.1` vs `joint:dummy_majority` | 65.25% | 269 | 99 | 95 | 101 | −0.010638 |

## 2. Root Cause Analysis

Input-length profiling across all `564` gold SciFact binary records:

| Metric | Mean Value |
|---|---:|
| Claim length (characters) | 88.6 |
| Abstract length (characters) | 1,742.9 |
| Claim length (tokens) | 12.2 |
| Abstract length (tokens) | 247.8 |
| **Claim-to-evidence token ratio** | **0.0569 (5.69%)** |

In a flat L2-normalized TF-IDF bag-of-words concatenation (`claim + abstract`), the abstract contributes roughly **94.3%** of tokens and dominates the linear feature vector. As a result, `joint:tfidf_logreg_c0.1` reproduces `evidence_only:tfidf_logreg_c0.1` on **561 of 564 records (99.47%)** with zero meaningful semantic interaction between claim and evidence.

## 3. Architectural Consequence

Scientific claim entailment requires **token-level cross-attention** between the short claim and the scientific abstract so that negation, quantitative mismatch, causal reversal, and scope narrowing are explicitly modeled. This motivates fine-tuning a cross-encoder transformer (`allenai/scibert_scivocab_uncased` and `microsoft/deberta-v3-small`) on external GPU hardware.
