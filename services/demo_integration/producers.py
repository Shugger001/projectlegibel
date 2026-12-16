"""Observe current broker/calendar evidence. Never invent quotes, events, or CURRENT flags."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from services.mt5_bridge.inventory import Inventory, inventory_status
from services.news.status import source_status

STALE = "STALE_OR_UNAVAILABLE"
CURRENT = "CURRENT"


def _locked(status: str, *, source: str, observation: str) -> dict[str, Any]:
    return {
        "status": status,
        "source": source,
        "observation": observation,
        "execution_eligible": False,
        "live_unlocked": False,
    }


def observe_broker(
    *,
    now: datetime,
    inventory_journal: Path | None = None,
    inventory: Inventory | None = None,
) -> dict[str, Any]:
    if inventory_journal is not None:
        report = inventory_status(inventory_journal, now)
        current = report["state"] == "EVIDENCE_AVAILABLE"
        locked = _locked(
            CURRENT if current else STALE,
            source="windows_inventory_journal",
            observation=str(report["state"]),
        )
        locked["last_received_at"] = report.get("received_at")
        locked["reconciliation"] = "UNVERIFIED"
        return locked
    if inventory is not None:
        age = now - inventory.captured_at
        current = timedelta(0) <= age <= timedelta(seconds=45)
        return _locked(
            CURRENT if current else STALE,
            source="inventory_payload",
            observation="FRESH_CAPTURE" if current else "STALE_OR_HISTORICAL",
        )
    return _locked(STALE, source="none", observation="UNAVAILABLE")


def observe_calendar(
    *,
    now: datetime,
    engine: Engine | None = None,
    archive: Path | None = None,
    source: str = "manual_calendar",
) -> dict[str, Any]:
    if engine is None or archive is None:
        return _locked(STALE, source=source, observation="UNAVAILABLE")
    try:
        with Session(engine) as session:
            report = source_status(session, archive, source=source, now=now)
    except Exception:
        return _locked(STALE, source=source, observation="UNAVAILABLE")
    current = report["status"] == "AVAILABLE_MANUAL_SNAPSHOT"
    return _locked(
        CURRENT if current else STALE,
        source=source,
        observation=str(report["status"]),
    )


def public_producers(
    *,
    now: datetime,
    inventory_journal: Path | None = None,
    engine: Engine | None = None,
    archive: Path | None = None,
    source: str = "manual_calendar",
) -> dict[str, Any]:
    return {
        "status": "OBSERVATION_ONLY",
        "ingest": "TELEMETRY_ONLY",
        "write": "NOT_ATTEMPTED",
        "dispatch": "NOT_ATTEMPTED",
        "broker": observe_broker(now=now, inventory_journal=inventory_journal),
        "calendar": observe_calendar(now=now, engine=engine, archive=archive, source=source),
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "note": (
            "Tailscale ingest is observation only. It cannot send orders, arm dispatch, "
            "or mark licensed evidence current."
        ),
    }
