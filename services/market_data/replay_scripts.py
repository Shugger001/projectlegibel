"""Inspect stored holdout replay scripts. Never executes them or returns source."""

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
            "A stored holdout replay script is not a run, accepted result, or verified fills. "
            "The script is not executed."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "SCRIPT_UNUSABLE",
        "byte_count": 0,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def public_scripts(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*-replay.py"))[:20]:
            raw = path.read_bytes()
            if (
                len(raw) > 64 * 1024
                or b"holdout-protocol.json" not in raw
                or b"empirical_acceptance" in raw
                or b"execution_eligible = True" in raw
            ):
                files.append(_unusable(path.name))
                continue
            files.append(
                {
                    "name": path.name,
                    "status": "SOURCE_SCRIPT_NOT_EXECUTED",
                    "byte_count": len(raw),
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_SCRIPT"
    elif any(item["status"] == "SCRIPT_UNUSABLE" for item in files):
        status = "SCRIPT_UNUSABLE"
    else:
        status = "SOURCE_SCRIPT_NOT_EXECUTED"
    return _locked(status=status, file_count=len(files), files=files)
