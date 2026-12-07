"""Measure fill versus an explicit contemporaneous quote. Never invents prices."""

from datetime import timedelta
from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from services.demo_integration.round_trip import DemoExport
from services.market_data.schemas import StrictModel, UTCStamp
from services.mt5_bridge.inventory import DealEvidence, OrderEvidence
from services.risk_engine.schemas import Positive


class QuoteSample(StrictModel):
    symbol: str = Field(min_length=1, max_length=40)
    observed_at: UTCStamp
    bid: Positive
    ask: Positive
    source_kind: Literal["BROKER", "RESEARCH"]

    @model_validator(mode="after")
    def uncrossed(self) -> "QuoteSample":
        if self.ask < self.bid:
            raise ValueError("Crossed quote")
        return self


def contemporaneous(quotes: tuple[QuoteSample, ...], deal: DealEvidence) -> QuoteSample | None:
    eligible = [
        quote
        for quote in quotes
        if quote.symbol == deal.symbol and quote.observed_at <= deal.occurred_at
    ]
    if not eligible:
        return None
    return max(eligible, key=lambda quote: quote.observed_at)


def measure_fill(
    deal: DealEvidence,
    order: OrderEvidence | None,
    quote: QuoteSample | None,
    *,
    tick_size: Decimal | None,
) -> dict[str, object]:
    latency_ms = None
    if order is not None:
        latency_ms = int((deal.occurred_at - order.setup_at) / timedelta(milliseconds=1))
        if latency_ms < 0:
            return {
                "status": "CLOCK_INVERSION",
                "deal_ticket": deal.ticket,
                "slippage": None,
                "slippage_ticks": None,
                "latency_ms": latency_ms,
                "execution_eligible": False,
            }
    if quote is None:
        return {
            "status": "QUALITY_UNMEASURED",
            "deal_ticket": deal.ticket,
            "reason": "No contemporaneous quote at or before the fill",
            "slippage": None,
            "slippage_ticks": None,
            "latency_ms": latency_ms,
            "execution_eligible": False,
        }
    age = deal.occurred_at - quote.observed_at
    if age > timedelta(seconds=2):
        return {
            "status": "STALE_QUOTE",
            "deal_ticket": deal.ticket,
            "quote_age_seconds": str(age.total_seconds()),
            "slippage": None,
            "slippage_ticks": None,
            "latency_ms": latency_ms,
            "execution_eligible": False,
        }
    reference = quote.ask if deal.type_code == 0 else quote.bid
    slippage = deal.price - reference if deal.type_code == 0 else reference - deal.price
    ticks = None
    if tick_size is not None and tick_size > 0:
        ticks = str((slippage / tick_size).quantize(Decimal("1")))
    return {
        "status": "MEASURED_AGAINST_QUOTE",
        "deal_ticket": deal.ticket,
        "reference_side": "ASK" if deal.type_code == 0 else "BID",
        "reference_price": str(reference),
        "fill_price": str(deal.price),
        "slippage": str(slippage),
        "slippage_ticks": ticks,
        "tick_size": str(tick_size) if tick_size is not None else None,
        "quote_source": quote.source_kind,
        "latency_ms": latency_ms,
        "execution_eligible": False,
    }


def measure_against_submission(
    deal: DealEvidence,
    intended: Decimal | None,
    *,
    tick_size: Decimal | None,
) -> dict[str, object]:
    if intended is None:
        return {
            "status": "SUBMISSION_PRICE_UNAVAILABLE",
            "deal_ticket": deal.ticket,
            "slippage": None,
            "slippage_ticks": None,
            "execution_eligible": False,
        }
    slippage = deal.price - intended if deal.type_code == 0 else intended - deal.price
    ticks = None
    if tick_size is not None and tick_size > 0:
        ticks = str((slippage / tick_size).quantize(Decimal("1")))
    return {
        "status": "MEASURED_AGAINST_SUBMISSION",
        "deal_ticket": deal.ticket,
        "intended_price": str(intended),
        "fill_price": str(deal.price),
        "slippage": str(slippage),
        "slippage_ticks": ticks,
        "tick_size": str(tick_size) if tick_size is not None else None,
        "note": "Runner intended price is not an independent bid/ask quote.",
        "execution_eligible": False,
    }


def measure_export(
    export: DemoExport,
    quotes: tuple[QuoteSample, ...],
    *,
    tick_size: Decimal | None,
    intended: dict[int, Decimal] | None = None,
) -> dict[str, object]:
    orders = {order.ticket: order for order in export.orders}
    fills = [deal for deal in export.deals if deal.type_code in (0, 1)]
    measurements = [
        measure_fill(
            deal,
            orders.get(deal.order_id),
            contemporaneous(quotes, deal),
            tick_size=tick_size,
        )
        for deal in fills
    ]
    versus_submission = [
        measure_against_submission(
            deal,
            None if intended is None else intended.get(deal.ticket),
            tick_size=tick_size,
        )
        for deal in fills
    ]
    statuses = {str(item["status"]) for item in measurements}
    if not measurements:
        overall = "NO_TRADE_FILLS"
    elif statuses == {"MEASURED_AGAINST_QUOTE"}:
        overall = "MEASURED_AGAINST_QUOTE"
    elif "CLOCK_INVERSION" in statuses:
        overall = "CLOCK_INVERSION"
    else:
        overall = "QUALITY_INCOMPLETE"
    return {
        "status": overall,
        "fills": measurements,
        "versus_submission": versus_submission,
        "execution_eligible": False,
        "note": "Quote comparison is not broker execution approval or cost evidence.",
    }
