"""Verified conditional research outcomes to decision-time candidate features."""

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from services.backtesting.accounting import SimulatedTrade
from services.machine_learning.artifacts import ReviewedSample
from services.machine_learning.research import candidate_features
from services.market_data.schemas import UTCStamp
from services.market_data.store import read_bounded
from services.trading_engine.baseline import BaselineScalper
from services.trading_engine.schemas import BaselineConfig, ResearchContext, ResearchSignal


def export_samples(
    artifact: Path,
    *,
    expected_sha256: str,
    context_at: Callable[[ResearchSignal, BaselineConfig], ResearchContext],
) -> tuple[ReviewedSample, ...]:
    """Reader must enforce accepted dataset integrity and point-in-time availability.

    The exported target is a simulated, risk-sized, cost-adjusted closed outcome.
    It is not a broker fill or a validated portfolio performance claim.
    """
    raw = read_bounded(artifact, 25 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Experiment artifact hash mismatch")
    payload = json.loads(raw)
    report, inputs = payload["report"], payload["inputs"]
    if (
        report.get("status") != "CONDITIONAL_SIMULATION"
        or report.get("execution_eligible") is not False
        or report.get("performance") is None
    ):
        raise ValueError("Only complete conditional research outcomes can be exported")
    if report.get("model_decisions") or inputs.get("model_artifact_sha256"):
        raise ValueError("Model-filtered outcomes cannot be relabeled as rule-only training data")
    config = BaselineConfig.model_validate(inputs["config"])
    trades, signals, label_times = (
        report.get("trades", []),
        report.get("trade_signals", []),
        report.get("label_available_at", []),
    )
    if not trades or not len(trades) == len(signals) == len(label_times):
        raise ValueError("Exact trade/signal/label availability lineage is required")
    samples = []
    previous_close: datetime | None = None
    from pydantic import TypeAdapter

    trade_adapter = TypeAdapter(SimulatedTrade)
    stamp_adapter = TypeAdapter(UTCStamp)
    for raw_trade, raw_signal, raw_stamp in zip(trades, signals, label_times):
        trade = trade_adapter.validate_python(raw_trade)
        signal = ResearchSignal.model_validate(raw_signal)
        known_at = stamp_adapter.validate_python(raw_stamp)
        if (
            trade.execution_eligible is not False
            or trade.side != signal.direction
            or trade.opened_at < signal.decision_at
            or trade.opened_at >= signal.expires_at
            or known_at < trade.closed_at
            or known_at <= signal.decision_at
            or (previous_close is not None and trade.opened_at < previous_close)
            or not trade.net_profit.is_finite()
            or trade.net_profit != trade.gross_profit - trade.commission
        ):
            raise ValueError("Inconsistent cost, timing or trade lineage")
        previous_close = trade.closed_at
        context = context_at(signal, config)
        if context.dataset_identity_sha256 != inputs["dataset_identity"]:
            raise ValueError("Feature source dataset identity mismatch")
        regenerated = BaselineScalper(config).evaluate(context).signal
        if regenerated != signal:
            raise ValueError("Recorded signal cannot be reproduced from available source data")
        identity = hashlib.sha256(
            (
                context.dataset_identity_sha256
                + signal.configuration_sha256
                + signal.decision_at.isoformat()
            ).encode()
        ).hexdigest()
        samples.append(
            ReviewedSample(
                sample_id=identity,
                decision_at=signal.decision_at,
                label_available_at=known_at,
                symbol=context.manifest.symbol,
                features=candidate_features(context, signal),
                net_outcome=Decimal(trade.net_profit),
            )
        )
    return tuple(samples)
