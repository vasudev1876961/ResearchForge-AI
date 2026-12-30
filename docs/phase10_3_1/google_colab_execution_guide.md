# Google Colab Execution Guide — Phase 10.3.1 Binary Verifier

1. Open [Google Colab](https://colab.research.google.com/) and upload one of:
   - `notebooks/ResearchForge_SciBERT_Binary_Training.ipynb`
   - `notebooks/ResearchForge_DeBERTa_Binary_Training.ipynb`
2. Select **Runtime → Change runtime type → T4 GPU** (or better).
3. Upload `%LOCALAPPDATA%\ResearchForgeAI\exports\ResearchForge_SciBERT_Training.zip` to the Colab session (`/content/ResearchForge_SciBERT_Training.zip`) or Google Drive.
4. Run the setup, extraction, and verification cells in order.
5. Verify the printed ZIP SHA-256 matches `a6e05071eec3f0446dc6298d5a5917d5f6ab4c2d90fd657111d21f07f5172b12` and split counts show `train=450`, `val=114`, `component_overlap=0`.
6. When ready to train manually, change `RUN_TRAINING = False` to `RUN_TRAINING = True` in the training cell and execute it.
7. Download the generated output archive (`metrics.json`, `oof_predictions.jsonl`, training curves PNG, best `safetensors` checkpoint, and reproducibility manifest) and place it under `%LOCALAPPDATA%\ResearchForgeAI\phase10_3_1\external_runs\`.
8. Do **not** promote the model automatically; share the actual metrics so ResearchForge can audit and compare against the `0.6015` TF-IDF baseline.
