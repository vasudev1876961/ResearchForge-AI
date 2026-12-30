"""Unit tests for Phase 10.3.1 neural training config, splitting, and notebooks."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from researchforge.neural_training import (
    BINARY_ID_TO_LABEL,
    BINARY_LABEL_TO_ID,
    DEBERTA_DEFAULT_CONFIG,
    SCIBERT_DEFAULT_CONFIG,
    TransformerTrainingConfig,
    build_group_aware_binary_split,
)

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_default_transformer_configs() -> None:
    assert SCIBERT_DEFAULT_CONFIG.model_name == "allenai/scibert_scivocab_uncased"
    assert DEBERTA_DEFAULT_CONFIG.model_name == "microsoft/deberta-v3-small"
    for cfg in (SCIBERT_DEFAULT_CONFIG, DEBERTA_DEFAULT_CONFIG):
        assert cfg.effective_batch_size == 16
        assert cfg.num_labels == 2
        assert cfg.label_to_id == BINARY_LABEL_TO_ID
        assert BINARY_ID_TO_LABEL[0] == "CONTRADICTED"
        assert BINARY_ID_TO_LABEL[1] == "SUPPORTED"
        assert cfg.save_safetensors is True
        assert cfg.trust_remote_code is False
        assert cfg.selection_metric == "macro_f1"


def test_custom_config_effective_batch_size() -> None:
    cfg = TransformerTrainingConfig(
        model_name="allenai/scibert_scivocab_uncased",
        physical_batch_size=4,
        gradient_accumulation_steps=4,
    )
    assert cfg.effective_batch_size == 16


def test_group_aware_binary_split_zero_overlap_and_deterministic() -> None:
    records = [
        {"source_id": f"rec-{i}", "label": "SUPPORTED" if i % 3 else "CONTRADICTED"}
        for i in range(30)
    ]
    group_ids = [f"comp-{i // 3}" for i in range(30)]

    split_a = build_group_aware_binary_split(records, group_ids, val_fraction=0.2, seed=42)
    split_b = build_group_aware_binary_split(records, group_ids, val_fraction=0.2, seed=42)

    assert split_a == split_b
    assert split_a["total_records"] == 30
    assert split_a["total_components"] == 10
    assert split_a["component_overlap"] == 0
    assert split_a["train_count"] + split_a["val_count"] == 30
    assert set(split_a["train_source_ids"]).isdisjoint(set(split_a["val_source_ids"]))
    assert set(split_a["train_labels"]).issubset({"SUPPORTED", "CONTRADICTED"})
    assert set(split_a["val_labels"]).issubset({"SUPPORTED", "CONTRADICTED"})


def test_group_aware_binary_split_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="equal length"):
        build_group_aware_binary_split([{"source_id": "1", "label": "SUPPORTED"}], [])

    with pytest.raises(ValueError, match="val_fraction"):
        build_group_aware_binary_split(
            [{"source_id": "1", "label": "SUPPORTED"}],
            ["g1"],
            val_fraction=0.8,
        )


@pytest.mark.parametrize(
    "notebook_name",
    [
        "ResearchForge_SciBERT_Binary_Training.ipynb",
        "ResearchForge_DeBERTa_Binary_Training.ipynb",
    ],
)
def test_notebooks_valid_json_ast_and_manual_gate(notebook_name: str) -> None:
    nb_path = REPO_ROOT / "notebooks" / notebook_name
    assert nb_path.exists(), f"Missing notebook: {nb_path}"
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    code_cells = [c for c in nb["cells"] if c.get("cell_type") == "code"]
    assert len(code_cells) >= 4

    joined_source = []
    for idx, cell in enumerate(code_cells):
        src = "".join(cell.get("source", []))
        # Skip IPython shell magic lines (`!pip ...`, `%...`) during AST parse.
        clean_lines = [
            line for line in src.splitlines() if not line.lstrip().startswith(("!", "%"))
        ]
        clean_src = "\n".join(clean_lines)
        ast.parse(clean_src, filename=f"{notebook_name}:cell_{idx}")
        joined_source.append(src)

    full_code = "\n".join(joined_source)
    assert "RUN_TRAINING = False" in full_code
    assert "trust_remote_code=False" in full_code
    assert "torch.no_grad()" in full_code
    assert "safetensors" in full_code.lower()
