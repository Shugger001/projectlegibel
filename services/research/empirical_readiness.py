"""Report missing licensed historical evidence. Never fabricates acceptance."""

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

RequirementState = Literal["MISSING", "UNVERIFIED", "PRESENT_UNREVIEWED", "REJECTED"]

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
    rejected = [key for key, value in items.items() if value == "REJECTED"]
    if missing or unverified or rejected:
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
        "rejected": rejected,
        "present_unreviewed": present,
        "note": (
            "Software verification is not empirical acceptance. Licensed historical "
            "bid/ask, contract, cost, calendar and risk evidence remain mandatory."
        ),
    }


def _intake_record(path: Path, item: str) -> dict[str, Any]:
    marker = path / f"{item}.present"
    sidecar = path / f"{item}.intake.json"
    record: dict[str, Any] = {
        "requirement": item,
        "review_state": "MISSING",
        "marker_present": False,
        "sha256": None,
        "source": None,
        "coverage_interval": None,
        "rights_attestation": None,
        "reviewer": None,
        "reviewed_at": None,
        "deficiencies": [],
        "empirical_acceptance": False,
        "execution_eligible": False,
    }
    if marker.is_file() and marker.stat().st_size <= 4096:
        record["marker_present"] = True
        record["review_state"] = "PRESENT_UNREVIEWED"
        record["sha256"] = hashlib.sha256(marker.read_bytes()).hexdigest()
    if sidecar.is_file() and sidecar.stat().st_size <= 16384:
        try:
            payload = json.loads(sidecar.read_text())
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            record["review_state"] = "UNVERIFIED"
            record["deficiencies"] = ["INTAKE_UNREADABLE"]
            return record
        if not isinstance(payload, dict):
            record["review_state"] = "UNVERIFIED"
            record["deficiencies"] = ["INTAKE_NOT_AN_OBJECT"]
            return record
        declared = payload.get("review_state")
        if declared == "ACCEPTED":
            record["review_state"] = "UNVERIFIED"
            record["deficiencies"] = ["SELF_DECLARED_ACCEPTANCE_REFUSED"]
        elif declared == "REJECTED":
            record["review_state"] = "REJECTED"
        elif declared in {"UNVERIFIED", "PRESENT_UNREVIEWED", "MISSING"}:
            if record["review_state"] != "PRESENT_UNREVIEWED":
                record["review_state"] = declared
        for field in (
            "source",
            "coverage_interval",
            "rights_attestation",
            "reviewer",
            "reviewed_at",
        ):
            value = payload.get(field)
            if isinstance(value, str) and value:
                record[field] = value
        record["sha256"] = hashlib.sha256(sidecar.read_bytes()).hexdigest()
    return record


def from_evidence_dir(path: Path | None) -> dict[str, Any]:
    overrides: dict[str, RequirementState] = {}
    intake: list[dict[str, Any]] = []
    if path is not None and path.is_dir():
        for item in REQUIRED:
            record = _intake_record(path, item)
            intake.append(record)
            state = record["review_state"]
            if state in {"PRESENT_UNREVIEWED", "UNVERIFIED", "REJECTED"}:
                overrides[item] = state
    report = assess(overrides)
    report["intake"] = intake
    return report
