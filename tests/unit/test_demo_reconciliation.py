from datetime import timedelta
from decimal import Decimal as D

from services.demo_integration.reconciliation import reconcile
from services.demo_integration.round_trip import DemoExport, verify
from services.mt5_bridge.inventory import DealEvidence, Inventory, OrderEvidence
from tests.market_helpers import NOW

START = NOW - timedelta(minutes=10)


def filled_order(*, ticket: int, position_id: int, type_code: int, setup_at, done_at):
    return OrderEvidence(
        ticket=ticket,
        position_id=position_id,
        symbol="EURUSDm",
        type_code=type_code,
        state_code=4,
        volume_initial=D("0.01"),
        volume_current=D("0"),
        setup_at=setup_at,
        done_at=done_at,
    )


def fill(
    *,
    ticket: int,
    order_id: int,
    position_id: int,
    type_code: int,
    entry_code: int,
    at,
    price: str,
):
    return DealEvidence(
        ticket=ticket,
        order_id=order_id,
        position_id=position_id,
        symbol="EURUSDm",
        type_code=type_code,
        entry_code=entry_code,
        volume=D("0.01"),
        price=D(price),
        profit=D("0") if entry_code == 0 else D("-0.18"),
        commission=D("0"),
        swap=D("0"),
        fee=D("0"),
        occurred_at=at,
    )


def complete_export():
    open_at = START + timedelta(minutes=1)
    close_at = START + timedelta(minutes=3)
    return DemoExport(
        kind="MT5_DEMO_DEAL_EXPORT",
        server="Exness-MT5Trial10",
        company="Exness Technologies Ltd",
        window_start=START,
        window_end=NOW,
        captured_at=NOW,
        orders=(
            filled_order(ticket=1, position_id=1, type_code=0, setup_at=open_at, done_at=open_at),
            filled_order(ticket=2, position_id=1, type_code=1, setup_at=close_at, done_at=close_at),
        ),
        deals=(
            fill(
                ticket=11,
                order_id=1,
                position_id=1,
                type_code=0,
                entry_code=0,
                at=open_at,
                price="1.09950",
            ),
            fill(
                ticket=12,
                order_id=2,
                position_id=1,
                type_code=1,
                entry_code=1,
                at=close_at,
                price="1.09932",
            ),
        ),
    )


def test_round_trip_matches_open_and_close():
    result = verify(complete_export(), 1)
    assert result["position_id"] == 1
    assert result["opening"]["ticket"] == 11
    assert result["closing"]["ticket"] == 12


def test_unbound_export_stays_unverified():
    report = reconcile(complete_export())
    assert report["lineage"] == "ROUND_TRIP_MATCHED"
    assert report["reconciliation"] == "UNVERIFIED"
    assert "STANDALONE_EXPORT_UNBOUND" in report["reason_codes"]
    assert "UNBOUND_POSITION" in report["findings"]
    assert report["reconciliation"] == "UNVERIFIED"
    assert report["execution_eligible"] is False


def test_journal_and_inventory_tickets_do_not_approve_reconciliation():
    export = complete_export()
    inventory = Inventory(
        login=1,
        server=export.server,
        company=export.company,
        window_start=START,
        window_end=NOW,
        captured_at=NOW,
        active_orders=(),
        history_orders=export.orders,
        deals=export.deals,
        positions=(),
    )
    report = reconcile(export, inventory=inventory, journal_position_ids=(1,))
    assert "JOURNAL_BOUND" in report["reason_codes"]
    assert "JOURNAL_IDS_PRESENT" not in report["reason_codes"]
    assert "INVENTORY_TICKETS_PRESENT" in report["reason_codes"]
    assert "MATCHED_DEAL" in report["findings"]
    assert "MATCHED_ORDER" in report["findings"]
    assert report["reconciliation"] == "UNVERIFIED"
    assert report["execution_eligible"] is False


def test_partial_journal_bind_flags_unbound_export_activity():
    first = complete_export()
    extra_open = START + timedelta(minutes=5)
    extra_close = START + timedelta(minutes=6)
    export = first.model_copy(
        update={
            "orders": first.orders
            + (
                filled_order(
                    ticket=3, position_id=2, type_code=0, setup_at=extra_open, done_at=extra_open
                ),
                filled_order(
                    ticket=4, position_id=2, type_code=1, setup_at=extra_close, done_at=extra_close
                ),
            ),
            "deals": first.deals
            + (
                fill(
                    ticket=21,
                    order_id=3,
                    position_id=2,
                    type_code=0,
                    entry_code=0,
                    at=extra_open,
                    price="1.09980",
                ),
                fill(
                    ticket=22,
                    order_id=4,
                    position_id=2,
                    type_code=1,
                    entry_code=1,
                    at=extra_close,
                    price="1.09970",
                ),
            ),
        }
    )
    report = reconcile(export, journal_position_ids=(1,))
    assert "JOURNAL_IDS_PRESENT" in report["reason_codes"]
    assert "UNBOUND_BROKER_ACTIVITY" in report["reason_codes"]
    assert "JOURNAL_BOUND" not in report["reason_codes"]
    missing = reconcile(complete_export(), journal_position_ids=(99,))
    assert "JOURNAL_POSITION_ABSENT" in missing["reason_codes"]


def test_inventory_gap_is_reported():
    export = complete_export()
    inventory = Inventory(
        login=1,
        server=export.server,
        company=export.company,
        window_start=START,
        window_end=NOW,
        captured_at=NOW,
        active_orders=(),
        history_orders=(),
        deals=(),
        positions=(),
    )
    report = reconcile(export, inventory=inventory)
    assert "INVENTORY_DEAL_GAP" in report["reason_codes"]
    assert report["reconciliation"] == "UNVERIFIED"
