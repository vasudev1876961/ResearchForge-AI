# Phase 10.3.1 — Binary Verifier Independent Evaluation

## 1. Persisted Artifact Verification

All three binary scientific verifier cross-validation runs executed by the user were independently audited against persisted files under `%LOCALAPPDATA%\ResearchForgeAI\phase10_2_6\binary_verifier\output\`:

| Text Mode | OOF File | SHA-256 | Rows | Expected | Duplicates | CV Runtime (s) |
|---|---|---|---:|---:|---:|---:|
| `joint` | `binary_verifier_joint_oof_predictions.jsonl` | `e00b9f0f9f38e36090fa9c7b730adb6f880d73b8ffed8d7b158cace1525f8945` | 2,820 | 2,820 | 0 | 7.673 |
| `claim_only` | `binary_verifier_claim_only_oof_predictions.jsonl` | `23bdfdad57ac8c10a8c56fb2c4bacf29deae4f79f2e4eb0f6a71139b424e4695` | 2,820 | 2,820 | 0 | 0.728 |
| `evidence_only` | `binary_verifier_evidence_only_oof_predictions.jsonl` | `d5874205ac82088930fbce3358a6fba3729d9bdfa1b1ab4cec5fa5a75e225a4c` | 2,820 | 2,820 | 0 | 7.125 |

- **Total persisted OOF rows:** `8,460` (`564 × 5 × 3`, `0` duplicates).
- **Fold alignment:** `identical_folds_across_all_modes = true` (5 grouped folds over `325` connected components).
- **Dataset:** SciFact binary scientific entailment (`564` source-annotated gold records: `370` `SUPPORTED`, `194` `CONTRADICTED`; `0` weak negatives).

## 2. Complete 15-Combination Leaderboard

Source: [`binary_candidate_leaderboard.csv`](binary_candidate_leaderboard.csv)

| Rank | Mode | Candidate | Fold Mean Acc | Fold Mean Macro F1 | Pooled Acc | Pooled Macro F1 | False Support Rate | False Contradiction Rate |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | `evidence_only` | `tfidf_logreg_c0.1` | 0.647140 | **0.601498** | 0.647163 | 0.610518 | 0.505155 | 0.272973 |
| 2 | `joint` | `tfidf_logreg_c0.1` | 0.645370 | **0.599869** | 0.645390 | 0.608088 | 0.510309 | 0.272973 |
| 3 | `claim_only` | `tfidf_linsvm_c1` | 0.657617 | **0.599669** | 0.657801 | 0.599619 | 0.597938 | 0.208108 |
| 4 | `evidence_only` | `tfidf_logreg_c1` | 0.650664 | 0.599149 | 0.650709 | 0.607568 | 0.536082 | 0.251351 |
| 5 | `joint` | `tfidf_logreg_c1` | 0.645354 | 0.593100 | 0.645390 | 0.602116 | 0.541237 | 0.256757 |
| 6 | `claim_only` | `tfidf_logreg_c1` | 0.643521 | 0.589908 | 0.643617 | 0.591768 | 0.582474 | 0.237838 |
| 7 | `claim_only` | `tfidf_sgd_log` | 0.678824 | 0.589822 | 0.679078 | 0.589904 | 0.690722 | 0.127027 |
| 8 | `claim_only` | `tfidf_logreg_c0.1` | 0.636441 | 0.581341 | 0.636525 | 0.584840 | 0.587629 | 0.245946 |
| 9 | `joint` | `tfidf_linsvm_c1` | 0.636457 | 0.575287 | 0.636525 | 0.579941 | 0.608247 | 0.235135 |
| 10 | `evidence_only` | `tfidf_linsvm_c1` | 0.631084 | 0.564478 | 0.631206 | 0.565021 | 0.649485 | 0.221622 |
| 11 | `joint` | `tfidf_sgd_log` | 0.648767 | 0.493422 | 0.648936 | 0.494129 | 0.860825 | 0.083784 |
| 12 | `evidence_only` | `tfidf_sgd_log` | 0.646966 | 0.485816 | 0.647163 | 0.487205 | 0.871134 | 0.081081 |
| 13 | `joint` | `dummy_majority` | 0.655831 | 0.395327 | 0.656028 | 0.396146 | 1.000000 | 0.000000 |
| 14 | `claim_only` | `dummy_majority` | 0.655831 | 0.395327 | 0.656028 | 0.396146 | 1.000000 | 0.000000 |
| 15 | `evidence_only` | `dummy_majority` | 0.655831 | 0.395327 | 0.656028 | 0.396146 | 1.000000 | 0.000000 |

## 3. Disposition

The classical TF-IDF binary verifier does **not** outperform its `evidence_only` or `claim_only` shortcut baselines and exhibits high false-support rates (`50.5%–59.8%` for the top three models). It is retained strictly as a historical research baseline. **Do not final-fit or promote** any classical binary verifier candidate.
