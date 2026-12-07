"""Read-only research diagnostics; no strategy activation or simulation endpoint."""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, JsonValue
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.dashboard import require_schema
from apps.api.models import BacktestRun, ModelStudy, SafetyControl, StrategyReplay
from services.research.live_readiness import assess as live_readiness_assess

ROOT = Path(__file__).resolve().parents[2]


class ReplayDiagnostics(BaseModel):
    run_id: int
    report: dict[str, JsonValue]
    execution_eligible: Literal[False] = False


class LiveReadiness(BaseModel):
    phase: Literal[11]
    status: Literal["LIVE_LOCKED"]
    live_unlocked: Literal[False]
    execution_eligible: Literal[False]
    command_channel_armed: Literal[False]
    empirical_acceptance: Literal[False]
    demo_dispatch: str
    emergency_stop_engaged: bool | None
    empirical: dict[str, JsonValue]
    holdout: dict[str, JsonValue] | None
    framework: dict[str, bool]
    outstanding_defects: list[str]
    remaining_risks: list[str]
    note: str


def create_research_router(engine: Engine) -> APIRouter:
    router = APIRouter(prefix="/api/research", tags=["technical research"])

    @router.get("/replays/{run_id}/report", response_model=ReplayDiagnostics)
    def report(run_id: int) -> ReplayDiagnostics:
        try:
            with Session(engine) as session:
                require_schema(session)
                row = session.get(StrategyReplay, run_id)
                if row is None:
                    raise HTTPException(404, "Research replay not found")
                if (
                    row.report.get("execution_eligible") is not False
                    or row.report.get("status") != "TECHNICAL_REPLAY_ONLY"
                ):
                    raise ValueError("Unexpected research report")
                return ReplayDiagnostics(run_id=run_id, report=row.report)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Research report unavailable") from None

    @router.get("/backtests/{run_id}/report", response_model=ReplayDiagnostics)
    def backtest_report(run_id: int) -> ReplayDiagnostics:
        try:
            with Session(engine) as session:
                require_schema(session)
                row = session.get(BacktestRun, run_id)
                if row is None:
                    raise HTTPException(404, "Backtest experiment not found")
                stored = row.configuration
                if (
                    stored.get("research_only") is not True
                    or stored.get("execution_eligible") is not False
                ):
                    raise ValueError("Unrecognized experiment record")
                result = stored.get("report")
                if not isinstance(result, dict) or result.get("execution_eligible") is not False:
                    raise ValueError("Invalid experiment report")
                return ReplayDiagnostics(
                    run_id=run_id,
                    report={
                        "status": row.status,
                        "artifact_sha256": stored["artifact_sha256"],
                        "inputs": stored["inputs"],
                        "result": result,
                        "execution_eligible": False,
                    },
                )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Backtest report unavailable") from None

    @router.get("/model-studies/{study_id}/report", response_model=ReplayDiagnostics)
    def model_study(study_id: int) -> ReplayDiagnostics:
        try:
            with Session(engine) as session:
                require_schema(session)
                row = session.get(ModelStudy, study_id)
                if row is None:
                    raise HTTPException(404, "Model study not found")
                if row.report is not None and (
                    row.report.get("execution_eligible") is not False
                    or row.report.get("status") != "DRAFT_OFFLINE_MODEL"
                ):
                    raise ValueError("Unexpected model study report")
                return ReplayDiagnostics(
                    run_id=study_id,
                    report={
                        "study_state": row.state,
                        "validation_status": "DRAFT",
                        "input_sha256": row.input_sha256,
                        "implementation_sha256": row.implementation_sha256,
                        "artifact_sha256": row.artifact_sha256,
                        "failure_code": row.failure_code,
                        "result": row.report,
                        "execution_eligible": False,
                    },
                )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Model study unavailable") from None

    @router.get("/live-readiness", response_model=LiveReadiness)
    def live_readiness() -> LiveReadiness:
        try:
            with Session(engine) as session:
                require_schema(session)
                control = session.get(SafetyControl, 1)
                engaged = None if control is None else bool(control.engaged)
            report = live_readiness_assess(
                holdout_folder=ROOT / ".local/research/exness-ticks",
                holdout_protocol=ROOT
                / "configs/research/november-15-20-2026-holdout-archives.json",
                emergency_stop_engaged=engaged,
                command_channel_armed=False,
            )
            if report.get("live_unlocked") is not False or report.get("status") != "LIVE_LOCKED":
                raise ValueError("Readiness report cannot unlock live trading")
            return LiveReadiness.model_validate(report)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Live-readiness report unavailable") from None

    return router
