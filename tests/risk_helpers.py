"""TEST_ONLY risk evidence, never represented as an actual broker connection."""

from datetime import timedelta
from decimal import Decimal as D
from uuid import uuid4

from services.risk_engine.schemas import (
    AccountEvidence,
    ContractEvidence,
    LossState,
    MarketEvidence,
    NewsEvidence,
    PositionBook,
    ProposedOrder,
    RiskConfig,
    StrategyEvidence,
)
from tests.market_helpers import NOW


def inputs():
    order = ProposedOrder(
        command_id=uuid4(),
        signal_id=1,
        account_ref="TEST_ONLY",
        mode="PAPER_SIMULATION",
        symbol="TEST_EURUSD",
        direction="BUY",
        entry_price=D("1.1002"),
        stop_loss=D("1.099"),
        take_profit=D("1.103"),
        created_at=NOW,
        expires_at=NOW + timedelta(seconds=30),
    )
    account = AccountEvidence(
        snapshot_id=1,
        account_ref="TEST_ONLY",
        mode="PAPER_SIMULATION",
        currency="USD",
        equity=D(10000),
        free_margin=D(10000),
        observed_at=NOW,
        cumulative_cashflow=D(0),
        cashflows_verified=True,
        fees_and_floating_in_equity=True,
        trading_permitted=True,
        tracking_epoch=NOW - timedelta(days=30),
        opening_day=NOW.date(),
        opening_equity=D(10000),
        opening_cashflow=D(0),
        opening_verified=True,
        historical_peak_adjusted_equity=D(10000),
        historical_peak_verified=True,
    )
    contract = ContractEvidence(
        account_ref="TEST_ONLY",
        symbol="TEST_EURUSD",
        base_currency="EUR",
        quote_currency="USD",
        observed_at=NOW,
        broker_reported=True,
        contract_size=D(100000),
        tick_size=D(".00001"),
        tick_value_loss=D(1),
        tick_value_currency="USD",
        volume_min=D(".01"),
        volume_max=D(100),
        volume_step=D(".01"),
        minimum_stop_ticks=5,
        margin_upper_bound_per_lot=D(1000),
        linear_loss_and_margin_verified=True,
        commission_round_trip_per_lot=D(7),
        fixed_fee=D(0),
        costs_verified=True,
    )
    market = MarketEvidence(
        symbol="TEST_EURUSD",
        observed_at=NOW,
        available_at=NOW,
        bid=D("1.1000"),
        ask=D("1.1002"),
        source_kind="RESEARCH",
        session_open=True,
        abnormal_volatility=False,
    )
    positions = PositionBook(
        account_ref="TEST_ONLY", currency="USD", observed_at=NOW, reconciled=True
    )
    news = NewsEvidence(
        currencies=("EUR", "USD"),
        coverage_start=NOW - timedelta(minutes=1),
        coverage_end=NOW + timedelta(minutes=1),
        retrieved_at=NOW,
        validated=True,
        passed_releases_verified=True,
        restricted=False,
    )
    strategy = StrategyEvidence(
        strategy_version_id=1, model_version_id=1, independently_validated=True, model_approved=True
    )
    losses = LossState(
        day=NOW.date(),
        opening_equity=D(10000),
        opening_cashflow=D(0),
        peak_adjusted_equity=D(10000),
    )
    return dict(
        order=order,
        account=account,
        contract=contract,
        market=market,
        positions=positions,
        news=news,
        strategy=strategy,
        losses=losses,
        config=RiskConfig(),
        now=NOW,
        runtime_mode="PAPER_SIMULATION",
        killed=False,
    )
