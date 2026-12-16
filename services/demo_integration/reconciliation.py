"""Lineage review of demo fills versus inventory and journal. Never approves reconciliation."""

from typing import Literal

from services.demo_integration.round_trip import DemoExport, verify
from services.mt5_bridge.inventory import Inventory


def reconcile(
    export: DemoExport,
    *,
    inventory: Inventory | None = None,
    journal_position_ids: tuple[int, ...] = (),
) -> dict[str, object]:
    positions = tuple(sorted({deal.position_id for deal in export.deals if deal.position_id > 0}))
    matched: list[dict[str, object]] = []
    incomplete: list[dict[str, object]] = []
    for position_id in positions:
        try:
            matched.append(verify(export, position_id))
        except ValueError as exc:
            incomplete.append({"position_id": position_id, "reason": str(exc)})

    codes: list[str] = []
    if incomplete:
        codes.append("LINEAGE_INCOMPLETE")
    if journal_position_ids:
        missing_journal = [pid for pid in journal_position_ids if pid not in positions]
        extra = [pid for pid in positions if pid not in journal_position_ids]
        if missing_journal:
            codes.append("JOURNAL_POSITION_ABSENT")
        elif not extra and not incomplete:
            codes.append("JOURNAL_BOUND")
        else:
            codes.append("JOURNAL_IDS_PRESENT")
        if extra:
            codes.append("UNBOUND_BROKER_ACTIVITY")
    else:
        codes.append("STANDALONE_EXPORT_UNBOUND")

    inventory_state: Literal["UNAVAILABLE", "IDENTITY_MISMATCH", "TICKET_GAP", "TICKETS_PRESENT"]
    if inventory is None:
        inventory_state = "UNAVAILABLE"
        codes.append("INVENTORY_UNAVAILABLE")
    elif (inventory.server, inventory.company) != (export.server, export.company):
        inventory_state = "IDENTITY_MISMATCH"
        codes.append("INVENTORY_IDENTITY_MISMATCH")
    else:
        export_tickets = {deal.ticket for deal in export.deals}
        inventory_tickets = {deal.ticket for deal in inventory.deals}
        overlap_start = max(export.window_start, inventory.window_start)
        overlap_end = min(export.window_end, inventory.window_end)
        expected = {
            deal.ticket for deal in export.deals if overlap_start <= deal.occurred_at <= overlap_end
        }
        if expected - inventory_tickets:
            inventory_state = "TICKET_GAP"
            codes.append("INVENTORY_DEAL_GAP")
        else:
            inventory_state = "TICKETS_PRESENT"
            codes.append("INVENTORY_TICKETS_PRESENT")
        if inventory_tickets - export_tickets:
            codes.append("INVENTORY_HAS_UNEXPORTED_DEALS")

    lineage = "ROUND_TRIP_MATCHED" if matched and not incomplete else "UNMATCHED"
    findings: list[str] = []
    if matched:
        findings.append("MATCHED_POSITION")
        if inventory is not None and not inventory.positions:
            findings.append("CLOSED_POSITION")
    if incomplete:
        findings.append("UNRESOLVED_OUTCOME")
        findings.append("AMBIGUOUS_SUBMISSION")
    if "UNBOUND_BROKER_ACTIVITY" in codes:
        findings.append("EXTRA_BROKER_ACTIVITY")
    if "INVENTORY_DEAL_GAP" in codes:
        findings.append("MISSING_DEAL")
    if "INVENTORY_TICKETS_PRESENT" in codes:
        findings.append("MATCHED_DEAL")
    if inventory is not None:
        known_orders = {
            item.ticket for item in (*inventory.active_orders, *inventory.history_orders)
        }
        export_orders = {item.ticket for item in export.orders}
        if export_orders & known_orders:
            findings.append("MATCHED_ORDER")
        if export_orders - known_orders:
            findings.append("MISSING_ORDER")
        partial = any(
            item.volume_current > 0 and item.volume_current < item.volume_initial
            for item in (*inventory.active_orders, *inventory.history_orders, *export.orders)
        )
        if partial:
            findings.append("PARTIAL_FILL")
    if "INVENTORY_UNAVAILABLE" in codes:
        findings.append("MISSING_CONTEMPORANEOUS_QUOTE")
    if "STANDALONE_EXPORT_UNBOUND" in codes:
        findings.append("UNBOUND_POSITION")
    return {
        "lineage": lineage,
        "reconciliation": "UNVERIFIED",
        "execution_eligible": False,
        "reason_codes": tuple(codes),
        "findings": tuple(findings),
        "matched_positions": matched,
        "incomplete_positions": incomplete,
        "inventory": inventory_state,
        "journal_position_ids": journal_position_ids,
    }
