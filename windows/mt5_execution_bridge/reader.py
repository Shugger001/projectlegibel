"""Only documented read calls; MetaTrader5 is loaded lazily on Windows x64."""

import importlib
import math
import sys
import sysconfig
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import PureWindowsPath
from typing import Any, Literal, Protocol, cast

from pydantic import Field, model_validator

from packages.shared_schemas.bridge import (
    BrokerPosition,
    BrokerQuote,
    BrokerSpec,
    DemoAccount,
    DemoObservation,
)
from services.market_data.schemas import StrictModel


class StaleBrokerQuote(RuntimeError):
    """Quotes failed freshness checks; no usable observation may be published."""


class TerminalAPI(Protocol):
    __version__: str
    ACCOUNT_TRADE_MODE_DEMO: int
    POSITION_TYPE_BUY: int
    POSITION_TYPE_SELL: int

    def initialize(self, path: str, *, timeout: int) -> bool: ...
    def shutdown(self) -> None: ...
    def terminal_info(self) -> Any: ...
    def account_info(self) -> Any: ...
    def symbol_info(self, symbol: str) -> Any: ...
    def symbol_info_tick(self, symbol: str) -> Any: ...
    def positions_get(self) -> Any: ...


class ProbeProfile(StrictModel):
    terminal_path: str = Field(min_length=1, max_length=1000)
    expected_login: int = Field(gt=0)
    expected_server: str = Field(min_length=1, max_length=100)
    expected_company: str = Field(min_length=1, max_length=100)
    symbols: tuple[str, ...] = Field(min_length=1, max_length=20)
    timeout_ms: int = Field(default=5000, ge=1000, le=10000)
    max_quote_age_seconds: int = Field(default=2, ge=1, le=10)

    @model_validator(mode="after")
    def explicit_profile(self) -> "ProbeProfile":
        path = PureWindowsPath(self.terminal_path)
        if (
            not path.is_absolute()
            or path.drive.startswith("\\\\")
            or path.name.lower() not in {"terminal64.exe", "terminal.exe"}
        ):
            raise ValueError("Use an explicit local MT5 terminal executable path")
        if len(set(self.symbols)) != len(self.symbols) or any(
            not symbol.strip() or len(symbol) > 40 for symbol in self.symbols
        ):
            raise ValueError("Use exact unique broker symbols")
        return self


def load_terminal() -> TerminalAPI:
    if sys.platform != "win32" or sysconfig.get_platform() != "win-amd64":
        raise RuntimeError("MT5 requires a verified Windows x64 Python environment")
    return cast(TerminalAPI, importlib.import_module("MetaTrader5"))


def money(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("Missing numeric terminal field")
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Nonfinite terminal field")
    return result


def quote_price(value: Any, digits: Any, point: Any) -> Decimal:
    """Normalize only double representation noise at verified broker precision."""
    if type(digits) is not int or not 0 <= digits <= 10:
        raise ValueError("Unsupported broker price precision")
    quantum = Decimal(1).scaleb(-digits)
    if money(point) != quantum:
        raise ValueError("Broker point and digits disagree")
    raw = money(value)
    rounded = raw.quantize(quantum)
    if isinstance(value, float):
        # SDK doubles can contain a few binary rounding bits beyond symbol digits.
        # Never round an actual off-grid price: tolerate at most two double ULPs.
        difference = abs(Decimal.from_float(value) - rounded)
        if difference > Decimal.from_float(math.ulp(value)) * 2:
            raise ValueError("Broker price exceeds declared precision")
    elif rounded != raw:
        raise ValueError("Broker price exceeds declared precision")
    return rounded


def epoch_ms(value: Any) -> datetime:
    if type(value) is not int or value <= 0:
        raise ValueError("Missing broker millisecond timestamp")
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=value)


def observe(
    api: TerminalAPI,
    profile: ProbeProfile,
    *,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> DemoObservation:
    start = clock()
    if start.utcoffset() is None:
        raise ValueError("Probe clock must be aware")
    try:
        if api.initialize(profile.terminal_path, timeout=profile.timeout_ms) is not True:
            raise RuntimeError("Terminal initialization failed")

        def account_identity() -> Any:
            account = api.account_info()
            if (
                account is None
                or account.login != profile.expected_login
                or account.server != profile.expected_server
                or account.company != profile.expected_company
                or account.trade_mode != api.ACCOUNT_TRADE_MODE_DEMO
            ):
                raise RuntimeError("Expected demo account identity is not established")
            return account

        account_identity()
        quotes = []
        specs = []
        for symbol in profile.symbols:
            spec, tick = api.symbol_info(symbol), api.symbol_info_tick(symbol)
            if spec is None or tick is None or spec.name != symbol or spec.select is not True:
                raise RuntimeError("Requested exact broker symbol is unavailable or not selected")
            if money(tick.ask) < money(tick.bid):
                raise ValueError("Crossed broker quote")
            quotes.append(
                BrokerQuote(
                    symbol=symbol,
                    bid=quote_price(tick.bid, spec.digits, spec.point),
                    ask=quote_price(tick.ask, spec.digits, spec.point),
                    observed_at=epoch_ms(tick.time_msc),
                )
            )
            specs.append(
                BrokerSpec(
                    symbol=symbol,
                    base_currency=spec.currency_base,
                    profit_currency=spec.currency_profit,
                    tick_size=money(spec.trade_tick_size),
                    tick_value_loss=money(spec.trade_tick_value_loss),
                    contract_size=money(spec.trade_contract_size),
                    volume_min=money(spec.volume_min),
                    volume_max=money(spec.volume_max),
                    volume_step=money(spec.volume_step),
                    stop_level_points=spec.trade_stops_level,
                    freeze_level_points=spec.trade_freeze_level,
                    point=money(spec.point),
                    trade_mode_code=spec.trade_mode,
                )
            )
        positions = api.positions_get()
        if positions is None or len(positions) > 1000:
            raise RuntimeError("Position observation unavailable or oversized")
        observed_positions = []
        for position in positions:
            side: Literal["BUY", "SELL"] | None = (
                "BUY"
                if position.type == api.POSITION_TYPE_BUY
                else "SELL"
                if position.type == api.POSITION_TYPE_SELL
                else None
            )
            if side is None:
                raise ValueError("Unknown position direction")
            observed_positions.append(
                BrokerPosition(
                    ticket=position.ticket,
                    symbol=position.symbol,
                    side=side,
                    volume=money(position.volume),
                    entry_price=money(position.price_open),
                    current_price=money(position.price_current),
                    stop_loss=money(position.sl),
                    take_profit=money(position.tp),
                    floating_profit=money(position.profit),
                    opened_at=epoch_ms(position.time_msc),
                )
            )
        account = account_identity()
        terminal = api.terminal_info()
        captured = clock()
        if terminal is None or terminal.connected is not True:
            raise RuntimeError("Terminal disconnected")
        if captured < start:
            raise RuntimeError("Probe clock moved backwards")
        if (captured - start).total_seconds() > profile.max_quote_age_seconds:
            raise RuntimeError("Probe collection exceeded freshness limit")
        if any(quote.observed_at > captured for quote in quotes):
            raise RuntimeError("Broker quote timestamp is in the future")
        if any(
            (captured - quote.observed_at).total_seconds() > profile.max_quote_age_seconds
            for quote in quotes
        ):
            raise StaleBrokerQuote("Broker quote is stale")
        return DemoObservation(
            captured_at=captured,
            package_version=api.__version__,
            terminal_build=terminal.build,
            terminal_trade_allowed=terminal.trade_allowed,
            terminal_tradeapi_disabled=terminal.tradeapi_disabled,
            account=DemoAccount(
                login=account.login,
                server=account.server,
                company=account.company,
                currency=account.currency,
                balance=money(account.balance),
                equity=money(account.equity),
                free_margin=money(account.margin_free),
                trade_allowed=account.trade_allowed,
                expert_allowed=account.trade_expert,
                observed_at=captured,
            ),
            quotes=tuple(quotes),
            specifications=tuple(specs),
            positions=tuple(observed_positions),
        )
    finally:
        api.shutdown()
