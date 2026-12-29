# Predictor Schema Compatibility Report (`v2.0.0` → `v2.1.0`)

- **Removed columns (both 100% `None` in all 241 records):** `hp_min_samples_split` (numeric idx `9`), `hp_min_samples_leaf` (numeric idx `10`).
- **Effective transformed feature space:** Identical — scikit-learn's `SimpleImputer(strategy='median')` previously dropped both columns at fit time (`Skipping features without any observed values: [9 10]`).
- **Categorical encoding & presence indicators:** Unchanged (`model_family`, `modality`, `hp_kernel`, `hp_solver`, `hp_C_present`, `hp_n_estimators_present`, `hp_max_depth_present`, `seed_present`).
- **New `rf_100` final artifact (`v2.1.0`):** `414,531` B, `sha256: 62a5acdc41881912541e619a94cd585f6e00da0e7c95a560fd41bdd5df91db5a`, **`warnings: []`**, `reload_verified: true`.
- **Legacy `et_100` (`v2.0.0`) & `gb_100` (`v2.0.0`):** Preserved untouched in SQLite `v10.0.0` (`EVALUATED`, `is_promoted=False`).
