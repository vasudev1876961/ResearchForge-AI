# ResearchForge AI — Data Architecture (WP0.3 / WP0.5)

## 1. Local-First Storage Layout

All mutable runtime data lives under **`RF_DATA_DIR`** (default configured outside OneDrive, e.g., `%LOCALAPPDATA%\ResearchForgeAI\data` on Windows) to prevent cloud-sync locking and bloat.

```text
$RF_DATA_DIR/
├── db/
│   └── researchforge.sqlite          # Primary metadata DB (WAL mode, FK ON)
├── artifacts/
│   └── sha256/<ab>/<cd>/<hash>       # Immutable content-addressed blobs
├── literature/
│   ├── raw/                          # Downloaded metadata JSON / PDFs
│   └── parsed/                       # Section/page chunks (Parquet)
├── vector_index/
│   └── qdrant_local/                 # Embedded Qdrant (Phase 2+, optional)
├── experiments/
│   └── <exp_id>/<run_id>/
│       ├── metrics.parquet           # Step/epoch/fold/seed raw metrics
│       ├── predictions.parquet       # Raw eval predictions (for stats/ECE)
│       ├── stdout.log / stderr.log
│       └── repro_manifest.json
├── memory/                           # Operational research memory (separate!)
├── training_data/                    # Curated, versioned datasets (separate!)
│   └── <dataset_name>/<version>/
│       ├── train.parquet
│       ├── val.parquet
│       ├── test.parquet              # Quarantined read-only hash
│       └── dataset_card.json
├── models/
│   └── <model_role>/<version>/       # Registered model weights (safetensors/joblib) + card
└── audit/
    └── audit_events.jsonl            # Append-only redacted audit stream
```

## 2. Primary SQLite Schema (Logical Entities)

| Table | Purpose | Key Integrity Constraints |
|---|---|---|
| `workflows` | Research objective, state, budgets, timestamps | `workflow_id` PK; CHECK valid status |
| `workflow_events` | Immutable state transition & domain event log | Append-only; FK `workflow_id` |
| `papers` | Retrieved paper metadata & license | Unique `(source, external_id)` |
| `citations` | Resolved citations & verification status | FK `paper_id` nullable; status enum |
| `hypotheses` | Testable propositions & falsification criteria | FK `workflow_id` |
| `experiments` | Controlled study definition & variables | FK `workflow_id`, `hypothesis_id` |
| `experiment_runs` | Individual run/seed execution, config hash, status | `run_id` PK; **no cascade delete of failed runs** |
| `artifacts` | Metadata pointing to CAS `sha256` blobs | Unique `sha256` + kind |
| `predictions` | Forecasts from Experiment Predictor (**separate from observed metrics**) | FK `model_version_id`; visibly tagged `PREDICTED` |
| `claims` | Extracted scientific claims with epistemic tag | Status enum (`OBSERVED`, `VERIFIED_CONCLUSION`, etc.) |
| `verifications` | Claim verification outcome + evidence refs | FK `claim_id` |
| `approvals` | HITL approval decisions & rationale | Append-only; actor + timestamp |
| `model_registry` | Registered pretrained/custom/fine-tuned models | Unique `(role, version)`; lineage & eval hash |

## 3. Data Separation Guarantee

Three domains are **physically and logically separated**:
1. **Observed Experimental Data** (`experiment_runs`, `metrics.parquet`) — immutable ground truth of what ran.
2. **Predicted / Advisory Data** (`predictions`, `SUGGESTION` claims) — model estimates, never mixed into observed tables.
3. **Training Data Engine** (`training_data/`) — curated datasets exported only through provenance, redaction, deduplication, and leakage-check gates.
