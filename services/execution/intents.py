"""Persist approved intents without placing orders."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.models import (
    AuditRecord,
    ExecutionReport,
    OrderTransition,
    RiskAssessment,
    SystemEvent,
    TradeRequest,
)
from services.execution.lifecycle import advance, stored
from services.execution.states import IntentState


class IntentBlocked(ValueError):
    pass


def snapshot_ledger(engine: Engine | None = None) -> dict[str, Any]:
    """Read stored intents. Never contacts a broker or unlocks live trading."""
    report: dict[str, Any] = {
        "status": "NO_INTENTS",
        "count": 0,
        "latest": None,
        "execution_eligible": False,
        "live_unlocked": False,
        "dispatch": "NOT_ATTEMPTED",
        "note": "Stored intents are not broker orders. Dispatch remains unarmed.",
    }
    if engine is None:
        return report
    with Session(engine) as session:
        count = session.scalar(select(func.count()).select_from(TradeRequest)) or 0
        row = session.scalar(select(TradeRequest).order_by(TradeRequest.id.desc()).limit(1))
        report["count"] = int(count)
        if row is None:
            return report
        requested = row.requested_at
        if requested is not None and requested.tzinfo is None:
            requested = requested.replace(tzinfo=UTC)
        report.update(
            status="INTENT_LEDGER",
            latest={
                "command_id": row.command_id,
                "state": row.state,
                "mode": row.mode,
                "symbol": row.symbol,
                "requested_at": requested.astimezone(UTC).isoformat() if requested else None,
                "execution_eligible": False,
                "live_unlocked": False,
            },
        )
        return report


def _symbol(payload: dict[str, Any] | None) -> str:
    evidence = (payload or {}).get("evidence") or {}
    order = evidence.get("order") or {}
    symbol = str(order.get("symbol") or "")
    if not symbol:
        raise IntentBlocked("Order symbol missing")
    return symbol


def record_intent(
    engine: Engine,
    command_id: UUID,
    *,
    runtime_mode: str,
    now: datetime,
) -> dict[str, object]:
    if now.utcoffset() is None:
        raise ValueError("Intent clock must be aware")
    with Session(engine) as session, session.begin():
        existing = session.scalar(
            select(TradeRequest).where(TradeRequest.command_id == str(command_id))
        )
        if existing is not None:
            return {
                "command_id": existing.command_id,
                "state": existing.state,
                "idempotent": True,
                "execution_eligible": False,
                "dispatch": "NOT_ATTEMPTED",
            }
        assessment = session.scalar(
            select(RiskAssessment).where(RiskAssessment.command_id == str(command_id))
        )
        if assessment is None:
            raise IntentBlocked("Risk assessment missing")
        if not assessment.approved:
            state: IntentState = advance(None, "RISK_REJECTED")
        elif runtime_mode != "DEMO":
            state = advance(None, "DISPATCH_BLOCKED")
        else:
            state = advance(None, "AWAITING_DISPATCH")
        request = TradeRequest(
            command_id=str(command_id),
            risk_assessment_id=assessment.id,
            mode="DEMO" if runtime_mode == "DEMO" else "PAPER_SIMULATION",
            symbol=_symbol(assessment.decision_payload),
            state=state,
            requested_at=now,
        )
        session.add(request)
        session.flush()
        session.add(
            OrderTransition(
                trade_request_id=request.id,
                from_state=None,
                to_state=state,
                reason="INTENT_RECORDED",
                observed_at=now,
            )
        )
        session.add(
            AuditRecord(
                actor="execution-framework",
                action="INTENT_RECORDED",
                target=f"trade-request:{request.id}",
                explanation="Intent stored; broker dispatch remains unarmed.",
            )
        )
        session.add(
            SystemEvent(
                code="INTENT_RECORDED",
                message=f"Trade request {state}; execution eligibility remains false.",
            )
        )
        return {
            "command_id": str(command_id),
            "state": state,
            "idempotent": False,
            "execution_eligible": False,
            "dispatch": "NOT_ATTEMPTED",
        }


def refuse_dispatch(
    engine: Engine,
    command_id: UUID,
    *,
    now: datetime,
    reason: str = "CHANNEL_NOT_ARMED",
) -> dict[str, object]:
    with Session(engine) as session, session.begin():
        request = session.scalar(
            select(TradeRequest).where(TradeRequest.command_id == str(command_id))
        )
        if request is None:
            raise IntentBlocked("Trade request missing")
        current = stored(request.state)
        if current == "DISPATCH_BLOCKED":
            target: IntentState = "DISPATCH_BLOCKED"
        else:
            target = advance(current, "DISPATCH_REFUSED")
        if target != current:
            session.add(
                OrderTransition(
                    trade_request_id=request.id,
                    from_state=current,
                    to_state=target,
                    reason=reason,
                    observed_at=now,
                )
            )
            session.add(
                ExecutionReport(
                    trade_request_id=request.id,
                    broker_order_id=None,
                    broker_deal_id=None,
                    state=target,
                    broker_return_code="NOT_SENT",
                    fill_price=None,
                    filled_volume=None,
                    fees=None,
                    response_at=now,
                    execution_at=None,
                )
            )
            request.state = target
        return {
            "command_id": str(command_id),
            "state": target,
            "execution_eligible": False,
            "dispatch": "REFUSED",
            "reason": reason,
        }


def mark_sent_unacked(
    engine: Engine,
    command_id: UUID,
    *,
    now: datetime,
) -> dict[str, object]:
    """Record that a send was claimed. Does not contact a broker or retry."""
    with Session(engine) as session, session.begin():
        request = session.scalar(
            select(TradeRequest).where(TradeRequest.command_id == str(command_id))
        )
        if request is None:
            raise IntentBlocked("Trade request missing")
        target = advance(stored(request.state), "DISPATCHED")
        session.add(
            OrderTransition(
                trade_request_id=request.id,
                from_state=request.state,
                to_state=target,
                reason="UNACKED_SEND_CLAIM",
                observed_at=now,
            )
        )
        request.state = target
        return {
            "command_id": str(command_id),
            "state": target,
            "execution_eligible": False,
            "dispatch": "UNACKED",
            "retry_permitted": False,
        }
