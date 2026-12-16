from datetime import timedelta

from services.mt5_bridge.observation_preflight import inspect as inspect_preflight
from services.mt5_bridge.observation_session import inspect as inspect_session
from tests.market_helpers import NOW


def test_preflight_does_not_start_sender_or_claim_current_observation(tmp_path):
    report = inspect_preflight(
        now=NOW,
        pairing=tmp_path / "pairing.json",
        telemetry_journal=tmp_path / "telemetry.sqlite",
        inventory_journal=tmp_path / "inventory.sqlite",
    )
    assert report["status"] == "PREFLIGHT_ONLY"
    assert report["sender_started"] is False
    assert report["observation_current"] is False
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["checks"]["sender"] == "NOT_STARTED_FROM_THIS_HOST"


def test_session_without_journals_is_not_a_live_observation(tmp_path):
    report = inspect_session(
        now=NOW + timedelta(seconds=1),
        telemetry_journal=tmp_path / "missing-telemetry.sqlite",
        inventory_journal=tmp_path / "missing-inventory.sqlite",
    )
    assert report["status"] == "NO_JOURNALS"
    assert report["observation_current"] is False
    assert report["sender_started"] is False
    assert report["telemetry_message_count"] == 0
    assert report["demo_account"] is None
    assert report["execution_eligible"] is False
