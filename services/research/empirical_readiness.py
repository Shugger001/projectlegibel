"""Report missing licensed historical evidence. Never fabricates acceptance."""

from pathlib import Path
from typing import Any, Literal

RequirementState = Literal["MISSING", "UNVERIFIED", "PRESENT_UNREVIEWED"]

REQUIRED = (
    "licensed_bid_ask_history",
    "historical_contract_specifications",
    "historical_commission_fees_slippage",
    "historical_calendar_news",
    "historical_account_risk_evidence",
    "validated_model_or_explicit_rule_only_scope",
    "frozen_out_of_sample_plan",
    "reviewed_holdout_results",
)


def assess(overrides: dict[str, RequirementState] | None = None) -> dict[str, Any]:
    items: dict[str, RequirementState] = {item: "MISSING" for item in REQUIRED}
    for key, value in (overrides or {}).items():
        if key not in REQUIRED:
            raise ValueError(f"Unknown empirical requirement: {key}")
        items[key] = value
    present = [key for key, value in items.items() if value == "PRESENT_UNREVIEWED"]
    missing = [key for key, value in items.items() if value == "MISSING"]
    unverified = [key for key, value in items.items() if value == "UNVERIFIED"]
    if missing or unverified:
        status = "BLOCKED"
    elif present:
        status = "READY_FOR_HUMAN_REVIEW"
    else:
        status = "BLOCKED"
    return {
        "status": status,
        "empirical_acceptance": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "requirements": items,
        "missing": missing,
        "unverified": unverified,
        "present_unreviewed": present,
        "note": (
            "Software verification is not empirical acceptance. Licensed historical "
            "bid/ask, contract, cost, calendar and risk evidence remain mandatory."
        ),
    }


def from_evidence_dir(path: Path | None) -> dict[str, Any]:
    overrides: dict[str, RequirementState] = {}
    if path is not None and path.is_dir():
        # A directory of private notes is not independent authentication.
        for item in REQUIRED:
            marker = path / f"{item}.present"
            if marker.is_file() and marker.stat().st_size <= 4096:
                overrides[item] = "PRESENT_UNREVIEWED"
    return assess(overrides)
