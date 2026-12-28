"""Unit tests for host-side Optuna TPE ask/tell adapter (Gate C3, L)."""

from __future__ import annotations

import pytest

from researchforge.core.errors import ValidationError
from researchforge.optimization import (
    LOGISTIC_REGRESSION_SPACE,
    SVM_SPACE,
    OptimizationDirection,
    OptunaTPEController,
    TrialStatus,
    validate_params_in_space,
)

pytestmark = pytest.mark.unit


def test_optuna_tpe_ask_tell_reproducibility_and_guided_trials() -> None:
    ctrl1 = OptunaTPEController(
        study_name="test-lr-1",
        direction=OptimizationDirection.MAXIMIZE,
        seed=42,
        n_startup_trials=2,
    )
    ctrl2 = OptunaTPEController(
        study_name="test-lr-2",
        direction=OptimizationDirection.MAXIMIZE,
        seed=42,
        n_startup_trials=2,
    )
    assert ctrl1.n_startup_trials == 2
    assert ctrl1.optuna_version

    seen_params1 = []
    seen_params2 = []
    for i in range(5):
        s1 = ctrl1.ask(LOGISTIC_REGRESSION_SPACE)
        s2 = ctrl2.ask(LOGISTIC_REGRESSION_SPACE)
        assert s1.params == s2.params
        assert s1.is_tpe_guided is (i >= 2)
        assert validate_params_in_space(LOGISTIC_REGRESSION_SPACE, s1.params) == []
        seen_params1.append(s1.params)
        seen_params2.append(s2.params)
        score = 0.90 + 0.01 * i
        ctrl1.tell(s1.optuna_trial_number, status=TrialStatus.COMPLETED, value=score)
        ctrl2.tell(s2.optuna_trial_number, status=TrialStatus.COMPLETED, value=score)

    assert seen_params1 == seen_params2

    # Unknown active trial rejected
    with pytest.raises(ValidationError, match="Unknown active Optuna trial"):
        ctrl1.tell(999, status=TrialStatus.COMPLETED, value=0.5)


def test_optuna_tpe_handles_conditional_space_and_failed_trials() -> None:
    ctrl = OptunaTPEController(
        study_name="test-svm-cond",
        direction=OptimizationDirection.MAXIMIZE,
        seed=123,
        n_startup_trials=1,
    )
    s = ctrl.ask(SVM_SPACE)
    assert validate_params_in_space(SVM_SPACE, s.params) == []
    ctrl.tell(s.optuna_trial_number, status=TrialStatus.FAILED, value=None)
