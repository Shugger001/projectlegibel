"""Private append-only authenticated review history; never a trading authority."""

import hashlib
import hmac
import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from services.mt5_bridge.baseline import comparison, read_baseline, sources
from services.mt5_bridge.transport import Pairing

MAX_RECORDS = 10000
MAX_BYTES = 128 * 1024 * 1024
ROOT = "0" * 64
_RECORDER_LOCK = threading.RLock()


def mac(value: str, pairing: Pairing) -> str:
    return hmac.new(
        pairing.secret.get_secret_value().encode(), value.encode(), hashlib.sha256
    ).hexdigest()


def checked_rows(db: sqlite3.Connection, pairing: Pairing) -> list[tuple[int, str, str, str, str]]:
    rows = db.execute(
        "SELECT seq,event_key,previous,body,signature FROM reviews ORDER BY seq"
    ).fetchall()
    if len(rows) > MAX_RECORDS or sum(len(row[3].encode()) for row in rows) > MAX_BYTES:
        raise ValueError("Review journal exceeds limits")
    previous = ROOT
    for index, row in enumerate(rows, 1):
        seq, event_key, prior, body, signature = row
        if (
            seq != index
            or prior != previous
            or not hmac.compare_digest(signature, mac(f"{seq}|{event_key}|{prior}|{body}", pairing))
        ):
            raise ValueError("Review journal integrity failed")
        value = json.loads(body)
        if (
            value["assessment"]["execution_eligible"] is not False
            or value["assessment"]["reconciliation"] != "UNVERIFIED"
        ):
            raise ValueError("Review journal cannot authorize execution")
        previous = signature
    head = db.execute("SELECT seq,digest,signature FROM review_head WHERE slot=1").fetchone()
    if (
        head is None
        or head[0] != len(rows)
        or head[1] != previous
        or not hmac.compare_digest(head[2], mac(f"HEAD|{head[0]}|{head[1]}", pairing))
    ):
        raise ValueError("Review head integrity failed")
    return rows


def append(path: Path, pairing: Pairing, event_key: str, value: dict[str, Any]) -> bool:
    body = json.dumps(value, sort_keys=True, separators=(",", ":"))
    if len(body.encode()) > 3 * 1024 * 1024:
        raise ValueError("Review record oversized")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
    except FileExistsError:
        pass
    with sqlite3.connect(path, timeout=2) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS reviews (seq INTEGER PRIMARY KEY,event_key TEXT UNIQUE NOT NULL,previous TEXT NOT NULL,body TEXT NOT NULL,signature TEXT NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS review_head (slot INTEGER PRIMARY KEY CHECK(slot=1),seq INTEGER NOT NULL,digest TEXT NOT NULL,signature TEXT NOT NULL)"
        )
        if db.execute("SELECT count(*) FROM review_head").fetchone()[0] == 0:
            if db.execute("SELECT count(*) FROM reviews").fetchone()[0] != 0:
                raise ValueError("Missing review head")
            db.execute(
                "INSERT INTO review_head VALUES (1,0,?,?)", (ROOT, mac(f"HEAD|0|{ROOT}", pairing))
            )
        rows = checked_rows(db, pairing)
        if any(row[1] == event_key for row in rows):
            return False
        if (
            len(rows) >= MAX_RECORDS
            or sum(len(row[3].encode()) for row in rows) + len(body.encode()) > MAX_BYTES
        ):
            raise ValueError("Review journal requires archival; no records discarded")
        seq = len(rows) + 1
        previous = rows[-1][4] if rows else ROOT
        signature = mac(f"{seq}|{event_key}|{previous}|{body}", pairing)
        db.execute(
            "INSERT INTO reviews VALUES (?,?,?,?,?)", (seq, event_key, previous, body, signature)
        )
        db.execute(
            "UPDATE review_head SET seq=?,digest=?,signature=? WHERE slot=1",
            (seq, signature, mac(f"HEAD|{seq}|{signature}", pairing)),
        )
    return True


def record_review(folder: Path, pairing: Pairing, now: datetime) -> bool:
    # The receiver runs one process. Serialize source selection + archive lookup
    # + append so a second worker cannot inspect a half-initialized local log.
    with _RECORDER_LOCK:
        return _record_review(folder, pairing, now)


def _record_review(folder: Path, pairing: Pairing, now: datetime) -> bool:
    if not (folder / "baseline.json").exists():
        return False
    baseline = read_baseline(folder / "baseline.json", pairing)
    try:
        report, inventory = sources(
            folder / "telemetry.sqlite", folder / "inventory.sqlite", pairing, now
        )
    except (ValueError, sqlite3.Error):
        return False  # No fresh evaluable source: never invent a comparison record.
    assessment = comparison(baseline, report, inventory, now, archive=folder, pairing=pairing)
    identity = json.dumps(
        {
            "baseline_id": str(baseline.baseline_id),
            "inventory_id": str(inventory.message_id),
            "state": assessment["state"],
            "cashflow": assessment["cashflow"],
        },
        sort_keys=True,
    )
    event_key = hashlib.sha256(identity.encode()).hexdigest()
    return append(
        folder / "reviews.sqlite",
        pairing,
        event_key,
        {
            "recorded_at": now.isoformat(),
            "assessment": assessment,
            "baseline_archive": json.loads((folder / "baseline.json").read_bytes()),
            "telemetry": report.model_dump(mode="json"),
            "inventory": inventory.model_dump(mode="json"),
        },
    )


def history(folder: Path, now: datetime, limit: int = 20) -> dict[str, Any]:
    result: dict[str, Any] = {
        "state": "NOT_STARTED",
        "checked_at": now.isoformat(),
        "records": [],
        "total": None,
        "execution_eligible": False,
        "reconciliation": "UNVERIFIED",
        "archive_required": False,
    }
    path = folder / "reviews.sqlite"
    if not path.exists():
        return result
    try:
        if not 1 <= limit <= 50 or path.stat().st_size > MAX_BYTES + 8 * 1024 * 1024:
            raise ValueError("Review journal bounds")
        pairing = Pairing.model_validate_json((folder / "pairing.json").read_bytes())
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2) as db:
            db.execute("BEGIN")
            rows = checked_rows(db, pairing)
        records = []
        for row in reversed(rows[-limit:]):
            value = json.loads(row[3])
            assessment = value["assessment"]
            cash = assessment["cashflow"]
            records.append(
                {
                    "sequence": row[0],
                    "recorded_at": value["recorded_at"],
                    "state": assessment["state"],
                    "reviewed_deals": cash["deal_count"] if cash is not None else None,
                    "difference": cash["difference"] if cash is not None else None,
                    "currency": assessment["currency"],
                }
            )
        result.update(
            state="VERIFIED_LOG",
            total=len(rows),
            records=records,
            archive_required=len(rows) >= MAX_RECORDS
            or sum(len(r[3].encode()) for r in rows) > MAX_BYTES - 3 * 1024 * 1024,
        )
        return result
    except Exception:
        result["state"] = "UNAVAILABLE"
        return result
