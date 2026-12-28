"""Multi-seed metric aggregation preserving failed runs (WP5.30-WP5.32)."""

from __future__ import annotations

import statistics
from collections import defaultdict

from researchforge.experiments.contracts import (
    AggregatedMetricSummary,
    ExperimentRunRecord,
    ExperimentStatus,
)


def aggregate_experiment_runs(
    runs: list[ExperimentRunRecord],
    *,
    metric_names: tuple[str, ...] = (
        "accuracy",
        "balanced_accuracy",
        "macro_f1",
        "weighted_f1",
        "roc_auc",
    ),
) -> list[AggregatedMetricSummary]:
    """Aggregate numeric metrics per `(dataset_id, model_id)` without hiding failures."""
    groups: dict[tuple[str, str], list[ExperimentRunRecord]] = defaultdict(list)
    for r in runs:
        groups[(r.config.dataset_id, r.config.model_id)].append(r)

    summaries: list[AggregatedMetricSummary] = []
    for (ds, model), items in sorted(groups.items()):
        succeeded = [i for i in items if i.status == ExperimentStatus.COMPLETED]
        failed_count = len(items) - len(succeeded)
        for metric in metric_names:
            vals = [
                float(i.metrics[metric])
                for i in succeeded
                if isinstance(i.metrics.get(metric), (int, float))
            ]
            if not vals:
                summaries.append(
                    AggregatedMetricSummary(
                        dataset_id=ds,
                        model_id=model,
                        metric_name=metric,
                        n_success=len(succeeded),
                        n_failed=failed_count,
                    )
                )
                continue
            summaries.append(
                AggregatedMetricSummary(
                    dataset_id=ds,
                    model_id=model,
                    metric_name=metric,
                    n_success=len(succeeded),
                    n_failed=failed_count,
                    mean=round(statistics.mean(vals), 6),
                    sample_std=round(statistics.stdev(vals), 6) if len(vals) >= 2 else None,
                    min_value=round(min(vals), 6),
                    max_value=round(max(vals), 6),
                    median=round(statistics.median(vals), 6),
                )
            )
    return summaries
