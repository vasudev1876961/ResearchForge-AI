# Mandatory Manual Training and Live Monitoring Policy

**Status:** Active for all current and future ResearchForge AI phases (Phase 10+)

1. Do not automatically initiate model training, retraining, fine-tuning, or large-scale scientific training experiments without explicit user authorization.
2. Implement and validate the required training scripts, configurations, dataset loaders, and evaluation pipelines first.
3. Provide complete, ready-to-paste PowerShell commands for the user to manually initiate training through the terminal, preserving the approved sandbox or training environment.
4. Expose configurable training parameters through CLI arguments or versioned configuration files.
5. Display detailed real-time terminal progress, including epochs, batches, loss, metrics, learning rate, resource utilization, elapsed time, and estimated remaining time, wherever applicable.
6. For traditional machine learning models, display algorithm-specific progress, iterations, cross-validation folds, and training duration.
7. Implement checkpoint saving, best-model selection, early stopping, interruption handling, and resume support where applicable.
8. Export actual training history, evaluation metrics, model configurations, checkpoints, resource measurements, and reproducibility manifests.
9. Clearly distinguish training metrics, validation metrics, and final held-out test metrics.
10. Never fabricate training progress, scores, resource utilization, or estimated completion times.
11. Before training, report the dataset size, model architecture, parameter count, hardware requirements, proposed hyperparameters, estimated runtime, and expected storage requirements.
12. After providing the commands, wait for the user to execute them and share the actual training results.
13. Apply this policy only when training is genuinely required. Do not unnecessarily interrupt ordinary implementation, testing, documentation, or data preprocessing activities.
