"""Phase 11 live-readiness report. Always keeps live execution locked."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from services.demo_integration.producers import CURRENT, observe_broker, observe_calendar
from services.execution.intents import snapshot_ledger
from services.market_data.holdout_archives import inspect_protocol_file
from services.research.empirical_readiness import from_evidence_dir
from services.research.external_stack import probe_all
from services.research.socratic_gate import snapshot as socratic_snapshot


def assess(
    *,
    evidence_dir: Path | None = None,
    holdout_folder: Path | None = None,
    holdout_protocol: Path | None = None,
    demo_dispatch: str = "NOT_ATTEMPTED",
    emergency_stop_engaged: bool | None = None,
    command_channel_armed: bool = False,
    producers: dict[str, Any] | None = None,
    socratic_store: Path | None = None,
    external_stack: dict[str, Any] | None = None,
    intent_ledger: dict[str, Any] | None = None,
) -> dict[str, Any]:
    empirical = from_evidence_dir(evidence_dir)
    clock = datetime.now(UTC)
    observed = producers or {
        "broker": observe_broker(now=clock),
        "calendar": observe_calendar(now=clock),
    }
    for name in ("broker", "calendar"):
        item = dict(observed.get(name) or {})
        item["execution_eligible"] = False
        item["live_unlocked"] = False
        observed[name] = item
    holdout: dict[str, Any] | None = None
    if holdout_folder is not None and holdout_protocol is not None:
        holdout = inspect_protocol_file(holdout_folder, holdout_protocol)
    defects = [
        *empirical["missing"],
        *(
            ["holdout_archives_incomplete"]
            if holdout and holdout["completeness"] not in ("COMPLETE_FILES", "OPERATOR_SKIPPED")
            else []
        ),
        *(["emergency_stop_unknown"] if emergency_stop_engaged is None else []),
    ]
    if command_channel_armed:
        defects.append("command_channel_must_not_be_armed")
    stack = dict(external_stack or probe_all(fetch_alpaca=False))
    stack["execution_eligible"] = False
    stack["live_unlocked"] = False
    ledger = dict(intent_ledger or snapshot_ledger())
    ledger["execution_eligible"] = False
    ledger["live_unlocked"] = False
    ledger["dispatch"] = "NOT_ATTEMPTED"
    if (stack.get("libraries") or {}).get("alpaca", {}).get("status") == "LIVE_REFUSED":
        defects.append("alpaca_live_mode_refused")
    return {
        "phase": 11,
        "status": "LIVE_LOCKED",
        "live_unlocked": False,
        "execution_eligible": False,
        "command_channel_armed": False,
        "empirical_acceptance": False,
        "demo_dispatch": demo_dispatch,
        "emergency_stop_engaged": emergency_stop_engaged,
        "empirical": empirical,
        "holdout": holdout,
        "framework": {
            "intent_lifecycle": True,
            "authenticated_commands": True,
            "ambiguous_no_retry": True,
            "live_mode_unlock": False,
        },
        "producers": observed,
        "socratic_gate": socratic_snapshot(socratic_store),
        "external_stack": stack,
        "intent_ledger": ledger,
        "outstanding_defects": defects,
        "remaining_risks": [
            "No licensed historical contract, cost, calendar or risk evidence.",
            "November 15–20 tick archives were skipped; that week is not an accepted holdout.",
            "Integrated strategy-driven demo dispatch is not armed.",
            "A socratic research grill cannot dispatch or unlock live trading.",
            "OpenBB, GS Quant, agent skills and Alpaca paper adapters cannot dispatch.",
            "Reconciliation remains UNVERIFIED even when tickets match.",
            *(
                ["Broker observation is stale or unavailable."]
                if observed.get("broker", {}).get("status") != CURRENT
                else []
            ),
            *(
                ["Calendar observation is stale or unavailable."]
                if observed.get("calendar", {}).get("status") != CURRENT
                else []
            ),
        ],
        "note": "This report is not authorization to enable live trading.",
    }
