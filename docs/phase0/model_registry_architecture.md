# ResearchForge AI — Model Registry Architecture (WP0.4 / Section 6)

## 1. Purpose

The Model Registry tracks **every** model used by ResearchForge AI—pretrained, custom-trained, and fine-tuned—with strict lineage, serialization safety, baseline comparison evidence, approval gates, and instant rollback.

## 2. Model Lineage Categories

| Category | Meaning | Examples |
|---|---|---|
| `PRETRAINED` | External model used as-is (local or API) | Embedding model, Ollama Q4 model, cloud LLM API |
| `CUSTOM_TRAINED` | Trained from scratch inside ResearchForge | Router (LightGBM), Experiment Predictor, Debugger |
| `FINE_TUNED` | Adapted from a pretrained base model | Verifier encoder, Scientific Embedding, LoRA Scientific LLM |

Categories are mandatory enum fields and **may never be conflated**.

## 3. Model Card Schema (`model_card.json`)

```json
{
  "model_id": "rf-router-v1.0.0",
  "role": "router",
  "lineage": "CUSTOM_TRAINED",
  "base_model_id": null,
  "version": "1.0.0",
  "status": "CANDIDATE",
  "artifact_format": "safetensors | joblib_trusted | api_ref | gguf",
  "artifact_sha256": "<hex>",
  "license": "Apache-2.0",
  "training_dataset_ref": "router_tasks:v1.0.0",
  "training_dataset_sha256": "<hex>",
  "git_commit_sha": "<hex>",
  "eval_metrics": {},
  "baseline_comparison": {"baseline_id": "rule-router-v1", "delta": {}},
  "created_at_utc": "ISO-8601",
  "approved_by": null
}
```

## 4. Registry Lifecycle & Gates

States: `EXPERIMENTAL` → `CANDIDATE` → `SHADOW_EVAL` → `AWAITING_APPROVAL` → `PRODUCTION` → (`ROLLED_BACK` | `ARCHIVED`).

- **Promotion Gate:** Requires (1) valid SHA-256, (2) safe serialization format, (3) passing evaluation comparison vs. baseline, (4) documented license compatibility, and (5) explicit human approval record.
- **Shadow Evaluation (Phase 12):** Candidate runs alongside baseline without controlling user-facing actions to gather real latency/agreement/error telemetry.
- **Instant Rollback:** Single atomic pointer update in SQLite `model_registry` restores previous `PRODUCTION` version (or deterministic baseline) in < 1 s.
