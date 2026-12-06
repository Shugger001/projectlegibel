"""Chronological experiment orchestration. Fixed-rule strategy, no model fitting."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Callable, Literal

from pydantic import Field, model_validator

from services.backtesting.simulation import SimulationReport
from services.backtesting.validation import Window, chronological_splits, walk_forward
from services.market_data.schemas import StrictModel, UTCStamp


class ExperimentPlan(StrictModel):
    start: UTCStamp
    train_end: UTCStamp
    validation_end: UTCStamp
    end: UTCStamp
    embargo_seconds: int = Field(ge=1, le=31622400)
    holding_horizon_seconds: int = Field(ge=1, le=31622400)
    walk_training_seconds: int = Field(ge=1, le=31622400)
    walk_evaluation_seconds: int = Field(ge=1, le=31622400)
    walk_step_seconds: int = Field(ge=1, le=31622400)
    selected_configuration_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_reason: str = Field(min_length=1, max_length=2000)
    slippage_multipliers: tuple[Decimal, ...] = (Decimal(1), Decimal(2))

    @model_validator(mode="after")
    def chronology(self) -> "ExperimentPlan":
        if self.embargo_seconds < self.holding_horizon_seconds:
            raise ValueError("Embargo must cover the declared maximum holding horizon")
        self.splits()
        folds = self.folds()
        if not folds or len(folds) > 100:
            raise ValueError("Plan requires 1 to 100 complete walk-forward folds")
        if not self.selection_reason.strip():
            raise ValueError("Record the pre-test selection rationale")
        if (
            not 1 <= len(self.slippage_multipliers) <= 10
            or any(not v.is_finite() or v < 1 or v > 10 for v in self.slippage_multipliers)
            or len(set(self.slippage_multipliers)) != len(self.slippage_multipliers)
            or Decimal(1) not in self.slippage_multipliers
        ):
            raise ValueError("Use unique finite slippage stress multipliers in [1,10], including 1")
        return self

    def splits(self) -> dict[str, Window]:
        return chronological_splits(
            self.start,
            self.train_end,
            self.validation_end,
            self.end,
            embargo=timedelta(seconds=self.embargo_seconds),
        )

    def folds(self) -> tuple[tuple[Window, Window], ...]:
        # Development folds never consume the final held-out test interval.
        return walk_forward(
            Window(self.start, self.validation_end),
            training=timedelta(seconds=self.walk_training_seconds),
            evaluation=timedelta(seconds=self.walk_evaluation_seconds),
            embargo=timedelta(seconds=self.embargo_seconds),
            step=timedelta(seconds=self.walk_step_seconds),
        )


@dataclass(frozen=True)
class ExperimentCase:
    label: str
    split: Literal["TRAIN", "VALIDATION", "TEST", "WALK_FORWARD"]
    window: Window
    slippage_multiplier: Decimal
    result: SimulationReport


def execute_plan(
    plan: ExperimentPlan,
    runner: Callable[[Window, Decimal], SimulationReport],
    *,
    release_test: bool = False,
) -> tuple[ExperimentCase, ...]:
    """Runner must create a fresh isolated ledger/gate per case.

    Training windows document development scope for the fixed rule baseline.
    They do not claim learned parameter fitting or independent model validation.
    """
    cases: list[ExperimentCase] = []
    splits = plan.splits()
    for name in ("TRAIN", "VALIDATION"):
        split: Literal["TRAIN", "VALIDATION"] = "TRAIN" if name == "TRAIN" else "VALIDATION"
        window = splits[name]
        cases.append(ExperimentCase(name, split, window, Decimal(1), runner(window, Decimal(1))))
    for index, (_, evaluation) in enumerate(plan.folds(), 1):
        cases.append(
            ExperimentCase(
                f"WALK_FORWARD_{index}",
                "WALK_FORWARD",
                evaluation,
                Decimal(1),
                runner(evaluation, Decimal(1)),
            )
        )
    for multiplier in plan.slippage_multipliers:
        if multiplier != 1:
            window = splits["VALIDATION"]
            cases.append(
                ExperimentCase(
                    f"SLIPPAGE_X{multiplier}",
                    "VALIDATION",
                    window,
                    multiplier,
                    runner(window, multiplier),
                )
            )
    if release_test:
        window = splits["TEST"]
        cases.append(ExperimentCase("TEST", "TEST", window, Decimal(1), runner(window, Decimal(1))))
    return tuple(cases)
