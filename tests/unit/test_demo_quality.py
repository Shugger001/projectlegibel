from datetime import timedelta
from decimal import Decimal as D

from services.demo_integration.quality import QuoteSample, measure_export, measure_fill
from services.demo_integration.round_trip import DemoExport
from services.mt5_bridge.inventory import DealEvidence, OrderEvidence
from tests.market_helpers import NOW


def order(**changes):
    return OrderEvidence.model_validate(
        {
            "ticket": 1,
            "position_id": 1,
            "symbol": "EURUSDm",
            "type_code": 0,
            "state_code": 4,
            "volume_initial": "0.01",
            "volume_current": "0.0",
            "setup_at": NOW,
            "done_at": NOW + timedelta(milliseconds=2),
            **changes,
        }
    )


def deal(**changes):
    return DealEvidence.model_validate(
        {
            "ticket": 10,
            "order_id": 1,
            "position_id": 1,
            "symbol": "EURUSDm",
            "type_code": 0,
            "entry_code": 0,
            "volume": "0.01",
            "price": "1.10002",
            "profit": "0.0",
            "commission": "0.0",
            "swap": "0.0",
            "fee": "0.0",
            "occurred_at": NOW + timedelta(milliseconds=2),
            **changes,
        }
    )


def quote(**changes):
    return QuoteSample.model_validate(
        {
            "symbol": "EURUSDm",
            "observed_at": NOW,
            "bid": "1.10000",
            "ask": "1.10001",
            "source_kind": "BROKER",
            **changes,
        }
    )


def test_buy_fill_slippage_against_ask():
    result = measure_fill(deal(), order(), quote(), tick_size=D("0.00001"))
    assert result["status"] == "MEASURED_AGAINST_QUOTE"
    assert result["slippage"] == "0.00001"
    assert result["slippage_ticks"] == "1"
    assert result["latency_ms"] == 2
    assert result["execution_eligible"] is False


def test_missing_quote_is_unmeasured_not_zero_slippage():
    result = measure_fill(deal(), order(), None, tick_size=D("0.00001"))
    assert result["status"] == "QUALITY_UNMEASURED"
    assert result["slippage"] is None


def test_stale_quote_is_not_used():
    result = measure_fill(
        deal(),
        order(),
        quote(observed_at=NOW - timedelta(seconds=3)),
        tick_size=D("0.00001"),
    )
    assert result["status"] == "STALE_QUOTE"
    assert result["slippage"] is None


def test_export_quality_incomplete_without_quotes():
    export = DemoExport(
        kind="MT5_DEMO_DEAL_EXPORT",
        server="TEST",
        company="TEST",
        window_start=NOW - timedelta(minutes=10),
        window_end=NOW + timedelta(minutes=1),
        captured_at=NOW + timedelta(minutes=1),
        orders=(order(),),
        deals=(deal(),),
    )
    report = measure_export(export, (), tick_size=D("0.00001"))
    assert report["status"] == "QUALITY_INCOMPLETE"
    assert report["versus_submission"][0]["status"] == "SUBMISSION_PRICE_UNAVAILABLE"
    assert report["execution_eligible"] is False
