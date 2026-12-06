"""Unverified raw broker-history export contracts, never research approval."""

from typing import Literal

from pydantic import Field, model_validator

from services.market_data.schemas import StrictModel, UTCStamp
from services.risk_engine.schemas import Positive


class Bar(StrictModel):
    opened_at: UTCStamp
    open: Positive
    high: Positive
    low: Positive
    close: Positive
    tick_volume: int = Field(ge=0)
    spread_points: int = Field(ge=0)
    real_volume: int = Field(ge=0)

    @model_validator(mode="after")
    def prices(self) -> "Bar":
        if (
            self.low > min(self.open, self.close)
            or self.high < max(self.open, self.close)
            or self.low > self.high
        ):
            raise ValueError("Invalid source OHLC")
        return self


class Series(StrictModel):
    symbol: str = Field(min_length=1, max_length=40)
    digits: int = Field(ge=0, le=10)
    point: Positive
    bars: tuple[Bar, ...] = Field(min_length=1, max_length=3000)


class RawExport(StrictModel):
    kind: Literal["UNVERIFIED_BROKER_RESEARCH_EXPORT"] = "UNVERIFIED_BROKER_RESEARCH_EXPORT"
    requested_start: UTCStamp
    requested_end_exclusive: UTCStamp
    retrieved_at: UTCStamp
    broker_company: str
    broker_server: str
    sdk_version: str
    terminal_build: int = Field(gt=0)
    series: tuple[Series, ...] = Field(min_length=1, max_length=20)
