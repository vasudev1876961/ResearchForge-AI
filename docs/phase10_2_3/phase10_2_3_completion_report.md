# Phase 10.2.3 Completion Report

## 1. Verified Artifact Integrity (Byte-Level, No Host `joblib` Deserialization)
- `predictor_macro_f1_et_100.joblib`: **`2,184,323` B**, `sha256: e959d8abf9c736e9394e2e7b5ae91615920cdc3a5ffccb8e85141aeee04f858b` (`MATCH`)
- `predictor_train_seconds_gb_100.joblib`: **`198,701` B**, `sha256: 09a023efc7904cdbf9315ff165f99001db2063bbe97bce248fc51316cb08910e` (`MATCH`)
- `verifier_final_tfidf_logreg_c1.joblib`: **`1,304,308` B**, `sha256: 67331ff1e1b3d75bef6ad492aa1d13eb076e786dbba99c89687ac56327f74f04` (`MATCH`)
- **All 6 CV OOF files verified** (`0` duplicates, exact expected counts, all metrics recomputed from raw OOF predictions).

## 2. Two Root Causes Uncovered & Fixed
1. **Predictor imputer warning `[9 10]`:** Exact indices `hp_min_samples_split` (idx `9`) and `hp_min_samples_leaf` (idx `10`), both 100% `None` in historical data. Removed in **feature schema `v2.1.0`**.
2. **Verifier shortcut learning (CRITICAL):** `303 / 303` (**100%**) of `INSUFFICIENT_EVIDENCE` rows have **`0.0` char empty evidence** (`doc_id='none'`), vs `1,539.0` (`SUPPORTED`) and `1,810.1` (`CONTRADICTED`). Thus `evidence_only` (`0.740158` Macro F1, `1.000` `INSUFFICIENT_EVIDENCE` recall) beats `joint` (`0.736382`; `12` wins vs `5` losses on 865 matched examples). Verifier is **`REJECTED` / `BLOCKED`** from promotion.

## 3. SQLite `v10.0.0` Model Registry
- Registered **3 verified experimental artifacts** (`2` `EVALUATED`, `1` `REJECTED`), **`0` promoted**. Active runtime path remains `deterministic_fallback` / `v0_deterministic_lexical`.

## 4. Deliverables & Selection Guard
- Added `src/researchforge/training/selection.py` (`validate_final_selection`) wired to `--cv-metrics-json` / `--override-reason` in both manual runners.
- Added `tests/unit/test_phase10_2_3.py`.
- All reports written under `docs/phase10_2_3/` and mirrored under `%LOCALAPPDATA%\ResearchForgeAI\phase10_2_3\`.
