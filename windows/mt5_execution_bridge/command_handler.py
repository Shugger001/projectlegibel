"""Windows-side command intake. Authenticates envelopes and refuses to send orders."""

from datetime import datetime
from pathlib import Path

from services.execution.commands import verify_command
from services.mt5_bridge.transport import Pairing


def handle(raw: bytes, pairing: Pairing, journal: Path, now: datetime) -> dict[str, object]:
    command = verify_command(raw, pairing, journal, now)
    return {
        "command_id": str(command.command_id),
        "accepted_for_review": True,
        "dispatched": False,
        "broker_contacted": False,
        "execution_eligible": False,
        "reason": "CHANNEL_NOT_ARMED",
        "reconciliation": "UNVERIFIED",
    }
