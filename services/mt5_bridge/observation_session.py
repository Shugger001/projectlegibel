"""Summarize actual telemetry and inventory journals. Never invents a session."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from services.mt5_bridge.inventory import inventory_status
from services.mt5_bridge.transport import Report
from services.mt5_bridge.transport import status as telemetry_status


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "reconciliation": "UNVERIFIED",
        "sender_started": False,
        "note": "Counts come from stored journals. Missing journals are not a live session.",
    }
    payload.update(extra)
    return payload


def _redact_login(login: int) -> str:
    text = str(login)
    if len(text) <= 4:
        return "****"
    return f"****{text[-4:]}"


def inspect(
    *,
    now: datetime,
    telemetry_journal: Path,
    inventory_journal: Path,
) -> dict[str, Any]:
    telemetry = telemetry_status(telemetry_journal, now)
    inventory = inventory_status(inventory_journal, now)
    if not telemetry_journal.is_file() and not inventory_journal.is_file():
        return _locked(
            status="NO_JOURNALS",
            session_id=None,
            telemetry_message_count=0,
            inventory_message_count=0,
            last_telemetry_at=None,
            last_inventory_at=None,
            last_telemetry_state=None,
            last_inventory_state=inventory["state"],
            broker_server=None,
            demo_account=None,
            observation_current=False,
        )
    first_sent = None
    last_body = None
    count = 0
    if telemetry_journal.is_file():
        try:
            with sqlite3.connect(f"file:{telemetry_journal}?mode=ro", uri=True, timeout=2) as db:
                count_row = db.execute("SELECT count(*) FROM reports_seen").fetchone()
                count = int(count_row[0]) if count_row else 0
                latest = db.execute(
                    "SELECT sent, received, body FROM latest_report WHERE slot=1"
                ).fetchone()
        except sqlite3.Error:
            latest = None
            count = 0
        else:
            if latest is not None:
                first_sent = latest[0]
                last_body = latest[2]
    session_id = None
    server = None
    account = None
    last_state = telemetry["state"]
    if last_body:
        try:
            report = Report.model_validate(json.loads(last_body))
            last_state = report.state
            digest = hashlib.sha256(
                f"{report.bridge_id}|{first_sent}|{report.message_id}".encode()
            ).hexdigest()
            session_id = str(UUID(digest[:32]))
            if report.observation is not None:
                server = report.observation.account.server
                account = _redact_login(report.observation.account.login)
        except (ValueError, json.JSONDecodeError, TypeError, KeyError):
            session_id = None
    telemetry_current = telemetry["state"] == "FRESH_OBSERVATION"
    inventory_current = inventory["state"] == "EVIDENCE_AVAILABLE"
    return _locked(
        status="JOURNAL_REVIEW",
        session_id=session_id,
        started_at=first_sent,
        ended_at=telemetry.get("received_at"),
        telemetry_message_count=count,
        inventory_message_count=1 if inventory.get("received_at") else 0,
        last_telemetry_at=telemetry.get("received_at"),
        last_inventory_at=inventory.get("received_at"),
        last_telemetry_state=telemetry["state"],
        last_report_state=last_state,
        last_inventory_state=inventory["state"],
        broker_server=server,
        demo_account=account,
        observation_current=bool(telemetry_current and inventory_current),
        stale_or_disconnected=not telemetry_current or not inventory_current,
    )
