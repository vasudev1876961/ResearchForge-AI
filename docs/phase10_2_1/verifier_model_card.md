# Model Card — ResearchForge Scientific Verifier (Draft / Do Not Promote)

- **Component:** `SCIENTIFIC_VERIFIER`
- **Selected Exploratory Candidate:** `tfidf_logreg_c1` (`TfidfVectorizer(ngram_range=(1,2), max_features=20000)` + `LogisticRegression(C=1.0, max_iter=1000, class_weight="balanced", random_state=42)`)
- **Lifecycle Status:** `CROSS_VALIDATION_COMPLETED` / `LEAKAGE_RISK_FOUND` / `DO_NOT_PROMOTE`
- **Artifact Status:** No serialized final model artifact exists yet.
- **Dataset:** `SciFact v1.0` (`CC-BY-4.0`), 1,189 normalized claim–evidence records (868 official `train` + 321 official `dev`).
- **Intended Use:** Advisory textual claim–evidence classification **only after** leak-free retraining on official `train` grouped by `claim_id`, held-out `dev` evaluation, shortcut-learning diagnostics, and probability calibration.
- **Prohibited Assumptions:** Must **never** override artifact-integrity failures, deterministic numerical discrepancies, execution security policies, or missing source provenance. Raw `predict_proba` outputs are **not** automatically calibrated confidence.
- **Active Fallback:** `v0_deterministic_lexical` (exact-match + honest abstention) remains active by default.
