"""Deterministic experiment matrix expansion & group budgeting (WP5.17, WP5.18)."""

from __future__ import annotations

from researchforge.core.errors import ValidationError
from researchforge.experiments.contracts import (
    ExperimentConfiguration,
    ExperimentGroup,
    ExperimentRunRecord,
    ExperimentStatus,
    canonical_sha256,
)
from researchforge.experiments.registries import get_algorithm, get_dataset, validate_model_config

DEFAULT_MAX_GROUP_SIZE = 50
MVP_BENCHMARK_DATASETS: tuple[str, ...] = ("breast_cancer", "wine", "digits")
MVP_BENCHMARK_MODELS: tuple[str, ...] = ("logistic_regression", "random_forest", "svm")
MVP_BENCHMARK_SEEDS: tuple[int, ...] = (42, 123, 2026)


def expand_experiment_matrix(
    *,
    name: str,
    datasets: tuple[str, ...],
    models: tuple[str, ...],
    seeds: tuple[int, ...],
    objective: str = "",
    hyperparameters_by_model: dict[str, dict[str, object]] | None = None,
    per_run_timeout_seconds: int = 60,
    max_group_size: int = DEFAULT_MAX_GROUP_SIZE,
) -> tuple[ExperimentGroup, list[ExperimentRunRecord]]:
    """Expand `datasets x models x seeds` deterministically with combinatorial guard."""
    if not datasets or not models or not seeds:
        raise ValidationError("datasets, models, and seeds must all be non-empty.")
    if len(set(datasets)) != len(datasets) or len(set(models)) != len(models):
        raise ValidationError("Duplicate dataset or model entries in experiment matrix.")
    if len(set(seeds)) != len(seeds):
        raise ValidationError("Duplicate seed entries in experiment matrix.")

    total = len(datasets) * len(models) * len(seeds)
    if total > max_group_size:
        raise ValidationError(
            f"Experiment matrix size ({total}) exceeds max_group_size ({max_group_size})."
        )

    hp_map = hyperparameters_by_model or {}
    runs: list[ExperimentRunRecord] = []
    config_hashes: list[str] = []

    for ds in datasets:
        get_dataset(ds)
        for model in models:
            spec = get_algorithm(model)
            params = dict(spec.default_params)
            if model in hp_map:
                params.update(hp_map[model])
            errs = validate_model_config(model, params)
            if errs:
                raise ValidationError("; ".join(errs))
            for seed in seeds:
                cfg = ExperimentConfiguration(
                    dataset_id=ds,
                    model_id=model,
                    hyperparameters=params,
                    seed=seed,
                )
                chash = cfg.config_sha256
                config_hashes.append(chash)
                runs.append(
                    ExperimentRunRecord(
                        config=cfg,
                        config_sha256=chash,
                        status=ExperimentStatus.AWAITING_APPROVAL,
                    )
                )

    group_hash = canonical_sha256(
        {
            "name": name,
            "datasets": list(datasets),
            "models": list(models),
            "seeds": list(seeds),
            "config_hashes": config_hashes,
        }
    )
    group = ExperimentGroup(
        name=name,
        objective=objective,
        datasets=datasets,
        models=models,
        seeds=seeds,
        total_runs=total,
        max_wall_seconds_total=total * per_run_timeout_seconds,
        status=ExperimentStatus.AWAITING_APPROVAL,
        group_sha256=group_hash,
    )
    bound_runs = [r.model_copy(update={"group_id": group.group_id}) for r in runs]
    return group, bound_runs
