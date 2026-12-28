"""Unit tests for Phase 6 optimization spaces, strategies, approvals, selection & Pareto."""

from __future__ import annotations

from datetime import timedelta

import pytest

from researchforge.core.errors import SecurityError, ValidationError
from researchforge.core.models import utc_now
from researchforge.optimization import (
    GridSearchStrategy,
    OptimizationDirection,
    OptimizationObjective,
    OptimizationTrial,
    RandomSearchStrategy,
    TrialStatus,
    compute_pareto_front,
    create_optimization_approval,
    get_search_space,
    get_strategy,
    prepare_optimization_study,
    select_best_trial,
    validate_params_in_space,
    verify_optimization_approval,
)

pytestmark = pytest.mark.unit


def test_search_spaces_and_conditional_validation() -> None:
    lr = get_search_space("logistic_regression")
    assert (
        validate_params_in_space(
            lr, {"C": 1.0, "penalty": "l2", "solver": "lbfgs", "max_iter": 1000}
        )
        == []
    )
    assert validate_params_in_space(
        lr, {"C": 1e5, "penalty": "l1", "solver": "bad", "max_iter": 500}
    )

    svm = get_search_space("svm")
    assert (
        validate_params_in_space(
            svm, {"C": 1.0, "kernel": "rbf", "gamma": "scale", "probability": True}
        )
        == []
    )
    assert validate_params_in_space(svm, {"C": 1.0, "kernel": "linear", "probability": True}) == []
    # gamma disallowed when kernel=linear
    errs = validate_params_in_space(
        svm, {"C": 1.0, "kernel": "linear", "gamma": "scale", "probability": True}
    )
    assert any("Conditional" in e for e in errs)

    with pytest.raises(ValidationError):
        get_search_space("unknown_model")


def test_random_and_grid_strategies_deterministic_and_bounded() -> None:
    lr = get_search_space("logistic_regression")
    rs = RandomSearchStrategy()
    c1 = rs.suggest(lr, seed=42, n_trials=5)
    c2 = rs.suggest(lr, seed=42, n_trials=5)
    assert c1 == c2 and len(c1) == 5
    for cand in c1:
        assert validate_params_in_space(lr, cand) == []

    gs = GridSearchStrategy(numeric_grid_points=3, max_combinations=20)
    gc = gs.suggest(lr, seed=0, n_trials=6)
    assert len(gc) == 6
    for cand in gc:
        assert validate_params_in_space(lr, cand) == []

    # Combinatorial guard
    rf = get_search_space("random_forest")
    with pytest.raises(ValidationError, match="max_combinations"):
        GridSearchStrategy(numeric_grid_points=5, max_combinations=10).suggest(
            rf, seed=0, n_trials=5
        )

    # Optuna deferred explicitly
    with pytest.raises(ValidationError, match="deferred"):
        get_strategy("optuna_tpe")


def test_approvals_best_trial_tie_breaking_and_pareto() -> None:
    study, trials = prepare_optimization_study(
        name="opt-test",
        dataset_id="breast_cancer",
        model_id="logistic_regression",
        max_trials=3,
        study_seed=42,
    )
    approval = create_optimization_approval(study, approved_by="reviewer")
    verify_optimization_approval(approval, study, executed_trials=0)

    with pytest.raises(SecurityError, match="exhausted"):
        verify_optimization_approval(approval, study, executed_trials=3)

    expired = approval.model_copy(update={"expires_at": utc_now() - timedelta(minutes=1)})
    with pytest.raises(SecurityError, match="expired"):
        verify_optimization_approval(expired, study, executed_trials=0)

    # Tie-breaking: t1 and t2 share objective 0.98, t2 is faster -> t2 wins
    t0 = OptimizationTrial(
        study_id=study.study_id,
        trial_number=0,
        params=trials[0].params,
        params_sha256=trials[0].params_sha256,
        status=TrialStatus.COMPLETED,
        objective_value=0.95,
        train_seconds=0.1,
    )
    t1 = OptimizationTrial(
        study_id=study.study_id,
        trial_number=1,
        params=trials[1].params,
        params_sha256=trials[1].params_sha256,
        status=TrialStatus.COMPLETED,
        objective_value=0.98,
        train_seconds=0.5,
    )
    t2 = OptimizationTrial(
        study_id=study.study_id,
        trial_number=2,
        params=trials[2].params,
        params_sha256=trials[2].params_sha256,
        status=TrialStatus.COMPLETED,
        objective_value=0.98,
        train_seconds=0.2,
    )
    res = select_best_trial(
        study.study_id,
        [t0, t1, t2],
        OptimizationObjective(metric_name="macro_f1", direction=OptimizationDirection.MAXIMIZE),
    )
    assert res.best_trial_id == t2.trial_id
    assert res.n_completed == 3

    pareto = compute_pareto_front([t0, t1, t2], direction=OptimizationDirection.MAXIMIZE)
    by_id = {p.trial_id: p.dominated for p in pareto}
    assert by_id[t2.trial_id] is False
    assert by_id[t1.trial_id] is True
    assert by_id[t0.trial_id] is False
