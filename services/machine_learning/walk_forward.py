"""Offline rolling model evaluation restricted to the development period."""

from datetime import timedelta
from typing import Any

from pydantic import Field, model_validator

from services.backtesting.validation import Window
from services.machine_learning.research import CandidateSample, train_and_evaluate
from services.market_data.schemas import StrictModel, UTCStamp


class ModelWalkPlan(StrictModel):
    start: UTCStamp
    end: UTCStamp
    training_seconds: int = Field(ge=1, le=31622400)
    validation_seconds: int = Field(ge=1, le=31622400)
    evaluation_seconds: int = Field(ge=1, le=31622400)
    step_seconds: int = Field(ge=1, le=31622400)
    embargo_seconds: int = Field(ge=1, le=31622400)
    label_horizon_seconds: int = Field(ge=1, le=31622400)

    @model_validator(mode="after")
    def coherent(self) -> "ModelWalkPlan":
        Window(self.start, self.end)
        if self.end - self.start > timedelta(days=366):
            raise ValueError("Walk-forward period exceeds 366 days")
        if self.embargo_seconds < self.label_horizon_seconds:
            raise ValueError("Embargo must cover declared label availability horizon")
        if self.step_seconds < self.evaluation_seconds:
            raise ValueError("Walk-forward evaluation windows cannot overlap")
        self.folds()
        return self

    def folds(self) -> tuple[tuple[Window, Window, Window], ...]:
        result: list[tuple[Window, Window, Window]] = []
        cursor = self.start
        while True:
            training = Window(cursor, cursor + timedelta(seconds=self.training_seconds))
            validation = Window(
                training.end + timedelta(seconds=self.embargo_seconds),
                training.end + timedelta(seconds=self.embargo_seconds + self.validation_seconds),
            )
            evaluation = Window(
                validation.end + timedelta(seconds=self.embargo_seconds),
                validation.end + timedelta(seconds=self.embargo_seconds + self.evaluation_seconds),
            )
            if evaluation.end > self.end:
                break
            if len(result) >= 50:
                raise ValueError("Maximum 50 complete model folds")
            result.append((training, validation, evaluation))
            cursor += timedelta(seconds=self.step_seconds)
        if not result:
            raise ValueError("Plan has no complete training/validation/evaluation fold")
        return tuple(result)


def evaluate_walk_forward(
    samples: tuple[CandidateSample, ...],
    *,
    plan: ModelWalkPlan,
    development: Window,
    reserved_test: Window,
    dataset_identity: str,
    target_description: str,
) -> dict[str, Any]:
    if not development.start <= plan.start < plan.end <= development.end <= reserved_test.start:
        raise ValueError("Model walk-forward cannot enter the reserved final test interval")
    selected = tuple(sample for sample in samples if plan.start <= sample.decision_at < plan.end)
    if not selected:
        raise ValueError("No development candidates in walk-forward period")
    if any(
        sample.label_available_at - sample.decision_at
        > timedelta(seconds=plan.label_horizon_seconds)
        for sample in selected
    ):
        raise ValueError("Observed label availability exceeds declared horizon")
    reports = []
    seen_evaluations: set[str] = set()
    for index, (training, validation, evaluation) in enumerate(plan.folds(), 1):
        result = train_and_evaluate(
            selected,
            train=training,
            validation=validation,
            test=evaluation,
            dataset_identity=dataset_identity,
            target_description=target_description,
        )
        evaluation_result = result["evaluation"]
        assert isinstance(evaluation_result, dict)
        ids = set(evaluation_result["TEST"]["sample_ids"])
        if ids & seen_evaluations:
            raise ValueError("A candidate cannot be scored in multiple evaluation folds")
        seen_evaluations.update(ids)
        reports.append({"fold": index, "result": result})
    return {
        "status": "DRAFT_WALK_FORWARD_RESEARCH",
        "execution_eligible": False,
        "plan": plan.model_dump(mode="json"),
        "fold_count": len(reports),
        "unique_evaluated_candidates": len(seen_evaluations),
        "folds": reports,
        "reserved_final_test_evaluated": False,
        "restrictions": [
            "FRESH_MODEL_AND_SCALING_PER_FOLD",
            "NO_AUTOMATIC_HYPERPARAMETER_SELECTION",
            "FOLD_TEST_MEANS_DEVELOPMENT_EVALUATION_NOT_FINAL_HOLDOUT",
            "NO_ONLINE_RETRAINING",
            "CANDIDATE_OUTCOMES_NOT_PORTFOLIO_PERFORMANCE",
            "NOT_APPROVED",
        ],
    }
