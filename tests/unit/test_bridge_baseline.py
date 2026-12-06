import json
from datetime import timedelta
from uuid import uuid4

import pytest

from services.mt5_bridge.baseline import baseline_status, pin, read_baseline
from services.mt5_bridge.inventory import InventoryReport, accept_inventory, signature
from services.mt5_bridge.transport import Report, accept, digest
from tests.market_helpers import NOW
from tests.unit.test_bridge_inventory import InventoryTerminal, order
from tests.unit.test_bridge_transport import pairing
from tests.unit.test_mt5_bridge import FakeTerminal, profile
from windows.mt5_execution_bridge.inventory import capture
from windows.mt5_execution_bridge.reader import observe


def seed(folder, now=NOW, *, balance=1000.0, active=False, currency="USD"):
    p = pairing()
    config = p.model_dump(mode="json")
    config["secret"] = p.secret.get_secret_value()
    (folder / "pairing.json").write_text(json.dumps(config))
    api = FakeTerminal()
    api.account.balance = balance
    api.account.currency = currency
    api.tick.time_msc = int(now.timestamp() * 1000)
    obs = observe(api, profile(), clock=lambda: now)
    report = Report(
        bridge_id=p.bridge_id,
        message_id=uuid4(),
        sent_at=now,
        expires_at=now + timedelta(seconds=10),
        state="FRESH_OBSERVATION",
        observation=obs,
        signature="0" * 64,
    )
    report = report.model_copy(update={"signature": digest(report, p)})
    accept(report.model_dump_json().encode(), p, folder / "telemetry.sqlite", now)
    terminal = InventoryTerminal()
    if active:
        terminal.active = (order(),)
    inventory = capture(terminal, profile(), clock=lambda: now)
    other = InventoryReport(
        bridge_id=p.bridge_id,
        message_id=uuid4(),
        sent_at=now,
        expires_at=now + timedelta(seconds=10),
        payload=inventory,
        signature="0" * 64,
    )
    other = other.model_copy(update={"signature": signature(other, p)})
    accept_inventory(other.model_dump_json().encode(), p, folder / "inventory.sqlite", now)


def save(folder, now=NOW):
    return pin(
        pairing(),
        folder / "telemetry.sqlite",
        folder / "inventory.sqlite",
        folder / "baseline.json",
        now,
    )


def status(folder, now):
    return baseline_status(
        folder / "pairing.json",
        folder / "telemetry.sqlite",
        folder / "inventory.sqlite",
        folder / "baseline.json",
        now,
    )


def test_flat_observed_baseline_is_pinned_and_cannot_reset(tmp_path):
    seed(tmp_path)
    baseline = save(tmp_path)
    assert baseline.balance == 1000 and not baseline.execution_eligible
    assert read_baseline(tmp_path / "baseline.json", pairing()) == baseline
    original = (tmp_path / "baseline.json").read_bytes()
    with pytest.raises(FileExistsError):
        save(tmp_path)
    assert (tmp_path / "baseline.json").read_bytes() == original
    assert status(tmp_path, NOW)["state"] == "AWAITING_POST_BASELINE_EVIDENCE"
    seed(tmp_path, NOW + timedelta(seconds=1))
    result = status(tmp_path, NOW + timedelta(seconds=1))
    assert result["state"] == "NO_ACTIVITY_MATCH"
    assert result["reconciliation"] == "UNVERIFIED" and not result["execution_eligible"]
    assert "login" not in result and "server" not in result


@pytest.mark.parametrize("kind", ["stale", "active"])
def test_missing_flat_or_fresh_evidence_cannot_pin(kind, tmp_path):
    seed(tmp_path, active=kind == "active")
    with pytest.raises(ValueError):
        save(tmp_path, NOW + timedelta(seconds=3) if kind == "stale" else NOW)
    assert not (tmp_path / "baseline.json").exists()


@pytest.mark.parametrize("kind", ["baseline", "source"])
def test_modified_baseline_or_source_is_detected(kind, tmp_path):
    seed(tmp_path)
    save(tmp_path)
    path = tmp_path / "baseline.json"
    raw = json.loads(path.read_bytes())
    if kind == "baseline":
        raw["baseline"]["balance"] = "999999"
    else:
        raw["telemetry"]["observation"]["account"]["balance"] = "999999"
    path.write_text(json.dumps(raw))
    assert status(tmp_path, NOW)["state"] == "BASELINE_INVALID"


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("balance", "UNEXPLAINED_BALANCE_CHANGE"),
        ("activity", "PENDING_ORDERS_REQUIRE_REVIEW"),
        ("currency", "ACCOUNT_CURRENCY_CHANGED"),
        ("gap", "HISTORY_ARCHIVE_UNAVAILABLE"),
        ("stale", "EVIDENCE_UNAVAILABLE"),
    ],
)
def test_forward_checks_never_silently_clear_gaps_or_changes(kind, expected, tmp_path):
    seed(tmp_path)
    save(tmp_path)
    now = NOW + timedelta(hours=25) if kind == "gap" else NOW + timedelta(seconds=1)
    seed(
        tmp_path,
        now,
        balance=2000.0 if kind == "balance" else 1000.0,
        active=kind == "activity",
        currency="EUR" if kind == "currency" else "USD",
    )
    if kind == "stale":
        now += timedelta(seconds=3)
    result = status(tmp_path, now)
    assert result["state"] == expected and result["reconciliation"] == "UNVERIFIED"
    assert result["starting_balance"] == "1000.0" and not result["execution_eligible"]
