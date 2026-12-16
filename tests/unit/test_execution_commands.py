from datetime import timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from services.execution.commands import (
    ExecutionCommand,
    sign,
    snapshot_channel,
    verify_command,
)
from tests.market_helpers import NOW
from tests.unit.test_bridge_transport import pairing
from windows.mt5_execution_bridge.command_handler import handle


def command(**changes):
    p = pairing()
    body = ExecutionCommand(
        message_id=uuid4(),
        command_id=uuid4(),
        bridge_id=p.bridge_id,
        symbol="EURUSDm",
        direction="BUY",
        volume="0.01",
        entry_price="1.1",
        risk_request_sha256="a" * 64,
        sent_at=NOW,
        expires_at=NOW + timedelta(seconds=5),
        signature="0" * 64,
    )
    signed = sign(body.model_copy(update=changes) if changes else body, p)
    return signed, p


def test_live_or_armed_commands_cannot_be_constructed():
    signed, _pairing = command()
    payload = signed.model_dump(mode="json")
    with pytest.raises(ValidationError):
        ExecutionCommand.model_validate({**payload, "mode": "LIVE"})
    with pytest.raises(ValidationError):
        ExecutionCommand.model_validate({**payload, "channel_armed": True})


def test_replay_and_bad_hmac_are_rejected(tmp_path):
    signed, p = command()
    journal = tmp_path / "commands.sqlite"
    raw = signed.model_dump_json().encode()
    assert verify_command(raw, p, journal, NOW).command_id == signed.command_id
    with pytest.raises(ValueError, match="Repeated"):
        verify_command(raw, p, journal, NOW)
    tampered = raw.replace(b'"BUY"', b'"SELL"')
    with pytest.raises(ValueError, match="authentication"):
        verify_command(tampered, p, tmp_path / "other.sqlite", NOW)


def test_windows_handler_never_contacts_a_broker(tmp_path):
    signed, p = command()
    result = handle(signed.model_dump_json().encode(), p, tmp_path / "commands.sqlite", NOW)
    assert result["dispatched"] is False
    assert result["broker_contacted"] is False
    assert result["execution_eligible"] is False
    assert result["reason"] == "CHANNEL_NOT_ARMED"


def test_channel_snapshot_stays_unarmed(tmp_path):
    missing = snapshot_channel(tmp_path / "absent.sqlite")
    assert missing["status"] == "CHANNEL_NOT_ARMED"
    assert missing["channel_armed"] is False
    assert missing["broker_contacted"] is False
    signed, p = command()
    journal = tmp_path / "commands.sqlite"
    handle(signed.model_dump_json().encode(), p, journal, NOW)
    present = snapshot_channel(journal)
    assert present["journal"] == "PRESENT"
    assert present["seen_commands"] == 1
    assert present["dispatched"] is False
    assert present["live_unlocked"] is False
