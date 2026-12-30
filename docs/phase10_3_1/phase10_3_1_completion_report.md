# Phase 10.3.1 Completion Report — Binary Verifier Audit & Transformer Training Readiness

## 1. Summary

Phase 10.3.1 independently audited all `8,460` persisted binary verifier OOF predictions, identified the quantitative root cause of shortcut learning, implemented optional dependency-isolated transformer training utilities, generated two complete AST-validated external GPU notebooks, and built a reproducible portable training package. No model training, refitting, neural downloads, cloud uploads, or GitHub pushes were executed.

## 2. Key Verified Findings

- **Persisted OOF audit:** `8,460` rows across 3 modes × 5 candidates × 564 gold records (`0` duplicates, identical connected-component folds across all modes).
- **Best classical models (fold-mean Macro F1):**
  - `evidence_only` / `tfidf_logreg_c0.1`: `0.601498` (Acc `0.647140`)
  - `joint` / `tfidf_logreg_c0.1`: `0.599869` (Acc `0.645370`)
  - `claim_only` / `tfidf_linsvm_c1`: `0.599669` (Acc `0.657617`)
- **Shortcut root cause:** `joint:tfidf_logreg_c0.1` agrees with `evidence_only:tfidf_logreg_c0.1` on **99.47%** (`561/564`) of predictions because the mean claim-to-evidence token ratio is **0.0569** (`12.2` vs `247.8` tokens). Flat TF-IDF concatenation drowns out the claim.
- **Decision:** Retain classical binary verifier as historical research baseline only; do **not** final-fit or promote.

## 3. Deliverables Created

- Optional package: `src/researchforge/neural_training/{__init__,configuration,splitting}.py` (zero `torch`/`transformers` import requirement)
- Notebooks (AST-validated, `RUN_TRAINING = False` manual gate):
  - `notebooks/ResearchForge_SciBERT_Binary_Training.ipynb`
  - `notebooks/ResearchForge_DeBERTa_Binary_Training.ipynb`
- Portable ZIP: `%LOCALAPPDATA%\ResearchForgeAI\exports\ResearchForge_SciBERT_Training.zip`
  - Size: `296,782` bytes
  - SHA-256: `a6e05071eec3f0446dc6298d5a5917d5f6ab4c2d90fd657111d21f07f5172b12`
  - Records: `564` gold `CC-BY-4.0` SciFact binary records (`0` weak negatives)
  - Split: `train=450` (`SUPPORTED: 300`, `CONTRADICTED: 150`), `val=114` (`SUPPORTED: 70`, `CONTRADICTED: 44`), `component_overlap=0`
- Documentation & evidence under `docs/phase10_3_1/`:
  - `binary_training_inventory.json`
  - `binary_candidate_leaderboard.csv`
  - `paired_comparison_report.json`
  - `portable_training_package_manifest.json`
  - `scibert_configuration.json`, `deberta_configuration.json`
  - `binary_independent_evaluation.md`
  - `shortcut_learning_investigation.md`
  - `transformer_training_protocol.md`
  - `google_colab_execution_guide.md`
  - `kaggle_execution_guide.md`
  - `manual_training_commands.md`
- Tests: `tests/unit/test_phase10_3_1.py` and import boundary update in `tests/unit/test_import_boundaries.py`.

## 4. Next Gate

**Manual external GPU training gate.** Upload the portable ZIP and either notebook to Google Colab or Kaggle, verify SHA-256 and split counts, set `RUN_TRAINING = True`, and return the actual output artifacts for Phase 10.3.2 evaluation.
