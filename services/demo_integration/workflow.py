"""Assemble strategy, risk, broker, quality and lineage evidence without placing orders."""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from services.demo_integration.journal import DemoJournal, intended_prices
from services.demo_integration.producers import observe_broker, observe_calendar
from services.demo_integration.quality import QuoteSample, measure_export
from services.demo_integration.reconciliation import reconcile
from services.demo_integration.round_trip import DemoExport
from services.execution.intents import record_intent, refuse_dispatch
from services.mt5_bridge.inventory import Inventory
from services.news.approval import assess_with_calendar
from services.research.socratic_gate import inspect as inspect_socratic
from services.risk_engine.schemas import (
    AccountEvidence,
    ContractEvidence,
    MarketEvidence,
    PositionBook,
    ProposedOrder,
    StrategyEvidence,
)
from services.risk_engine.service import PersistentRiskManager
from services.trading_engine.schemas import StrategyDecision


def evaluate(
    *,
    candidate: StrategyDecision,
    risk: dict[str, object] | None,
    export: DemoExport | None = None,
    inventory: Inventory | None = None,
    quotes: tuple[QuoteSample, ...] = (),
    journal: DemoJournal | None = None,
    journal_position_ids: tuple[int, ...] = (),
    tick_size: Decimal | None = None,
    now: datetime | None = None,
    runtime_mode: str,
    broker: dict[str, object] | None = None,
    calendar: dict[str, object] | None = None,
    socratic: dict[str, object] | None = None,
    intent: dict[str, object] | None = None,
) -> dict[str, object]:
    bound_ids = journal.position_ids if journal is not None else journal_position_ids
    intended = intended_prices(journal) if journal is not None else None
    quality = (
        measure_export(export, quotes, tick_size=tick_size, intended=intended)
        if export is not None
        else {
            "status": "NO_FILL_EXPORT",
            "fills": [],
            "versus_submission": [],
            "execution_eligible": False,
        }
    )
    lineage = (
        reconcile(export, inventory=inventory, journal_position_ids=bound_ids)
        if export is not None
        else {
            "lineage": "NO_FILL_EXPORT",
            "reconciliation": "UNVERIFIED",
            "execution_eligible": False,
            "reason_codes": ("NO_FILL_EXPORT",),
        }
    )
    proposed = candidate.outcome == "CANDIDATE" and candidate.signal is not None
    approved = bool(risk and risk.get("approved"))
    broker = broker or observe_broker(now=now or datetime.now(UTC), inventory=inventory)
    calendar = calendar or {
        "status": "STALE_OR_UNAVAILABLE",
        "source": "none",
        "observation": "UNAVAILABLE",
        "execution_eligible": False,
        "live_unlocked": False,
    }
    return {
        "candidate_outcome": candidate.outcome,
        "candidate_reason_codes": candidate.reason_codes,
        "proposed": proposed,
        "runtime_mode": runtime_mode,
        "broker_evidence": broker["status"],
        "calendar_evidence": calendar["status"],
        "producers": {"broker": broker, "calendar": calendar},
        "risk": risk,
        "quality": quality,
        "lineage": lineage,
        "reconciliation": "UNVERIFIED",
        "socratic": socratic
        or {
            "status": "INCOMPLETE",
            "reason_codes": ["SOCRATIC_GATE_INCOMPLETE"],
            "passing_unlocks_live": False,
            "dispatch": "NOT_ATTEMPTED",
            "execution_eligible": False,
            "live_unlocked": False,
        },
        "intent": intent,
        "dispatch": "NOT_ATTEMPTED",
        "execution_eligible": False,
        "live_unlocked": False,
        "blocked": (not proposed) or (not approved) or runtime_mode != "DEMO",
        "note": "Integrated review never submits orders or unlocks live trading.",
    }


def assess_candidate(
    manager: PersistentRiskManager,
    order: ProposedOrder,
    account: AccountEvidence | None,
    positions: PositionBook | None,
    market: MarketEvidence | None,
    contract: ContractEvidence | None,
    strategy: StrategyEvidence | None,
    candidate: StrategyDecision,
    *,
    archive: Path,
    source: str,
    now: datetime,
    export: DemoExport | None = None,
    inventory: Inventory | None = None,
    quotes: tuple[QuoteSample, ...] = (),
    journal: DemoJournal | None = None,
    journal_position_ids: tuple[int, ...] = (),
    tick_size: Decimal | None = None,
    inventory_journal: Path | None = None,
    socratic_store: Path | None = None,
) -> dict[str, object]:
    result = assess_with_calendar(
        manager,
        order,
        account,
        positions,
        market,
        contract,
        strategy,
        archive=archive,
        source=source,
        now=now,
    )
    intent = record_intent(
        manager.engine, order.command_id, runtime_mode=manager.runtime_mode, now=now
    )
    if intent["state"] in ("AWAITING_DISPATCH", "DISPATCH_BLOCKED"):
        intent = refuse_dispatch(manager.engine, order.command_id, now=now)
    return evaluate(
        candidate=candidate,
        risk={
            "approved": result.approved,
            "reason_codes": result.reason_codes,
            "execution_eligible": result.execution_eligible,
            "explanation": result.explanation,
        },
        export=export,
        inventory=inventory,
        quotes=quotes,
        journal=journal,
        journal_position_ids=journal_position_ids,
        tick_size=tick_size,
        runtime_mode=manager.runtime_mode,
        broker=observe_broker(
            now=now, inventory_journal=inventory_journal, inventory=inventory
        ),
        calendar=observe_calendar(
            now=now, engine=manager.engine, archive=archive, source=source
        ),
        socratic=inspect_socratic(
            socratic_store
            or Path(__file__).resolve().parents[2] / ".local/research/socratic-reviews",
            order.command_id,
        ),
        intent=intent,
    )
