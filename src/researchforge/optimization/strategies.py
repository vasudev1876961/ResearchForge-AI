"""Provider-independent optimization strategies: Random Search & bounded Grid Search.

Optuna TPE is intentionally deferred pending separate dependency approval (WP6.34-WP6.35).
"""

from __future__ import annotations

import itertools
import math
import random
from abc import ABC, abstractmethod
from typing import Any

from researchforge.core.errors import ValidationError
from researchforge.experiments.contracts import canonical_sha256
from researchforge.optimization.contracts import (
    ParameterDistribution,
    SearchParameter,
    SearchSpace,
)

MAX_GRID_COMBINATIONS = 100


def _sample_param(spec: SearchParameter, rng: random.Random) -> Any:
    if spec.distribution == ParameterDistribution.FIXED:
        return spec.fixed_value
    if spec.distribution == ParameterDistribution.CATEGORICAL:
        return rng.choice(list(spec.choices))
    if spec.distribution == ParameterDistribution.INT_UNIFORM:
        assert spec.low is not None and spec.high is not None
        return rng.randint(int(spec.low), int(spec.high))
    if spec.distribution == ParameterDistribution.FLOAT_UNIFORM:
        assert spec.low is not None and spec.high is not None
        return round(rng.uniform(spec.low, spec.high), 6)
    if spec.distribution == ParameterDistribution.FLOAT_LOG_UNIFORM:
        assert spec.low is not None and spec.high is not None and spec.low > 0 and spec.high > 0
        val = math.exp(rng.uniform(math.log(spec.low), math.log(spec.high)))
        return round(val, 6)
    raise ValidationError(f"Unsupported distribution: {spec.distribution}")


class OptimizationStrategy(ABC):
    name: str

    @abstractmethod
    def suggest(self, space: SearchSpace, *, seed: int, n_trials: int) -> list[dict[str, Any]]:
        """Generate deterministic candidate hyperparameter dictionaries."""


class RandomSearchStrategy(OptimizationStrategy):
    """Deterministic seeded Random Search with best-effort duplicate avoidance (WP6.32)."""

    name = "random_search"

    def suggest(self, space: SearchSpace, *, seed: int, n_trials: int) -> list[dict[str, Any]]:
        if n_trials <= 0:
            raise ValidationError("n_trials must be >= 1.")
        rng = random.Random(seed)
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        max_attempts = n_trials * 10
        attempts = 0
        while len(results) < n_trials and attempts < max_attempts:
            attempts += 1
            cand: dict[str, Any] = {}
            for spec in space.parameters:
                if (
                    spec.condition_param is not None
                    and cand.get(spec.condition_param) != spec.condition_value
                ):
                    continue
                cand[spec.name] = _sample_param(spec, rng)
            h = canonical_sha256(cand)
            if h not in seen or attempts > n_trials * 5:
                seen.add(h)
                results.append(cand)
        return results


class GridSearchStrategy(OptimizationStrategy):
    """Bounded deterministic Grid Search rejecting combinatorial explosions (WP6.33)."""

    name = "grid_search"

    def __init__(
        self,
        *,
        numeric_grid_points: int = 3,
        max_combinations: int = MAX_GRID_COMBINATIONS,
    ) -> None:
        self._points = max(2, numeric_grid_points)
        self._max_combinations = max_combinations

    def _param_values(self, spec: SearchParameter) -> list[Any]:
        if spec.distribution == ParameterDistribution.FIXED:
            return [spec.fixed_value]
        if spec.distribution == ParameterDistribution.CATEGORICAL:
            return list(spec.choices)
        if spec.distribution == ParameterDistribution.INT_UNIFORM:
            assert spec.low is not None and spec.high is not None
            lo, hi = int(spec.low), int(spec.high)
            if hi - lo + 1 <= self._points:
                return list(range(lo, hi + 1))
            step = (hi - lo) / (self._points - 1)
            return sorted({round(lo + i * step) for i in range(self._points)})
        if spec.distribution == ParameterDistribution.FLOAT_UNIFORM:
            assert spec.low is not None and spec.high is not None
            step = (spec.high - spec.low) / (self._points - 1)
            return [round(spec.low + i * step, 6) for i in range(self._points)]
        if spec.distribution == ParameterDistribution.FLOAT_LOG_UNIFORM:
            assert spec.low is not None and spec.high is not None and spec.low > 0
            log_lo, log_hi = math.log(spec.low), math.log(spec.high)
            step = (log_hi - log_lo) / (self._points - 1)
            return [round(math.exp(log_lo + i * step), 6) for i in range(self._points)]
        raise ValidationError(f"Unsupported distribution: {spec.distribution}")

    def suggest(self, space: SearchSpace, *, seed: int, n_trials: int) -> list[dict[str, Any]]:
        _ = seed
        uncond = [p for p in space.parameters if p.condition_param is None]
        cond = [p for p in space.parameters if p.condition_param is not None]
        est_total = 1
        for p in uncond:
            est_total *= len(self._param_values(p))
        for p in cond:
            est_total *= len(self._param_values(p))
        if est_total > self._max_combinations:
            raise ValidationError(
                f"Grid search space ({est_total} combinations) exceeds "
                f"max_combinations={self._max_combinations}."
            )
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        value_lists = [self._param_values(p) for p in uncond]
        for combo in itertools.product(*value_lists):
            base = {p.name: v for p, v in zip(uncond, combo, strict=True)}
            active_cond = [
                p
                for p in cond
                if p.condition_param is not None
                and base.get(p.condition_param) == p.condition_value
            ]
            if not active_cond:
                h = canonical_sha256(base)
                if h not in seen:
                    seen.add(h)
                    results.append(base)
            else:
                for c_combo in itertools.product(*(self._param_values(p) for p in active_cond)):
                    merged = dict(base)
                    for p, v in zip(active_cond, c_combo, strict=True):
                        merged[p.name] = v
                    h = canonical_sha256(merged)
                    if h not in seen:
                        seen.add(h)
                        results.append(merged)
            if len(results) >= n_trials:
                break
        return results[:n_trials]


AVAILABLE_STRATEGIES: dict[str, OptimizationStrategy] = {
    "random_search": RandomSearchStrategy(),
    "grid_search": GridSearchStrategy(),
}


def get_strategy(name: str) -> OptimizationStrategy:
    key = name.strip().lower()
    if key not in AVAILABLE_STRATEGIES:
        raise ValidationError(
            f"Unsupported or deferred optimization strategy '{name}'. "
            f"Available: {sorted(AVAILABLE_STRATEGIES)} (optuna_tpe deferred pending approval)."
        )
    return AVAILABLE_STRATEGIES[key]
