# Training Observability Specification — Phase 10.2.3

- **Classical ML (implemented in `scripts/sandbox_jobs/`):** prints component, mode, protocol, record count, feature count, candidate index/total, fold index/total, MAE/RMSE/R² (or accuracy/Macro F1), fit duration, ETA, warnings, and for `--mode final` artifact name, bytes, SHA-256, and reload verification. Persists `*_fold_metrics.json`, `*_oof_predictions.jsonl`, and `*_manifest.json`.
- **Future Neural Networks (reserved, not yet implemented):** epoch/total, batch/total, batch size, learning rate, optimizer, scheduler, train/val loss, train/val accuracy, Macro F1, precision, recall, GPU VRAM, epoch duration, ETA, best checkpoint, and early stopping status.
- **Policy:** Never fabricate epochs, batch sizes, or loss curves for classical algorithms.
