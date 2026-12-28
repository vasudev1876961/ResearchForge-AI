"""Gate 14-15 & 20: Retrospective Phase 5 & Phase 6 evaluation + 60-case verifier benchmark.

Reads preserved historical artifacts under `%LOCALAPPDATA%\\ResearchForgeAI\\` without
modifying them and writes all Phase 7 statistical, calibration, selective-prediction,
claim-verification, integrity, and training-data exports to `phase7/`.
"""

from __future__ import annotations

import csv
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from researchforge.core.models import utc_now
from researchforge.evaluation import (
    ClaimCategory,
    ClaimEvidenceTrainingRecord,
    CorrectionMethod,
    EvaluationStore,
    ScientificClaim,
    analyze_prediction_disagreement,
    apply_multiple_comparison_correction,
    audit_scientific_integrity,
    compute_calibration_metrics,
    compute_descriptive_stats,
    compute_effect_size,
    compute_selective_prediction,
    evaluate_verifier_benchmark,
    mcnemar_test,
    paired_bootstrap_ci,
    paired_permutation_test,
    verify_comparative_claim,
    verify_numerical_claim,
    verify_reproducibility_claim,
)
from researchforge.experiments.metrics import load_predictions_csv


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    root = _runtime_root()
    out_dir = root / "phase7"
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = root / "data" / "researchforge.sqlite3"
    estore = EvaluationStore(db_path)
    estore.initialize()

    try:
        # 1. Frozen 60-case controlled verifier benchmark
        vbench = evaluate_verifier_benchmark()
        (out_dir / "verifier_benchmark_results.json").write_text(
            json.dumps(vbench, indent=2), encoding="utf-8"
        )

        # 2. Retrospective Phase 5 analysis (27 runs, preserved read-only)
        p5_runs = json.loads(
            (root / "experiments" / "reports" / "benchmark_run_results.json").read_text(
                encoding="utf-8"
            )
        )
        p5_ver = json.loads(
            (root / "experiments" / "reports" / "benchmark_verification_summary.json").read_text(
                encoding="utf-8"
            )
        )
        by_ds_model: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
        for r in p5_runs:
            by_ds_model[(r["dataset_id"], r["model_id"])][int(r["seed"])] = r

        p5_stat_rows: list[dict[str, Any]] = []
        p5_ci_rows: list[dict[str, Any]] = []
        p5_pair_rows: list[dict[str, Any]] = []
        p_values_all: list[float] = []
        effect_rows: list[dict[str, Any]] = []

        for (ds, model), seed_map in sorted(by_ds_model.items()):
            for metric in ("accuracy", "macro_f1", "roc_auc", "log_loss"):
                vals = [float(seed_map[s][metric]) for s in sorted(seed_map) if seed_map[s].get(metric) is not None]
                st = compute_descriptive_stats(vals)
                p5_stat_rows.append(
                    {
                        "dataset_id": ds,
                        "model_id": model,
                        "metric": metric,
                        "n_valid": st.n_valid,
                        "mean": st.mean,
                        "sample_std": st.sample_std,
                        "median": st.median,
                        "iqr": st.iqr,
                        "std_error": st.std_error,
                    }
                )

        pairs = [
            ("logistic_regression", "random_forest"),
            ("logistic_regression", "svm"),
            ("random_forest", "svm"),
        ]
        for ds in ("breast_cancer", "wine", "digits"):
            for ma, mb in pairs:
                seeds = sorted(set(by_ds_model[(ds, ma)]) & set(by_ds_model[(ds, mb)]))
                va = [float(by_ds_model[(ds, ma)][s]["macro_f1"]) for s in seeds]
                vb = [float(by_ds_model[(ds, mb)][s]["macro_f1"]) for s in seeds]
                ci = paired_bootstrap_ci(va, vb, n_resamples=2000, seed=42)
                perm = paired_permutation_test(va, vb, alpha=0.05)
                eff = compute_effect_size(va, vb)
                if perm.p_value is not None:
                    p_values_all.append(perm.p_value)
                p5_ci_rows.append(
                    {
                        "dataset_id": ds,
                        "model_a": ma,
                        "model_b": mb,
                        "metric": "macro_f1",
                        "estimate": ci.estimate,
                        "lower_95": ci.lower,
                        "upper_95": ci.upper,
                        "n_seeds": len(seeds),
                    }
                )
                p5_pair_rows.append(
                    {
                        "dataset_id": ds,
                        "model_a": ma,
                        "model_b": mb,
                        "metric": "macro_f1",
                        "n_pairs": len(seeds),
                        "p_value": perm.p_value,
                        "decision": str(perm.decision),
                        "note": "Only 3 seeds; low statistical power.",
                    }
                )
                effect_rows.append(
                    {
                        "dataset_id": ds,
                        "model_a": ma,
                        "model_b": mb,
                        "metric": "macro_f1",
                        "absolute_diff": eff.absolute_diff,
                        "relative_diff": eff.relative_diff,
                        "cohens_d": eff.cohens_d,
                        "hedges_g": eff.hedges_g,
                    }
                )

        holm = apply_multiple_comparison_correction(p_values_all, method=CorrectionMethod.HOLM)
        (out_dir / "statistical_test_results.json").write_text(
            json.dumps(
                {
                    "phase5_paired_macro_f1_tests": p5_pair_rows,
                    "holm_correction": holm.model_dump(mode="json"),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        for fname, rows in (
            ("phase5_statistical_summary.csv", p5_stat_rows),
            ("phase5_confidence_intervals.csv", p5_ci_rows),
            ("phase5_paired_comparisons.csv", p5_pair_rows),
            ("effect_size_results.csv", effect_rows),
        ):
            with (out_dir / fname).open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)

        # 3. Retrospective Phase 6 HPO held-out evaluation (calibration, selective risk, disagreement)
        p6_eval_root = root / "phase6" / "hpo_pilot" / "final_eval"
        p6_summary = json.loads(
            (root / "phase6" / "hpo_pilot" / "optimization_study_summary.json").read_text(
                encoding="utf-8"
            )
        )
        p6_preds: dict[str, tuple[list[int], list[int], list[list[float]]]] = {}
        cal_rows: list[dict[str, Any]] = []
        rel_data: dict[str, Any] = {}
        sel_rows: list[dict[str, Any]] = []

        for label in ("default_baseline", "best_random_search", "best_optuna_tpe"):
            yt, yp, yprob = load_predictions_csv(p6_eval_root / label / "output" / "predictions.csv")
            assert yprob is not None
            p6_preds[label] = (yt, yp, yprob)
            cal = compute_calibration_metrics(yt, yprob, [0, 1], n_bins=10)
            cal_rows.append(
                {
                    "configuration": label,
                    "n_samples": cal.n_samples,
                    "brier_score": cal.brier_score,
                    "ece": cal.ece,
                    "mce": cal.mce,
                }
            )
            rel_data[label] = [b.model_dump(mode="json") for b in cal.bins]
            sel = compute_selective_prediction(yt, yp, yprob)
            sel_rows.append({"configuration": label, "n_samples": sel.n_samples, "aurc": sel.aurc})

        dis_rows: list[dict[str, Any]] = []
        for la, lb in (
            ("default_baseline", "best_random_search"),
            ("default_baseline", "best_optuna_tpe"),
            ("best_random_search", "best_optuna_tpe"),
        ):
            yt, pa, _ = p6_preds[la]
            _, pb, _ = p6_preds[lb]
            dis = analyze_prediction_disagreement(yt, pa, pb)
            mcn = mcnemar_test(yt, pa, pb)
            dis_rows.append({"model_a": la, "model_b": lb, **dis, "mcnemar_p": mcn.p_value})

        with (out_dir / "calibration_metrics.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(cal_rows[0].keys()))
            w.writeheader()
            w.writerows(cal_rows)
        (out_dir / "reliability_diagram_data.json").write_text(
            json.dumps(rel_data, indent=2), encoding="utf-8"
        )
        with (out_dir / "risk_coverage_results.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(sel_rows[0].keys()))
            w.writeheader()
            w.writerows(sel_rows)
        with (out_dir / "phase6_prediction_disagreement.csv").open(
            "w", newline="", encoding="utf-8"
        ) as fh:
            w = csv.DictWriter(fh, fieldnames=list(dis_rows[0].keys()))
            w.writeheader()
            w.writerows(dis_rows)

        # 4. Verify evidence-backed scientific claims from actual Phase 5 & 6 results
        claims_results: list[dict[str, Any]] = []
        c1 = ScientificClaim(
            claim_id="claim-p5-27-completed",
            text="All 27 Phase 5 benchmark runs completed.",
            category=ClaimCategory.QUANTITATIVE,
        )
        r1 = verify_numerical_claim(c1, observed_value=float(len(p5_runs)), claimed_value=27.0)
        c2 = ScientificClaim(
            claim_id="claim-p5-27-verified",
            text="All 27 Phase 5 benchmark runs were independently verified.",
            category=ClaimCategory.QUANTITATIVE,
        )
        r2 = verify_numerical_claim(
            c2, observed_value=float(p5_ver["verified_count"]), claimed_value=27.0
        )
        p6_fx = json.loads(
            (root / "phase6" / "failure_benchmark" / "repair_verification_summary.json").read_text(
                encoding="utf-8"
            )
        )
        c3 = ScientificClaim(
            claim_id="claim-p6-6-repairs",
            text="Phase 6 achieved 6 verified repairs on eligible synthetic fixtures.",
            category=ClaimCategory.QUANTITATIVE,
        )
        r3 = verify_numerical_claim(
            c3, observed_value=float(p6_fx["verified_repairs_count"]), claimed_value=6.0
        )
        eval_by_label = {e["label"]: e for e in p6_summary["final_evaluations"]}
        c4 = ScientificClaim(
            claim_id="claim-p6-rs-beats-baseline-f1",
            text="Random Search improved held-out macro F1 over default baseline.",
            category=ClaimCategory.COMPARATIVE,
        )
        r4 = verify_comparative_claim(
            c4,
            value_a=float(eval_by_label["best_random_search"]["test_macro_f1"]),
            value_b=float(eval_by_label["default_baseline"]["test_macro_f1"]),
            direction="greater",
        )
        c5 = ScientificClaim(
            claim_id="claim-p6-tpe-repro",
            text="Selected Optuna TPE configuration reproduced its prediction artifact.",
            category=ClaimCategory.REPRODUCIBILITY,
        )
        repro = p6_summary["reproducibility_rerun"]
        r5 = verify_reproducibility_claim(
            c5,
            config_match=bool(repro["config_sha256_match"]),
            split_match=bool(repro["split_sha256_match"]),
            predictions_match=bool(repro["predictions_sha256_match"]),
            metrics_match=bool(repro["macro_f1_match"]),
        )
        t_records: list[dict[str, Any]] = []
        for cl, vr in ((c1, r1), (c2, r2), (c3, r3), (c4, r4), (c5, r5)):
            estore.save_claim(cl)
            estore.save_verification(vr)
            claims_results.append(
                {
                    "claim_id": cl.claim_id,
                    "text": cl.text,
                    "status": str(vr.status),
                    "rationale": vr.rationale,
                }
            )
            trec = ClaimEvidenceTrainingRecord(
                claim_text=cl.text,
                evidence_text=vr.rationale,
                claim_category=cl.category,
                relation_label=vr.status,
                is_synthetic=False,
                deterministically_verified=True,
                human_reviewed=False,
                training_eligible=False,
                ineligibility_reason="auto-derived claim wording pending human review",
            )
            estore.save_training_record(trec)
            t_records.append(trec.model_dump(mode="json"))

        with (out_dir / "claim_verification_results.csv").open(
            "w", newline="", encoding="utf-8"
        ) as fh:
            w = csv.DictWriter(fh, fieldnames=list(claims_results[0].keys()))
            w.writeheader()
            w.writerows(claims_results)
        (out_dir / "verifier_training_records.json").write_text(
            json.dumps(t_records, indent=2), encoding="utf-8"
        )

        # 5. Integrity audit findings
        findings = audit_scientific_integrity(
            affected_ref="phase5_phase6_retrospective",
            overlap_count=0,
            has_baseline=True,
            n_seeds=3,
            has_failed_runs_reported=True,
            has_uncertainty=True,
            test_set_used_for_tuning=False,
        )
        for f in findings:
            estore.save_integrity_finding(f)
        (out_dir / "scientific_integrity_findings.json").write_text(
            json.dumps([f.model_dump(mode="json") for f in findings], indent=2), encoding="utf-8"
        )
        (out_dir / "evaluation_manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": "7.0.0",
                    "verifier_benchmark_accuracy": vbench["accuracy"],
                    "phase5_runs_analyzed": len(p5_runs),
                    "claims_verified": len(claims_results),
                    "integrity_findings": len(findings),
                    "generated_at": utc_now().isoformat(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            json.dumps(
                {
                    "verifier_benchmark": {
                        "total_cases": vbench["total_cases"],
                        "accuracy": vbench["accuracy"],
                        "false_support_rate": vbench["false_support_rate"],
                        "false_contradiction_rate": vbench["false_contradiction_rate"],
                        "abstention_rate": vbench["abstention_rate"],
                    },
                    "claims": claims_results,
                    "calibration": cal_rows,
                    "disagreement": dis_rows,
                    "holm_rejected_count": sum(1 for r in holm.rejected if r),
                    "integrity_findings_count": len(findings),
                },
                indent=2,
            )
        )
    finally:
        estore.close()


if __name__ == "__main__":
    main()
