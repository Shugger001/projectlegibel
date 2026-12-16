"""Inspect stored session-selection records. Never scores performance or fills gaps."""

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
        "note": (
            "Joint bucket presence is not complete tick coverage, historical availability, "
            "or a backtest."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "SELECTION_UNUSABLE",
        "session_count": 0,
        "jointly_complete_sessions": 0,
        "incomplete_sessions": 0,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def public_sessions(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*-session-selection.json"))[:20]:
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
            complete = (
                payload.get("jointly_complete_sessions") if isinstance(payload, dict) else None
            )
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("selection_rule"), str)
                or not isinstance(sessions, list)
                or not isinstance(complete, int)
                or complete < 0
                or payload.get("backtest_eligible") is not False
                or payload.get("execution_eligible") is True
                or payload.get("empirical_acceptance") is True
                or "net_pnl_usd" in payload
                or "scenarios" in payload
            ):
                files.append(_unusable(path.name))
                continue
            observed = 0
            for item in sessions:
                if not isinstance(item, dict) or not isinstance(item.get("jointly_complete"), bool):
                    files.append(_unusable(path.name))
                    break
                observed += int(item["jointly_complete"])
            else:
                if observed != complete:
                    files.append(_unusable(path.name))
                    continue
                files.append(
                    {
                        "name": path.name,
                        "status": "SESSION_SELECTION_STORED",
                        "session_count": len(sessions),
                        "jointly_complete_sessions": complete,
                        "incomplete_sessions": len(sessions) - complete,
                        "backtest_eligible": False,
                        "execution_eligible": False,
                    }
                )
                continue
            continue
    if not files:
        status = "NO_STORED_SELECTION"
    elif any(item["status"] == "SELECTION_UNUSABLE" for item in files):
        status = "SELECTION_UNUSABLE"
    else:
        status = "SESSION_SELECTION_STORED"
    return _locked(status=status, file_count=len(files), files=files)
