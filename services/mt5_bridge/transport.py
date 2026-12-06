"""Private read-only telemetry, never an execution or reconciliation authority."""

import hashlib
import hmac
import ipaddress
import json
import sqlite3
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, SecretStr, model_validator

from packages.shared_schemas.bridge import DemoObservation
from services.market_data.schemas import StrictModel, UTCStamp


class Pairing(StrictModel):
    endpoint: str
    bridge_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    secret: SecretStr
    expected_login: int = Field(gt=0)
    expected_server: str = Field(min_length=1, max_length=100)
    expected_company: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def private_target(self) -> "Pairing":
        from urllib.parse import urlsplit

        target = urlsplit(self.endpoint)
        if (
            target.scheme != "http"
            or target.username is not None
            or target.password is not None
            or target.port != 8787
            or target.path != "/telemetry"
            or target.query
            or target.fragment
            or ipaddress.ip_address(target.hostname or "")
            not in ipaddress.ip_network("100.64.0.0/10")
        ):
            raise ValueError("Use only the configured Tailscale IPv4 telemetry endpoint")
        if not 32 <= len(self.secret.get_secret_value().encode()) <= 128:
            raise ValueError("Dedicated bridge secret required")
        return self


class Report(StrictModel):
    version: Literal[1] = 1
    bridge_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    message_id: UUID
    sent_at: UTCStamp
    expires_at: UTCStamp
    state: Literal["FRESH_OBSERVATION", "STALE_BROKER_QUOTES", "UNAVAILABLE"]
    observation: DemoObservation | None = None
    execution_eligible: Literal[False] = False
    signature: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def contract(self) -> "Report":
        if not self.sent_at < self.expires_at <= self.sent_at + timedelta(seconds=10):
            raise ValueError("Short report lifetime required")
        if (self.state == "FRESH_OBSERVATION") != (self.observation is not None):
            raise ValueError("Only fresh observation reports may contain broker data")
        return self


def digest(report: Report, pairing: Pairing) -> str:
    return hmac.new(
        pairing.secret.get_secret_value().encode(),
        report.model_dump_json(exclude={"signature"}).encode(),
        hashlib.sha256,
    ).hexdigest()


def accept(raw: bytes, pairing: Pairing, journal: Path, now: datetime) -> None:
    if now.utcoffset() is None or len(raw) > 1024 * 1024:
        raise ValueError("Bounded message and aware clock required")
    report = Report.model_validate_json(raw)
    if not hmac.compare_digest(report.signature, digest(report, pairing)):
        raise ValueError("Report authentication rejected")
    if report.bridge_id != pairing.bridge_id:
        raise ValueError("Report bridge identity rejected")
    if not report.sent_at <= now < report.expires_at:
        raise ValueError("Report clock or freshness rejected")
    observation = report.observation
    if observation is not None:
        account = observation.account
        if (
            account.login != pairing.expected_login
            or account.server != pairing.expected_server
            or account.company != pairing.expected_company
        ):
            raise ValueError("Unexpected demo account")
        if not report.sent_at - timedelta(seconds=2) <= observation.captured_at <= report.sent_at:
            raise ValueError("Observation capture stale at send")
        if any(not now - timedelta(seconds=2) <= q.observed_at <= now for q in observation.quotes):
            raise ValueError("Broker quote stale or future at receipt")
    journal.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(journal, timeout=2) as db:
        db.execute("CREATE TABLE IF NOT EXISTS reports_seen (id TEXT PRIMARY KEY, expires TEXT)")
        db.execute("BEGIN IMMEDIATE")
        if "expires" not in {row[1] for row in db.execute("PRAGMA table_info(reports_seen)")}:
            db.execute("ALTER TABLE reports_seen ADD COLUMN expires TEXT")
        # Expired reports cannot pass the timestamp guard above. Retain an hour
        # of replay IDs and preserve legacy rows whose expiry is unknown.
        db.execute(
            "DELETE FROM reports_seen WHERE expires IS NOT NULL AND expires < ?",
            ((now - timedelta(hours=1)).isoformat(),),
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS latest_report (slot INTEGER PRIMARY KEY CHECK(slot=1), sent TEXT NOT NULL, received TEXT NOT NULL, body TEXT NOT NULL)"
        )
        if db.execute("SELECT count(*) FROM reports_seen").fetchone()[0] >= 100000:
            raise ValueError("Journal capacity requires operator review")
        previous = db.execute("SELECT sent FROM latest_report WHERE slot=1").fetchone()
        if previous and datetime.fromisoformat(previous[0]) >= report.sent_at:
            raise ValueError("Out of order report rejected")
        try:
            db.execute(
                "INSERT INTO reports_seen (id, expires) VALUES (?, ?)",
                (str(report.message_id), report.expires_at.isoformat()),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Replay rejected") from None
        db.execute(
            "INSERT OR REPLACE INTO latest_report VALUES (1, ?, ?, ?)",
            (report.sent_at.isoformat(), now.isoformat(), report.model_dump_json()),
        )


def status(journal: Path, now: datetime) -> dict[str, Any]:
    result: dict[str, Any] = {
        "state": "NOT_CONNECTED",
        "received_at": None,
        "captured_at": None,
        "symbols": [],
        "position_count": None,
        "execution_eligible": False,
        "reconciliation": "UNVERIFIED",
        "valid_until": None,
        "data": None,
    }
    if not journal.is_file():
        return result
    try:
        with sqlite3.connect(f"file:{journal}?mode=ro", uri=True, timeout=2) as db:
            row = db.execute("SELECT received, body FROM latest_report WHERE slot=1").fetchone()
        if row is None:
            return result
        report = Report.model_validate(json.loads(row[1]))
        received = datetime.fromisoformat(row[0])
        result["received_at"] = received.isoformat()
        if not received <= now <= received + timedelta(seconds=15):
            result["state"] = "DISCONNECTED"
            return result
        result["state"] = report.state
        observation = report.observation
        if observation is not None:
            result["captured_at"] = observation.captured_at.isoformat()
            deadline = min(
                observation.captured_at,
                observation.account.observed_at,
                *(q.observed_at for q in observation.quotes),
            ) + timedelta(seconds=2)
            if (
                now > deadline
                or observation.captured_at > now
                or any(q.observed_at > now for q in observation.quotes)
            ):
                result["state"] = "STALE_BROKER_QUOTES"
            else:
                result["symbols"] = [q.symbol for q in observation.quotes]
                result["position_count"] = len(observation.positions)
                result["valid_until"] = deadline.isoformat()
                account = observation.account
                result["data"] = {
                    "account": {
                        "currency": account.currency,
                        "balance": format(account.balance, "f"),
                        "equity": format(account.equity, "f"),
                        "free_margin": format(account.free_margin, "f"),
                        "observed_at": account.observed_at.isoformat(),
                    },
                    "quotes": [
                        {
                            "symbol": q.symbol,
                            "bid": format(q.bid, "f"),
                            "ask": format(q.ask, "f"),
                            "spread": format(q.ask - q.bid, "f"),
                            "observed_at": q.observed_at.isoformat(),
                        }
                        for q in observation.quotes
                    ],
                    "positions": [
                        {
                            **{
                                name: format(value, "f")
                                if isinstance(value, Decimal)
                                else value.isoformat()
                                if isinstance(value, datetime)
                                else value
                                for name, value in p.model_dump().items()
                            },
                            "ticket": str(p.ticket),
                        }
                        for p in observation.positions
                    ],
                }
        return result
    except Exception:
        result["state"] = "UNAVAILABLE"
        return result
