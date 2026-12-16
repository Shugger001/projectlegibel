"""Inspect stored replay-preflight records. Never grants availability or rounding."""

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

CHECK_INTS = (
    "candles",
    "candles_missing_availability",
    "off_grid_prices",
    "candles_with_off_grid_prices",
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
        "availability": "UNVERIFIED",
        "note": (
            "Missing availability and off-grid tails are not a live feed, rounding policy, "
            "or a backtest."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "PREFLIGHT_UNUSABLE",
        "symbol_count": 0,
        "session_count": 0,
        "candles_missing_availability": 0,
        "candles_with_off_grid_prices": 0,
        "availability": "UNVERIFIED",
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def public_preflight(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*-replay-preflight.json"))[:20]:
            raw = path.read_bytes()
            if len(raw) > 64 * 1024:
                files.append(_unusable(path.name))
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(_unusable(path.name))
                continue
            checks = payload.get("checks") if isinstance(payload, dict) else None
            try:
                tick = Decimal(str(payload.get("tick_size"))) if isinstance(payload, dict) else None
            except (InvalidOperation, TypeError):
                tick = None
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("sessions"), int)
                or payload["sessions"] < 0
                or tick is None
                or not tick.is_finite()
                or tick <= 0
                or not isinstance(checks, dict)
                or not checks
                or payload.get("backtest_eligible") is True
                or payload.get("execution_eligible") is True
                or payload.get("empirical_acceptance") is True
                or "net_pnl_usd" in payload
                or "scenarios" in payload
            ):
                files.append(_unusable(path.name))
                continue
            missing = off_grid = 0
            usable = True
            for symbol, item in checks.items():
                if not isinstance(symbol, str) or not isinstance(item, dict):
                    usable = False
                    break
                if any(
                    not isinstance(item.get(key), int) or item[key] < 0 for key in CHECK_INTS
                ) or not isinstance(item.get("maximum_price_distance_to_tick_grid"), str):
                    usable = False
                    break
                missing += item["candles_missing_availability"]
                off_grid += item["candles_with_off_grid_prices"]
            if not usable:
                files.append(_unusable(path.name))
                continue
            files.append(
                {
                    "name": path.name,
                    "status": "PREFLIGHT_REVIEW_REQUIRED",
                    "symbol_count": len(checks),
                    "session_count": payload["sessions"],
                    "candles_missing_availability": missing,
                    "candles_with_off_grid_prices": off_grid,
                    "availability": "UNVERIFIED",
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_PREFLIGHT"
    elif any(item["status"] == "PREFLIGHT_UNUSABLE" for item in files):
        status = "PREFLIGHT_UNUSABLE"
    else:
        status = "PREFLIGHT_REVIEW_REQUIRED"
    return _locked(status=status, file_count=len(files), files=files)
