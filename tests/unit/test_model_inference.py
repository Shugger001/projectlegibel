import hashlib
import json
from dataclasses import asdict, replace
from datetime import timedelta
from decimal import Decimal

import pytest

from services.backtesting.filtering import FilterDecision
from services.backtesting.reports import _encode
from services.backtesting.simulation import simulate
from services.backtesting.validation import Window
from services.machine_learning.artifacts import train_archive
from services.machine_learning.inference import FrozenModelFilter, load_frozen_filter
from services.machine_learning.model import FEATURE_NAMES, LogisticModel
from tests.market_helpers import START
from tests.strategy_helpers import configuration, context
from tests.unit.test_backtest_simulation import ECONOMICS, TestOnlyGate
from tests.unit.test_machine_learning import samples


def frozen(intercept=10.0):
    return FrozenModelFilter(
        LogisticModel((0.0,) * 6, (1.0,) * 6, (0.0,) * 6, intercept),
        "b" * 64,
        "a" * 64,
        START,
        "TEST_EURUSD",
    )


def portfolio(candidate_filter=None, gate=True):
    data = context(count=25)
    return simulate(
        manifest=data.manifest,
        dataset_identity=data.dataset_identity_sha256,
        candles=data.candles,
        config=configuration(),
        window=Window(data.candles[0].opened_at, data.decision_at),
        economics=ECONOMICS,
        initial_balance=Decimal("10000"),
        slippage=Decimal(".00001"),
        gate=TestOnlyGate() if gate else None,
        candidate_filter=candidate_filter,
    )


def test_accepting_filter_preserves_baseline_and_cannot_bypass_risk():
    baseline, filtered = portfolio(), portfolio(frozen())
    assert filtered.trades == baseline.trades
    assert filtered.performance == baseline.performance
    assert filtered.model_decisions and all(d.accepted for d in filtered.model_decisions)
    assert not portfolio(frozen(), gate=False).trades
    assert portfolio(frozen(), gate=False).performance is None


def test_rejecting_filter_can_remove_all_entries_without_fake_trades():
    report = portfolio(frozen(-10.0))
    assert report.candidates > 0 and report.model_filtered_candidates == report.candidates
    assert report.trades == () and report.assessments == ()
    assert report.execution_eligible is False


def test_missing_scope_and_malformed_score_fail_closed():
    unknown = replace(frozen(), symbol="OTHER")
    report = portfolio(unknown)
    assert report.trades == () and report.performance is None

    class BadFilter:
        model_sha256 = "b" * 64

        def evaluate(self, context, signal):
            return FilterDecision(signal.decision_at, True, float("nan"), (), self.model_sha256)

    bad = portfolio(BadFilter())
    assert bad.trades == () and bad.performance is None


def test_model_artifact_loading_requires_unseen_future_scope_and_valid_parameters(tmp_path):
    rows = tuple(replace(sample, symbol="TEST_EURUSD") for sample in samples())
    source = tmp_path / "source.json"
    source.write_text(
        json.dumps(
            {
                "dataset_identity": "a" * 64,
                "target_description": "TEST_ONLY",
                "provenance": "TEST_ONLY",
                "label_review_attested": True,
                "train_start": START,
                "train_end": START + timedelta(minutes=20),
                "validation_start": START + timedelta(minutes=20),
                "validation_end": START + timedelta(minutes=40),
                "test_start": START + timedelta(minutes=40),
                "test_end": START + timedelta(minutes=60),
                "samples": [
                    {k: v for k, v in asdict(sample).items() if k != "dataset_identity"}
                    for sample in rows
                ],
            },
            default=_encode,
        )
    )
    artifact = train_archive(
        source,
        expected_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        output=tmp_path / "models",
    )
    model = load_frozen_filter(artifact, expected_sha256=artifact.stem, dataset_identity="a" * 64)
    assert model.model.feature_names == FEATURE_NAMES
    with pytest.raises(ValueError, match="after all model"):
        model.validate_window(Window(START, START + timedelta(minutes=1)))
    model.validate_window(Window(START + timedelta(minutes=60), START + timedelta(minutes=70)))
    with pytest.raises(ValueError, match="hash mismatch"):
        load_frozen_filter(artifact, expected_sha256="0" * 64, dataset_identity="a" * 64)
    payload = json.loads(artifact.read_text())
    payload["report"]["model"]["scales"] = [0.0] * 6
    raw = json.dumps(payload).encode()
    artifact.write_bytes(raw)
    with pytest.raises(ValueError, match="parameters"):
        load_frozen_filter(
            artifact, expected_sha256=hashlib.sha256(raw).hexdigest(), dataset_identity="a" * 64
        )
