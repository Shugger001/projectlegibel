"""Local read-only safety diagnostics. No mutation, approval or resume endpoint."""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.dashboard import require_schema
from apps.api.models import RiskAccountState, RiskReservation, SafetyControl


class RiskStatus(BaseModel):
    emergency_stop_engaged: bool
    generation: int
    reason: str
    updated_at: datetime
    tracked_accounts: int
    pending_reservations: int
    execution_eligible: bool = False


def create_risk_router(engine: Engine) -> APIRouter:
    router = APIRouter(prefix="/api/risk", tags=["read-only risk status"])

    @router.get("/status", response_model=RiskStatus)
    def status() -> RiskStatus:
        try:
            with Session(engine) as session:
                require_schema(session)
                control = session.get(SafetyControl, 1)
                if control is None:
                    raise ValueError("Safety state unavailable")
                return RiskStatus(
                    emergency_stop_engaged=control.engaged,
                    generation=control.generation,
                    reason=control.reason,
                    updated_at=control.updated_at,
                    tracked_accounts=session.scalar(
                        select(func.count()).select_from(RiskAccountState)
                    )
                    or 0,
                    pending_reservations=session.scalar(
                        select(func.count()).select_from(RiskReservation)
                    )
                    or 0,
                )
        except Exception:
            raise HTTPException(503, "Risk safety state unavailable; new entries blocked") from None

    return router
