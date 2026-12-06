"""Conservative observed cashflow/flat-position checks, never execution approval."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from typing import Any

from packages.shared_schemas.bridge import DemoObservation
from services.mt5_bridge.history_coverage import CombinedInventory
from services.mt5_bridge.inventory import Inventory


def review(
    starting_balance: Decimal,
    baseline_at: datetime,
    observation: DemoObservation,
    inventory: Inventory | CombinedInventory,
) -> dict[str, Any]:
    def blocked(state: str) -> dict[str, Any]:
        return {"state": state, "cashflow": None}

    if inventory.window_start > baseline_at:
        return blocked("COVERAGE_GAP")
    if inventory.positions or observation.positions:
        return blocked("OPEN_EXPOSURE_REQUIRES_REVIEW")
    if inventory.active_orders:
        return blocked("PENDING_ORDERS_REQUIRE_REVIEW")
    # These separate broker reads are not an atomic snapshot. Do not compare a
    # current balance with history collected many seconds earlier.
    if abs((observation.captured_at - inventory.captured_at).total_seconds()) > 2:
        return blocked("AWAITING_ALIGNED_EVIDENCE")
    boundary = baseline_at - timedelta(seconds=2)
    if any(
        boundary <= d.occurred_at <= baseline_at + timedelta(seconds=2) for d in inventory.deals
    ):
        return blocked("BOUNDARY_ACTIVITY_REQUIRES_REVIEW")
    deals = [d for d in inventory.deals if d.occurred_at > baseline_at]
    orders = {
        o.ticket: o
        for o in inventory.history_orders
        if o.setup_at > baseline_at or (o.done_at is not None and o.done_at > baseline_at)
    }
    if any(d.type_code not in (0, 1, 2) for d in deals):
        return blocked("UNSUPPORTED_DEAL_REQUIRES_REVIEW")
    with localcontext() as context:
        context.prec = 40
        positions: dict[int, Decimal] = defaultdict(Decimal)
        symbols: dict[int, str] = {}
        closed: set[int] = set()
        fills: dict[int, Decimal] = defaultdict(Decimal)
        at_time: dict[tuple[int, datetime], set[int]] = defaultdict(set)
        for d in sorted(deals, key=lambda d: (d.occurred_at, d.ticket)):
            if d.type_code == 2:
                if (
                    d.order_id
                    or d.position_id
                    or d.symbol
                    or d.volume
                    or d.price
                    or d.commission
                    or d.swap
                    or d.fee
                ):
                    return blocked("UNSUPPORTED_DEAL_REQUIRES_REVIEW")
                continue
            if (
                d.entry_code not in (0, 1)
                or d.volume <= 0
                or d.price <= 0
                or d.order_id <= 0
                or d.position_id <= 0
                or not d.symbol
            ):
                return blocked("UNSUPPORTED_DEAL_REQUIRES_REVIEW")
            order = orders.get(d.order_id)
            if (
                order is None
                or order.symbol != d.symbol
                or order.position_id != d.position_id
                or order.type_code not in ({0, 2, 4, 6} if d.type_code == 0 else {1, 3, 5, 7})
            ):
                return blocked("ORDER_LINK_REQUIRES_REVIEW")
            if order.setup_at > d.occurred_at or (
                order.done_at is not None and order.done_at < d.occurred_at
            ):
                return blocked("ORDER_LINK_REQUIRES_REVIEW")
            at_time[(d.position_id, d.occurred_at)].add(d.entry_code)
            if len(at_time[(d.position_id, d.occurred_at)]) > 1:
                return blocked("AMBIGUOUS_DEAL_ORDER")
            if d.position_id in symbols and symbols[d.position_id] != d.symbol:
                return blocked("POSITION_LINEAGE_REQUIRES_REVIEW")
            symbols[d.position_id] = d.symbol
            previous = positions[d.position_id]
            signed = d.volume if d.type_code == 0 else -d.volume
            if d.entry_code == 0:
                if d.position_id in closed or (previous and previous * signed < 0) or d.profit:
                    return blocked("POSITION_LINEAGE_REQUIRES_REVIEW")
            elif not previous or previous * signed >= 0 or abs(signed) > abs(previous):
                return blocked("POSITION_LINEAGE_REQUIRES_REVIEW")
            positions[d.position_id] += signed
            if not positions[d.position_id]:
                closed.add(d.position_id)
            fills[d.order_id] += d.volume
        if any(positions.values()):
            return blocked("POSITION_LINEAGE_REQUIRES_REVIEW")
        for ticket, order in orders.items():
            if (
                order.volume_initial <= 0
                or order.volume_current > order.volume_initial
                or fills[ticket] != order.volume_initial - order.volume_current
            ):
                return blocked("ORDER_VOLUME_REQUIRES_REVIEW")
            # Only cancelled, filled or expired historical orders are treated as
            # terminal evidence here. Partial/request/rejected states need review.
            if order.state_code not in (2, 4, 6) or order.done_at is None:
                return blocked("ORDER_STATE_REQUIRES_REVIEW")
        profit = sum((d.profit for d in deals if d.type_code in (0, 1)), Decimal(0))
        transfers = sum((d.profit for d in deals if d.type_code == 2), Decimal(0))
        commission = sum((d.commission for d in deals), Decimal(0))
        swap = sum((d.swap for d in deals), Decimal(0))
        fees = sum((d.fee for d in deals), Decimal(0))
        expected = starting_balance + profit + transfers + commission + swap + fees
        difference = observation.account.balance - expected
        state = "CASHFLOW_MATCH" if not difference else "BALANCE_MISMATCH"
        if not deals and not orders:
            state = "NO_ACTIVITY_MATCH" if not difference else "UNEXPLAINED_BALANCE_CHANGE"
        return {
            "state": state,
            "cashflow": {
                "deal_count": len(deals),
                "trade_profit": format(profit, "f"),
                "balance_operations": format(transfers, "f"),
                "commission": format(commission, "f"),
                "swap": format(swap, "f"),
                "fees": format(fees, "f"),
                "expected_balance": format(expected, "f"),
                "observed_balance": format(observation.account.balance, "f"),
                "difference": format(difference, "f"),
            },
        }
