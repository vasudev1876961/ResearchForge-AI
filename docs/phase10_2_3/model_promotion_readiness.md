# Model Promotion Readiness — Phase 10.2.3

| Model | Readiness State | Registry Status (`SQLite v10.0.0`) | Promoted? |
|---|---|---|---|
| `predictor_macro_f1_et_100` | `TRAINED` / `CROSS_VALIDATED` / `ARTIFACT_VERIFIED` (grouped in-domain only) | `EVALUATED` | **No** (`deterministic_fallback` active) |
| `predictor_train_seconds_gb_100` | `TRAINED` / `CROSS_VALIDATED` / `ARTIFACT_VERIFIED` (superseded by `rf_100`) | `EVALUATED` | **No** |
| `verifier_final_tfidf_logreg_c1` | `TRAINED` / `ARTIFACT_VERIFIED` / **`BLOCKED`** (empty-evidence shortcut) | `REJECTED` | **No** (`v0_deterministic_lexical` active) |

**Active promotions: `0`.** None of the current models are classified as production-ready.
