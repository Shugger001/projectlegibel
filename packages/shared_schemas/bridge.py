"""Read-only demo observations. These are not risk approval or reconciliation proof."""

from typing import Literal

from pydantic import Field, StrictBool, model_validator

from services.market_data.schemas import StrictModel, UTCStamp
from services.risk_engine.schemas import Money, Nonnegative, Positive


class DemoAccount(StrictModel):
    login: int = Field(gt=0)
    server: str = Field(min_length=1, max_length=100)
    company: str = Field(min_length=1, max_length=100)
    mode: Literal["DEMO"] = "DEMO"
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    balance: Money
    equity: Money
    free_margin: Nonnegative
    trade_allowed: StrictBool
    expert_allowed: StrictBool
    observed_at: UTCStamp


class BrokerQuote(StrictModel):
    symbol: str = Field(min_length=1, max_length=40)
    bid: Positive
    ask: Positive
    observed_at: UTCStamp

    @model_validator(mode="after")
    def spread(self) -> "BrokerQuote":
        if self.ask < self.bid:
            raise ValueError("Crossed broker quote")
        return self


class BrokerSpec(StrictModel):
    symbol: str = Field(min_length=1, max_length=40)
    base_currency: str = Field(pattern=r"^[A-Z]{3}$")
    profit_currency: str = Field(pattern=r"^[A-Z]{3}$")
    tick_size: Positive
    tick_value_loss: Nonnegative
    contract_size: Positive
    volume_min: Positive
    volume_max: Positive
    volume_step: Positive
    stop_level_points: int = Field(ge=0)
    freeze_level_points: int = Field(ge=0)
    point: Positive
    trade_mode_code: int = Field(ge=0)

    @model_validator(mode="after")
    def volume_grid(self) -> "BrokerSpec":
        if self.volume_max < self.volume_min:
            raise ValueError("Invalid broker volume range")
        return self


class BrokerPosition(StrictModel):
    ticket: int = Field(gt=0)
    symbol: str = Field(min_length=1, max_length=40)
    side: Literal["BUY", "SELL"]
    volume: Positive
    entry_price: Positive
    current_price: Positive
    stop_loss: Nonnegative
    take_profit: Nonnegative
    floating_profit: Money
    opened_at: UTCStamp


class DemoObservation(StrictModel):
    captured_at: UTCStamp
    package_version: str = Field(min_length=1, max_length=40)
    terminal_build: int = Field(gt=0)
    terminal_trade_allowed: StrictBool
    terminal_tradeapi_disabled: StrictBool
    account: DemoAccount
    quotes: tuple[BrokerQuote, ...] = Field(min_length=1, max_length=20)
    specifications: tuple[BrokerSpec, ...] = Field(min_length=1, max_length=20)
    positions: tuple[BrokerPosition, ...] = Field(max_length=1000)
    reconciliation_status: Literal["UNVERIFIED"] = "UNVERIFIED"
    execution_eligible: Literal[False] = False

    @model_validator(mode="after")
    def identities(self) -> "DemoObservation":
        symbols = [quote.symbol for quote in self.quotes]
        if (
            len(set(symbols)) != len(symbols)
            or set(symbols) != {spec.symbol for spec in self.specifications}
            or len(symbols) != len(self.specifications)
        ):
            raise ValueError("Unique matching quote/spec identities required")
        if (
            self.account.observed_at > self.captured_at
            or any(quote.observed_at > self.captured_at for quote in self.quotes)
            or any(p.opened_at > self.captured_at for p in self.positions)
        ):
            raise ValueError("Observation contains future timestamps")
        if len({p.ticket for p in self.positions}) != len(self.positions):
            raise ValueError("Duplicate broker position ticket")
        return self
