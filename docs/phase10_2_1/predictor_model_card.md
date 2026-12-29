# Model Card — ResearchForge Experiment Predictor (Draft / Unregistered)

- **Component:** `EXPERIMENT_PREDICTOR`
- **Selected Exploratory Candidates:** `et_100` (`macro_f1`), `gb_100` (`train_seconds`)
- **Lifecycle Status:** `CROSS_VALIDATION_COMPLETED` / `FINAL_FITTING_REQUIRED` / `NOT_REGISTERED` / `NOT_PROMOTED`
- **Artifact Status:** No serialized final model artifact exists yet.
- **Execution Environment:** Hardened WSL2 Docker sandbox (`researchforge-sandbox:phase4.1`, `scikit-learn==1.6.1`, `1` CPU, `512 MiB` RAM, no network).
- **Training Domain:** 4 classical tabular classification datasets (`breast_cancer`, `wine`, `digits`, `iris`), 5 algorithms (`logistic_regression`, `random_forest`, `svm`, `decision_tree`, `dummy`).
- **Active Features (4):** `n_samples`, `n_features`, `n_classes`, `model_id` (strictly pre-execution).
- **Intended Use:** Exploratory pre-execution estimate of expected `macro_f1` and CPU `train_seconds` for small classical tabular classification jobs on equivalent hardware.
- **Prohibited Assumptions / Out-of-Scope:** Must **not** be extrapolated to CNNs, transformers, LLMs, GPU training, regression, or large datasets (`n_samples > 5000`, `n_features > 200`). Uncalibrated point estimates only.
- **Active Fallback:** `deterministic_fallback` (honest abstention) remains active by default.
