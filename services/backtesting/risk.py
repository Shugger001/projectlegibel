"""Historical evidence adapter to the central pure risk evaluator. No live state writes."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import NAMESPACE_URL, uuid5

from services.backtesting.accounting import ContractEconomics
from services.risk_engine.evaluation import evaluate_trade
from services.risk_engine.schemas import (
    AccountEvidence,
    ContractEvidence,
    LossState,
    MarketEvidence,
    NewsEvidence,
    PositionBook,
    ProposedOrder,
    RiskConfig,
    RiskResult,
    StrategyEvidence,
)
from services.trading_engine.schemas import ResearchSignal


@dataclass(frozen=True)
class HistoricalEvidence:
    account: AccountEvidence
    contract: ContractEvidence
    market: MarketEvidence
    positions: PositionBook
    losses: LossState
    news: NewsEvidence | None
    strategy: StrategyEvidence | None
    provenance: str


class HistoricalEvidenceSource(Protocol):
    def at(self, signal: ResearchSignal, *, at: datetime) -> HistoricalEvidence | None: ...


class CentralRiskGate:
    """One instance per sequential experiment, with conservative loss latches.

    Source adapters must establish historical authenticity outside this class. No
    missing news/model approval is synthesized, and no broker evidence flag is set.
    """

    def __init__(
        self,
        source: HistoricalEvidenceSource,
        *,
        economics: ContractEconomics,
        slippage: Decimal,
        config: RiskConfig,
    ) -> None:
        self.source = source
        self.economics = economics
        self.slippage = slippage
        self.config = config
        self.history: list[HistoricalEvidence] = []
        self._previous_at: datetime | None = None
        self._losses: LossState | None = None

    def validate_model(self, economics: ContractEconomics, slippage: Decimal) -> None:
        if economics != self.economics or slippage != self.slippage:
            raise ValueError("Simulation costs differ from central risk adapter costs")

    def assess(
        self,
        signal: ResearchSignal,
        *,
        at: datetime,
        bid: Decimal,
        ask: Decimal,
        balance: Decimal,
    ) -> RiskResult | None:
        if self._previous_at is not None and at <= self._previous_at:
            raise ValueError("Historical risk adapter requires strictly increasing entry times")
        self._previous_at = at
        evidence = self.source.at(signal, at=at)
        if evidence is None or not evidence.provenance.strip():
            return None
        self.history.append(evidence)
        account, contract, market = evidence.account, evidence.contract, evidence.market
        conversion = (
            Decimal(1)
            if contract.tick_value_currency == account.currency
            else contract.conversion_rate
        )
        if (
            not account.opening_verified
            or account.opening_day != at.date()
            or account.opening_equity != evidence.losses.opening_equity
            or account.opening_cashflow != evidence.losses.opening_cashflow
            or not account.historical_peak_verified
            or account.historical_peak_adjusted_equity is None
            or evidence.losses.peak_adjusted_equity < account.historical_peak_adjusted_equity
            or account.mode != "BACKTEST"
            or account.equity != balance
            or account.currency != self.economics.account_currency
            or account.cumulative_cashflow != 0
            or market.source_kind != "RESEARCH"
            or market.bid != bid
            or market.ask != ask
            or market.symbol != signal.symbol
            or evidence.positions.positions
            or contract.tick_size != self.economics.tick_size
            or conversion is None
            or contract.tick_value_loss * conversion
            != self.economics.account_value_per_tick_per_lot
            or contract.commission_round_trip_per_lot
            != 2 * self.economics.commission_per_lot_per_side
            or contract.fixed_fee != 2 * self.economics.fixed_fee_per_side
            or self.slippage < 0
            or 2 * self.slippage > contract.tick_size * self.config.max_slippage_ticks
        ):
            return None
        losses = evidence.losses
        previous = self._losses
        if previous is not None:
            if losses.day < previous.day:
                return None
            if losses.day == previous.day and (
                losses.opening_equity != previous.opening_equity
                or losses.opening_cashflow != previous.opening_cashflow
            ):
                return None
            losses = losses.model_copy(
                update={
                    "peak_adjusted_equity": max(
                        previous.peak_adjusted_equity, losses.peak_adjusted_equity, balance
                    ),
                    "daily_latched": losses.daily_latched
                    or (previous.daily_latched and losses.day == previous.day),
                    "drawdown_latched": losses.drawdown_latched or previous.drawdown_latched,
                }
            )
        order = ProposedOrder(
            command_id=uuid5(NAMESPACE_URL, signal.model_dump_json() + at.isoformat()),
            signal_id=len(self.history),
            account_ref=account.account_ref,
            mode="BACKTEST",
            symbol=signal.symbol,
            direction=signal.direction,
            entry_price=ask if signal.direction == "BUY" else bid,
            stop_loss=signal.stop_loss,
            take_profit=signal.take_profit,
            created_at=signal.decision_at,
            expires_at=signal.expires_at,
        )
        verdict = evaluate_trade(
            order,
            account,
            evidence.positions,
            market,
            evidence.news,
            self.config,
            contract=contract,
            strategy=evidence.strategy,
            losses=losses,
            now=at,
            runtime_mode="BACKTEST",
            killed=False,
        )
        self._losses = losses.model_copy(
            update={
                "daily_latched": losses.daily_latched or "DAILY_LOSS_LIMIT" in verdict.reason_codes,
                "drawdown_latched": losses.drawdown_latched
                or "DRAWDOWN_LIMIT" in verdict.reason_codes,
            }
        )
        return verdict

    def observe_equity(self, *, adverse_equity: Decimal, closed_balance: Decimal) -> None:
        """Conservative candle envelope; never clear a latch from a favorable close."""
        if self._losses is None:
            raise ValueError("Risk state must exist before observing an open position")
        losses = self._losses
        peak = max(losses.peak_adjusted_equity, closed_balance)
        self._losses = losses.model_copy(
            update={
                "peak_adjusted_equity": peak,
                "daily_latched": losses.daily_latched
                or max(Decimal(0), losses.opening_equity - adverse_equity)
                >= losses.opening_equity * self.config.daily_loss_fraction,
                "drawdown_latched": losses.drawdown_latched
                or (peak - adverse_equity) / peak >= self.config.max_drawdown_fraction,
            }
        )
