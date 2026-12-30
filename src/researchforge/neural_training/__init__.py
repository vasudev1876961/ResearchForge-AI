"""Optional dependency-isolated neural verifier training configs & splits (Phase 10.3.1)."""

from researchforge.neural_training.configuration import (
    BINARY_ID_TO_LABEL,
    BINARY_LABEL_TO_ID,
    DEBERTA_DEFAULT_CONFIG,
    SCIBERT_DEFAULT_CONFIG,
    TransformerTrainingConfig,
)
from researchforge.neural_training.splitting import build_group_aware_binary_split

__all__ = [
    "BINARY_ID_TO_LABEL",
    "BINARY_LABEL_TO_ID",
    "DEBERTA_DEFAULT_CONFIG",
    "SCIBERT_DEFAULT_CONFIG",
    "TransformerTrainingConfig",
    "build_group_aware_binary_split",
]
