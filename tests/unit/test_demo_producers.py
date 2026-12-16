from datetime import timedelta

from services.demo_integration.producers import observe_broker, observe_calendar, public_producers
from services.mt5_bridge.inventory import Inventory
from tests.market_helpers import NOW


def inventory(*, captured_at=NOW):
    return Inventory(
        login=1,
        server="Exness-MT5Trial10",
        company="Exness Technologies Ltd",
        window_start=captured_at - timedelta(minutes=10),
        window_end=captured_at,
        captured_at=captured_at,
        active_orders=(),
        history_orders=(),
        deals=(),
        positions=(),
    )


def test_missing_and_historical_inventory_are_not_current():
    missing = observe_broker(now=NOW)
    assert missing["status"] == "STALE_OR_UNAVAILABLE"
    assert missing["execution_eligible"] is False
    assert missing["live_unlocked"] is False
    assert "last_received_at" not in missing or missing.get("last_received_at") is None
    historical = observe_broker(now=NOW, inventory=inventory(captured_at=NOW - timedelta(hours=1)))
    assert historical["status"] == "STALE_OR_UNAVAILABLE"
    assert historical["observation"] == "STALE_OR_HISTORICAL"


def test_fresh_inventory_capture_is_current_but_not_executable():
    report = observe_broker(now=NOW, inventory=inventory())
    assert report["status"] == "CURRENT"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False


def test_calendar_without_a_store_is_stale():
    report = observe_calendar(now=NOW)
    assert report["status"] == "STALE_OR_UNAVAILABLE"
    assert report["observation"] == "UNAVAILABLE"
    assert report["execution_eligible"] is False


def test_public_producers_cannot_write_or_unlock():
    report = public_producers(now=NOW)
    assert report["status"] == "OBSERVATION_ONLY"
    assert report["ingest"] == "TELEMETRY_ONLY"
    assert report["write"] == "NOT_ATTEMPTED"
    assert report["dispatch"] == "NOT_ATTEMPTED"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["empirical_acceptance"] is False
    assert report["broker"]["live_unlocked"] is False
    assert report["calendar"]["execution_eligible"] is False
