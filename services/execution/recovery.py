"""Ambiguous-outcome handling. Never retries a command whose broker result is unknown."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.models import AuditRecord, OrderTransition, SystemEvent, TradeRequest
from services.execution.lifecycle import advance, stored
from services.execution.states import IntentState
from services.mt5_bridge.inventory import Inventory
from services.risk_engine.service import engage_stop

FROZEN_STATES = ("AMBIGUOUS", "STILL_AMBIGUOUS", "RECONCILING")
UNACKED_STATES = ("DISPATCHED",)


def snapshot_freeze(engine: Engine | None = None) -> dict[str, Any]:
    """Report freeze state. Never retries, sends, or unlocks live trading."""
    report: dict[str, Any] = {
        "status": "NO_AMBIGUOUS_INTENTS",
        "ambiguous_count": 0,
        "unacked_count": 0,
        "latest_command_id": None,
        "latest_state": None,
        "retry_permitted": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "dispatch": "NOT_ATTEMPTED",
        "reconciliation": "UNVERIFIED",
        "note": "Unknown broker outcomes freeze new entries. This report does not retry or send orders.",
    }
    if engine is None:
        return report
    with Session(engine) as session:
        ambiguous = (
            session.scalar(
                select(func.count())
                .select_from(TradeRequest)
                .where(TradeRequest.state.in_(FROZEN_STATES))
            )
            or 0
        )
        unacked = (
            session.scalar(
                select(func.count())
                .select_from(TradeRequest)
                .where(TradeRequest.state.in_(UNACKED_STATES))
            )
            or 0
        )
        latest = session.scalar(
            select(TradeRequest)
            .where(TradeRequest.state.in_((*FROZEN_STATES, *UNACKED_STATES)))
            .order_by(TradeRequest.id.desc())
            .limit(1)
        )
        report["ambiguous_count"] = int(ambiguous)
        report["unacked_count"] = int(unacked)
        if latest is not None:
            report["latest_command_id"] = latest.command_id
            report["latest_state"] = latest.state
        if ambiguous or unacked:
            report["status"] = "ENTRIES_FROZEN"
        return report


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
