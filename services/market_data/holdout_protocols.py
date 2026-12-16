"""Inspect frozen M5 holdout protocols. Never loads result trades or claims acceptance."""

import json
from pathlib import Path
from typing import Any

ALLOWED = frozenset(
    {
        "AWAITING_HOLDOUT_TICKS_AND_BROKER_DEALS",
        "AWAITING_SOURCE_TICKS",
        "NOT_RUN",
    }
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
            "A frozen holdout protocol is not an accepted week of ticks, verified fills, "
            "or empirical acceptance."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "PROTOCOL_UNUSABLE",
        "symbol": "",
        "timeframe": "",
        "holdout_status": "UNUSABLE",
        "actual_fill_status": "UNUSABLE",
        "required_archive_count": 0,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def public_protocols(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*-m5-holdout-protocol.json"))[:20]:
            raw = path.read_bytes()
            if len(raw) > 64 * 1024:
                files.append(_unusable(path.name))
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(_unusable(path.name))
                continue
            holdout = payload.get("holdout_status") if isinstance(payload, dict) else None
            fills = payload.get("actual_fill_status") if isinstance(payload, dict) else None
            if (
                not isinstance(payload, dict)
                or payload.get("status") not in ALLOWED
                or not isinstance(payload.get("symbol"), str)
                or not isinstance(payload.get("timeframe"), str)
                or not isinstance(payload.get("holdout_start_utc"), str)
                or not isinstance(payload.get("holdout_end_exclusive_utc"), str)
                or payload.get("backtest_eligible") is True
                or payload.get("execution_eligible") is True
                or payload.get("empirical_acceptance") is True
                or "outcomes" in payload
                or "scenarios" in payload
                or "net_pnl_usd" in payload
                or (holdout is not None and holdout not in ALLOWED)
            ):
                files.append(_unusable(path.name))
                continue
            archives = payload.get("required_daily_archives")
            archive_count = len(archives) if isinstance(archives, list) else 0
            files.append(
                {
                    "name": path.name,
                    "status": payload["status"],
                    "symbol": payload["symbol"],
                    "timeframe": payload["timeframe"],
                    "holdout_status": holdout if isinstance(holdout, str) else payload["status"],
                    "actual_fill_status": fills if isinstance(fills, str) else "NOT_RECORDED",
                    "required_archive_count": archive_count,
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_PROTOCOL"
    elif any(item["status"] == "PROTOCOL_UNUSABLE" for item in files):
        status = "PROTOCOL_UNUSABLE"
    else:
        status = "HOLDOUT_PROTOCOLS_FROZEN"
    return _locked(status=status, file_count=len(files), files=files)
