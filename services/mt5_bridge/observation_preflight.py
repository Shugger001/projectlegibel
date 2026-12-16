"""Read-only observation preflight. Never starts a sender or prints secrets."""

from __future__ import annotations

import importlib.util
import shutil
import sqlite3
import subprocess
import sys
import sysconfig
from datetime import datetime
from pathlib import Path
from typing import Any

from services.mt5_bridge.inventory import inventory_status
from services.mt5_bridge.transport import status as telemetry_status


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": "PREFLIGHT_ONLY",
        "sender_started": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "reconciliation": "UNVERIFIED",
        "note": "Preflight does not start the Windows sender or mark telemetry current.",
    }
    payload.update(extra)
    return payload


def _tailscale_cli() -> str:
    if shutil.which("tailscale") is None:
        return "CLI_MISSING"
    try:
        completed = subprocess.run(
            ["tailscale", "ip", "-4"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "CLI_UNAVAILABLE"
    text = completed.stdout.strip()
    if completed.returncode == 0 and text.startswith("100."):
        return "TAILSCALE_IPV4_PRESENT"
    return "NO_TAILSCALE_IPV4"


def _file_state(path: Path) -> str:
    if not path.is_file():
        return "MISSING"
    if path.stat().st_size <= 0:
        return "EMPTY"
    return "PRESENT"


def _seen_count(journal: Path) -> int | None:
    if not journal.is_file():
        return None
    try:
        with sqlite3.connect(f"file:{journal}?mode=ro", uri=True, timeout=2) as db:
            row = db.execute("SELECT count(*) FROM reports_seen").fetchone()
        return int(row[0]) if row else 0
    except sqlite3.Error:
        return None


def inspect(
    *,
    now: datetime,
    pairing: Path,
    telemetry_journal: Path,
    inventory_journal: Path,
    profile: Path | None = None,
) -> dict[str, Any]:
    host = sys.platform
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    abi = sysconfig.get_platform()
    mt5 = importlib.util.find_spec("MetaTrader5") is not None
    telemetry = telemetry_status(telemetry_journal, now)
    inventory = inventory_status(inventory_journal, now)
    checks = {
        "host": host,
        "python": python_version,
        "abi": abi,
        "metatrader5_package": "PRESENT" if mt5 else "ABSENT",
        "windows_x64": "YES" if host == "win32" and "amd64" in abi else "NO",
        "tailscale": _tailscale_cli(),
        "pairing_file": _file_state(pairing),
        "profile_file": _file_state(profile) if profile is not None else "NOT_SUPPLIED",
        "telemetry_journal": _file_state(telemetry_journal),
        "inventory_journal": _file_state(inventory_journal),
        "telemetry_state": telemetry["state"],
        "inventory_state": inventory["state"],
        "telemetry_received_at": telemetry.get("received_at"),
        "inventory_received_at": inventory.get("received_at"),
        "telemetry_message_count": _seen_count(telemetry_journal),
    }
    if host != "win32":
        checks["terminal"] = "NOT_PROBED_ON_THIS_HOST"
        checks["sender"] = "NOT_STARTED_FROM_THIS_HOST"
    else:
        checks["terminal"] = "NOT_PROBED"
        checks["sender"] = "NOT_STARTED_BY_PREFLIGHT"
    current = (
        telemetry["state"] == "FRESH_OBSERVATION" and inventory["state"] == "EVIDENCE_AVAILABLE"
    )
    return _locked(
        observation_current=False if not current else True,
        checks=checks,
    )
