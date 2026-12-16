"""Inspect owner-filed contract screenshots and statements. Never copies P&L or costs."""

import json
from pathlib import Path
from typing import Any


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "historical_applicability": "UNVERIFIED",
        "historical_specs_confirmed": False,
        "note": (
            "Filed statements and create-account screenshots are not a full historical "
            "contract table. P&L is not returned."
        ),
    }
    payload.update(extra)
    return payload


def public_contracts(folder: Path) -> dict[str, Any]:
    path = folder / "capture.json"
    if not path.is_file():
        return _locked(status="NO_STORED_CAPTURE", statement_count=0, image_count=0, files=[])
    raw = path.read_bytes()
    if len(raw) > 64 * 1024:
        return _locked(status="CAPTURE_UNUSABLE", statement_count=0, image_count=0, files=[])
    try:
        payload = json.loads(raw.decode())
    except (ValueError, UnicodeDecodeError):
        return _locked(status="CAPTURE_UNUSABLE", statement_count=0, image_count=0, files=[])
    statements = payload.get("statements") if isinstance(payload, dict) else None
    images = payload.get("images") if isinstance(payload, dict) else None
    if (
        not isinstance(payload, dict)
        or payload.get("historical_specs_confirmed") is True
        or payload.get("historical_applicability") not in (None, "UNVERIFIED")
        or payload.get("backtest_eligible") is True
        or payload.get("execution_eligible") is True
        or payload.get("empirical_acceptance") is True
        or not isinstance(statements, list)
        or not isinstance(images, list)
    ):
        return _locked(status="CAPTURE_UNUSABLE", statement_count=0, image_count=0, files=[])
    files: list[dict[str, Any]] = []
    for item in statements:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            return _locked(status="CAPTURE_UNUSABLE", statement_count=0, image_count=0, files=[])
        if any(key in item for key in ("profit", "balance", "equity", "commission", "swap")):
            return _locked(status="CAPTURE_UNUSABLE", statement_count=0, image_count=0, files=[])
        files.append(
            {
                "name": item["name"],
                "kind": "statement",
                "covers_october_month": bool(item.get("covers_october_month")),
                "covers_november_holdout": bool(item.get("covers_november_holdout")),
                "eurusd_closed_trades": item.get("eurusd_closed_trades")
                if isinstance(item.get("eurusd_closed_trades"), int)
                and item["eurusd_closed_trades"] >= 0
                else 0,
                "backtest_eligible": False,
                "execution_eligible": False,
            }
        )
    return _locked(
        status="STATEMENTS_FILED_NOT_FULL_SPECS"
        if payload.get("state") == "MONTH_STATEMENTS_FILED_NOT_FULL_SPECS"
        else "CAPTURE_NOT_HISTORICAL_SPECS",
        statement_count=len(statements),
        image_count=len(images),
        files=files,
    )
