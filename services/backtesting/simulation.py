"""Offline single-position candle simulation with a mandatory external evidence gate."""

import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from services.backtesting.accounting import (
    ContractEconomics,
    Performance,
    SimulatedTrade,
    settle_trade,
    summarize,
)
from services.backtesting.execution import protective_exit
from services.backtesting.filtering import CandidateFilter, FilterDecision
from services.backtesting.risk import CentralRiskGate, HistoricalEvidence
from services.backtesting.validation import Window
from services.market_data.schemas import Candle, Manifest
from services.risk_engine.schemas import RiskConfig, RiskResult
from services.trading_engine.baseline import BaselineScalper
from services.trading_engine.schemas import BaselineConfig, ResearchContext, ResearchSignal


@dataclass(frozen=True)
class SimulationReport:
    status: str
    candidates: int
    blocked_entries: int
    model_filtered_candidates: int
    model_decisions: tuple[FilterDecision, ...]
    trades: tuple[SimulatedTrade, ...]
    trade_signals: tuple[ResearchSignal, ...]
    label_available_at: tuple[datetime, ...]
    assessments: tuple[RiskResult, ...]
    historical_evidence: tuple[HistoricalEvidence, ...]
    risk_policy: RiskConfig | None
    maximum_candle_envelope_drawdown: Decimal
    equity_observations: tuple[tuple[datetime, Decimal], ...]
    performance: Performance | None
    restrictions: tuple[str, ...]
    execution_eligible: bool = False


@dataclass(frozen=True)
class OpenPosition:
    signal: ResearchSignal
    at: datetime
    bid: Decimal
    ask: Decimal
    lots: Decimal


def simulate(
    *,
    manifest: Manifest,
    dataset_identity: str,
    candles: tuple[Candle, ...],
    config: BaselineConfig,
    window: Window,
    economics: ContractEconomics,
    initial_balance: Decimal,
    slippage: Decimal,
    gate: CentralRiskGate | None = None,
    candidate_filter: CandidateFilter | None = None,
) -> SimulationReport:
    """Decision at a completed bar; earliest entry is a subsequent bar open.

    This kernel cannot establish historical evidence authenticity. Central risk
    evaluation consumes supplied evidence without authenticating its source. No default gate, live authority or broker exists.
    """
    if gate is not None:
        if not isinstance(gate, CentralRiskGate):
            raise TypeError("Simulation requires the central risk evidence adapter")
        gate.validate_model(economics, slippage)
    # Reuse validated monetary inputs rather than permitting floats/NaNs.
    summarize((), initial_balance=initial_balance, account_currency=economics.account_currency)
    if not isinstance(slippage, Decimal) or not slippage.is_finite() or slippage < 0:
        raise ValueError("Use nonnegative finite Decimal slippage")
    if manifest.kind != "CANDLES" or manifest.price_basis != "BID_ASK":
        raise ValueError("Paired candles are required")
    for i, bar in enumerate(candles):
        if not bar.completed or bar.bid is None or bar.ask is None:
            raise ValueError("Complete paired candles are required")
        if i and bar.opened_at < candles[i - 1].closed_at:
            raise ValueError("Candles must be chronological and nonoverlapping")
    if any(
        b.opened_at < edge < b.closed_at for b in candles for edge in (window.start, window.end)
    ):
        raise ValueError("Simulation boundaries must align with candle boundaries")
    if not candles or len(candles) > 10000:
        raise ValueError("Use 1 to 10000 candles")
    if candles[0].opened_at > window.start or candles[-1].closed_at < window.end:
        raise ValueError("Candles do not cover the requested window")
    strategy = BaselineScalper(config)
    trades: list[SimulatedTrade] = []
    trade_signals: list[ResearchSignal] = []
    label_times: list[datetime] = []
    label_available: datetime | None = None
    assessments: list[RiskResult] = []
    pending: ResearchSignal | None = None
    position: OpenPosition | None = None
    candidates = blocked = filtered = 0
    filter_decisions: list[FilterDecision] = []
    balance = initial_balance
    unavailable = False
    peak = initial_balance
    envelope_drawdown = Decimal(0)
    equity_observations: list[tuple[datetime, Decimal]] = []
    for i, bar in enumerate(candles):
        assert bar.bid is not None and bar.ask is not None
        if bar.opened_at >= window.end:
            break
        if pending is not None and position is None and bar.opened_at >= window.start:
            signal, pending = pending, None
            if signal.decision_at <= bar.opened_at < signal.expires_at:
                verdict = (
                    gate.assess(
                        signal,
                        at=bar.opened_at,
                        bid=bar.bid.open,
                        ask=bar.ask.open,
                        balance=balance,
                    )
                    if gate is not None
                    else None
                )
                if verdict is not None:
                    assessments.append(verdict)
                if verdict is None:
                    unavailable = True
                entry = (
                    bar.ask.open + slippage
                    if signal.direction == "BUY"
                    else bar.bid.open - slippage
                )
                protective = (
                    signal.stop_loss < entry < signal.take_profit
                    if signal.direction == "BUY"
                    else signal.take_profit < entry < signal.stop_loss
                )
                if (
                    verdict is not None
                    and verdict.approved
                    and verdict.volume is not None
                    and verdict.margin_required is not None
                    and verdict.margin_required <= balance
                    and verdict.expires_at > bar.opened_at
                    and protective
                ):
                    label_available = bar.available_at
                    position = OpenPosition(
                        signal, bar.opened_at, bar.bid.open, bar.ask.open, verdict.volume
                    )
                else:
                    blocked += 1
            else:
                blocked += 1
        if position is not None:
            label_available = max(label_available or bar.available_at, bar.available_at)
            signal = position.signal
            executable = bar.bid if signal.direction == "BUY" else bar.ask
            adverse_price = executable.low if signal.direction == "BUY" else executable.high
            envelope = settle_trade(
                side=signal.direction,
                opened_at=position.at,
                closed_at=bar.closed_at,
                lots=position.lots,
                entry_bid=position.bid,
                entry_ask=position.ask,
                exit_bid=adverse_price,
                exit_ask=adverse_price,
                entry_slippage=slippage,
                exit_slippage=slippage,
                economics=economics,
                exit_reason="CANDLE_ENVELOPE_ONLY",
            )
            adverse_equity = balance + envelope.net_profit
            peak = max(peak, balance)
            envelope_drawdown = max(envelope_drawdown, (peak - adverse_equity) / peak)
            equity_observations.append((bar.closed_at, adverse_equity))
            if gate is not None:
                gate.observe_equity(adverse_equity=adverse_equity, closed_balance=balance)
            # Exit slippage is charged in settlement, never twice.
            exit = protective_exit(
                signal.direction, executable, signal.stop_loss, signal.take_profit, Decimal(0)
            )
            end = bar.closed_at >= min(signal.maximum_exit_at, window.end)
            if exit is not None or end or i == len(candles) - 1:
                price = exit.price if exit is not None else executable.close
                # Only the executable side is consumed by settlement. Use a zero
                # synthetic opposite-side spread at exit, not an invented market quote.
                closed = settle_trade(
                    side=signal.direction,
                    opened_at=position.at,
                    closed_at=bar.closed_at,
                    lots=position.lots,
                    entry_bid=position.bid,
                    entry_ask=position.ask,
                    exit_bid=price,
                    exit_ask=price,
                    entry_slippage=slippage,
                    exit_slippage=slippage,
                    economics=economics,
                    exit_reason=exit.reason if exit is not None else "HORIZON_OR_DATA_END",
                )
                trades.append(closed)
                trade_signals.append(signal)
                label_times.append(label_available)
                balance += closed.net_profit
                position = None
        decision_at = bar.closed_at
        if not window.start <= decision_at < window.end or position is not None or balance <= 0:
            continue
        available = [
            (n + 1, c)
            for n, c in enumerate(candles[: i + 1])
            if c.closed_at <= decision_at and c.available_at <= decision_at
        ][-config.warmup_bars :]
        feature_context = ResearchContext(
            manifest=manifest,
            dataset_identity_sha256=dataset_identity,
            decision_at=decision_at,
            candles=tuple(c for _, c in available),
            sequences=tuple(n for n, _ in available),
        )
        decision = strategy.evaluate(feature_context)
        if decision.signal is not None:
            candidates += 1
            if candidate_filter is not None:
                try:
                    filtered_decision = candidate_filter.evaluate(feature_context, decision.signal)
                    if (
                        filtered_decision.decision_at != decision.signal.decision_at
                        or type(filtered_decision.accepted) is not bool
                        or (filtered_decision.score is None and filtered_decision.accepted)
                        or (
                            filtered_decision.score is not None
                            and (
                                type(filtered_decision.score) not in (int, float)
                                or not math.isfinite(filtered_decision.score)
                                or not 0 <= filtered_decision.score <= 1
                            )
                        )
                        or filtered_decision.execution_eligible is not False
                        or filtered_decision.model_sha256 != candidate_filter.model_sha256
                    ):
                        raise ValueError("Filter decision binding mismatch")
                except Exception:
                    filtered_decision = FilterDecision(
                        feature_context.decision_at,
                        False,
                        None,
                        ("MODEL_FILTER_UNAVAILABLE",),
                        candidate_filter.model_sha256,
                    )
                filter_decisions.append(filtered_decision)
                if filtered_decision.score is None:
                    unavailable = True
                if not filtered_decision.accepted:
                    filtered += 1
                    continue
            pending = decision.signal
    if pending is not None:
        blocked += 1
    return SimulationReport(
        status="BLOCKED_EVIDENCE_UNAVAILABLE"
        if unavailable or gate is None
        else "CONDITIONAL_SIMULATION",
        candidates=candidates,
        blocked_entries=blocked,
        model_filtered_candidates=filtered,
        model_decisions=tuple(filter_decisions),
        trades=tuple(trades),
        trade_signals=tuple(trade_signals),
        label_available_at=tuple(label_times),
        assessments=tuple(assessments),
        historical_evidence=tuple(gate.history) if gate else (),
        risk_policy=gate.config if gate else None,
        maximum_candle_envelope_drawdown=envelope_drawdown,
        equity_observations=tuple(equity_observations),
        performance=None
        if unavailable or gate is None
        else summarize(
            tuple(trades),
            initial_balance=initial_balance,
            account_currency=economics.account_currency,
        ),
        restrictions=(
            "OFFLINE_ONLY",
            "GATE_EVIDENCE_NOT_INDEPENDENTLY_AUTHENTICATED",
            "CANDLE_INTRABAR_ORDER_UNKNOWN",
            "CANDLE_ENVELOPE_IS_CONSERVATIVE_NOT_TICK_DRAWDOWN",
            "CONSTANT_LINEAR_CONTRACT_ONLY",
            "EXECUTION_LOCKED",
        ),
    )
