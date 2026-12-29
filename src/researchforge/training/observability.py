"""Reusable neural/classical training observability logger (Phase 10.2.4)."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class EpochMetricRecord:
    """Structured epoch-level metrics (never fabricated for non-iterative models)."""

    epoch: int
    total_epochs: int
    train_loss: float | None = None
    val_loss: float | None = None
    train_accuracy: float | None = None
    val_accuracy: float | None = None
    precision: float | None = None
    recall: float | None = None
    macro_f1: float | None = None
    learning_rate: float | None = None
    grad_norm: float | None = None
    gpu_memory_mb: float | None = None
    cpu_memory_mb: float | None = None
    elapsed_seconds: float | None = None
    eta_seconds: float | None = None
    is_best_checkpoint: bool = False
    early_stopping_status: str = "active"


class TrainingHistoryLogger:
    """Persists training_history.json, training_history.csv & training_events.jsonl."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._records: list[dict[str, Any]] = []

    def log_epoch(self, rec: EpochMetricRecord) -> str:
        payload = asdict(rec)
        payload["timestamp_utc"] = datetime.now(UTC).isoformat()
        self._records.append(payload)
        events_path = self.output_dir / "training_events.jsonl"
        with events_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload) + "\n")
        return (
            f"Epoch {rec.epoch}/{rec.total_epochs} | "
            f"train_loss={rec.train_loss} val_loss={rec.val_loss} "
            f"macro_f1={rec.macro_f1} lr={rec.learning_rate} "
            f"best={rec.is_best_checkpoint} es={rec.early_stopping_status}"
        )

    def flush(self) -> None:
        (self.output_dir / "training_history.json").write_text(
            json.dumps(self._records, indent=2) + "\n", encoding="utf-8"
        )
        if self._records:
            fieldnames = list(self._records[0].keys())
            with (self.output_dir / "training_history.csv").open(
                "w", newline="", encoding="utf-8"
            ) as fh:
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(self._records)
