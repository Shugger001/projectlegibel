from datetime import timedelta
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from pydantic import ValidationError

from services.mt5_bridge.inventory import (
    InventoryReport,
    accept_inventory,
    inventory_status,
    signature,
)
from tests.market_helpers import NOW
from tests.unit.test_bridge_transport import pairing
from tests.unit.test_mt5_bridge import FakeTerminal, profile
from windows.mt5_execution_bridge.inventory import capture


class InventoryTerminal(FakeTerminal):
    def __init__(self):
        super().__init__()
        self.active = ()
        self.orders = ()
        self.deals = ()
        self.order_count = 0
        self.deal_count = 0
        self.active_reads = 0
        self.change_active = False

    def orders_get(self):
        self.active_reads += 1
        if self.change_active and self.active_reads > 1:
            return (order(),)
        return self.active

    def history_orders_get(self, start, end):
        assert end - start == timedelta(days=1)
        return self.orders

    def history_deals_get(self, start, end):
        return self.deals

    def history_orders_total(self, start, end):
        return self.order_count

    def history_deals_total(self, start, end):
        return self.deal_count


def order():
    return NS(
        ticket=10,
        position_id=0,
        symbol="TEST_ONLY",
        type=2,
        state=1,
        volume_initial=0.1,
        volume_current=0.1,
        time_setup_msc=int((NOW - timedelta(hours=1)).timestamp() * 1000),
        time_done_msc=0,
    )


def packet(evidence):
    p = pairing()
    r = InventoryReport(
        bridge_id=p.bridge_id,
        message_id=uuid4(),
        sent_at=NOW,
        expires_at=NOW + timedelta(seconds=10),
        payload=evidence,
        signature="0" * 64,
    )
    return r.model_copy(update={"signature": signature(r, p)})


def test_empty_verified_reads_are_evidence_not_reconciliation_or_execution(tmp_path):
    api = InventoryTerminal()
    evidence = capture(api, profile(), clock=lambda: NOW)
    assert (
        api.closed and evidence.reconciliation == "UNVERIFIED" and not evidence.execution_eligible
    )
    r = packet(evidence)
    path = tmp_path / "inventory.sqlite"
    accept_inventory(r.model_dump_json().encode(), pairing(), path, NOW)
    result = inventory_status(path, NOW)
    assert result["state"] == "EVIDENCE_AVAILABLE" and result["active_order_count"] == 0
    assert result["deal_count"] == 0 and result["unmatched_order_references"] == 0
    assert "login" not in result and "server" not in result
    assert inventory_status(path, NOW + timedelta(seconds=46))["deal_count"] is None
    with pytest.raises(ValueError):
        accept_inventory(r.model_dump_json().encode(), pairing(), path, NOW)


@pytest.mark.parametrize(
    "kind",
    [
        "none_orders",
        "none_deals",
        "none_positions",
        "bad_count",
        "change",
        "account_switch",
        "disconnected",
        "oversized",
    ],
)
def test_missing_changing_or_mismatched_inventory_refuses_evidence(kind):
    api = InventoryTerminal()
    if kind == "none_orders":
        api.orders = None
    elif kind == "none_deals":
        api.deals = None
    elif kind == "none_positions":
        api.positions = None
    elif kind == "bad_count":
        api.deal_count = 1
    elif kind == "change":
        api.change_active = True
    elif kind == "account_switch":
        api.switch_account = True
    elif kind == "disconnected":
        api.terminal.connected = False
    else:
        api.active = (order(),) * 1001
    with pytest.raises((ValueError, RuntimeError)):
        capture(api, profile(), clock=lambda: NOW)
    assert api.closed


def test_inventory_duplicates_future_and_overlapping_orders_are_rejected():
    api = InventoryTerminal()
    api.active = (order(), order())
    with pytest.raises(ValidationError):
        capture(api, profile(), clock=lambda: NOW)
    api = InventoryTerminal()
    api.active = (order(),)
    api.orders = (order(),)
    api.order_count = 1
    with pytest.raises(ValidationError):
        capture(api, profile(), clock=lambda: NOW)


def test_inventory_tampering_expiry_and_identity_cannot_update_status(tmp_path):
    evidence = capture(InventoryTerminal(), profile(), clock=lambda: NOW)
    path = tmp_path / "inventory.sqlite"
    r = packet(evidence)
    bad = r.model_copy(update={"bridge_id": "TAMPERED"})
    with pytest.raises(ValueError):
        accept_inventory(bad.model_dump_json().encode(), pairing(), path, NOW)
    with pytest.raises(ValueError):
        accept_inventory(r.model_dump_json().encode(), pairing(), path, NOW + timedelta(seconds=10))
    wrong = packet(evidence.model_copy(update={"login": 202}))
    with pytest.raises(ValueError):
        accept_inventory(wrong.model_dump_json().encode(), pairing(), path, NOW)
    assert inventory_status(path, NOW)["active_order_count"] is None


def test_deal_references_and_cashflows_remain_review_evidence(tmp_path):
    api = InventoryTerminal()
    api.spec = NS(name="TEST_ONLY", digits=5, point=0.00001)
    stamp = int((NOW - timedelta(minutes=1)).timestamp() * 1000)
    trade = NS(
        ticket=30,
        order=999,
        position_id=20,
        symbol="TEST_ONLY",
        type=0,
        entry=0,
        volume=0.1,
        price=1.0997000000000001,
        profit=0.0,
        commission=-0.1,
        swap=0.0,
        fee=-0.01,
        time_msc=stamp,
    )
    cash = NS(
        ticket=31,
        order=0,
        position_id=0,
        symbol="",
        type=2,
        entry=0,
        volume=0.0,
        price=0.0,
        profit=1000.0,
        commission=0.0,
        swap=0.0,
        fee=0.0,
        time_msc=stamp,
    )
    api.deals = (trade, cash)
    api.deal_count = 2
    evidence = capture(api, profile(), clock=lambda: NOW)
    path = tmp_path / "inventory.sqlite"
    accept_inventory(packet(evidence).model_dump_json().encode(), pairing(), path, NOW)
    result = inventory_status(path, NOW)
    assert result["deal_count"] == 2 and result["unmatched_order_references"] == 1
    assert result["reconciliation"] == "UNVERIFIED" and result["execution_eligible"] is False
    assert str(evidence.deals[0].fee) == "-0.01"
    assert str(evidence.deals[0].price) == "1.09970"

    trade.price = 1.09970123456789
    with pytest.raises(ValueError, match="Broker price exceeds declared precision"):
        capture(api, profile(), clock=lambda: NOW)


def test_real_account_and_unsupported_history_counts_fail_closed():
    api = InventoryTerminal()
    api.account.trade_mode = 1
    with pytest.raises(RuntimeError):
        capture(api, profile(), clock=lambda: NOW)
    assert api.closed
    api = InventoryTerminal()
    api.order_count = None
    with pytest.raises(RuntimeError):
        capture(api, profile(), clock=lambda: NOW)
    assert api.closed


def test_private_inventory_route_authenticates_and_remains_separate_from_telemetry(
    tmp_path, monkeypatch
):
    from fastapi.testclient import TestClient

    from services.mt5_bridge import receiver

    monkeypatch.setattr(receiver, "datetime", NS(now=lambda *_: NOW))
    evidence = capture(InventoryTerminal(), profile(), clock=lambda: NOW)
    r = packet(evidence)
    app = receiver.create_receiver(pairing(), tmp_path / "telemetry.sqlite", "100.64.0.2")
    with TestClient(app, client=("100.64.0.2", 5000)) as client:
        assert client.post("/inventory", content=r.model_dump_json()).status_code == 200
        assert client.post("/inventory", content=r.model_dump_json()).status_code == 400
        assert client.post("/telemetry", content=r.model_dump_json()).status_code == 400
    with TestClient(app, client=("100.64.0.3", 5000)) as client:
        assert client.post("/inventory", content=r.model_dump_json()).status_code == 403
    assert inventory_status(tmp_path / "inventory.sqlite", NOW)["state"] == "EVIDENCE_AVAILABLE"
