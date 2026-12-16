"""Authenticated demo command envelopes. Verification never arms the broker channel."""

import hashlib
import hmac
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from services.market_data.schemas import StrictModel, UTCStamp
from services.mt5_bridge.transport import Pairing
from services.risk_engine.schemas import Positive


class ExecutionCommand(StrictModel):
    protocol_version: Literal[1] = 1
    kind: Literal["DEMO_EXECUTION_COMMAND"] = "DEMO_EXECUTION_COMMAND"
    message_id: UUID
    command_id: UUID
    bridge_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    mode: Literal["DEMO"] = "DEMO"
    symbol: str = Field(min_length=1, max_length=40)
    direction: Literal["BUY", "SELL"]
    volume: Positive
    entry_price: Positive
    risk_request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    sent_at: UTCStamp
    expires_at: UTCStamp
    channel_armed: Literal[False] = False
    signature: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def lifetime(self) -> "ExecutionCommand":
        if not self.sent_at < self.expires_at <= self.sent_at + timedelta(seconds=10):
            raise ValueError("Command lifetime must be positive and at most 10 seconds")
        return self


def canonical(command: ExecutionCommand) -> bytes:
    return command.model_dump_json(exclude={"signature"}).encode()


def digest(command: ExecutionCommand, pairing: Pairing) -> str:
    return hmac.new(
        pairing.secret.get_secret_value().encode(), canonical(command), hashlib.sha256
    ).hexdigest()


def sign(command: ExecutionCommand, pairing: Pairing) -> ExecutionCommand:
    return command.model_copy(update={"signature": digest(command, pairing)})


def snapshot_channel(journal: Path | None = None) -> dict[str, object]:
    """Read the command journal. Never verifies an envelope or contacts a broker."""
    report: dict[str, object] = {
        "status": "CHANNEL_NOT_ARMED",
        "channel_armed": False,
        "journal": "MISSING",
        "seen_commands": 0,
        "dispatched": False,
        "broker_contacted": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "dispatch": "NOT_ATTEMPTED",
        "reason": "CHANNEL_NOT_ARMED",
        "note": "Envelope authentication does not arm the Windows execution channel.",
    }
    if journal is None or not journal.is_file():
        return report
    try:
        with sqlite3.connect(f"file:{journal}?mode=ro", uri=True, timeout=2) as connection:
            exists = connection.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='seen_commands'"
            ).fetchone()[0]
            count = 0
            if exists:
                count = int(
                    connection.execute("SELECT count(*) FROM seen_commands").fetchone()[0]
                )
    except sqlite3.Error:
        report["journal"] = "UNREADABLE"
        return report
    report.update(journal="PRESENT", seen_commands=count)
    return report


def verify_command(
    raw: bytes,
    pairing: Pairing,
    journal: Path,
    now: datetime,
) -> ExecutionCommand:
    if now.utcoffset() is None or len(raw) > 64 * 1024:
        raise ValueError("Use an aware clock and a bounded command")
    now = now.astimezone(UTC)
    command = ExecutionCommand.model_validate_json(raw)
    if not hmac.compare_digest(command.signature, digest(command, pairing)):
        raise ValueError("Command authentication failed")
    if command.bridge_id != pairing.bridge_id or not command.sent_at <= now < command.expires_at:
        raise ValueError("Bridge identity or command freshness check failed")
    if command.channel_armed:
        raise ValueError("Armed execution channel is not permitted")
    journal.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(journal, timeout=2) as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS seen_commands "
            "(message_id TEXT PRIMARY KEY, command_id TEXT NOT NULL, payload_sha256 TEXT NOT NULL)"
        )
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("SELECT count(*) FROM seen_commands").fetchone()[0] >= 10000:
            raise ValueError("Command journal capacity requires operator review")
        existing = connection.execute(
            "SELECT command_id FROM seen_commands WHERE command_id=?",
            (str(command.command_id),),
        ).fetchone()
        if existing is not None:
            raise ValueError("Repeated execution command rejected")
        try:
            connection.execute(
                "INSERT INTO seen_commands VALUES (?, ?, ?)",
                (
                    str(command.message_id),
                    str(command.command_id),
                    hashlib.sha256(canonical(command)).hexdigest(),
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Repeated execution command rejected") from None
    return command
