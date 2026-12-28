# ResearchForge AI — Model Training Architecture (WP0.4)

## 1. Design Goals

The `model_training` subsystem provides a uniform, reproducible offline training harness shared across classical ML models, small PyTorch neural networks, encoder fine-tuning, and remote GPU LLM fine-tuning.

## 2. Standardized Training Pipeline Interface

```text
TrainingJobSpec (YAML/Pydantic)
  ├── model_role: router | verifier | predictor | debugger | embedding | scientific_llm
  ├── trainer_backend: sklearn | lightgbm | xgboost | pytorch_cpu | pytorch_cuda | peft_remote
  ├── dataset_ref: <name>:<version> (verified SHA-256 + quarantined test hash)
  ├── baseline_ref: <rule/pretrained/previous model_id>
  ├── hyperparameters: dict
  ├── seeds: list[int]
  ├── resource_limits: {max_ram_gb, max_vram_gb, max_wall_s}
  └── output_dir: $RF_DATA_DIR/models/staging/<job_id>/
```

Every trainer must execute identically through 5 lifecycle stages:
1. **Verify Inputs:** Check dataset checksum, split separation, license compatibility, and hardware availability.
2. **Train:** Execute with explicit seeds, `--device auto|cpu|cuda`, checkpointing, and live metric logging.
3. **Evaluate:** Compute task-specific metrics, calibration/uncertainty metrics, and confidence intervals on the **quarantined** test split.
4. **Compare vs. Baseline:** Generate standardized `comparison_report.json` with delta, CI, and pass/fail against promotion threshold.
5. **Stage Artifact:** Export weights (`safetensors` for neural models; SHA-256 verified artifacts for GBDT/sklearn), `model_card.json`, and `repro_manifest.json` to staging (never directly to production).

## 3. Hardware-Aware Execution Strategy

| Host Class | Supported Trainers | Precision |
|---|---|---|
| **Local Dev Host (i5-1240P, 0 GB VRAM)** | `sklearn`, `lightgbm`, `xgboost`, `pytorch_cpu` (smoke tests / tiny MLPs) | `fp32` |
| **Remote GPU Worker (Phase 11+, CUDA 16–24 GB VRAM)** | `pytorch_cuda`, encoder fine-tuning, `peft_remote` (LoRA/QLoRA) | `bf16` / `fp16` / `4-bit NF4` (CUDA only) |

## 4. Promotion & Approval Gates

- **Automated Gate:** Staging model must beat or satisfy non-inferiority+efficiency criteria vs. `baseline_ref`, pass leakage checks, pass serialization safety checks, and include complete lineage metadata.
- **Human Gate:** Signed approval in SQLite `approvals` table required before switching registry pointer to `PRODUCTION`.
- **No Online Auto-Updates:** Production weights remain immutable during live workflow execution.
