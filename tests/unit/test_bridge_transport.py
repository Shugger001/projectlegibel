from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from services.mt5_bridge.receiver import create_receiver
from services.mt5_bridge.transport import Pairing, Report, accept, digest, status
from tests.market_helpers import NOW
from tests.unit.test_mt5_bridge import observation


def pairing():
    return Pairing(
        endpoint="http://100.64.0.1:8787/telemetry",
        bridge_id="TEST_ONLY",
        secret="TEST_ONLY_" * 5,
        expected_login=101,
        expected_server="TEST_ONLY",
        expected_company="TEST_ONLY",
    )


def report(state="STALE_BROKER_QUOTES", payload=None, now=NOW):
    p = pairing()
    r = Report(
        bridge_id=p.bridge_id,
        message_id=uuid4(),
        sent_at=now,
        expires_at=now + timedelta(seconds=10),
        state=state,
        observation=payload,
        signature="0" * 64,
    )
    return r.model_copy(update={"signature": digest(r, p)})


def test_heartbeat_expires_without_inventing_account_metrics(tmp_path):
    path = tmp_path / "journal.sqlite"
    assert status(path, NOW)["state"] == "NOT_CONNECTED"
    accept(report().model_dump_json().encode(), pairing(), path, NOW)
    result = status(path, NOW)
    assert result["state"] == "STALE_BROKER_QUOTES"
    assert result["position_count"] is None and result["symbols"] == []
    assert result["execution_eligible"] is False
    assert status(path, NOW + timedelta(seconds=16))["state"] == "DISCONNECTED"


def test_authenticated_fresh_data_ages_out_and_never_authorizes_execution(tmp_path):
    path = tmp_path / "journal.sqlite"
    r = report("FRESH_OBSERVATION", observation())
    accept(r.model_dump_json().encode(), pairing(), path, NOW)
    assert status(path, NOW)["position_count"] == 0
    assert status(path, NOW + timedelta(seconds=3))["state"] == "STALE_BROKER_QUOTES"
    assert status(path, NOW + timedelta(seconds=3))["position_count"] is None
    with pytest.raises(ValueError):
        accept(r.model_dump_json().encode(), pairing(), path, NOW)


@pytest.mark.parametrize("kind", ["tamper", "expired", "future", "wrong_account", "stale"])
def test_bad_messages_do_not_change_latest_status(tmp_path, kind):
    path = tmp_path / "journal.sqlite"
    r = report("FRESH_OBSERVATION", observation())
    clock = NOW
    if kind == "tamper":
        r = r.model_copy(update={"bridge_id": "ALTERED"})
    elif kind == "expired":
        clock += timedelta(seconds=10)
    elif kind == "future":
        clock -= timedelta(seconds=1)
    elif kind == "stale":
        clock += timedelta(seconds=3)
    else:
        obs = observation()
        obs = obs.model_copy(update={"account": obs.account.model_copy(update={"login": 202})})
        r = report("FRESH_OBSERVATION", obs)
    with pytest.raises(ValueError):
        accept(r.model_dump_json().encode(), pairing(), path, clock)
    assert status(path, NOW)["state"] == "NOT_CONNECTED"


def test_receiver_rejects_other_peers_and_has_no_order_route(tmp_path):
    app = create_receiver(pairing(), tmp_path / "journal.sqlite", "100.64.0.2")
    with TestClient(app, client=("100.64.0.3", 5000)) as client:
        assert client.post("/telemetry", content=report().model_dump_json()).status_code == 403
        assert client.post("/orders").status_code == 404
        assert client.get("/docs").status_code == 404


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://127.0.0.1:8787/telemetry",
        "http://example.com:8787/telemetry",
        "http://100.64.0.1:8000/telemetry",
        "http://user@100.64.0.1:8787/telemetry",
    ],
)
def test_sender_cannot_target_public_or_main_api_addresses(endpoint):
    with pytest.raises(ValidationError):
        Pairing.model_validate({**pairing().model_dump(), "endpoint": endpoint})


def test_receiver_accepts_signed_heartbeat_from_expected_peer(tmp_path):
    from datetime import UTC, datetime

    path = tmp_path / "journal.sqlite"
    r = report(now=datetime.now(UTC))
    with TestClient(
        create_receiver(pairing(), path, "100.64.0.2"), client=("100.64.0.2", 5000)
    ) as client:
        response = client.post("/telemetry", content=r.model_dump_json())
        assert response.status_code == 200
        assert response.json() == {"accepted": True, "execution_eligible": False}
        assert client.post("/telemetry", content=r.model_dump_json()).status_code == 400
    assert status(path, datetime.now(UTC))["state"] == "STALE_BROKER_QUOTES"


def test_older_status_cannot_replace_newer_status(tmp_path):
    path = tmp_path / "journal.sqlite"
    accept(report().model_dump_json().encode(), pairing(), path, NOW)
    earlier = report(now=NOW - timedelta(seconds=1))
    with pytest.raises(ValueError):
        accept(earlier.model_dump_json().encode(), pairing(), path, NOW)
    assert status(path, NOW)["state"] == "STALE_BROKER_QUOTES"


def test_dashboard_data_is_redacted_and_expires_at_oldest_quote(tmp_path):
    path = tmp_path / "journal.sqlite"
    obs = observation()
    older = obs.quotes[0].model_copy(update={"observed_at": NOW - timedelta(seconds=1)})
    obs = obs.model_copy(update={"quotes": (older,)})
    accept(report("FRESH_OBSERVATION", obs).model_dump_json().encode(), pairing(), path, NOW)
    current = status(path, NOW)
    assert current["valid_until"] == (NOW + timedelta(seconds=1)).isoformat()
    assert set(current["data"]["account"]) == {
        "currency",
        "balance",
        "equity",
        "free_margin",
        "observed_at",
    }
    assert current["data"]["account"]["balance"] == "1000.0"
    assert current["data"]["quotes"][0]["spread"] == "0.0001"
    assert current["data"]["positions"] == []
    stale = status(path, NOW + timedelta(seconds=1, microseconds=1))
    assert stale["state"] == "STALE_BROKER_QUOTES"
    assert stale["data"] is None and stale["position_count"] is None
    disconnected = status(path, NOW + timedelta(seconds=16))
    assert disconnected["data"] is None


def test_replay_retention_migrates_legacy_ids_and_never_accepts_expired_messages(tmp_path):
    import sqlite3

    path = tmp_path / "journal.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE reports_seen (id TEXT PRIMARY KEY)")
        db.execute("INSERT INTO reports_seen VALUES (?)", ("legacy-id",))
    old = report()
    accept(old.model_dump_json().encode(), pairing(), path, NOW)
    later = NOW + timedelta(hours=2)
    accept(report(now=later).model_dump_json().encode(), pairing(), path, later)
    with sqlite3.connect(path) as db:
        ids = {row[0] for row in db.execute("SELECT id FROM reports_seen")}
    assert "legacy-id" in ids and str(old.message_id) not in ids
    with pytest.raises(ValueError, match="clock or freshness"):
        accept(old.model_dump_json().encode(), pairing(), path, later)


def test_one_second_polling_accounts_for_work_time_and_backs_off_delivery_failures():
    from windows.mt5_execution_bridge.send import remaining_delay

    assert remaining_delay(10, 10.2, True) == pytest.approx(0.8)
    assert remaining_delay(10, 12, True) == 0.05
    assert remaining_delay(10, 10.2, False) == pytest.approx(4.8)
