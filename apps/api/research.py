"""Read-only research diagnostics; no strategy activation or simulation endpoint."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, JsonValue
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.config import Settings
from apps.api.dashboard import require_schema
from apps.api.models import BacktestRun, ModelStudy, SafetyControl, StrategyReplay
from services.demo_integration.producers import observe_broker, observe_calendar, public_producers
from services.demo_integration.stored_review import public_review
from services.execution.commands import snapshot_channel
from services.execution.intents import snapshot_ledger
from services.execution.recovery import snapshot_freeze
from services.machine_learning.studies import public_index as public_model_studies
from services.market_data.broker_notes import public_notes
from services.market_data.conditional_replays import public_replays
from services.market_data.evidence_needed import public_needed
from services.market_data.historical_contracts import public_contracts
from services.market_data.holdout_archives import public_holdout
from services.market_data.holdout_plan import inspect as inspect_holdout_plan
from services.market_data.holdout_protocols import public_protocols
from services.market_data.holdout_results import public_results
from services.market_data.quality_report import public_quality
from services.market_data.quote_audits import public_audits
from services.market_data.replay_preflight import public_preflight
from services.market_data.replay_scripts import public_scripts
from services.market_data.research_candles import public_summaries
from services.market_data.session_selection import public_sessions
from services.market_data.tick_review import public_diagnostics
from services.market_data.vendor_imports import public_imports
from services.market_data.zip_intakes import public_intakes
from services.mt5_bridge.observation_preflight import inspect as inspect_observation_preflight
from services.mt5_bridge.observation_session import inspect as inspect_observation_session
from services.mt5_bridge.research_exports import public_exports
from services.news.stored_files import inspect_folders
from services.research.empirical_readiness import from_evidence_dir
from services.research.external_stack import probe_all
from services.research.live_readiness import assess as live_readiness_assess
from services.research.operator_readiness import assess as operator_readiness_assess
from services.research.socratic_gate import questions as socratic_questions
from services.research.socratic_gate import record as record_socratic
from services.research.socratic_gate import snapshot as socratic_snapshot

ROOT = Path(__file__).resolve().parents[2]


class ReplayDiagnostics(BaseModel):
    run_id: int
    report: dict[str, JsonValue]
    execution_eligible: Literal[False] = False


class SocraticReviewIn(BaseModel):
    command_id: UUID
    answers: dict[str, str]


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
    producers: dict[str, JsonValue]
    socratic_gate: dict[str, JsonValue]
    external_stack: dict[str, JsonValue]
    intent_ledger: dict[str, JsonValue]
    outstanding_defects: list[str]
    remaining_risks: list[str]
    note: str


def _stack(settings: Settings | None, *, fetch: bool) -> dict[str, JsonValue]:
    if settings is None:
        return probe_all(fetch_alpaca=fetch)
    return probe_all(
        fetch_alpaca=fetch,
        api_key=settings.alpaca_api_key.get_secret_value() if settings.alpaca_api_key else "",
        secret_key=(
            settings.alpaca_secret_key.get_secret_value() if settings.alpaca_secret_key else ""
        ),
        paper=settings.alpaca_paper_trade,
    )


def create_research_router(engine: Engine, settings: Settings | None = None) -> APIRouter:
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

    @router.get("/model-studies")
    def model_studies() -> dict[str, JsonValue]:
        try:
            report = public_model_studies(engine)
            if (
                report.get("execution_eligible") is not False
                or report.get("live_unlocked") is not False
                or report.get("empirical_acceptance") is not False
                or report.get("inference_eligible") is not False
                or report.get("dispatch") != "NOT_ATTEMPTED"
                or any(
                    "result" in item or "report" in item or "net_pnl" in item
                    for item in report.get("studies") or []
                )
            ):
                raise HTTPException(503, "Model studies cannot unlock inference")
            return report
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Model studies unavailable") from None

    @router.get("/live-readiness", response_model=LiveReadiness)
    def live_readiness() -> LiveReadiness:
        try:
            with Session(engine) as session:
                require_schema(session)
                control = session.get(SafetyControl, 1)
                engaged = None if control is None else bool(control.engaged)
            clock = datetime.now(UTC)
            report = live_readiness_assess(
                evidence_dir=ROOT / ".local/research/empirical-evidence",
                holdout_folder=ROOT / ".local/research/exness-ticks",
                holdout_protocol=ROOT
                / "configs/research/november-15-20-2026-holdout-archives.json",
                emergency_stop_engaged=engaged,
                command_channel_armed=False,
                socratic_store=ROOT / ".local/research/socratic-reviews",
                external_stack=_stack(settings, fetch=True),
                intent_ledger=snapshot_ledger(engine),
                producers={
                    "broker": observe_broker(
                        now=clock,
                        inventory_journal=ROOT / ".local/bridge/inventory.sqlite",
                    ),
                    "calendar": observe_calendar(
                        now=clock,
                        engine=engine,
                        archive=ROOT / ".local/calendar",
                        source="manual_calendar",
                    ),
                },
            )
            if report.get("live_unlocked") is not False or report.get("status") != "LIVE_LOCKED":
                raise ValueError("Readiness report cannot unlock live trading")
            return LiveReadiness.model_validate(report)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Live-readiness report unavailable") from None

    @router.get("/external-stack")
    def external_stack() -> dict[str, JsonValue]:
        report = _stack(settings, fetch=True)
        if (
            report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
        ):
            raise HTTPException(503, "External stack cannot unlock trading")
        return report

    @router.get("/socratic-gate")
    def socratic_gate() -> dict[str, JsonValue]:
        report = socratic_snapshot(ROOT / ".local/research/socratic-reviews")
        if (
            report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
        ):
            raise HTTPException(503, "Socratic gate unavailable")
        return report

    @router.post("/socratic-gate/reviews")
    def socratic_review(body: SocraticReviewIn) -> dict[str, JsonValue]:
        result = record_socratic(
            ROOT / ".local/research/socratic-reviews",
            body.command_id,
            dict(body.answers),
            now=datetime.now(UTC),
        )
        if (
            result.get("execution_eligible") is not False
            or result.get("live_unlocked") is not False
        ):
            raise HTTPException(503, "Socratic review cannot unlock trading")
        return result

    @router.get("/socratic-gate/questions")
    def socratic_question_list() -> dict[str, JsonValue]:
        return socratic_questions()

    @router.get("/holdout-archives")
    def holdout_archives() -> dict[str, JsonValue]:
        report = public_holdout(
            ROOT / ".local/research/exness-ticks",
            ROOT / "configs/research/november-15-20-2026-holdout-archives.json",
        )
        if (
            report.get("empirical_acceptance") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("backtest_eligible") is not False
            or report.get("research_import_eligible") is not False
        ):
            raise HTTPException(503, "Holdout report cannot accept archives")
        return report

    @router.get("/empirical-readiness")
    def empirical_readiness() -> dict[str, JsonValue]:
        report = from_evidence_dir(ROOT / ".local/research/empirical-evidence")
        if (
            report.get("empirical_acceptance") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
        ):
            raise HTTPException(503, "Empirical checklist cannot unlock trading")
        return report

    @router.get("/observation-preflight")
    def observation_preflight() -> dict[str, JsonValue]:
        report = inspect_observation_preflight(
            now=datetime.now(UTC),
            pairing=ROOT / ".local/bridge/pairing.json",
            telemetry_journal=ROOT / ".local/bridge/telemetry.sqlite",
            inventory_journal=ROOT / ".local/bridge/inventory.sqlite",
        )
        if (
            report.get("sender_started") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
        ):
            raise HTTPException(503, "Observation preflight cannot start a sender")
        return report

    @router.get("/observation-session")
    def observation_session() -> dict[str, JsonValue]:
        report = inspect_observation_session(
            now=datetime.now(UTC),
            telemetry_journal=ROOT / ".local/bridge/telemetry.sqlite",
            inventory_journal=ROOT / ".local/bridge/inventory.sqlite",
        )
        if (
            report.get("sender_started") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
        ):
            raise HTTPException(503, "Observation session cannot invent a live sender")
        return report

    @router.get("/operator-readiness")
    def operator_readiness() -> dict[str, JsonValue]:
        report = operator_readiness_assess(now=datetime.now(UTC), root=ROOT)
        if (
            report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("command_channel_armed") is not False
        ):
            raise HTTPException(503, "Operator readiness cannot unlock trading")
        return report

    @router.get("/market-data-quality")
    def market_data_quality() -> dict[str, JsonValue]:
        report = public_quality(ROOT / ".local/research/exness-ticks")
        if (
            report.get("mid_price_substitution") != "FORBIDDEN"
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
        ):
            raise HTTPException(503, "Market-data quality cannot accept a dataset")
        return report

    @router.get("/holdout-plan")
    def holdout_plan() -> dict[str, JsonValue]:
        report = inspect_holdout_plan(
            folder=ROOT / ".local/research/exness-ticks",
            protocol=ROOT / "configs/research/november-15-20-2026-holdout-archives.json",
        )
        if (
            report.get("empirical_acceptance") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("status") == "ACCEPTED"
        ):
            raise HTTPException(503, "Holdout plan cannot accept skipped archives")
        return report

    @router.get("/holdout-protocols")
    def holdout_protocols() -> dict[str, JsonValue]:
        report = public_protocols(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
        ):
            raise HTTPException(503, "Holdout protocols cannot accept results")
        return report

    @router.get("/session-selection")
    def session_selection() -> dict[str, JsonValue]:
        report = public_sessions(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
        ):
            raise HTTPException(503, "Session selection cannot unlock trading")
        return report

    @router.get("/replay-preflight")
    def replay_preflight() -> dict[str, JsonValue]:
        report = public_preflight(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("availability") != "UNVERIFIED"
        ):
            raise HTTPException(503, "Replay preflight cannot grant availability")
        return report

    @router.get("/quote-audits")
    def quote_audits() -> dict[str, JsonValue]:
        report = public_audits(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("actual_fills_verified") is not False
            or report.get("reconciliation") != "UNVERIFIED"
            or any("net_pnl" in str(item) for item in report.get("files") or [])
        ):
            raise HTTPException(503, "Quote audits cannot verify fills")
        return report

    @router.get("/conditional-replays")
    def conditional_replays() -> dict[str, JsonValue]:
        report = public_replays(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("actual_fills_verified") is not False
            or any(
                "sessions" in item or "financial_performance" in item or "decisions" in item
                for item in report.get("files") or []
            )
        ):
            raise HTTPException(503, "Conditional replays cannot accept P&L or fills")
        return report

    @router.get("/replay-scripts")
    def replay_scripts() -> dict[str, JsonValue]:
        report = public_scripts(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or any("source" in item for item in report.get("files") or [])
        ):
            raise HTTPException(503, "Replay scripts cannot be executed or accepted")
        return report

    @router.get("/broker-notes")
    def broker_notes() -> dict[str, JsonValue]:
        report = public_notes(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("historical_applicability") != "UNVERIFIED"
            or any(
                "commission" in item or "tick_value" in item or "swap" in item
                for item in report.get("files") or []
            )
        ):
            raise HTTPException(503, "Broker notes cannot prove historical costs")
        return report

    @router.get("/vendor-imports")
    def vendor_imports() -> dict[str, JsonValue]:
        report = public_imports(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("actual_fills_verified") is not False
            or any(
                "content" in item or "net_pnl" in item or "scenarios" in item
                for item in report.get("files") or []
            )
        ):
            raise HTTPException(503, "Vendor imports cannot accept P&L or fills")
        return report

    @router.get("/holdout-results")
    def holdout_results() -> dict[str, JsonValue]:
        report = public_results(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("actual_fills_verified") is not False
            or any(
                "scenarios" in item or "net_pnl" in item or "outcomes" in item
                for item in report.get("files") or []
            )
        ):
            raise HTTPException(503, "Holdout results cannot accept P&L or fills")
        return report

    @router.get("/historical-contracts")
    def historical_contracts() -> dict[str, JsonValue]:
        report = public_contracts(ROOT / ".local/research/exness-ticks/historical-contracts")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("historical_specs_confirmed") is not False
            or report.get("historical_applicability") != "UNVERIFIED"
            or any(
                "profit" in item or "commission" in item or "balance" in item
                for item in report.get("files") or []
            )
        ):
            raise HTTPException(503, "Historical contracts cannot confirm specs or P&L")
        return report

    @router.get("/evidence-needed")
    def evidence_needed() -> dict[str, JsonValue]:
        report = public_needed(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
        ):
            raise HTTPException(503, "Evidence-needed records cannot unlock trading")
        return report

    @router.get("/research-summaries")
    def research_summaries() -> dict[str, JsonValue]:
        report = public_summaries(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("session_schedule") != "UNVERIFIED"
            or any("candles" in item for item in report.get("files") or [])
        ):
            raise HTTPException(503, "Research summaries cannot import or unlock trading")
        return report

    @router.get("/tick-diagnostics")
    def tick_diagnostics() -> dict[str, JsonValue]:
        report = public_diagnostics(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("session_schedule") != "UNVERIFIED"
        ):
            raise HTTPException(503, "Tick diagnostics cannot import or unlock trading")
        return report

    @router.get("/zip-intakes")
    def zip_intakes() -> dict[str, JsonValue]:
        report = public_intakes(ROOT / ".local/research/exness-ticks")
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or any(
                item.get("rights_attestation")
                not in ("NOT_YET_RECORDED_FOR_THIS_SOURCE", "UNUSABLE")
                for item in report.get("files") or []
            )
        ):
            raise HTTPException(503, "ZIP intakes cannot record rights or unlock trading")
        return report

    @router.get("/broker-exports")
    def broker_exports() -> dict[str, JsonValue]:
        report = public_exports(
            ROOT / ".local/research/broker-exports",
            ROOT / ".local/bridge/pairing.json",
        )
        if (
            report.get("import") != "NOT_ATTEMPTED"
            or report.get("research_import_eligible") is not False
            or report.get("backtest_eligible") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
            or report.get("data_rights") != "UNVERIFIED"
        ):
            raise HTTPException(503, "Broker export review cannot import or unlock trading")
        return report

    @router.get("/fill-quality")
    def fill_quality() -> dict[str, JsonValue]:
        report = public_review(ROOT / ".local/research/demo-execution")
        if (
            report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("reconciliation") != "UNVERIFIED"
        ):
            raise HTTPException(503, "Fill review cannot approve reconciliation")
        return report

    @router.get("/observation-producers")
    def observation_producers() -> dict[str, object]:
        report = public_producers(
            now=datetime.now(UTC),
            inventory_journal=ROOT / ".local/bridge/inventory.sqlite",
            engine=engine,
            archive=ROOT / ".local/calendar",
            source="manual_calendar",
        )
        if (
            report.get("write") != "NOT_ATTEMPTED"
            or report.get("dispatch") != "NOT_ATTEMPTED"
            or report.get("ingest") != "TELEMETRY_ONLY"
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("empirical_acceptance") is not False
        ):
            raise HTTPException(503, "Observation producers cannot write or unlock trading")
        return report

    @router.get("/command-channel")
    def command_channel() -> dict[str, object]:
        report = snapshot_channel(ROOT / ".local/bridge/commands.sqlite")
        if (
            report.get("channel_armed") is not False
            or report.get("dispatched") is not False
            or report.get("broker_contacted") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("status") != "CHANNEL_NOT_ARMED"
        ):
            raise HTTPException(503, "Command channel cannot arm or unlock trading")
        return report

    @router.get("/calendar-files")
    def calendar_files() -> dict[str, JsonValue]:
        report = inspect_folders(
            ROOT / ".local/research/calendar",
            ROOT / ".local/calendar",
        )
        if (
            report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
            or report.get("fetch") != "NOT_ATTEMPTED"
            or report.get("import") != "NOT_ATTEMPTED"
        ):
            raise HTTPException(503, "Calendar files cannot unlock trading")
        return report

    @router.get("/dispatch-freeze")
    def dispatch_freeze() -> dict[str, JsonValue]:
        report = snapshot_freeze(engine)
        if (
            report.get("retry_permitted") is not False
            or report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
        ):
            raise HTTPException(503, "Dispatch freeze cannot unlock trading")
        return report

    @router.get("/intent-ledger")
    def intent_ledger() -> dict[str, JsonValue]:
        report = snapshot_ledger(engine)
        if (
            report.get("execution_eligible") is not False
            or report.get("live_unlocked") is not False
        ):
            raise HTTPException(503, "Intent ledger cannot unlock trading")
        return report

    return router
