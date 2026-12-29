"""Sandbox job: Experiment Predictor CV, baselines, OOF persistence & final refit.

Executes strictly inside hardened WSL2 Docker sandbox (scikit-learn==1.6.1).
Persists:
  - predictor_<target>_<protocol>_fold_metrics.json
  - predictor_<target>_<protocol>_oof_predictions.jsonl
  - predictor_<target>_<selected>.joblib (only when mode == "final")
  - predictor_<target>_<selected>_manifest.json (SHA-256 + versions + warnings)
"""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import sys
import time
import warnings
from typing import Any

import joblib
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import (
    ExtraTreesRegressor,
    GradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _make_estimator(name: str) -> Any:
    mapping: dict[str, Any] = {
        "global_median": DummyRegressor(strategy="median"),
        "model_family_median": DummyRegressor(strategy="median"),
        "ridge_0.1": Ridge(alpha=0.1),
        "ridge_1.0": Ridge(alpha=1.0),
        "ridge_10.0": Ridge(alpha=10.0),
        "rf_100": RandomForestRegressor(n_estimators=100, max_depth=5, n_jobs=1, random_state=42),
        "rf_200": RandomForestRegressor(
            n_estimators=200, max_depth=None, n_jobs=1, random_state=42
        ),
        "gb_100": GradientBoostingRegressor(
            n_estimators=100, learning_rate=0.1, max_depth=3, random_state=42
        ),
        "et_100": ExtraTreesRegressor(n_estimators=100, max_depth=None, n_jobs=1, random_state=42),
    }
    if name not in mapping:
        raise ValueError(f"Unknown candidate: {name}")
    return mapping[name]


def _build_pipeline(name: str, num_idx: list[int], cat_idx: list[int]) -> Pipeline:
    num_pipe = Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())])
    cat_pipe = Pipeline(
        [
            ("imp", SimpleImputer(strategy="most_frequent")),
            ("oh", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    pre = ColumnTransformer([("num", num_pipe, num_idx), ("cat", cat_pipe, cat_idx)])
    return Pipeline([("pre", pre), ("est", _make_estimator(name))])


def _extract_matrix(
    rows: list[dict[str, Any]],
    feature_names: list[str],
) -> tuple[np.ndarray, list[int], list[int]]:
    cat_keys = {"model_family", "modality", "hp_kernel", "hp_solver"}
    num_idx = [i for i, k in enumerate(feature_names) if k not in cat_keys]
    cat_idx = [i for i, k in enumerate(feature_names) if k in cat_keys]
    data = [[r["x"][k] for k in feature_names] for r in rows]
    return np.array(data, dtype=object), num_idx, cat_idx


def main() -> None:
    cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    rows = [
        json.loads(ln)
        for ln in pathlib.Path("/input/predictor_prepared.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if ln.strip()
    ]
    out = pathlib.Path("/output")
    out.mkdir(parents=True, exist_ok=True)
    target = str(cfg["target"])
    mode = str(cfg["mode"])
    protocol = str(cfg.get("protocol", "lodo"))
    feature_names: list[str] = list(cfg["feature_names"])
    candidates: list[str] = list(cfg["candidate_names"])
    t0 = time.monotonic()

    x_arr, num_idx, cat_idx = _extract_matrix(rows, feature_names)
    y_arr = np.array([float(r["y"]) for r in rows], dtype=float)
    ds_arr = np.array([str(r["dataset_id"]) for r in rows])
    grp_arr = np.array([str(r["group_id"]) for r in rows])
    print(
        f"[PREDICTOR] mode={mode} target={target} protocol={protocol} "
        f"n={len(rows)} features={len(feature_names)} candidates={len(candidates)}",
        flush=True,
    )

    if mode == "final":
        sel = str(cfg["selected_candidate"])
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            pipe = _build_pipeline(sel, num_idx, cat_idx)
            ft0 = time.perf_counter()
            pipe.fit(x_arr, y_arr)
            fit_dur = time.perf_counter() - ft0
        model_path = out / f"predictor_{target}_{sel}.joblib"
        joblib.dump(pipe, model_path)
        sha = _sha256_file(model_path)
        reloaded = joblib.load(model_path)
        pred_orig = pipe.predict(x_arr[:5])
        pred_rel = reloaded.predict(x_arr[:5])
        assert np.allclose(pred_orig, pred_rel), "Reload prediction mismatch!"
        manifest = {
            "component": "EXPERIMENT_PREDICTOR",
            "target": target,
            "candidate": sel,
            "feature_names": feature_names,
            "feature_schema_version": cfg.get("feature_schema_version", "2.0.0"),
            "n_records": len(rows),
            "fit_seconds": round(fit_dur, 4),
            "wall_seconds": round(time.monotonic() - t0, 4),
            "artifact_file": model_path.name,
            "artifact_bytes": model_path.stat().st_size,
            "artifact_sha256": sha,
            "serialization_format": "joblib_local_verified",
            "approval_sha256": cfg.get("approval_sha256"),
            "warnings": [str(w.message) for w in caught],
            "reload_verified": True,
        }
        (out / f"predictor_{target}_{sel}_manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        print(f"[FINAL DONE] {model_path.name} ({manifest['artifact_bytes']} B) sha={sha[:12]}")
        return

    splits: list[tuple[str, np.ndarray, np.ndarray]] = []
    if protocol == "lodo":
        for held_ds in sorted(set(ds_arr)):
            splits.append((str(held_ds), ds_arr != held_ds, ds_arr == held_ds))
    else:
        gkf = GroupKFold(n_splits=min(5, len(set(grp_arr))))
        for fi, (tr, te) in enumerate(gkf.split(x_arr, y_arr, grp_arr), start=1):
            splits.append((f"group_fold_{fi}", tr, te))

    oof_lines: list[str] = []
    fold_records: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    total_fits = len(candidates) * len(splits)
    done_fits = 0

    for ci, cname in enumerate(candidates, start=1):
        maes, rmses, r2s = [], [], []
        for fi, (split_tag, tr_idx, te_idx) in enumerate(splits, start=1):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                ft0 = time.perf_counter()
                if cname == "model_family_median":
                    tr_rows_s = (
                        [rows[i] for i in np.where(tr_idx)[0]]
                        if tr_idx.dtype == bool
                        else [rows[i] for i in tr_idx]
                    )
                    te_idxs = np.where(te_idx)[0] if te_idx.dtype == bool else te_idx
                    med_all = float(np.median([r["y"] for r in tr_rows_s]))
                    by_fam: dict[str, list[float]] = {}
                    for r in tr_rows_s:
                        by_fam.setdefault(str(r["x"]["model_family"]), []).append(float(r["y"]))
                    fam_med = {k: float(np.median(v)) for k, v in by_fam.items()}
                    preds = np.array(
                        [fam_med.get(str(rows[i]["x"]["model_family"]), med_all) for i in te_idxs]
                    )
                    y_te = np.array([float(rows[i]["y"]) for i in te_idxs])
                else:
                    pipe = _build_pipeline(cname, num_idx, cat_idx)
                    pipe.fit(x_arr[tr_idx], y_arr[tr_idx])
                    preds = pipe.predict(x_arr[te_idx])
                    y_te = y_arr[te_idx]
                    te_idxs = np.where(te_idx)[0] if te_idx.dtype == bool else te_idx
                dur = time.perf_counter() - ft0

            mae = float(mean_absolute_error(y_te, preds))
            rmse = float(math.sqrt(mean_squared_error(y_te, preds)))
            r2 = float(r2_score(y_te, preds)) if len(set(y_te)) > 1 else 0.0
            maes.append(mae)
            rmses.append(rmse)
            r2s.append(r2)
            done_fits += 1
            elapsed = time.monotonic() - t0
            eta = (elapsed / done_fits) * (total_fits - done_fits) if done_fits else 0.0
            print(
                f"  [{ci}/{len(candidates)}] {cname} | fold {fi}/{len(splits)} ({split_tag}) "
                f"| MAE={mae:.4f} RMSE={rmse:.4f} R2={r2:.4f} | {dur:.3f}s | ETA={eta:.1f}s",
                flush=True,
            )
            fold_records.append(
                {
                    "candidate": cname,
                    "fold": fi,
                    "split_tag": split_tag,
                    "n_eval": len(y_te),
                    "mae": round(mae, 6),
                    "rmse": round(rmse, 6),
                    "r2": round(r2, 6),
                    "fit_seconds": round(dur, 4),
                    "warnings": [str(w.message) for w in caught],
                }
            )
            for idx, pred_val in zip(te_idxs, preds, strict=True):
                row_meta = rows[int(idx)]
                y_true = float(row_meta["y"])
                oof_lines.append(
                    json.dumps(
                        {
                            "record_id": row_meta["record_id"],
                            "dataset_id": row_meta["dataset_id"],
                            "group_id": row_meta["group_id"],
                            "candidate": cname,
                            "fold": fi,
                            "split_tag": split_tag,
                            "y_true": round(y_true, 6),
                            "y_pred": round(float(pred_val), 6),
                            "residual": round(y_true - float(pred_val), 6),
                            "feature_schema_version": cfg.get("feature_schema_version", "2.0.0"),
                            "approval_sha256": cfg.get("approval_sha256"),
                        }
                    )
                )
        summary_rows.append(
            {
                "candidate": cname,
                "mean_mae": round(float(np.mean(maes)), 6),
                "mean_rmse": round(float(np.mean(rmses)), 6),
                "mean_r2": round(float(np.mean(r2s)), 6),
            }
        )

    stem = f"predictor_{target}_{protocol}"
    (out / f"{stem}_oof_predictions.jsonl").write_text(
        "\n".join(oof_lines) + "\n", encoding="utf-8"
    )
    (out / f"{stem}_fold_metrics.json").write_text(
        json.dumps(
            {
                "target": target,
                "protocol": protocol,
                "feature_schema_version": cfg.get("feature_schema_version", "2.0.0"),
                "feature_names": feature_names,
                "n_records": len(rows),
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "summary": summary_rows,
                "folds": fold_records,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    best = min(summary_rows, key=lambda r: r["mean_mae"])
    print(f"[DONE] {stem} | best={best} | oof_rows={len(oof_lines)}", flush=True)


if __name__ == "__main__":
    main()
