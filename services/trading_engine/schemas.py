from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from services.market_data.schemas import Candle, Manifest, Price, StrictModel, UTCStamp

STRATEGY_ID = "baseline_scalper"
CODE_VERSION = "1.0.0"
HYPOTHESIS = "A completed-candle breakout in the direction of a rising or falling moving-average trend may continue over a short holding horizon. ATR-based exits and spread/volatility filters make this testable after realistic costs. This hypothesis is unvalidated and does not imply profitability."
MANDATORY_RESTRICTIONS = (
    "RISK_ENGINE_UNAVAILABLE",
    "NEWS_CLEARANCE_UNAVAILABLE",
    "MODEL_UNVALIDATED",
    "EXECUTION_LOCKED",
    "EXPOSURE_UNVERIFIED",
    "EXECUTABLE_QUOTE_UNVERIFIED",
)


class BaselineConfig(StrictModel):
    allowed_symbols: tuple[str, ...] = Field(min_length=1, max_length=30)
    allowed_timeframes: tuple[Literal["M1", "M5", "M15"], ...] = ("M1", "M5")
    fast_period: int = Field(default=9, ge=2, le=200)
    slow_period: int = Field(default=21, ge=3, le=400)
    atr_period: int = Field(default=14, ge=2, le=200)
    breakout_period: int = Field(default=3, ge=2, le=100)
    stop_atr_multiple: Decimal = Field(default=Decimal("1.5"), gt=0, le=10, allow_inf_nan=False)
    target_atr_multiple: Decimal = Field(default=Decimal("2"), gt=0, le=10, allow_inf_nan=False)
    max_spread_to_atr: Decimal = Field(default=Decimal("0.2"), gt=0, le=1, allow_inf_nan=False)
    min_atr_fraction: Decimal = Field(default=Decimal("0.00005"), gt=0, le=1, allow_inf_nan=False)
    max_atr_fraction: Decimal = Field(default=Decimal("0.005"), gt=0, le=1, allow_inf_nan=False)
    maximum_holding_bars: int = Field(default=10, ge=1, le=100)
    maximum_concurrent_positions: Literal[1] = 1
    max_data_age_bars: int = Field(default=1, ge=1, le=2)

    @model_validator(mode="after")
    def coherent(self) -> "BaselineConfig":
        if self.fast_period >= self.slow_period or self.min_atr_fraction >= self.max_atr_fraction:
            raise ValueError("Periods and volatility bounds must be strictly ordered")
        if self.stop_atr_multiple <= self.max_spread_to_atr:
            raise ValueError("Protective stop distance must exceed the allowed spread")
        if len(set(self.allowed_symbols)) != len(self.allowed_symbols) or any(
            not s or len(s) > 40 for s in self.allowed_symbols
        ):
            raise ValueError("Use unique, explicit source symbols")
        if not self.allowed_timeframes:
            raise ValueError("At least one supported timeframe is required")
        return self

    @property
    def warmup_bars(self) -> int:
        return max(self.slow_period + 1, self.atr_period + 1, self.breakout_period + 1)


class ResearchContext(StrictModel):
    manifest: Manifest
    dataset_identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision_at: UTCStamp
    candles: tuple[Candle, ...] = Field(max_length=1000)
    sequences: tuple[int, ...] = Field(max_length=1000)

    @model_validator(mode="after")
    def coherent(self) -> "ResearchContext":
        if len(self.sequences) != len(self.candles) or any(
            sequence < 1 for sequence in self.sequences
        ):
            raise ValueError("Each input candle must have a positive source sequence")
        return self


class ResearchSignal(StrictModel):
    strategy_id: Literal["baseline_scalper"] = "baseline_scalper"
    code_version: Literal["1.0.0"] = "1.0.0"
    configuration_sha256: str
    symbol: str
    timeframe: str
    direction: Literal["BUY", "SELL"]
    decision_at: UTCStamp
    input_available_at: UTCStamp
    proposed_entry: Price
    stop_loss: Price
    take_profit: Price
    expires_at: UTCStamp
    maximum_exit_at: UTCStamp
    input_sequences: tuple[int, ...]
    reason_codes: tuple[str, ...]
    explanation: str
    execution_eligible: Literal[False] = False
    restrictions: tuple[str, ...] = MANDATORY_RESTRICTIONS

    @model_validator(mode="after")
    def protective_prices(self) -> "ResearchSignal":
        if (
            self.input_available_at > self.decision_at
            or self.expires_at <= self.decision_at
            or self.maximum_exit_at <= self.decision_at
        ):
            raise ValueError("Signal must use available data and future expiry/exit deadlines")
        if self.direction == "BUY" and not self.stop_loss < self.proposed_entry < self.take_profit:
            raise ValueError("Invalid long protective prices")
        if self.direction == "SELL" and not self.take_profit < self.proposed_entry < self.stop_loss:
            raise ValueError("Invalid short protective prices")
        return self


class StrategyDecision(StrictModel):
    outcome: Literal["CANDIDATE", "NO_SETUP", "INELIGIBLE"]
    reason_codes: tuple[str, ...]
    explanation: str
    indicators: dict[str, str] = Field(default_factory=dict)
    signal: ResearchSignal | None = None
    execution_eligible: Literal[False] = False
    restrictions: tuple[str, ...] = MANDATORY_RESTRICTIONS

    @model_validator(mode="after")
    def candidate_only(self) -> "StrategyDecision":
        if (self.outcome == "CANDIDATE") != (self.signal is not None):
            raise ValueError("Only technical candidates carry proposed signals")
        return self
