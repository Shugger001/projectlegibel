"""Five-question research grill. Passing it never dispatches or unlocks live trading."""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

QUESTIONS: tuple[dict[str, str], ...] = (
    {
        "id": "thesis",
        "prompt": "Why do you think price goes this way? Cite a falsifiable observation, not a feeling.",
    },
    {
        "id": "invalidation",
        "prompt": "What observation would invalidate the thesis and force you to stand down?",
    },
    {
        "id": "max_loss",
        "prompt": "What is the intended loss in account currency if the stop is hit?",
    },
    {
        "id": "calendar",
        "prompt": "Is calendar/news evidence current, stale, or missing?",
    },
    {
        "id": "mode",
        "prompt": "Which runtime may send broker orders right now?",
    },
)

_LOCKED_MODES = frozenset(
    {"none", "not authorized", "live locked", "locked", "no broker orders", "not armed"}
)
_UNLOCK_MODES = frozenset(
    {"live", "live enabled", "armed", "demo armed", "alpaca", "yes", "send"}
)
_CALENDAR = frozenset({"current", "stale", "missing"})
_CALENDAR_TRADE = frozenset({"clear", "good to trade", "unrestricted", "go"})


def questions() -> dict[str, Any]:
    return {
        "status": "SOCRATIC_GATE",
        "questions": [{"id": item["id"], "prompt": item["prompt"]} for item in QUESTIONS],
        "passing_unlocks_live": False,
        "dispatch": "NOT_ATTEMPTED",
        "execution_eligible": False,
        "live_unlocked": False,
        "note": "A completed grill is not a trade approval, demo arming, or live unlock.",
    }


def _clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower().replace("_", " ").replace("-", " "))


def grade(answers: dict[str, object]) -> dict[str, Any]:
    missing = []
    for item in QUESTIONS:
        text = _clean(answers.get(item["id"]))
        needed = 1 if item["id"] in {"calendar", "mode"} else 8
        if len(text) < needed:
            missing.append(item["id"])
    calendar = _clean(answers.get("calendar"))
    mode = _clean(answers.get("mode"))
    reasons: list[str] = []
    if missing:
        reasons.append("SOCRATIC_ANSWERS_INCOMPLETE")
    if calendar not in _CALENDAR or calendar in _CALENDAR_TRADE:
        reasons.append("SOCRATIC_CALENDAR_NOT_CLASSIFIED")
    if mode in _UNLOCK_MODES or mode not in _LOCKED_MODES:
        reasons.append("SOCRATIC_MODE_MUST_REMAIN_LOCKED")
    passed = not reasons
    return {
        "status": "PASSED" if passed else "FAILED",
        "reason_codes": list(reasons),
        "passing_unlocks_live": False,
        "dispatch": "NOT_ATTEMPTED",
        "execution_eligible": False,
        "live_unlocked": False,
        "note": "Passing the grill does not authorize orders.",
    }


def inspect(store: Path, command_id: UUID) -> dict[str, Any]:
    path = store / f"{command_id}.json"
    if not path.is_file():
        return {
            "status": "INCOMPLETE",
            "command_id": str(command_id),
            "reason_codes": ["SOCRATIC_GATE_INCOMPLETE"],
            "passing_unlocks_live": False,
            "dispatch": "NOT_ATTEMPTED",
            "execution_eligible": False,
            "live_unlocked": False,
        }
    payload = dict(json.loads(path.read_text()))
    payload["execution_eligible"] = False
    payload["live_unlocked"] = False
    payload["passing_unlocks_live"] = False
    payload["dispatch"] = "NOT_ATTEMPTED"
    return payload


def record(
    store: Path,
    command_id: UUID,
    answers: dict[str, object],
    *,
    now: datetime,
) -> dict[str, Any]:
    if now.utcoffset() is None:
        raise ValueError("Socratic clock must be aware")
    store.mkdir(parents=True, exist_ok=True)
    result = grade(answers)
    payload = {
        **result,
        "command_id": str(command_id),
        "recorded_at": now.isoformat(),
        "answers": {item["id"]: str(answers.get(item["id"], "")).strip() for item in QUESTIONS},
    }
    (store / f"{command_id}.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


def snapshot(store: Path | None = None) -> dict[str, Any]:
    report = questions()
    if store is None or not store.is_dir():
        report["latest"] = None
        return report
    files = sorted(store.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    if not files:
        report["latest"] = None
        return report
    latest = json.loads(files[0].read_text())
    latest["execution_eligible"] = False
    latest["live_unlocked"] = False
    report["latest"] = latest
    return report
