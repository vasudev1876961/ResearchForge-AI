"""Frozen, validated scientific search spaces for Phase 6 (WP6.37-WP6.40)."""

from __future__ import annotations

from typing import Any

from researchforge.core.errors import ValidationError
from researchforge.optimization.contracts import (
    ParameterDistribution,
    SearchParameter,
    SearchSpace,
)

LOGISTIC_REGRESSION_SPACE = SearchSpace(
    model_id="logistic_regression",
    version="1.0.0",
    description="Bounded L2 Logistic Regression search space (C log-uniform, max_iter fixed).",
    parameters=(
        SearchParameter(
            name="C",
            distribution=ParameterDistribution.FLOAT_LOG_UNIFORM,
            low=1e-3,
            high=1e2,
        ),
        SearchParameter(
            name="penalty",
            distribution=ParameterDistribution.FIXED,
            fixed_value="l2",
        ),
        SearchParameter(
            name="solver",
            distribution=ParameterDistribution.CATEGORICAL,
            choices=("lbfgs", "liblinear"),
        ),
        SearchParameter(
            name="max_iter",
            distribution=ParameterDistribution.FIXED,
            fixed_value=1000,
        ),
    ),
)

RANDOM_FOREST_SPACE = SearchSpace(
    model_id="random_forest",
    version="1.0.0",
    description="Single-thread bounded Random Forest search space for 512 MB CPU sandbox.",
    parameters=(
        SearchParameter(
            name="n_estimators",
            distribution=ParameterDistribution.INT_UNIFORM,
            low=50,
            high=200,
        ),
        SearchParameter(
            name="max_depth",
            distribution=ParameterDistribution.CATEGORICAL,
            choices=(None, 5, 10, 20),
        ),
        SearchParameter(
            name="min_samples_split",
            distribution=ParameterDistribution.INT_UNIFORM,
            low=2,
            high=10,
        ),
        SearchParameter(
            name="min_samples_leaf",
            distribution=ParameterDistribution.INT_UNIFORM,
            low=1,
            high=4,
        ),
    ),
)

SVM_SPACE = SearchSpace(
    model_id="svm",
    version="1.0.0",
    description="Bounded SVC search space with probability=True for ROC-AUC & log loss.",
    parameters=(
        SearchParameter(
            name="C",
            distribution=ParameterDistribution.FLOAT_LOG_UNIFORM,
            low=1e-2,
            high=1e2,
        ),
        SearchParameter(
            name="kernel",
            distribution=ParameterDistribution.CATEGORICAL,
            choices=("rbf", "linear"),
        ),
        SearchParameter(
            name="gamma",
            distribution=ParameterDistribution.CATEGORICAL,
            choices=("scale", "auto"),
            condition_param="kernel",
            condition_value="rbf",
        ),
        SearchParameter(
            name="probability",
            distribution=ParameterDistribution.FIXED,
            fixed_value=True,
        ),
    ),
)

APPROVED_SEARCH_SPACES: dict[str, SearchSpace] = {
    "logistic_regression": LOGISTIC_REGRESSION_SPACE,
    "random_forest": RANDOM_FOREST_SPACE,
    "svm": SVM_SPACE,
}


def get_search_space(model_id: str) -> SearchSpace:
    key = model_id.strip().lower()
    if key not in APPROVED_SEARCH_SPACES:
        raise ValidationError(f"No approved search space for model '{model_id}'.")
    return APPROVED_SEARCH_SPACES[key]


def validate_params_in_space(space: SearchSpace, params: dict[str, Any]) -> list[str]:
    """Validate candidate hyperparameters strictly against declared bounds & conditions."""
    errors: list[str] = []
    param_map = {p.name: p for p in space.parameters}
    for k in params:
        if k not in param_map:
            errors.append(f"Parameter '{k}' is outside approved search space '{space.model_id}'.")
    for spec in space.parameters:
        if spec.condition_param is not None:
            cond_val = params.get(spec.condition_param)
            if cond_val != spec.condition_value:
                if spec.name in params:
                    errors.append(
                        f"Conditional parameter '{spec.name}' disallowed when "
                        f"{spec.condition_param}={cond_val!r}."
                    )
                continue
        if spec.name not in params:
            errors.append(f"Missing required parameter '{spec.name}'.")
            continue
        val = params[spec.name]
        if spec.distribution == ParameterDistribution.FIXED and val != spec.fixed_value:
            errors.append(
                f"Fixed parameter '{spec.name}' must equal {spec.fixed_value!r} (got {val!r})."
            )
        elif spec.distribution == ParameterDistribution.CATEGORICAL and val not in spec.choices:
            errors.append(f"Categorical '{spec.name}' value {val!r} not in {list(spec.choices)}.")
        elif spec.distribution == ParameterDistribution.INT_UNIFORM:
            if (
                not isinstance(val, int)
                or isinstance(val, bool)
                or (spec.low is not None and val < spec.low)
                or (spec.high is not None and val > spec.high)
            ):
                errors.append(f"Int '{spec.name}' value {val!r} outside [{spec.low}, {spec.high}].")
        elif spec.distribution in {
            ParameterDistribution.FLOAT_UNIFORM,
            ParameterDistribution.FLOAT_LOG_UNIFORM,
        } and (
            not isinstance(val, (int, float))
            or isinstance(val, bool)
            or (spec.low is not None and val < spec.low)
            or (spec.high is not None and val > spec.high)
        ):
            errors.append(f"Float '{spec.name}' value {val!r} outside [{spec.low}, {spec.high}].")
    return errors
