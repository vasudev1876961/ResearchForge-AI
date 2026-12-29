# Remaining Intelligence Component Dataset Status — Phase 10.2.1 (Gate 17)

| Component | Current Verified Records | Status | Next Approved Step |
|---|---:|---|---|
| **Experiment Predictor** | `241` verified Docker observations (`204` with `features.observed_macro_f1`) | `TRAINING_DATA_READY` | Persist OOF predictions, add hyperparameter features, final refit (manual). |
| **Scientific Verifier** | `1,189` `SciFact v1.0` (`868` train + `321` dev, `CC-BY-4.0`) + `5` deterministic claims | `SPLIT_CORRECTION_REQUIRED` | Retrain strictly on `train` (868) grouped by `claim_id`; keep `dev` (321) held out. |
| **Router** | `2` Phase 6 pilot records (`router_training_records`, non-optimal manual selections) | `ACQUISITION_PENDING` | Acquire licensed comparative routing/tool-selection benchmark or log multi-agent routing outcomes. |
| **Debugger** | `12` synthetic controlled failure fixtures + `17` `BugsInPy` project metadata entries (`MIT`) | `ACQUISITION_PENDING` | Acquire bug-level diagnostic metadata only (no repo execution or patch execution). |
| **Scientific Embeddings** | `0` acquired training pairs | `ACQUISITION_PENDING` | Acquire `SciDocs` (verified training split only, no eval leakage) under existing 512 MiB budget. |
| **Scientific LLM** | `0` acquired instruction pairs | `ACQUISITION_PENDING` | Acquire `QASPER` (`CC-BY-4.0`) under existing 512 MiB budget (currently `3.1 MB` / `0.58%` used). |
| **OpenML Metadata** | `50` `OpenML-CC18` task-3 run metadata entries (`CC-BY-4.0`, no accuracy targets) | `METADATA_ONLY` | Filter/fetch runs with actual observed evaluation metrics and compatible schemas. |
