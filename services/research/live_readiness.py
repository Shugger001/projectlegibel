"""Phase 11 live-readiness report. Always keeps live execution locked."""

from pathlib import Path
from typing import Any

from services.market_data.holdout_archives import inspect_protocol_file
from services.research.empirical_readiness import from_evidence_dir


def assess(
    *,
    evidence_dir: Path | None = None,
    holdout_folder: Path | None = None,
    holdout_protocol: Path | None = None,
    demo_dispatch: str = "NOT_ATTEMPTED",
    emergency_stop_engaged: bool | None = None,
    command_channel_armed: bool = False,
) -> dict[str, Any]:
    empirical = from_evidence_dir(evidence_dir)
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
        "outstanding_defects": defects,
        "remaining_risks": [
            "No licensed historical contract, cost, calendar or risk evidence.",
            "November 15–20 tick archives were skipped; that week is not an accepted holdout.",
            "Integrated strategy-driven demo dispatch is not armed.",
            "Reconciliation remains UNVERIFIED even when tickets match.",
        ],
        "note": "This report is not authorization to enable live trading.",
    }
