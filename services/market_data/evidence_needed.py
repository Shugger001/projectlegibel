"""Inspect stored historical-evidence-needed records. Never infers costs or sessions."""

import json
from pathlib import Path
from typing import Any

NEEDED_FIELDS = (
    "historical_account_category",
    "historical_account_currency",
    "historical_tick_size",
    "historical_account_value_per_tick_per_lot",
    "historical_commission_per_lot_per_side",
    "historical_fixed_fee_per_side",
    "historical_swap_or_rollover_terms",
    "historical_slippage_evidence",
    "dated_instrument_sessions_and_closures",
    "source_usage_rights_for_downloads",
    "historical_observation_availability",
    "precision_policy",
)


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "note": (
            "Null historical contract, cost and session fields stay missing. "
            "Current help pages are not historical proof."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "EVIDENCE_RECORD_UNUSABLE",
        "symbol_count": 0,
        "missing_count": 0,
        "current_pages_are_historical_proof": False,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def public_needed(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*.evidence-needed.json"))[:20]:
            raw = path.read_bytes()
            if len(raw) > 64 * 1024:
                files.append(_unusable(path.name))
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(_unusable(path.name))
                continue
            symbols = payload.get("symbols") if isinstance(payload, dict) else None
            if (
                not isinstance(payload, dict)
                or payload.get("state") != "HISTORICAL_EVIDENCE_REQUIRED"
                or not isinstance(symbols, list)
                or not all(isinstance(item, str) for item in symbols)
                or payload.get("current_pages_are_historical_proof") is not False
                or payload.get("backtest_eligible") is not False
                or payload.get("execution_eligible") is not False
                or any(key not in payload for key in NEEDED_FIELDS)
            ):
                files.append(_unusable(path.name))
                continue
            missing = [key for key in NEEDED_FIELDS if payload.get(key) is None]
            files.append(
                {
                    "name": path.name,
                    "status": "HISTORICAL_EVIDENCE_REQUIRED",
                    "symbol_count": len(symbols),
                    "missing_count": len(missing),
                    "current_pages_are_historical_proof": False,
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_RECORD"
    elif all(item["status"] == "HISTORICAL_EVIDENCE_REQUIRED" for item in files):
        status = "HISTORICAL_EVIDENCE_REQUIRED"
    else:
        status = "EVIDENCE_RECORD_UNUSABLE"
    return _locked(status=status, file_count=len(files), files=files)
