from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from services.backtesting.experiments import ExperimentPlan, execute_plan
from tests.market_helpers import START
from tests.unit.test_backtest_simulation import run


def plan(**changes):
    return ExperimentPlan.model_validate(
        {
            "start": START,
            "train_end": START + timedelta(minutes=30),
            "validation_end": START + timedelta(minutes=70),
            "end": START + timedelta(minutes=100),
            "embargo_seconds": 600,
            "holding_horizon_seconds": 600,
            "walk_training_seconds": 1200,
            "walk_evaluation_seconds": 600,
            "walk_step_seconds": 600,
            "selected_configuration_sha256": "a" * 64,
            "selection_reason": "TEST_ONLY frozen rule configuration before test release",
            **changes,
        }
    )


def test_development_and_sensitivity_never_touch_holdout():
    specification = plan()
    calls = []
    blocked = run()

    def runner(window, multiplier):
        calls.append((window, multiplier))
        return blocked

    cases = execute_plan(specification, runner)
    assert cases and all(case.split != "TEST" for case in cases)
    assert all(window.end <= specification.validation_end for window, _ in calls)
    assert any(multiplier == Decimal(2) for _, multiplier in calls)
    assert all(case.result.performance is None for case in cases)
    released = execute_plan(specification, runner, release_test=True)
    assert sum(case.split == "TEST" for case in released) == 1
    assert released[-1].window == specification.splits()["TEST"]


@pytest.mark.parametrize(
    "changes",
    [
        {"embargo_seconds": 1},
        {"walk_step_seconds": 1},
        {"slippage_multipliers": ["1", "NaN"]},
        {"slippage_multipliers": ["1", "1"]},
        {"walk_training_seconds": 999999},
        {"selection_reason": " "},
    ],
)
def test_invalid_or_leaky_plans_rejected(changes):
    with pytest.raises(ValidationError):
        plan(**changes)
