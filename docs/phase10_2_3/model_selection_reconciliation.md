# Model Selection Reconciliation — Phase 10.2.3

| Component | Saved Artifact | CV Winner | Verdict | Refit Needed? |
|---|---|---|---|---|
| **Predictor `macro_f1`** | `et_100` (`2.18 MB`, `sha256: e959d8ab...`) | Grouped: **`et_100`** / LODO: **`model_family_median`** | Keep `et_100` for **in-domain** grouped config prediction; use `model_family_median` for **unseen datasets**. | Optional (only if refreshing on `v2.1.0` schema without `[9, 10]` warning). |
| **Predictor `train_seconds`** | `gb_100` (`198 KB`, `sha256: 09a023ef...`) | LODO: **`rf_100`** (`0.034115` vs `0.036494`) | **`rf_100` outperforms saved `gb_100`** across MAE, RMSE, and R². | **Yes** — manual `--selected-candidate rf_100`. |
| **Verifier `joint`** | `tfidf_logreg_c1` (`1.30 MB`, `sha256: 67331ff1...`) | Joint: **`tfidf_logreg_c0.1`** / Overall: **`evidence_only` (`0.740158`)** | **BLOCKED (`REJECTED`)** — confirmed empty-evidence shortcut (`100%` of `INSUFFICIENT_EVIDENCE` rows have `0` chars evidence). | **No TF-IDF refit until dataset shortcut is fixed.** |

All future `--mode final` calls now enforce `validate_final_selection` (`--cv-metrics-json` + explicit `--override-reason` if choosing a non-winning candidate).
