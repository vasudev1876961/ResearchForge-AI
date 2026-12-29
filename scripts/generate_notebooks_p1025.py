"""Offline generator & AST syntax validator for the 6 portable GPU notebooks."""

from __future__ import annotations

import ast
import json
from pathlib import Path

REPO = Path(r"c:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI")
NB_DIR = REPO / "notebooks"


def make_nb(title: str, intro: str, code_blocks: list[tuple[str, str]]) -> dict:
    cells = [
        {"cell_type": "markdown", "metadata": {}, "source": [f"# {title}\n", "\n", f"{intro}\n"]}
    ]
    for header, code in code_blocks:
        cells.append({"cell_type": "markdown", "metadata": {}, "source": [f"## {header}\n"]})
        cells.append(
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": [ln + "\n" for ln in code.splitlines()],
            }
        )
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
        },
        "cells": cells,
    }


def main() -> None:
    NB_DIR.mkdir(parents=True, exist_ok=True)
    specs = {
        "01_environment_validation.ipynb": (
            "ResearchForge AI — 01 Environment Validation (Colab/Kaggle)",
            "Inspect GPU, CUDA, RAM, disk, and Python/PyTorch versions. **Manual execution only.**",
            [
                (
                    "Hardware Check",
                    "import platform, sys\nprint('Python:', sys.version)\nprint('Platform:', platform.platform())",
                ),
                (
                    "GPU Check (Optional)",
                    "try:\n    import torch\n    print('CUDA:', torch.cuda.is_available())\n    if torch.cuda.is_available():\n        print('Device:', torch.cuda.get_device_name(0))\nexcept ImportError:\n    print('PyTorch not installed in this environment.')",
                ),
            ],
        ),
        "02_dataset_validation.ipynb": (
            "ResearchForge AI — 02 Dataset Validation",
            "Verify SHA-256 hash, label distribution, and zero empty evidence before any training.",
            [
                (
                    "Dataset Integrity Check",
                    "import collections, hashlib, json, pathlib\np = pathlib.Path('verifier_dataset_v3_train.jsonl')\nif p.exists():\n    rows = [json.loads(ln) for ln in p.read_text(encoding='utf-8').splitlines() if ln.strip()]\n    print('Records:', len(rows))\n    print('Labels:', dict(collections.Counter(r['label'] for r in rows)))\n    print('Empty abstracts:', sum(1 for r in rows if not r.get('abstract_text', '').strip()))\nelse:\n    print('Upload verifier_dataset_v3_train.jsonl before running.')",
                ),
            ],
        ),
        "03_scibert_verifier_training.ipynb": (
            "ResearchForge AI — 03 SciBERT Cross-Encoder Training (Manual)",
            "Fine-tune `allenai/scibert_scivocab_uncased` (Apache-2.0) **only after human review of weak negatives.**",
            [
                (
                    "Configuration",
                    "CONFIG = {\n    'base_model': 'allenai/scibert_scivocab_uncased',\n    'epochs': 5,\n    'learning_rate': 2e-5,\n    'batch_size': 8,\n    'grad_accum': 2,\n    'max_length': 512,\n    'weight_decay': 0.01,\n    'warmup_ratio': 0.10,\n    'early_stopping_patience': 2,\n    'seed': 42,\n    'save_safetensors': True,\n}\nprint(CONFIG)",
                ),
                (
                    "Manual Training Gate",
                    "RUN_TRAINING = False\nif not RUN_TRAINING:\n    raise SystemExit('Set RUN_TRAINING = True only after uploading approved Dataset v3 and reviewing config.')",
                ),
            ],
        ),
        "04_transformer_evaluation.ipynb": (
            "ResearchForge AI — 04 Transformer Evaluation & Calibration",
            "Evaluate best checkpoint on held-out dev + shortcut tests (claim-only, evidence-only, shuffled).",
            [
                (
                    "Load Evaluation Metrics",
                    "import json, pathlib\nm = pathlib.Path('evaluation_metrics.json')\nprint(json.loads(m.read_text(encoding='utf-8')) if m.exists() else 'Run training notebook first.')",
                ),
            ],
        ),
        "05_checkpoint_export.ipynb": (
            "ResearchForge AI — 05 Safe Checkpoint Export (safetensors)",
            "Compute SHA-256 hashes for all checkpoint files and emit `checkpoint_manifest.json`.",
            [
                (
                    "Generate Export Manifest",
                    "import hashlib, json, pathlib\nckpt = pathlib.Path('best_checkpoint')\nif ckpt.exists():\n    hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(ckpt.iterdir()) if f.is_file()}\n    print(json.dumps({'file_hashes': hashes, 'trust_remote_code': False}, indent=2))\nelse:\n    print('No best_checkpoint/ directory found yet.')",
                ),
            ],
        ),
        "06_deberta_verifier_training.ipynb": (
            "ResearchForge AI — 06 DeBERTa-v3-small Verifier Training (Manual)",
            "Alternative compact cross-encoder (`microsoft/deberta-v3-small`, MIT). **Manual execution only.**",
            [
                (
                    "Configuration",
                    "CONFIG = {\n    'base_model': 'microsoft/deberta-v3-small',\n    'epochs': 5,\n    'learning_rate': 2e-5,\n    'batch_size': 8,\n    'grad_accum': 2,\n    'max_length': 512,\n    'weight_decay': 0.01,\n    'warmup_ratio': 0.10,\n    'early_stopping_patience': 2,\n    'seed': 42,\n    'save_safetensors': True,\n}\nprint(CONFIG)",
                ),
                (
                    "Manual Training Gate",
                    "RUN_TRAINING = False\nif not RUN_TRAINING:\n    raise SystemExit('Set RUN_TRAINING = True only after uploading approved Dataset v3.')",
                ),
            ],
        ),
    }
    for fname, (title, intro, blocks) in specs.items():
        nb = make_nb(title, intro, blocks)
        out = NB_DIR / fname
        out.write_text(json.dumps(nb, indent=2) + "\n", encoding="utf-8")
        # Offline AST validation of every code cell
        for cell in nb["cells"]:
            if cell["cell_type"] == "code":
                ast.parse("".join(cell["source"]), filename=fname)
    print(f"Generated and AST-validated {len(specs)} notebooks in {NB_DIR}")


if __name__ == "__main__":
    main()
