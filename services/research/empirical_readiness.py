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

ACQUISITION: dict[str, dict[str, str]] = {
    "licensed_bid_ask_history": {
        "required": "Executable bid/ask ticks or paired bid and ask candles you are entitled to store.",
        "why": "Mid-price cannot reconstruct spread paid at entry and exit.",
        "sources": "Broker export or a vendor license that permits local research storage.",
        "coverage": "The full intended research and holdout windows, UTC.",
        "metadata": "SHA-256, retrieval time, timezone, symbol including suffix, price_basis BID_ASK.",
        "licensing": "rights_attestation separate from file presence.",
        "formats": "CSV/JSON plus manifest; ZIP intakes remain unaccepted until rights are recorded.",
        "validation": "UTC timestamps, bid<=ask, no silent mid substitution, duplicate/gap diagnostics only.",
        "reviewer": "Independent human review after structural validation.",
        "blocker": "No accepted licensed history is on file.",
    },
    "historical_contract_specifications": {
        "required": "Account-bound specs for the same window: size, tick, volume, stops, freeze, margin.",
        "why": "Current Help Center pages do not prove historical contract terms.",
        "sources": "Account-dated broker documents for that login and server.",
        "coverage": "Each day or revision inside the research window.",
        "metadata": "Account reference (redacted), server, effective dates.",
        "licensing": "Personal account records; do not paste passwords.",
        "formats": "PDF/statement export plus sidecar metadata.",
        "validation": "Must match the traded symbol suffix and account mode.",
        "reviewer": "Human; screenshots of create-account are not specs.",
        "blocker": "Current pages and create-account shots are on file, not historical specs.",
    },
    "historical_commission_fees_slippage": {
        "required": "Commission, swap/financing, conversion, and observed fill notes for the window.",
        "why": "Constant spread guesses are not historical cost evidence.",
        "sources": "Account history, broker schedule effective in that window, fill reviews.",
        "coverage": "Same interval as the bid/ask history.",
        "metadata": "Currency, per-side fees, swap rules, retrieval date.",
        "licensing": "Account-bound; redistribution of vendor schedules may be restricted.",
        "formats": "CSV/JSON cost table plus provenance sidecar.",
        "validation": "Backtests must cite this file; missing costs block empirical acceptance.",
        "reviewer": "Human; a current spread screenshot is not history.",
        "blocker": "Cost assumptions remain explicit software defaults, not reviewed history.",
    },
    "historical_calendar_news": {
        "required": "Rights-attested calendar snapshot covering the window.",
        "why": "A CSV without redistribution rights is not usable evidence.",
        "sources": "A feed or dump you are entitled to store; never a Forex Factory scrape.",
        "coverage": "Research and holdout windows, with timezone.",
        "metadata": "rights_confirmed, retrieved_at, source.",
        "licensing": "Explicit redistribution or personal-use rights.",
        "formats": "Authorized snapshot JSON via the manual import path.",
        "validation": "UNAUTHORIZED_LAYOUT stays unusable.",
        "reviewer": "Human rights decision is required.",
        "blocker": "No rights-attested snapshot for the research window.",
    },
    "historical_account_risk_evidence": {
        "required": "Mode, leverage, currency, starting equity, and loss-limit observations.",
        "why": "P&L screenshots omit the risk state used in that window.",
        "sources": "Account statements and contemporaneous risk settings.",
        "coverage": "Start of the window and any leverage/mode changes.",
        "metadata": "UTC day, currency, mode DEMO/LIVE, redacted login.",
        "licensing": "Personal account records.",
        "formats": "Statement export plus sidecar.",
        "validation": "Independent of simulated P&L.",
        "reviewer": "Human.",
        "blocker": "Month statements without risk context are not enough.",
    },
    "validated_model_or_explicit_rule_only_scope": {
        "required": "Written rule-only scope, or DRAFT model studies that remain unapproved.",
        "why": "Software tests do not validate a model for trading.",
        "sources": "Internal study records; no vendor model license is implied.",
        "coverage": "The strategy version frozen for evaluation.",
        "metadata": "Config hash, implementation hash.",
        "licensing": "Not applicable beyond code ownership.",
        "formats": "JSON study index; inference stays blocked.",
        "validation": "Evaluated remains DRAFT.",
        "reviewer": "Human before any production claim.",
        "blocker": "No approved model; rule-only scope is still unwritten as accepted evidence.",
    },
    "frozen_out_of_sample_plan": {
        "required": "Predeclared interval, frozen hashes, embargo, and licensed inputs written first.",
        "why": "Retuning against the same holdout invalidates the test.",
        "sources": "Internal protocol files.",
        "coverage": "A window after development data, with embargo.",
        "metadata": "start, end exclusive, config hash, model hashes.",
        "licensing": "Inputs must already be licensed.",
        "formats": "Holdout protocol JSON.",
        "validation": "November 15–20 OPERATOR_SKIPPED cannot become this plan.",
        "reviewer": "Author of the freeze, then independent reviewer later.",
        "blocker": "No new frozen plan; skipped archives remain skipped.",
    },
    "reviewed_holdout_results": {
        "required": "Independent review of a run that used licensed inputs and the frozen plan.",
        "why": "Conditional replay P&L is not holdout acceptance.",
        "sources": "Reproducible research artifacts plus reviewer notes.",
        "coverage": "Exactly the frozen interval.",
        "metadata": "Reviewer identity, reviewed_at, decision.",
        "licensing": "Same as licensed inputs.",
        "formats": "Review sidecar; self-declared ACCEPTED is refused.",
        "validation": "Sidecar ACCEPTED stays UNVERIFIED.",
        "reviewer": "Independent of the person who tuned the strategy.",
        "blocker": "No independent review; skipped data is not accepted.",
    },
}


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
    report["acquisition"] = [
        {"requirement": name, **ACQUISITION[name], "state": report["requirements"][name]}
        for name in REQUIRED
    ]
    return report
