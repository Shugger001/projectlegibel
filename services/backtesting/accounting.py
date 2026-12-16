"""Exact offline trade accounting. Prices and costs are explicit assumptions, not fills."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

ZERO = Decimal(0)


def _decimal(value: Decimal, *, positive: bool = False) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("Use finite Decimal amounts")
    if value < 0 or (positive and value == 0):
        raise ValueError("Amount is outside its permitted range")


@dataclass(frozen=True)
class ContractEconomics:
    """Constant linear quote-to-account conversion over this experiment only."""

    account_currency: str
    tick_size: Decimal
    account_value_per_tick_per_lot: Decimal
    commission_per_lot_per_side: Decimal
    fixed_fee_per_side: Decimal
    provenance: str

    def __post_init__(self) -> None:
        if (
            len(self.account_currency) != 3
            or not self.account_currency.isascii()
            or not self.account_currency.isalpha()
            or self.account_currency != self.account_currency.upper()
            or not self.provenance.strip()
        ):
            raise ValueError("Explicit currency and contract provenance are required")
        _decimal(self.tick_size, positive=True)
        _decimal(self.account_value_per_tick_per_lot, positive=True)
        _decimal(self.commission_per_lot_per_side)
        _decimal(self.fixed_fee_per_side)


@dataclass(frozen=True)
class SimulatedTrade:
    side: Literal["BUY", "SELL"]
    opened_at: datetime
    closed_at: datetime
    lots: Decimal
    entry: Decimal
    exit: Decimal
    gross_profit: Decimal
    commission: Decimal
    net_profit: Decimal
    account_currency: str
    exit_reason: str
    execution_eligible: Literal[False] = False


def settle_trade(
    *,
    side: Literal["BUY", "SELL"],
    opened_at: datetime,
    closed_at: datetime,
    lots: Decimal,
    entry_bid: Decimal,
    entry_ask: Decimal,
    exit_bid: Decimal,
    exit_ask: Decimal,
    entry_slippage: Decimal,
    exit_slippage: Decimal,
    economics: ContractEconomics,
    exit_reason: str,
) -> SimulatedTrade:
    """Charge spread through executable sides, then adverse slippage and both fees.

    Do not pass already slipped prices: slippage is applied exactly once here.
    No funding, rollover, variable FX conversion or nonlinear contracts are supported.
    """
    if side not in ("BUY", "SELL"):
        raise ValueError("Unsupported side")
    if (
        opened_at.utcoffset() is None
        or closed_at.utcoffset() is None
        or closed_at < opened_at
        or not exit_reason.strip()
    ):
        raise ValueError("Use aware ordered trade times and an exit reason")
    for value in (lots, entry_bid, entry_ask, exit_bid, exit_ask):
        _decimal(value, positive=True)
    for value in (entry_slippage, exit_slippage):
        _decimal(value)
    if entry_bid > entry_ask or exit_bid > exit_ask:
        raise ValueError("Crossed quotes are invalid")
    if side == "BUY":
        entry = entry_ask + entry_slippage
        exit_price = exit_bid - exit_slippage
        movement = exit_price - entry
    else:
        entry = entry_bid - entry_slippage
        exit_price = exit_ask + exit_slippage
        movement = entry - exit_price
    if min(entry, exit_price) <= 0:
        raise ValueError("Slippage produced an invalid executable price")
    gross = movement / economics.tick_size * economics.account_value_per_tick_per_lot * lots
    commission = 2 * (economics.commission_per_lot_per_side * lots + economics.fixed_fee_per_side)
    return SimulatedTrade(
        side,
        opened_at,
        closed_at,
        lots,
        entry,
        exit_price,
        gross,
        commission,
        gross - commission,
        economics.account_currency,
        exit_reason,
    )


@dataclass(frozen=True)
class Performance:
    trade_count: int
    net_profit: Decimal
    total_commission: Decimal
    win_rate: Decimal | None
    expectancy: Decimal | None
    profit_factor: Decimal | None
    maximum_closed_equity_drawdown: Decimal
    ending_balance: Decimal
    account_currency: str
    sharpe_ratio: Decimal | None = None
    sortino_ratio: Decimal | None = None
    average_win: Decimal | None = None
    average_loss: Decimal | None = None
    consecutive_losses: int = 0
    exposure: Decimal | None = None
    trade_frequency: Decimal | None = None
    execution_eligible: Literal[False] = False


def _sample_stdev(values: tuple[Decimal, ...]) -> Decimal | None:
    if len(values) < 2:
        return None
    mean = sum(values, ZERO) / Decimal(len(values))
    variance = sum(((value - mean) * (value - mean) for value in values), ZERO) / Decimal(
        len(values) - 1
    )
    if variance <= 0:
        return None
    return variance.sqrt()


def summarize(
    trades: tuple[SimulatedTrade, ...], *, initial_balance: Decimal, account_currency: str
) -> Performance:
    """Closed-trade equity only; this deliberately does not claim intratrade drawdown."""
    _decimal(initial_balance, positive=True)
    balance = peak = initial_balance
    drawdown = profit = loss = commission = ZERO
    winners = 0
    losses = 0
    streak = 0
    longest_loss = 0
    previous_close: datetime | None = None
    nets: list[Decimal] = []
    held = ZERO
    for trade in trades:
        if trade.account_currency != account_currency:
            raise ValueError("Cannot combine different account currencies")
        if previous_close is not None and trade.opened_at < previous_close:
            raise ValueError("Single-position trades must be chronological and nonoverlapping")
        previous_close = trade.closed_at
        balance += trade.net_profit
        peak = max(peak, balance)
        drawdown = max(drawdown, (peak - balance) / peak)
        commission += trade.commission
        nets.append(trade.net_profit)
        held += Decimal(str((trade.closed_at - trade.opened_at).total_seconds()))
        if trade.net_profit > 0:
            profit += trade.net_profit
            winners += 1
            streak = 0
        elif trade.net_profit < 0:
            loss -= trade.net_profit
            losses += 1
            streak += 1
            longest_loss = max(longest_loss, streak)
        else:
            streak = 0
    count = len(trades)
    mean = (balance - initial_balance) / count if count else None
    stdev = _sample_stdev(tuple(nets))
    downside = _sample_stdev(tuple(value for value in nets if value < 0))
    elapsed = ZERO
    if trades:
        elapsed = Decimal(str((trades[-1].closed_at - trades[0].opened_at).total_seconds()))
    return Performance(
        count,
        balance - initial_balance,
        commission,
        Decimal(winners) / count if count else None,
        mean,
        profit / loss if loss else None,
        drawdown,
        balance,
        account_currency,
        None if mean is None or stdev is None else mean / stdev,
        None if mean is None or downside is None else mean / downside,
        profit / winners if winners else None,
        loss / losses if losses else None,
        longest_loss,
        None if elapsed <= 0 else held / elapsed,
        None if elapsed <= 0 else Decimal(count) / (elapsed / Decimal("86400")),
    )
