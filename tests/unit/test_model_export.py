import hashlib
import json
from dataclasses import asdict
from decimal import Decimal

import pytest

from services.backtesting.reports import save_report
from services.backtesting.validation import Window
from services.machine_learning.export import export_samples
from tests.strategy_helpers import configuration, context
from tests.unit.test_backtest_simulation import ECONOMICS, TestOnlyGate, run


def artifact(tmp_path, blocked=False):
    data = context(count=25)
    report = run(None if blocked else TestOnlyGate(), data)
    path = save_report(
        tmp_path,
        report,
        inputs={
            "dataset_identity": data.dataset_identity_sha256,
            "config": configuration(),
            "window": asdict(Window(data.candles[0].opened_at, data.decision_at)),
            "economics": asdict(ECONOMICS),
            "initial_balance": Decimal("10000"),
            "slippage": Decimal(".00001"),
        },
    )
    return path


def source(signal, config):
    # The first technical candidate in this synthetic fixture is at candle 22.
    return context(count=22)


def test_export_reconstructs_features_and_uses_actual_simulated_outcome(tmp_path):
    path = artifact(tmp_path)
    samples = export_samples(path, expected_sha256=path.stem, context_at=source)
    report = json.loads(path.read_text())["report"]
    assert len(samples) == len(report["trades"]) == 1
    assert samples[0].net_outcome == Decimal(report["trades"][0]["net_profit"])
    assert samples[0].label_available_at > samples[0].decision_at
    assert len(samples[0].features) == 6


def test_blocked_and_hash_mismatched_sources_cannot_export(tmp_path):
    path = artifact(tmp_path, blocked=True)
    with pytest.raises(ValueError, match="conditional"):
        export_samples(path, expected_sha256=path.stem, context_at=source)
    with pytest.raises(ValueError, match="hash mismatch"):
        export_samples(path, expected_sha256="0" * 64, context_at=source)


def test_wrong_context_and_missing_lineage_are_rejected(tmp_path):
    path = artifact(tmp_path)
    with pytest.raises(ValueError, match="reproduced"):
        export_samples(
            path,
            expected_sha256=path.stem,
            context_at=lambda signal, config: context("SELL", count=22),
        )
    payload = json.loads(path.read_text())
    payload["report"]["trade_signals"] = []
    raw = json.dumps(payload).encode()
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="lineage"):
        export_samples(path, expected_sha256=hashlib.sha256(raw).hexdigest(), context_at=source)


def test_label_cannot_be_known_before_trade_closes(tmp_path):
    path = artifact(tmp_path)
    payload = json.loads(path.read_text())
    payload["report"]["label_available_at"][0] = payload["report"]["trade_signals"][0][
        "decision_at"
    ]
    raw = json.dumps(payload).encode()
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="timing"):
        export_samples(path, expected_sha256=hashlib.sha256(raw).hexdigest(), context_at=source)


def test_filtered_outcomes_cannot_be_recycled_as_rule_only_labels(tmp_path):
    path = artifact(tmp_path)
    payload = json.loads(path.read_text())
    payload["inputs"]["model_artifact_sha256"] = "c" * 64
    raw = json.dumps(payload).encode()
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="Model-filtered"):
        export_samples(path, expected_sha256=hashlib.sha256(raw).hexdigest(), context_at=source)
