"""Bounded broker evidence for reconciliation review, never reconciliation approval."""

import hashlib
import hmac
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, model_validator

from services.market_data.schemas import StrictModel, UTCStamp
from services.mt5_bridge.transport import Pairing
from services.risk_engine.schemas import Money, Nonnegative


class OrderEvidence(StrictModel):
    ticket: int = Field(gt=0)
    position_id: int = Field(ge=0)
    symbol: str = Field(min_length=1, max_length=40)
    type_code: int = Field(ge=0)
    state_code: int = Field(ge=0)
    volume_initial: Nonnegative
    volume_current: Nonnegative
    setup_at: UTCStamp
    done_at: UTCStamp | None


class DealEvidence(StrictModel):
    ticket: int = Field(gt=0)
    order_id: int = Field(ge=0)
    position_id: int = Field(ge=0)
    symbol: str = Field(max_length=40)
    type_code: int = Field(ge=0)
    entry_code: int = Field(ge=0)
    volume: Nonnegative
    price: Nonnegative
    profit: Money
    commission: Money
    swap: Money
    fee: Money
    occurred_at: UTCStamp


class PositionEvidence(StrictModel):
    ticket: int = Field(gt=0)
    identifier: int = Field(gt=0)
    symbol: str = Field(min_length=1, max_length=40)
    type_code: int = Field(ge=0)
    volume: Nonnegative
    opened_at: UTCStamp


class Inventory(StrictModel):
    login: int = Field(gt=0)
    server: str = Field(min_length=1, max_length=100)
    company: str = Field(min_length=1, max_length=100)
    mode: Literal["DEMO"] = "DEMO"
    window_start: UTCStamp
    window_end: UTCStamp
    captured_at: UTCStamp
    active_orders: tuple[OrderEvidence, ...] = Field(max_length=1000)
    history_orders: tuple[OrderEvidence, ...] = Field(max_length=2000)
    deals: tuple[DealEvidence, ...] = Field(max_length=2000)
    positions: tuple[PositionEvidence, ...] = Field(max_length=1000)
    reconciliation: Literal["UNVERIFIED"] = "UNVERIFIED"
    execution_eligible: Literal[False] = False

    @model_validator(mode="after")
    def integrity(self) -> "Inventory":
        if (
            not self.window_start
            < self.window_end
            <= self.captured_at
            <= self.window_end + timedelta(seconds=10)
            or self.window_end - self.window_start > timedelta(days=1)
        ):
            raise ValueError("Invalid bounded history window")
        for rows in (self.active_orders, self.history_orders, self.deals, self.positions):
            if len({r.ticket for r in rows}) != len(rows):
                raise ValueError("Duplicate broker evidence identity")
        if {o.ticket for o in self.active_orders} & {o.ticket for o in self.history_orders}:
            raise ValueError("Order appears both active and historical")
        if any(not self.window_start <= d.occurred_at <= self.window_end for d in self.deals):
            raise ValueError("Deal outside requested history window")
        if any(
            o.setup_at > self.captured_at
            or (o.done_at is not None and o.done_at > self.captured_at)
            for o in (*self.active_orders, *self.history_orders)
        ) or any(p.opened_at > self.captured_at for p in self.positions):
            raise ValueError("Future broker evidence")
        return self


class InventoryReport(StrictModel):
    kind: Literal["DEMO_INVENTORY"] = "DEMO_INVENTORY"
    bridge_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    message_id: UUID
    sent_at: UTCStamp
    expires_at: UTCStamp
    payload: Inventory
    signature: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def lifetime(self) -> "InventoryReport":
        if (
            not self.sent_at < self.expires_at <= self.sent_at + timedelta(seconds=10)
            or not self.sent_at - timedelta(seconds=2) <= self.payload.captured_at <= self.sent_at
        ):
            raise ValueError("Inventory freshness invalid")
        return self


def signature(report: InventoryReport, pairing: Pairing) -> str:
    return hmac.new(
        pairing.secret.get_secret_value().encode(),
        report.model_dump_json(exclude={"signature"}).encode(),
        hashlib.sha256,
    ).hexdigest()


def accept_inventory(raw: bytes, pairing: Pairing, journal: Path, now: datetime) -> None:
    if now.utcoffset() is None or len(raw) > 1024 * 1024:
        raise ValueError("Inventory size or clock invalid")
    report = InventoryReport.model_validate_json(raw)
    evidence = report.payload
    if (
        not hmac.compare_digest(report.signature, signature(report, pairing))
        or report.bridge_id != pairing.bridge_id
        or not report.sent_at <= now < report.expires_at
        or (evidence.login, evidence.server, evidence.company)
        != (pairing.expected_login, pairing.expected_server, pairing.expected_company)
    ):
        raise ValueError("Inventory authentication, identity or freshness rejected")
    journal.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(journal, timeout=2) as db:
        db.execute("CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY, expires TEXT NOT NULL)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS latest (slot INTEGER PRIMARY KEY CHECK(slot=1), received TEXT NOT NULL, body TEXT NOT NULL)"
        )
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM seen WHERE expires < ?", ((now - timedelta(hours=1)).isoformat(),))
        previous = db.execute("SELECT body FROM latest WHERE slot=1").fetchone()
        if previous and InventoryReport.model_validate_json(previous[0]).sent_at >= report.sent_at:
            raise ValueError("Out of order inventory")
        if db.execute("SELECT count(*) FROM seen").fetchone()[0] >= 100000:
            raise ValueError("Inventory journal full")
        try:
            db.execute(
                "INSERT INTO seen VALUES (?,?)",
                (str(report.message_id), report.expires_at.isoformat()),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Inventory replay") from None
        db.execute(
            "INSERT OR REPLACE INTO latest VALUES (1,?,?)",
            (now.isoformat(), report.model_dump_json()),
        )


def inventory_status(journal: Path, now: datetime) -> dict[str, Any]:
    result: dict[str, Any] = {
        "state": "UNAVAILABLE",
        "reconciliation": "UNVERIFIED",
        "execution_eligible": False,
        "received_at": None,
        "window_start": None,
        "window_end": None,
        "active_order_count": None,
        "history_order_count": None,
        "deal_count": None,
        "position_count": None,
        "unmatched_order_references": None,
    }
    if not journal.is_file():
        return result
    try:
        with sqlite3.connect(f"file:{journal}?mode=ro", uri=True, timeout=2) as db:
            row = db.execute("SELECT received,body FROM latest WHERE slot=1").fetchone()
        if row is None:
            return result
        received = datetime.fromisoformat(row[0])
        report = InventoryReport.model_validate_json(row[1])
        evidence = report.payload
        result["received_at"] = received.isoformat()
        if not received <= now <= received + timedelta(seconds=45):
            result["state"] = "STALE"
            return result
        known = {o.ticket for o in (*evidence.active_orders, *evidence.history_orders)}
        missing = {d.order_id for d in evidence.deals if d.order_id > 0 and d.order_id not in known}
        result.update(
            state="EVIDENCE_AVAILABLE",
            window_start=evidence.window_start.isoformat(),
            window_end=evidence.window_end.isoformat(),
            active_order_count=len(evidence.active_orders),
            history_order_count=len(evidence.history_orders),
            deal_count=len(evidence.deals),
            position_count=len(evidence.positions),
            unmatched_order_references=len(missing),
        )
        return result
    except Exception:
        return result
