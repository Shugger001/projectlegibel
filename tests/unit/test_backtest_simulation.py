from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal as D

import pytest

from services.backtesting.accounting import ContractEconomics
from services.backtesting.reports import save_report
from services.backtesting.risk import CentralRiskGate, HistoricalEvidence
from services.backtesting.simulation import simulate
from services.backtesting.validation import Window
from services.risk_engine.schemas import RiskConfig
from tests.risk_helpers import inputs
from tests.strategy_helpers import configuration, context

ECONOMICS = ContractEconomics("USD", D(".00001"), D("1"), D("3"), D("0"), "TEST_ONLY")


class TestSource:
    __test__ = False

    def __init__(self, approve=True, margin=None):
        self.approve = approve
        self.margin = margin
        self.seen = []

    def at(self, signal, *, at):
        data = inputs()
        balance = D("10000")
        self.seen.append((signal, at, signal.proposed_entry, signal.proposed_entry, balance))
        account = data["account"].model_copy(
            update={
                "mode": "BACKTEST",
                "observed_at": at,
                "opening_day": at.date(),
                "tracking_epoch": at - timedelta(days=1),
                "free_margin": self.margin if self.margin is not None else balance,
            }
        )
        # Fixture trend candles have a fixed .00001 spread; next open equals last close.
        bid = (
            signal.proposed_entry - D(".00001")
            if signal.direction == "BUY"
            else signal.proposed_entry
        )
        ask = bid + D(".00001")
        self.seen[-1] = (signal, at, bid, ask, balance)
        return HistoricalEvidence(
            account=account,
            contract=data["contract"].model_copy(
                update={
                    "observed_at": at,
                    "commission_round_trip_per_lot": D("6"),
                }
            ),
            market=data["market"].model_copy(
                update={"observed_at": at, "available_at": at, "bid": bid, "ask": ask}
            ),
            positions=data["positions"].model_copy(update={"observed_at": at}),
            losses=data["losses"].model_copy(update={"day": at.date()}),
            news=data["news"].model_copy(
                update={
                    "retrieved_at": at,
                    "coverage_start": at - timedelta(minutes=1),
                    "coverage_end": at + timedelta(minutes=1),
                    "restricted": not self.approve,
                }
            ),
            strategy=data["strategy"],
            provenance="TEST_ONLY",
        )


class TestOnlyGate(CentralRiskGate):
    __test__ = False

    def __init__(self, approve=True, margin=None):
        source = TestSource(approve, margin)
        super().__init__(source, economics=ECONOMICS, slippage=D(".00001"), config=RiskConfig())
        self.seen = source.seen


def run(gate=None, data=None, window=None):
    data = data or context(count=50)
    return simulate(
        manifest=data.manifest,
        dataset_identity=data.dataset_identity_sha256,
        candles=data.candles,
        config=configuration(),
        window=window or Window(data.candles[0].opened_at, data.candles[-1].closed_at),
        economics=ECONOMICS,
        initial_balance=D("10000"),
        slippage=D(".00001"),
        gate=gate,
    )


def test_default_missing_evidence_blocks_every_fill_and_withholds_metrics():
    report = run()
    assert report.candidates > 0 and report.blocked_entries > 0
    assert report.trades == () and report.performance is None
    assert report.status == "BLOCKED_EVIDENCE_UNAVAILABLE"
    assert report.execution_eligible is False


@pytest.mark.parametrize("direction", ["BUY", "SELL"])
def test_conditional_simulation_next_bar_entry_and_exact_costs(direction):
    gate = TestOnlyGate()
    report = run(gate, context(direction, count=25))
    assert report.trades and report.performance.trade_count == len(report.trades)
    assert report.assessments
    for trade in report.trades:
        signal, at, bid, ask, _ = next(x for x in gate.seen if x[1] == trade.opened_at)
        assert signal.decision_at <= at
        assert trade.entry == (ask + D(".00001") if direction == "BUY" else bid - D(".00001"))
        assert trade.commission == trade.lots * D("6")
        assert not trade.execution_eligible


def test_explicit_rejections_never_fill():
    report = run(TestOnlyGate(False))
    assert report.candidates > 0 and not report.trades
    assert all(not assessment.approved for assessment in report.assessments)


def test_partial_candle_boundary_is_rejected():
    data = context()
    with pytest.raises(ValueError, match="boundaries"):
        run(window=Window(data.candles[0].opened_at + timedelta(seconds=1), data.decision_at))


def test_delayed_inputs_cannot_create_premature_entry():
    data = context(count=50)
    delayed = data.model_copy(
        update={
            "candles": tuple(
                c.model_copy(update={"available_at": data.decision_at + timedelta(days=1)})
                for c in data.candles
            )
        }
    )
    report = run(TestOnlyGate(), delayed)
    assert report.candidates == 0 and not report.trades


def test_saved_report_is_repeatable_and_detects_corruption(tmp_path):
    data = context(count=50)
    inputs = {
        "dataset_identity": data.dataset_identity_sha256,
        "config": configuration(),
        "window": asdict(Window(data.candles[0].opened_at, data.decision_at)),
        "economics": asdict(ECONOMICS),
        "initial_balance": D("10000"),
        "slippage": D(".00001"),
    }
    report = run()
    path = save_report(tmp_path, report, inputs=inputs)
    assert save_report(tmp_path, report, inputs=inputs) == path
    assert '"performance":null' in path.read_text()
    path.write_text("corrupted")
    with pytest.raises(ValueError, match="integrity"):
        save_report(tmp_path, report, inputs=inputs)


def test_unaffordable_margin_never_enters():
    assert not run(TestOnlyGate(margin=D("0"))).trades


def test_arbitrary_approval_provider_is_rejected():
    with pytest.raises(TypeError, match="central risk"):
        run(object())


def test_simulation_cost_mismatch_is_rejected():
    gate = TestOnlyGate()
    gate.slippage = D("0")
    with pytest.raises(ValueError, match="costs differ"):
        run(gate)


def test_incorrect_simulated_balance_blocks_further_entries():
    report = run(TestOnlyGate())
    assert report.trades
    # The synthetic source reports the original balance after it has changed.
    assert report.status == "BLOCKED_EVIDENCE_UNAVAILABLE"
    assert report.performance is None


def test_missing_news_is_rejected_by_central_evaluator():
    from dataclasses import replace

    gate = TestOnlyGate()
    original = gate.source.at

    class MissingNews:
        def at(self, signal, *, at):
            return replace(original(signal, at=at), news=None)

    gate.source = MissingNews()
    report = run(gate)
    assert report.assessments and not report.trades
    assert all(not result.approved for result in report.assessments)
    assert report.historical_evidence and report.risk_policy == gate.config


def test_gate_cannot_rewind_or_change_same_day_loss_baseline():
    from dataclasses import replace

    from services.trading_engine.baseline import BaselineScalper

    data = context(count=25)
    signal = BaselineScalper(configuration()).evaluate(data).signal
    gate = TestOnlyGate()
    at = signal.decision_at
    bid, ask = signal.proposed_entry - D(".00001"), signal.proposed_entry
    assert gate.assess(signal, at=at, bid=bid, ask=ask, balance=D("10000")) is not None
    with pytest.raises(ValueError, match="strictly increasing"):
        gate.assess(signal, at=at, bid=bid, ask=ask, balance=D("10000"))
    original = gate.source.at

    class ResetBaseline:
        def at(self, signal, *, at):
            evidence = original(signal, at=at)
            return replace(
                evidence, losses=evidence.losses.model_copy(update={"opening_equity": D("9000")})
            )

    gate.source = ResetBaseline()
    assert (
        gate.assess(signal, at=at + timedelta(seconds=1), bid=bid, ask=ask, balance=D("10000"))
        is None
    )


def test_unverified_opening_baseline_cannot_bootstrap_risk_state():
    from dataclasses import replace

    gate = TestOnlyGate()
    original = gate.source.at

    class UnverifiedOpening:
        def at(self, signal, *, at):
            evidence = original(signal, at=at)
            return replace(
                evidence, account=evidence.account.model_copy(update={"opening_verified": False})
            )

    gate.source = UnverifiedOpening()
    report = run(gate)
    assert not report.trades and report.performance is None


def test_candle_envelope_breach_latches_even_after_recovery():
    from services.trading_engine.baseline import BaselineScalper

    signal = BaselineScalper(configuration()).evaluate(context(count=25)).signal
    gate = TestOnlyGate()
    at = signal.decision_at
    kwargs = {
        "bid": signal.proposed_entry - D(".00001"),
        "ask": signal.proposed_entry,
        "balance": D("10000"),
    }
    assert gate.assess(signal, at=at, **kwargs).approved
    gate.observe_equity(adverse_equity=D("8999"), closed_balance=D("10000"))
    verdict = gate.assess(signal, at=at + timedelta(seconds=1), **kwargs)
    assert not verdict.approved
    assert "DRAWDOWN_LIMIT" in verdict.reason_codes and "DAILY_LOSS_LIMIT" in verdict.reason_codes


def test_round_trip_slippage_must_fit_central_risk_allowance():
    gate = TestOnlyGate()
    gate.slippage = D(".00002")
    from services.trading_engine.baseline import BaselineScalper

    signal = BaselineScalper(configuration()).evaluate(context(count=25)).signal
    assert (
        gate.assess(
            signal,
            at=signal.decision_at,
            bid=signal.proposed_entry - D(".00001"),
            ask=signal.proposed_entry,
            balance=D("10000"),
        )
        is None
    )
