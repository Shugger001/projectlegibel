"""Inspect stored conditional-replay files. Never loads session decisions or P&L."""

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
            "A stored conditional technical replay is not accepted evidence or verified fills. "
            "Session decisions and P&L are not returned."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "REPLAY_UNUSABLE",
        "symbol": "",
        "executed_orders": 0,
        "candidate_count": 0,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def _prefix(path: Path) -> dict[str, Any] | None:
    raw = path.read_bytes()[:65536]
    marker = b'"sessions":'
    index = raw.find(marker)
    if index == -1:
        return None
    head = raw[:index].rstrip()
    if head.endswith(b","):
        head = head[:-1]
    try:
        payload = json.loads(head + b"}")
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def public_replays(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*conditional-replay.json"))[:20]:
            if path.stat().st_size > 8 * 1024 * 1024:
                files.append(_unusable(path.name))
                continue
            payload = _prefix(path)
            counts = payload.get("counts") if isinstance(payload, dict) else None
            if (
                payload is None
                or payload.get("status") != "CONDITIONAL_TECHNICAL_REPLAY"
                or not isinstance(payload.get("symbol"), str)
                or payload.get("executed_orders") != 0
                or payload.get("financial_performance") is not None
                or payload.get("backtest_eligible") is True
                or payload.get("execution_eligible") is True
                or payload.get("empirical_acceptance") is True
                or not isinstance(counts, dict)
                or not isinstance(counts.get("CANDIDATE"), int)
                or counts["CANDIDATE"] < 0
                or "sessions" in payload
            ):
                files.append(_unusable(path.name))
                continue
            files.append(
                {
                    "name": path.name,
                    "status": "CONDITIONAL_TECHNICAL_REPLAY_NOT_ACCEPTED",
                    "symbol": payload["symbol"],
                    "executed_orders": 0,
                    "candidate_count": counts["CANDIDATE"],
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_REPLAY"
    elif any(item["status"] == "REPLAY_UNUSABLE" for item in files):
        status = "REPLAY_UNUSABLE"
    else:
        status = "CONDITIONAL_TECHNICAL_REPLAY_NOT_ACCEPTED"
    return _locked(status=status, file_count=len(files), files=files)
