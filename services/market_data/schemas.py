"""Strict local historical-data contracts. All exported timestamps must be UTC."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


def utc_only(value: datetime) -> datetime:
    offset = value.utcoffset()
    if offset is None or offset.total_seconds() != 0:
        raise ValueError("Export timestamps must include UTC offset Z or +00:00")
    return value.astimezone(UTC)


def parse_timestamp(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("Use an ISO-8601 UTC timestamp with explicit offset")
    return datetime.fromisoformat(value)


UTCStamp = Annotated[AwareDatetime, BeforeValidator(parse_timestamp), AfterValidator(utc_only)]
Price = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=10, allow_inf_nan=False)]
TIMEFRAMES = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600}
FIAT_CURRENCIES = {
    "USD",
    "EUR",
    "GBP",
    "JPY",
    "AUD",
    "CAD",
    "CHF",
    "NZD",
    "NOK",
    "SEK",
    "DKK",
    "SGD",
    "HKD",
    "ZAR",
    "MXN",
    "TRY",
    "PLN",
    "CZK",
    "HUF",
    "CNH",
    "CNY",
}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SessionWindow(StrictModel):
    weekday: int = Field(ge=0, le=6)
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=1440)

    @model_validator(mode="after")
    def ordered(self) -> "SessionWindow":
        if self.end_minute <= self.start_minute:
            raise ValueError("Split sessions crossing midnight into separate days")
        return self


class Closure(StrictModel):
    start: UTCStamp
    end: UTCStamp
    reason: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def ordered(self) -> "Closure":
        if self.end <= self.start:
            raise ValueError("Closure end must follow start")
        return self


class ValidationPolicy(StrictModel):
    max_relative_price_jump: Decimal = Field(
        default=Decimal("0.05"), gt=0, le=1, allow_inf_nan=False
    )
    max_relative_spread: Decimal = Field(default=Decimal("0.01"), gt=0, le=1, allow_inf_nan=False)
    max_tick_gap_seconds: int = Field(default=60, ge=1, le=3600)


class Manifest(StrictModel):
    schema_version: Literal[1] = 1
    source: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_. -]+$")
    source_reference: str = Field(min_length=1, max_length=500)
    usage_rights: str = Field(min_length=1, max_length=1000)
    rights_confirmed: Literal[True]
    symbol: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    base_currency: str
    quote_currency: str
    kind: Literal["CANDLES", "TICKS"]
    price_basis: Literal["BID", "ASK", "MID", "BID_ASK"]
    timeframe: Literal["M1", "M5", "M15", "M30", "H1"] | None
    source_timezone: str = Field(min_length=1, max_length=80)
    session_timezone: str = Field(min_length=1, max_length=80)
    sessions: tuple[SessionWindow, ...] = Field(min_length=1, max_length=30)
    scheduled_closures: tuple[Closure, ...] = Field(default=(), max_length=100)
    period_start: UTCStamp
    period_end: UTCStamp
    retrieved_at: UTCStamp
    availability_basis: Literal["SOURCE_REPORTED", "CONSERVATIVE_EXPORT_TIME"]
    policy: ValidationPolicy = Field(default_factory=ValidationPolicy)

    @field_validator("source_timezone", "session_timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Use a known IANA timezone") from None
        return value

    @model_validator(mode="after")
    def consistent(self) -> "Manifest":
        if (
            self.base_currency not in FIAT_CURRENCIES
            or self.quote_currency not in FIAT_CURRENCIES
            or self.base_currency == self.quote_currency
        ):
            raise ValueError("Dataset must identify a supported forex currency pair")
        if self.period_end <= self.period_start or self.period_end - self.period_start > timedelta(
            days=366
        ):
            raise ValueError("Use a positive dataset interval of at most 366 days")
        if self.kind == "CANDLES" and self.timeframe is None:
            raise ValueError("Candle timeframe is required")
        if self.kind == "TICKS" and (self.timeframe is not None or self.price_basis != "BID_ASK"):
            raise ValueError("Ticks require BID_ASK basis and null timeframe")
        windows = sorted(self.sessions, key=lambda w: (w.weekday, w.start_minute))
        for left, right in zip(windows, windows[1:]):
            if left.weekday == right.weekday and left.end_minute > right.start_minute:
                raise ValueError("Trading sessions must not overlap")
        closures = sorted(self.scheduled_closures, key=lambda w: w.start)
        for earlier, later in zip(closures, closures[1:]):
            if earlier.end > later.start:
                raise ValueError("Scheduled closures must not overlap")
        return self


class OHLC(StrictModel):
    open: Price
    high: Price
    low: Price
    close: Price

    @model_validator(mode="after")
    def coherent(self) -> "OHLC":
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("Invalid OHLC relationships")
        return self


class Candle(StrictModel):
    opened_at: UTCStamp
    closed_at: UTCStamp
    available_at: UTCStamp
    completed: bool
    bid: OHLC | None = None
    ask: OHLC | None = None
    mid: OHLC | None = None

    @model_validator(mode="after")
    def coherent(self) -> "Candle":
        if self.closed_at <= self.opened_at or self.available_at < self.opened_at:
            raise ValueError("Invalid candle timestamps")
        if self.completed and self.available_at < self.closed_at:
            raise ValueError("Completed candle was not available before close")
        if not any((self.bid, self.ask, self.mid)):
            raise ValueError("Candle prices are required")
        if self.bid and self.ask:
            for field in ("open", "high", "low", "close"):
                if getattr(self.ask, field) < getattr(self.bid, field):
                    raise ValueError("Ask OHLC must not cross corresponding bid OHLC")
        return self


class Tick(StrictModel):
    observed_at: UTCStamp
    available_at: UTCStamp
    bid: Price
    ask: Price

    @model_validator(mode="after")
    def coherent(self) -> "Tick":
        if self.ask < self.bid or self.available_at < self.observed_at:
            raise ValueError("Crossed quote or invalid availability timestamp")
        return self


class Issue(StrictModel):
    code: str
    row: int | None = None
    explanation: str


class ValidationReport(StrictModel):
    validator_version: Literal["1.0.0"] = "1.0.0"
    status: Literal["ACCEPTED", "REJECTED"]
    row_count: int
    error_count: int
    issues: tuple[Issue, ...]
    issues_truncated: bool
    expected_candles: int | None
    missing_observations: int
    scheduled_closed_intervals: int
    checked_at: UTCStamp
    historical_only: Literal[True] = True
    live_eligible: Literal[False] = False
    execution_price_coverage: Literal["BID_ASK", "RESEARCH_ONLY"]
