"""Phase 10.2.3 tests: v2.1 feature schema, selection guard & non-empty invariant."""

from __future__ import annotations

import pytest

from researchforge.core.errors import SecurityError
from researchforge.training import (
    ABLATION_SETS,
    PREDICTOR_FEATURE_SCHEMA_V2_VERSION,
    assert_no_target_leakage,
    validate_final_selection,
)

pytestmark = pytest.mark.unit


def test_feature_schema_v2_1_removes_permanently_empty_columns() -> None:
    assert PREDICTOR_FEATURE_SCHEMA_V2_VERSION == "2.1.0"
    for name in ("v2_with_hparams", "v2_full"):
        cols = ABLATION_SETS[name]
        assert "hp_min_samples_split" not in cols
        assert "hp_min_samples_leaf" not in cols
        assert_no_target_leakage(cols)


def test_final_selection_guard_blocks_unjustified_override() -> None:
    ok = validate_final_selection(selected_candidate="rf_100", cv_winner="rf_100")
    assert ok.override_used is False and ok.override_reason is None

    with pytest.raises(SecurityError, match="does not match CV winner"):
        validate_final_selection(selected_candidate="gb_100", cv_winner="rf_100")

    with pytest.raises(SecurityError, match="does not match CV winner"):
        validate_final_selection(
            selected_candidate="gb_100", cv_winner="rf_100", override_reason="   "
        )

    over = validate_final_selection(
        selected_candidate="gb_100",
        cv_winner="rf_100",
        override_reason="Smaller model size (198 KB vs larger RF) for latency comparison.",
    )
    assert over.override_used is True and over.selected_candidate == "gb_100"
