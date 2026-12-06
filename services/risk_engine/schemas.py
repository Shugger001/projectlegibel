from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BeforeValidator, Field, model_validator

from services.market_data.schemas import StrictModel, UTCStamp


def reject_float(value: object) -> object:
    if isinstance(value, (float, bool)):
        raise ValueError(
            "Risk money/price values require Decimal, integer or exact decimal strings"
        )
    return value


Money = Annotated[
    Decimal,
    BeforeValidator(reject_float),
    Field(max_digits=24, decimal_places=10, allow_inf_nan=False),
]
Positive = Annotated[Money, Field(gt=0)]
Nonnegative = Annotated[Money, Field(ge=0)]
Mode = Literal["BACKTEST", "PAPER_SIMULATION", "DEMO", "LIVE_LOCKED", "LIVE_ENABLED"]


class RiskConfig(StrictModel):
    version: str = "1.0.0"
    max_risk_fraction: Decimal = Field(
        default=Decimal("0.01"), gt=0, le=Decimal("0.01"), allow_inf_nan=False
    )
    daily_loss_fraction: Decimal = Field(
        default=Decimal("0.03"), gt=0, le=Decimal("0.03"), allow_inf_nan=False
    )
    max_drawdown_fraction: Decimal = Field(default=Decimal("0.10"), gt=0, le=1, allow_inf_nan=False)
    max_aggregate_risk_fraction: Decimal = Field(
        default=Decimal("0.03"), gt=0, le=Decimal("0.03"), allow_inf_nan=False
    )
    max_positions: int = Field(default=1, ge=1, le=10)
    max_spread_ticks: int = Field(default=30, ge=1, le=1000)
    max_slippage_ticks: int = Field(default=2, ge=0, le=100)
    account_max_age_seconds: int = Field(default=10, ge=1, le=60)
    quote_max_age_seconds: int = Field(default=2, ge=1, le=10)
    spec_max_age_seconds: int = Field(default=3600, ge=1, le=86400)
    news_max_age_seconds: int = Field(default=900, ge=1, le=3600)
    signal_max_age_seconds: int = Field(default=10, ge=1, le=60)
    decision_ttl_seconds: int = Field(default=5, ge=1, le=30)


class ProposedOrder(StrictModel):
    command_id: UUID
    signal_id: int = Field(gt=0)
    account_ref: str = Field(min_length=1, max_length=100)
    mode: Mode
    symbol: str = Field(min_length=1, max_length=40)
    direction: Literal["BUY", "SELL"]
    entry_price: Positive
    stop_loss: Positive | None
    take_profit: Positive | None
    created_at: UTCStamp
    expires_at: UTCStamp
    sizing_method: Literal["FIXED_FRACTIONAL"] = "FIXED_FRACTIONAL"
    purpose: Literal["NEW_ENTRY"] = "NEW_ENTRY"


class AccountEvidence(StrictModel):
    snapshot_id: int = Field(gt=0)
    account_ref: str
    mode: Mode
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    equity: Positive
    free_margin: Nonnegative
    observed_at: UTCStamp
    cumulative_cashflow: Money
    cashflows_verified: bool = False
    fees_and_floating_in_equity: bool = False
    trading_permitted: bool = False
    tracking_epoch: UTCStamp
    opening_day: date
    opening_equity: Positive | None = None
    opening_cashflow: Money | None = None
    opening_verified: bool = False
    historical_peak_adjusted_equity: Positive | None = None
    historical_peak_verified: bool = False


class ContractEvidence(StrictModel):
    account_ref: str
    symbol: str
    base_currency: str
    quote_currency: str
    observed_at: UTCStamp
    broker_reported: bool = False
    contract_size: Positive
    tick_size: Positive
    tick_value_loss: Positive
    tick_value_currency: str
    conversion_rate: Positive | None = None
    conversion_observed_at: UTCStamp | None = None
    conversion_verified: bool = False
    volume_min: Positive
    volume_max: Positive
    volume_step: Positive
    minimum_stop_ticks: int = Field(ge=0)
    margin_upper_bound_per_lot: Positive
    linear_loss_and_margin_verified: bool = False
    commission_round_trip_per_lot: Nonnegative
    fixed_fee: Nonnegative
    costs_verified: bool = False

    @model_validator(mode="after")
    def grid(self) -> "ContractEvidence":
        if self.volume_max < self.volume_min or self.volume_min % self.volume_step != 0:
            raise ValueError("Unsupported broker volume grid")
        return self


class MarketEvidence(StrictModel):
    symbol: str
    observed_at: UTCStamp
    available_at: UTCStamp
    bid: Positive
    ask: Positive
    source_kind: Literal["BROKER", "RESEARCH"]
    session_open: bool = False
    abnormal_volatility: bool = True

    @model_validator(mode="after")
    def coherent(self) -> "MarketEvidence":
        if self.ask < self.bid or self.available_at < self.observed_at:
            raise ValueError("Crossed quote or invalid availability")
        return self


class PositionRisk(StrictModel):
    position_id: str
    stop_protected: bool = False
    intended_loss_account_currency: Nonnegative


class PositionBook(StrictModel):
    account_ref: str
    currency: str
    observed_at: UTCStamp
    reconciled: bool = False
    positions: tuple[PositionRisk, ...] = ()


class NewsEvidence(StrictModel):
    currencies: tuple[str, ...]
    coverage_start: UTCStamp
    coverage_end: UTCStamp
    retrieved_at: UTCStamp
    validated: bool = False
    passed_releases_verified: bool = False
    restricted: bool = True

    source: str | None = Field(default=None, min_length=1, max_length=80)
    producer_policy_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    snapshot_payload_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    snapshot_artifact_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    calendar_import_id: int | None = Field(default=None, gt=0)
    assessed_at: UTCStamp | None = None
    expires_at: UTCStamp | None = None
    reason_codes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def provenance_binding(self) -> "NewsEvidence":
        fields = (
            self.source,
            self.producer_policy_sha256,
            self.snapshot_payload_sha256,
            self.assessed_at,
            self.expires_at,
        )
        if any(value is not None for value in fields):
            if any(value is None for value in fields) or not self.reason_codes:
                raise ValueError("Producer news provenance and assessment times must be complete")
            assert self.assessed_at is not None and self.expires_at is not None
            if self.assessed_at < self.retrieved_at or (
                not self.restricted and self.expires_at <= self.assessed_at
            ):
                raise ValueError("Invalid news assessment lifetime")
        elif self.calendar_import_id is not None or self.snapshot_artifact_sha256 is not None:
            raise ValueError("Archive binding requires complete producer provenance")
        return self


class StrategyEvidence(StrictModel):
    strategy_version_id: int = Field(gt=0)
    model_version_id: int | None = None
    independently_validated: bool = False
    model_approved: bool = False


class LossState(StrictModel):
    day: date
    opening_equity: Positive
    opening_cashflow: Money
    peak_adjusted_equity: Positive
    daily_latched: bool = False
    drawdown_latched: bool = False


class RiskResult(StrictModel):
    approved: bool
    reason_codes: tuple[str, ...]
    explanation: str
    volume: Positive | None = None
    intended_loss: Positive | None = None
    margin_required: Nonnegative | None = None
    risk_budget: Nonnegative | None = None
    daily_loss: Nonnegative | None = None
    drawdown_fraction: Decimal | None = None
    request_sha256: str
    expires_at: UTCStamp
    control_generation: int = Field(ge=0)
    execution_eligible: Literal[False] = False

    @model_validator(mode="after")
    def complete_verdict(self) -> "RiskResult":
        if self.approved and any(
            value is None for value in (self.volume, self.intended_loss, self.margin_required)
        ):
            raise ValueError("Approved risk verdict requires complete sizing dimensions")
        if not self.approved and any(
            value is not None for value in (self.volume, self.intended_loss, self.margin_required)
        ):
            raise ValueError("Rejected verdict cannot carry approved sizing dimensions")
        return self
