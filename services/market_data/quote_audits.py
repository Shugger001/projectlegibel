"""Inspect stored conditional quote audits. Never treats them as broker fills."""

import json
from pathlib import Path
from typing import Any

KINDS = {
    "entry-quote-audit.json": "CONDITIONAL_ENTRY_QUOTE_AUDIT",
    "tick-exit-audit.json": "CONDITIONAL_TICK_EXIT_AUDIT",
    "conditional-fill-simulation.json": "CONDITIONAL_QUOTE_FILL_SIMULATION",
}


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "reconciliation": "UNVERIFIED",
        "actual_fills_verified": False,
        "note": (
            "Conditional quote audits are not broker orders, verified fills, or empirical "
            "acceptance."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "AUDIT_UNUSABLE",
        "kind": "UNUSABLE",
        "count_total": 0,
        "actual_orders": 0,
        "actual_fills_verified": False,
        "reconciliation": "UNVERIFIED",
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def _kind(name: str) -> str | None:
    for suffix, status in KINDS.items():
        if name.endswith(suffix):
            return status
    return None


def public_audits(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        paths = sorted(
            path
            for path in folder.iterdir()
            if path.is_file() and _kind(path.name) is not None
        )[:20]
        for path in paths:
            expected = _kind(path.name)
            raw = path.read_bytes()
            if expected is None or len(raw) > 512 * 1024:
                files.append(_unusable(path.name))
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(_unusable(path.name))
                continue
            orders = payload.get("actual_orders", 0) if isinstance(payload, dict) else None
            if (
                not isinstance(payload, dict)
                or payload.get("status") != expected
                or payload.get("backtest_eligible") is True
                or payload.get("execution_eligible") is True
                or payload.get("empirical_acceptance") is True
                or payload.get("actual_fills_verified") is True
                or payload.get("reconciliation") == "VERIFIED"
                or not isinstance(orders, int)
                or orders != 0
            ):
                files.append(_unusable(path.name))
                continue
            if expected == "CONDITIONAL_QUOTE_FILL_SIMULATION":
                scenarios = payload.get("scenarios")
                if (
                    not isinstance(scenarios, list)
                    or not scenarios
                    or not all(
                        isinstance(item, dict)
                        and isinstance(item.get("trade_count"), int)
                        and item["trade_count"] >= 0
                        for item in scenarios
                    )
                ):
                    files.append(_unusable(path.name))
                    continue
                total = sum(item["trade_count"] for item in scenarios)
            else:
                counts = payload.get("counts")
                if (
                    not isinstance(counts, dict)
                    or not counts
                    or not all(isinstance(value, int) and value >= 0 for value in counts.values())
                ):
                    files.append(_unusable(path.name))
                    continue
                total = sum(counts.values())
            files.append(
                {
                    "name": path.name,
                    "status": expected,
                    "kind": expected,
                    "count_total": total,
                    "actual_orders": 0,
                    "actual_fills_verified": False,
                    "reconciliation": "UNVERIFIED",
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_AUDIT"
    elif any(item["status"] == "AUDIT_UNUSABLE" for item in files):
        status = "AUDIT_UNUSABLE"
    else:
        status = "CONDITIONAL_QUOTE_AUDITS"
    return _locked(status=status, file_count=len(files), files=files)
