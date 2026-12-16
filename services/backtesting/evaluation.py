"""Declare evaluation metrics without inventing P&L or sample significance."""

from decimal import Decimal
from typing import Any, Literal

from services.backtesting.accounting import Performance, SimulatedTrade, summarize

SAMPLE_KINDS = (
    "IN_SAMPLE",
    "OUT_OF_SAMPLE",
    "HOLDOUT",
    "DEMO_OBSERVATION",
    "LIVE",
)

METRICS = (
    "net_profitability",
    "maximum_drawdown",
    "profit_factor",
    "sharpe_ratio",
    "sortino_ratio",
    "expectancy",
    "win_rate",
    "average_win",
    "average_loss",
    "exposure",
    "trade_frequency",
    "consecutive_losses",
    "spread_sensitivity",
    "slippage_sensitivity",
    "commission_sensitivity",
    "performance_by_market_regime",
)


def locked_report(
    *,
    sample_kind: Literal[
        "IN_SAMPLE",
        "OUT_OF_SAMPLE",
        "HOLDOUT",
        "DEMO_OBSERVATION",
        "LIVE",
    ],
    performance: Performance | None = None,
) -> dict[str, Any]:
    if sample_kind not in SAMPLE_KINDS:
        raise ValueError("Unknown evaluation sample kind")
    return {
        "status": "NOT_A_BROKER_RESULT" if performance is not None else "NOT_COMPUTED",
        "sample_kind": sample_kind,
        "metrics": METRICS,
        "performance": None
        if performance is None
        else {
            "trade_count": performance.trade_count,
            "net_profit": str(performance.net_profit),
            "maximum_closed_equity_drawdown": str(performance.maximum_closed_equity_drawdown),
            "profit_factor": None
            if performance.profit_factor is None
            else str(performance.profit_factor),
            "sharpe_ratio": None
            if performance.sharpe_ratio is None
            else str(performance.sharpe_ratio),
            "sortino_ratio": None
            if performance.sortino_ratio is None
            else str(performance.sortino_ratio),
            "expectancy": None if performance.expectancy is None else str(performance.expectancy),
            "win_rate": None if performance.win_rate is None else str(performance.win_rate),
            "average_win": None
            if performance.average_win is None
            else str(performance.average_win),
            "average_loss": None
            if performance.average_loss is None
            else str(performance.average_loss),
            "exposure": None if performance.exposure is None else str(performance.exposure),
            "trade_frequency": None
            if performance.trade_frequency is None
            else str(performance.trade_frequency),
            "consecutive_losses": performance.consecutive_losses,
        },
        "spread_sensitivity": "NOT_COMPUTED",
        "slippage_sensitivity": "NOT_COMPUTED",
        "commission_sensitivity": "NOT_COMPUTED",
        "performance_by_market_regime": "NOT_COMPUTED",
        "statistical_significance": "NOT_CLAIMED",
        "broker_verified": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "note": (
            "Simulated closed-trade metrics are not broker-verified results, "
            "holdout acceptance, or live performance."
        ),
    }


def from_trades(
    trades: tuple[SimulatedTrade, ...],
    *,
    initial_balance: Decimal,
    account_currency: str,
    sample_kind: Literal[
        "IN_SAMPLE",
        "OUT_OF_SAMPLE",
        "HOLDOUT",
        "DEMO_OBSERVATION",
        "LIVE",
    ],
) -> dict[str, Any]:
    if sample_kind in {"HOLDOUT", "LIVE", "DEMO_OBSERVATION"} and not trades:
        return locked_report(sample_kind=sample_kind)
    return locked_report(
        sample_kind=sample_kind,
        performance=summarize(
            trades, initial_balance=initial_balance, account_currency=account_currency
        ),
    )
