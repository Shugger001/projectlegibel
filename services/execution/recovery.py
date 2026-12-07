"""Ambiguous-outcome handling. Never retries a command whose broker result is unknown."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.models import AuditRecord, OrderTransition, SystemEvent, TradeRequest
from services.execution.lifecycle import advance, stored
from services.execution.states import IntentState
from services.mt5_bridge.inventory import Inventory
from services.risk_engine.service import engage_stop


def mark_ambiguous(
    engine: Engine, command_id: UUID, *, now: datetime, reason: str
) -> dict[str, object]:
    with Session(engine) as session, session.begin():
        request = session.scalar(
            select(TradeRequest).where(TradeRequest.command_id == str(command_id))
        )
        if request is None:
            raise ValueError("Trade request missing")
        target = advance(stored(request.state), "AMBIGUOUS")
        session.add(
            OrderTransition(
                trade_request_id=request.id,
                from_state=request.state,
                to_state=target,
                reason=reason,
                observed_at=now,
            )
        )
        request.state = target
        session.add(
            AuditRecord(
                actor="execution-framework",
                action="AMBIGUOUS_EXECUTION",
                target=f"trade-request:{request.id}",
                explanation="New entries freeze until broker history is reviewed. No retry.",
            )
        )
        session.add(
            SystemEvent(
                code="AMBIGUOUS_EXECUTION",
                message="Command outcome unknown; resubmission is forbidden.",
            )
        )
    engage_stop(engine, reason="AMBIGUOUS_EXECUTION_NO_RETRY", now=now)
    return {
        "command_id": str(command_id),
        "state": target,
        "retry_permitted": False,
        "execution_eligible": False,
        "reconciliation": "UNVERIFIED",
    }


def review_inventory(
    engine: Engine,
    command_id: UUID,
    inventory: Inventory,
    *,
    now: datetime,
    broker_order_id: int | None,
) -> dict[str, object]:
    with Session(engine) as session, session.begin():
        request = session.scalar(
            select(TradeRequest).where(TradeRequest.command_id == str(command_id))
        )
        if request is None:
            raise ValueError("Trade request missing")
        current = stored(request.state)
        if current == "AMBIGUOUS":
            current = advance(current, "RECONCILING")
            session.add(
                OrderTransition(
                    trade_request_id=request.id,
                    from_state=request.state,
                    to_state=current,
                    reason="INVENTORY_REVIEW",
                    observed_at=now,
                )
            )
            request.state = current
        found = broker_order_id is not None and any(
            order.ticket == broker_order_id
            for order in (*inventory.history_orders, *inventory.active_orders)
        )
        target: IntentState = "RESOLVED_FILL" if found else "RESOLVED_NO_FILL"
        target = advance(stored(request.state), target)
        session.add(
            OrderTransition(
                trade_request_id=request.id,
                from_state=request.state,
                to_state=target,
                reason="INVENTORY_REVIEW",
                observed_at=now,
            )
        )
        request.state = target
        return {
            "command_id": str(command_id),
            "state": target,
            "retry_permitted": False,
            "execution_eligible": False,
            "reconciliation": "UNVERIFIED",
            "inventory_identity": (inventory.server, inventory.company),
        }
