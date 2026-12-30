# Kaggle Execution Guide — Phase 10.3.1 Binary Verifier

1. Create a **private** Kaggle Dataset and upload `%LOCALAPPDATA%\ResearchForgeAI\exports\ResearchForge_SciBERT_Training.zip` (`296,782` bytes, SHA-256 `a6e05071eec3f0446dc6298d5a5917d5f6ab4c2d90fd657111d21f07f5172b12`).
2. Import `notebooks/ResearchForge_SciBERT_Binary_Training.ipynb` or `notebooks/ResearchForge_DeBERTa_Binary_Training.ipynb` into a new Kaggle Notebook.
3. Attach the private dataset under **Add Input**, enable **Accelerator: GPU T4 x2** (or **P100**), and enable **Internet** only to pull the official Hugging Face checkpoint (`allenai/scibert_scivocab_uncased` or `microsoft/deberta-v3-small`).
4. Point the dataset path variable to `/kaggle/input/<your-dataset-slug>/ResearchForge_SciBERT_Training.zip` (or the extracted directory).
5. Execute all pre-training verification cells and confirm `train=450`, `val=114`, `component_overlap=0`.
6. Set `RUN_TRAINING = True` manually to start training.
7. Download all output artifacts from `/kaggle/working/` into `%LOCALAPPDATA%\ResearchForgeAI\phase10_3_1\external_runs\` for independent audit.
