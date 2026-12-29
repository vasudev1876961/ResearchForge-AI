"""Read-only Gate 1-2 inspector for the 204-run Phase 9.1 observation study."""

from __future__ import annotations

import json
import os
import sqlite3
from collections import Counter
from pathlib import Path

root = Path(os.environ["LOCALAPPDATA"]) / "ResearchForgeAI"
obs_path = root / "phase9_1" / "predictor_study" / "observations.jsonl"
rows = [
    json.loads(line) for line in obs_path.read_text(encoding="utf-8").splitlines() if line.strip()
]

print(f"Total rows: {len(rows)} | Unique hashes: {len({r['config_sha256'] for r in rows})}")
by_model_status: Counter[tuple[str, str]] = Counter((r["model_id"], r["status"]) for r in rows)
for k, v in sorted(by_model_status.items()):
    print(f"  {k}: {v}")

# Inspect verification discrepancies in SQLite experiment_runs_v5
db = sqlite3.connect(root / "data" / "researchforge.sqlite3")
cur = db.cursor()
failed_hashes = {r["config_sha256"] for r in rows if r["status"] != "COMPLETED"}
print(f"\nFailed count: {len(failed_hashes)}")

samples: list[dict] = []
disc_keys: Counter[str] = Counter()
for h in sorted(failed_hashes):
    rec = cur.execute(
        "SELECT run_id, dataset_id, model_id, status, run_json "
        "FROM experiment_runs_v5 WHERE config_sha256 = ? ORDER BY updated_at DESC LIMIT 1",
        (h,),
    ).fetchone()
    if rec is None:
        continue
    rj = json.loads(rec[4])
    recomp = rj.get("recomputed_metrics", {})
    discs = recomp.get("discrepancies", {})
    for dk in discs:
        disc_keys[f"{rec[2]}:{dk}"] += 1
    if len(samples) < 8:
        samples.append(
            {
                "run_id": rec[0],
                "dataset": rec[1],
                "model": rec[2],
                "status": rec[3],
                "seed": rj["config"]["seed"],
                "discrepancies": discs,
                "reported_roc_auc": rj.get("metrics", {}).get("roc_auc"),
                "reported_log_loss": rj.get("metrics", {}).get("log_loss"),
                "reported_macro_f1": rj.get("metrics", {}).get("macro_f1"),
                "reported_balanced_accuracy": rj.get("metrics", {}).get("balanced_accuracy"),
                "reported_precision_macro": rj.get("metrics", {}).get("precision_macro"),
                "reported_recall_macro": rj.get("metrics", {}).get("recall_macro"),
            }
        )

print("\nDiscrepancy keys across all 46 failures:")
for k, v in sorted(disc_keys.items()):
    print(f"  {k}: {v}")

print("\nSample failed records:")
print(json.dumps(samples, indent=2))
