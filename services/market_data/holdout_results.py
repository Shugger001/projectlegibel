"""Inspect stored M5 holdout-result files. Never returns P&L, trades, or acceptance."""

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
        "actual_fills_verified": False,
        "note": (
            "A stored conditional holdout-result is not accepted evidence, verified fills, "
            "or a measured result. P&L and trade lists are not returned."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "RESULT_UNUSABLE",
        "session_count": 0,
        "scenario_count": 0,
        "source_tick_count": 0,
        "actual_fills_verified": False,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def public_results(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*-m5-holdout-result.json"))[:20]:
            raw = path.read_bytes()
            if len(raw) > 256 * 1024:
                files.append(_unusable(path.name))
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(_unusable(path.name))
                continue
            sessions = payload.get("sessions") if isinstance(payload, dict) else None
            scenarios = payload.get("scenarios") if isinstance(payload, dict) else None
            ticks = payload.get("source_ticks") if isinstance(payload, dict) else None
            if (
                not isinstance(payload, dict)
                or payload.get("status") != "CONDITIONAL_HOLDOUT"
                or payload.get("actual_fills_verified") != 0
                or payload.get("backtest_eligible") is True
                or payload.get("execution_eligible") is True
                or payload.get("empirical_acceptance") is True
                or not isinstance(ticks, int)
                or ticks < 0
                or not isinstance(sessions, list)
                or not all(isinstance(item, str) for item in sessions)
                or not isinstance(scenarios, list)
            ):
                files.append(_unusable(path.name))
                continue
            files.append(
                {
                    "name": path.name,
                    "status": "CONDITIONAL_HOLDOUT_NOT_ACCEPTED",
                    "session_count": len(sessions),
                    "scenario_count": len(scenarios),
                    "source_tick_count": ticks,
                    "actual_fills_verified": False,
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_RESULT"
    elif any(item["status"] == "RESULT_UNUSABLE" for item in files):
        status = "RESULT_UNUSABLE"
    else:
        status = "CONDITIONAL_HOLDOUT_NOT_ACCEPTED"
    return _locked(status=status, file_count=len(files), files=files)
