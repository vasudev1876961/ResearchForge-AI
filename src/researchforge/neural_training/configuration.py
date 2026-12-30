"""Typed configuration contracts for optional neural verifier fine-tuning (Phase 10.3.1)."""

from __future__ import annotations

from pydantic import Field

from researchforge.core.models import DomainModel

BINARY_LABEL_TO_ID: dict[str, int] = {"CONTRADICTED": 0, "SUPPORTED": 1}
BINARY_ID_TO_LABEL: dict[int, str] = {0: "CONTRADICTED", 1: "SUPPORTED"}


class TransformerTrainingConfig(DomainModel):
    """Serializable config for Colab/Kaggle SciBERT or DeBERTa cross-encoder training."""

    model_name: str = Field(min_length=1)
    task: str = "binary_scientific_entailment"
    num_labels: int = Field(default=2, ge=2)
    label_to_id: dict[str, int] = Field(default_factory=lambda: dict(BINARY_LABEL_TO_ID))
    epochs: int = Field(default=5, ge=1, le=50)
    physical_batch_size: int = Field(default=8, ge=1, le=128)
    gradient_accumulation_steps: int = Field(default=2, ge=1, le=32)
    learning_rate: float = Field(default=2e-5, gt=0.0, lt=1.0)
    optimizer: str = "AdamW"
    weight_decay: float = Field(default=0.01, ge=0.0, le=1.0)
    max_seq_length: int = Field(default=512, ge=64, le=1024)
    warmup_ratio: float = Field(default=0.10, ge=0.0, le=0.5)
    gradient_clipping: float = Field(default=1.0, gt=0.0)
    early_stopping_patience: int = Field(default=2, ge=1, le=20)
    selection_metric: str = "macro_f1"
    seed: int = Field(default=42, ge=0)
    save_safetensors: bool = True
    trust_remote_code: bool = False

    @property
    def effective_batch_size(self) -> int:
        return self.physical_batch_size * self.gradient_accumulation_steps


SCIBERT_DEFAULT_CONFIG = TransformerTrainingConfig(
    model_name="allenai/scibert_scivocab_uncased",
)

DEBERTA_DEFAULT_CONFIG = TransformerTrainingConfig(
    model_name="microsoft/deberta-v3-small",
)
