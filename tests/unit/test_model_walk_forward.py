import hashlib
import json
from dataclasses import asdict, replace
from datetime import timedelta

import pytest
from pydantic import ValidationError

from services.backtesting.reports import _encode
from services.backtesting.validation import Window
from services.machine_learning.artifacts import train_archive
from services.machine_learning.walk_forward import ModelWalkPlan, evaluate_walk_forward
from tests.market_helpers import START
from tests.unit.test_machine_learning import samples


def data():
    base = samples()
    return tuple(
        replace(
            base[index % 60],
            sample_id=f"TEST_ONLY_{index}",
            decision_at=START + timedelta(minutes=index),
            label_available_at=START + timedelta(minutes=index, seconds=30),
            symbol="TEST_EURUSD",
        )
        for index in range(180)
    )


def plan(**changes):
    return ModelWalkPlan.model_validate(
        {
            "start": START,
            "end": START + timedelta(minutes=120),
            "training_seconds": 1260,
            "validation_seconds": 1260,
            "evaluation_seconds": 1260,
            "step_seconds": 1260,
            "embargo_seconds": 30,
            "label_horizon_seconds": 30,
            **changes,
        }
    )


def evaluate(rows=None, specification=None):
    return evaluate_walk_forward(
        data() if rows is None else rows,
        plan=specification or plan(),
        development=Window(START, START + timedelta(minutes=120)),
        reserved_test=Window(START + timedelta(minutes=120), START + timedelta(minutes=180)),
        dataset_identity="a" * 64,
        target_description="TEST_ONLY synthetic reviewed outcomes",
    )


def test_folds_retrain_and_evaluations_never_repeat_candidates():
    report = evaluate()
    assert report["fold_count"] == 3
    assert report["reserved_final_test_evaluated"] is False
    assert not report["execution_eligible"]
    identities = [
        identity
        for fold in report["folds"]
        for identity in fold["result"]["evaluation"]["TEST"]["sample_ids"]
    ]
    assert len(identities) == len(set(identities)) == report["unique_evaluated_candidates"]
    assert (
        report["folds"][0]["result"]["model"]["means"]
        != report["folds"][1]["result"]["model"]["means"]
    )


def test_reserved_final_test_cannot_change_walk_forward_results():
    original = evaluate()
    changed = tuple(
        replace(
            sample, features=(999999.0, 0.0, 1.0, 0.0, 0.0, 1.0), net_outcome=-sample.net_outcome
        )
        if index >= 120
        else sample
        for index, sample in enumerate(data())
    )
    assert evaluate(changed) == original


def test_later_development_data_cannot_change_earlier_fold():
    original = evaluate()
    changed = tuple(
        replace(sample, features=(100.0, 0.0, 1.0, 0.0, 0.0, 1.0)) if index >= 65 else sample
        for index, sample in enumerate(data())
    )
    assert evaluate(changed)["folds"][0] == original["folds"][0]


def test_overlap_understated_horizon_and_holdout_access_rejected():
    with pytest.raises(ValidationError, match="overlap"):
        plan(step_seconds=1)
    with pytest.raises(ValidationError, match="Embargo"):
        plan(embargo_seconds=1)
    with pytest.raises(ValueError, match="reserved final test"):
        evaluate(specification=plan(end=START + timedelta(minutes=121)))
    rows = data()
    with pytest.raises(ValueError, match="availability"):
        evaluate((replace(rows[0], label_available_at=START + timedelta(seconds=31)), *rows[1:]))


def test_insufficient_folds_and_fold_limit_rejected():
    with pytest.raises(ValidationError, match="no complete"):
        plan(end=START + timedelta(minutes=10))
    with pytest.raises(ValidationError, match="Maximum 50"):
        plan(
            training_seconds=1,
            validation_seconds=1,
            evaluation_seconds=1,
            step_seconds=1,
            embargo_seconds=1,
            label_horizon_seconds=1,
        )


def test_walk_mode_creates_repeatable_research_artifact(tmp_path):
    rows = data()
    archive = {
        "dataset_identity": "a" * 64,
        "target_description": "TEST_ONLY outcomes",
        "provenance": "TEST_ONLY",
        "label_review_attested": True,
        "train_start": START,
        "train_end": START + timedelta(minutes=60),
        "validation_start": START + timedelta(minutes=60),
        "validation_end": START + timedelta(minutes=120),
        "test_start": START + timedelta(minutes=120),
        "test_end": START + timedelta(minutes=180),
        "samples": [
            {k: v for k, v in asdict(sample).items() if k != "dataset_identity"} for sample in rows
        ],
    }
    path = tmp_path / "source.json"
    path.write_text(json.dumps(archive, default=_encode))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    result = train_archive(
        path, expected_sha256=digest, output=tmp_path / "models", walk_plan=plan()
    )
    assert (
        train_archive(path, expected_sha256=digest, output=tmp_path / "models", walk_plan=plan())
        == result
    )
    saved = json.loads(result.read_text())["report"]
    assert saved["status"] == "DRAFT_WALK_FORWARD_RESEARCH"
    assert saved["reserved_final_test_evaluated"] is False
