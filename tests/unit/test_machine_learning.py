from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from services.backtesting.validation import Window
from services.machine_learning.model import fit, metrics
from services.machine_learning.research import (
    CandidateSample,
    candidate_features,
    train_and_evaluate,
)
from services.trading_engine.baseline import BaselineScalper
from tests.market_helpers import START
from tests.strategy_helpers import configuration, context


def samples():
    return tuple(
        CandidateSample(
            sample_id=f"TEST_ONLY_{i}",
            dataset_identity="a" * 64,
            decision_at=START + timedelta(minutes=i),
            label_available_at=START + timedelta(minutes=i, seconds=30),
            features=(float(i % 2), 0.0, 0.0, 0.0, 0.0, 1.0),
            net_outcome=Decimal(1 if i % 2 else -1),
        )
        for i in range(60)
    )


def run(data=None):
    return train_and_evaluate(
        samples() if data is None else data,
        train=Window(START, START + timedelta(minutes=20)),
        validation=Window(START + timedelta(minutes=20), START + timedelta(minutes=40)),
        test=Window(START + timedelta(minutes=40), START + timedelta(minutes=60)),
        dataset_identity="a" * 64,
        target_description="TEST_ONLY reviewed unit outcomes",
    )


def test_features_reject_delayed_and_future_inputs():
    ctx = context()
    signal = BaselineScalper(configuration()).evaluate(ctx).signal
    assert len(candidate_features(ctx, signal)) == 6
    changed = ctx.model_copy(
        update={
            "candles": (
                *ctx.candles[:-1],
                ctx.candles[-1].model_copy(
                    update={"available_at": ctx.decision_at + timedelta(seconds=1)}
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="available"):
        candidate_features(changed, signal)


def test_training_deterministic_and_only_train_statistics_are_fitted():
    original = run()
    again = run()
    assert original == again and original["execution_eligible"] is False
    changed = tuple(
        replace(sample, features=(999999.0, 0.0, 0.0, 0.0, 0.0, 1.0)) if i >= 20 else sample
        for i, sample in enumerate(samples())
    )
    assert run(changed)["model"] == original["model"]
    assert original["model"]["means"][0] == 0.5
    evaluation = original["evaluation"]["TEST"]
    assert evaluation["model_filter"]["count"] == 10
    assert evaluation["rule_only_accept_all"]["count"] == 20


def test_future_training_label_is_purged_not_leaked():
    data = samples()
    changed = (replace(data[0], label_available_at=START + timedelta(minutes=20)), *data[1:])
    with pytest.raises(ValueError, match="20"):
        run(changed)


def test_duplicate_and_wrong_dataset_samples_rejected():
    data = samples()
    with pytest.raises(ValueError, match="unique"):
        run((data[0], data[0], *data[2:]))
    with pytest.raises(ValueError, match="provenance"):
        run((replace(data[0], dataset_identity="b" * 64), *data[1:]))


def test_calibration_bins_boundary_scores_and_unavailable_ratios():
    report = metrics((0, 1), (0.0, 1.0))
    assert report["brier_score"] == 0
    assert report["reliability_bins"][0]["count"] == 1
    assert report["reliability_bins"][-1]["count"] == 1
    assert metrics((0, 0), (0.1, 0.1))["precision"] is None
    assert metrics((0, 0), (0.1, 0.1))["recall"] is None


def test_one_class_and_nonfinite_inputs_cannot_train():
    rows = tuple(sample.features for sample in samples()[:20])
    with pytest.raises(ValueError, match="both classes"):
        fit(rows, (1,) * 20)
    with pytest.raises(ValueError, match="finite"):
        fit(((float("nan"), 0.0, 0.0, 0.0, 0.0, 1.0), *rows[1:]), (0, 1) * 10)


def test_reviewed_archive_builds_repeatable_draft_artifact(tmp_path):
    import hashlib
    import json
    from dataclasses import asdict

    from services.backtesting.reports import _encode
    from services.machine_learning.artifacts import train_archive

    archive = {
        "dataset_identity": "a" * 64,
        "target_description": "TEST_ONLY synthetic outcome",
        "provenance": "TEST_ONLY not market observations",
        "label_review_attested": True,
        "train_start": START,
        "train_end": START + timedelta(minutes=20),
        "validation_start": START + timedelta(minutes=20),
        "validation_end": START + timedelta(minutes=40),
        "test_start": START + timedelta(minutes=40),
        "test_end": START + timedelta(minutes=60),
        "samples": [
            {k: v for k, v in asdict(sample).items() if k != "dataset_identity"}
            for sample in samples()
        ],
    }
    source = tmp_path / "samples.json"
    source.write_text(json.dumps(archive, default=_encode))
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "models"
    path = train_archive(source, expected_sha256=digest, output=output)
    assert train_archive(source, expected_sha256=digest, output=output) == path
    report = json.loads(path.read_text())
    assert report["report"]["status"] == "DRAFT_OFFLINE_MODEL"
    assert report["report"]["execution_eligible"] is False
    assert report["input_sha256"] == digest
    with pytest.raises(ValueError, match="hash mismatch"):
        train_archive(source, expected_sha256="0" * 64, output=output)
    path.write_text("corrupt")
    with pytest.raises(ValueError, match="integrity"):
        train_archive(source, expected_sha256=digest, output=output)
