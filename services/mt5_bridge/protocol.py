"""Authenticated read-only observation envelopes with persistent local replay rejection."""

import hashlib
import hmac
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from packages.shared_schemas.bridge import DemoObservation
from services.market_data.schemas import StrictModel, UTCStamp


class ObservationEnvelope(StrictModel):
    protocol_version: Literal[1] = 1
    kind: Literal["DEMO_OBSERVATION"] = "DEMO_OBSERVATION"
    message_id: UUID
    bridge_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    sent_at: UTCStamp
    expires_at: UTCStamp
    payload: DemoObservation
    signature: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def lifetime(self) -> "ObservationEnvelope":
        if not self.sent_at < self.expires_at <= self.sent_at + timedelta(seconds=10):
            raise ValueError("Observation lifetime must be positive and at most 10 seconds")
        if (
            self.payload.captured_at > self.sent_at
            or self.sent_at - self.payload.captured_at > timedelta(seconds=2)
        ):
            raise ValueError("Observation capture must be recent at send time")
        return self


def canonical(envelope: ObservationEnvelope) -> bytes:
    return envelope.model_dump_json(exclude={"signature"}).encode()


def signature(envelope: ObservationEnvelope, key: bytes) -> str:
    if not 32 <= len(key) <= 128:
        raise ValueError("Use a dedicated 32 to 128 byte bridge secret")
    return hmac.new(key, canonical(envelope), hashlib.sha256).hexdigest()


def sign(envelope: ObservationEnvelope, key: bytes) -> ObservationEnvelope:
    return envelope.model_copy(update={"signature": signature(envelope, key)})


def verify_observation(
    raw: bytes,
    *,
    key: bytes,
    bridge_id: str,
    expected_login: int,
    expected_server: str,
    expected_company: str,
    journal: Path,
    now: datetime,
) -> ObservationEnvelope:
    if now.utcoffset() is None or len(raw) > 1024 * 1024:
        raise ValueError("Use an aware clock and bounded observation message")
    now = now.astimezone(UTC)
    envelope = ObservationEnvelope.model_validate_json(raw)
    if not hmac.compare_digest(envelope.signature, signature(envelope, key)):
        raise ValueError("Bridge authentication failed")
    if envelope.bridge_id != bridge_id or not envelope.sent_at <= now < envelope.expires_at:
        raise ValueError("Bridge identity or message freshness check failed")
    account = envelope.payload.account
    if (
        account.login != expected_login
        or account.server != expected_server
        or account.company != expected_company
    ):
        raise ValueError("Unexpected demo account identity")
    if any(
        now - quote.observed_at > timedelta(seconds=2) or quote.observed_at > now
        for quote in envelope.payload.quotes
    ):
        raise ValueError("Broker quotes are stale or future")
    journal.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(journal, timeout=2) as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS seen_observations (message_id TEXT PRIMARY KEY, bridge_id TEXT NOT NULL, payload_sha256 TEXT NOT NULL)"
        )
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("SELECT count(*) FROM seen_observations").fetchone()[0] >= 100000:
            raise ValueError("Replay journal capacity requires operator review")
        try:
            connection.execute(
                "INSERT INTO seen_observations VALUES (?, ?, ?)",
                (
                    str(envelope.message_id),
                    envelope.bridge_id,
                    hashlib.sha256(canonical(envelope)).hexdigest(),
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Repeated bridge observation rejected") from None
    return envelope
