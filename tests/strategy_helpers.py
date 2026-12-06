"""Synthetic TEST_ONLY directional fixtures, not measured forex history."""

from datetime import timedelta
from decimal import Decimal

from services.market_data.schemas import OHLC, Candle
from services.trading_engine.schemas import BaselineConfig, ResearchContext
from tests.market_helpers import NOW, START, manifest


def configuration(**overrides: object) -> BaselineConfig:
    return BaselineConfig.model_validate({"allowed_symbols": ["TEST_EURUSD"], **overrides})


def context(direction: str = "BUY", count: int = 30) -> ResearchContext:
    bars = []
    step = Decimal("0.0001") if direction == "BUY" else Decimal("-0.0001")
    spread = Decimal("0.00001")
    previous = Decimal("1.1")
    for index in range(count):
        closed = previous + step
        bid = OHLC(
            open=previous,
            close=closed,
            high=max(previous, closed) + Decimal("0.00002"),
            low=min(previous, closed) - Decimal("0.00002"),
        )
        ask = OHLC.model_validate(
            {field: getattr(bid, field) + spread for field in ("open", "high", "low", "close")}
        )
        at = START + timedelta(minutes=index)
        bars.append(
            Candle(
                opened_at=at,
                closed_at=at + timedelta(minutes=1),
                available_at=at + timedelta(minutes=1),
                completed=True,
                bid=bid,
                ask=ask,
            )
        )
        previous = closed
    metadata = manifest(period_end=START + timedelta(minutes=count), retrieved_at=NOW)
    return ResearchContext(
        manifest=metadata,
        dataset_identity_sha256="a" * 64,
        decision_at=bars[-1].closed_at,
        candles=tuple(bars),
        sequences=tuple(range(1, count + 1)),
    )
