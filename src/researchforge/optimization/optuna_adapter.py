"""Host-side Optuna TPE ask/tell adapter (Gate C3).

All scientific model training remains strictly inside the hardened WSL2 Docker sandbox.
Never passes model-training callbacks into Optuna.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import optuna

from researchforge.core.errors import ValidationError
from researchforge.optimization.contracts import (
    OptimizationDirection,
    ParameterDistribution,
    SearchSpace,
    TrialStatus,
)

DEFAULT_N_STARTUP_TRIALS = 2


@dataclass(frozen=True, slots=True)
class OptunaSuggestedTrial:
    optuna_trial_number: int
    params: dict[str, Any]
    is_tpe_guided: bool


class OptunaTPEController:
    """Persistent-capable ask/tell wrapper around `optuna.samplers.TPESampler`."""

    def __init__(
        self,
        *,
        study_name: str,
        direction: OptimizationDirection = OptimizationDirection.MAXIMIZE,
        seed: int = 42,
        n_startup_trials: int = DEFAULT_N_STARTUP_TRIALS,
        storage_url: str | None = None,
    ) -> None:
        self._n_startup = max(1, n_startup_trials)
        self._direction = direction
        opt_dir: Literal["maximize", "minimize"] = (
            "maximize" if direction == OptimizationDirection.MAXIMIZE else "minimize"
        )
        sampler = optuna.samplers.TPESampler(
            seed=seed,
            n_startup_trials=self._n_startup,
        )
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        self._study = optuna.create_study(
            study_name=study_name,
            direction=opt_dir,
            sampler=sampler,
            storage=storage_url,
            load_if_exists=storage_url is not None,
        )
        self._active_trials: dict[int, optuna.trial.Trial] = {}

    @property
    def n_startup_trials(self) -> int:
        return self._n_startup

    @property
    def optuna_version(self) -> str:
        return optuna.__version__

    def ask(self, space: SearchSpace) -> OptunaSuggestedTrial:
        """Request the next validated hyperparameter dictionary without running training."""
        trial = self._study.ask()
        params: dict[str, Any] = {}
        for spec in space.parameters:
            if (
                spec.condition_param is not None
                and params.get(spec.condition_param) != spec.condition_value
            ):
                continue
            if spec.distribution == ParameterDistribution.FIXED:
                params[spec.name] = spec.fixed_value
            elif spec.distribution == ParameterDistribution.CATEGORICAL:
                params[spec.name] = trial.suggest_categorical(spec.name, list(spec.choices))
            elif spec.distribution == ParameterDistribution.INT_UNIFORM:
                assert spec.low is not None and spec.high is not None
                params[spec.name] = trial.suggest_int(spec.name, int(spec.low), int(spec.high))
            elif spec.distribution == ParameterDistribution.FLOAT_UNIFORM:
                assert spec.low is not None and spec.high is not None
                params[spec.name] = round(
                    float(trial.suggest_float(spec.name, spec.low, spec.high)), 6
                )
            elif spec.distribution == ParameterDistribution.FLOAT_LOG_UNIFORM:
                assert spec.low is not None and spec.high is not None and spec.low > 0
                params[spec.name] = round(
                    float(trial.suggest_float(spec.name, spec.low, spec.high, log=True)), 6
                )
            else:
                raise ValidationError(f"Unsupported distribution: {spec.distribution}")
        self._active_trials[trial.number] = trial
        is_guided = trial.number >= self._n_startup
        return OptunaSuggestedTrial(
            optuna_trial_number=trial.number,
            params=params,
            is_tpe_guided=is_guided,
        )

    def tell(
        self,
        optuna_trial_number: int,
        *,
        status: TrialStatus,
        value: float | None = None,
    ) -> None:
        """Report sandbox-verified outcome back to Optuna."""
        trial = self._active_trials.pop(optuna_trial_number, None)
        if trial is None:
            raise ValidationError(f"Unknown active Optuna trial number: {optuna_trial_number}")
        if status == TrialStatus.COMPLETED and value is not None:
            self._study.tell(trial, value)
        else:
            self._study.tell(trial, state=optuna.trial.TrialState.FAIL)
