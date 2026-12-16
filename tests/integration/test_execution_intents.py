from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api import models as m
from services.execution.intents import (
    mark_sent_unacked,
    record_intent,
    refuse_dispatch,
    snapshot_ledger,
)
from services.execution.recovery import mark_ambiguous, review_inventory, snapshot_freeze
from services.mt5_bridge.inventory import Inventory
from tests.integration.test_risk import assess
from tests.integration.test_risk import risk_environment as risk_environment
from tests.market_helpers import NOW

pytestmark = pytest.mark.integration


def test_approved_locked_intent_is_recorded_and_never_dispatched(risk_environment):
    engine, _, data = risk_environment
    result = assess(engine, data)
    assert result.approved
    first = record_intent(
        engine, data["order"].command_id, runtime_mode="LIVE_LOCKED", now=data["now"]
    )
    second = record_intent(
        engine, data["order"].command_id, runtime_mode="LIVE_LOCKED", now=data["now"]
    )
    assert first["state"] == "DISPATCH_BLOCKED"
    assert second["idempotent"] is True
    refused = refuse_dispatch(engine, data["order"].command_id, now=data["now"])
    assert refused["dispatch"] == "REFUSED"
    assert refused["state"] == "DISPATCH_BLOCKED"
    with Session(engine) as session:
        row = session.scalar(
            select(m.TradeRequest).where(m.TradeRequest.command_id == str(data["order"].command_id))
        )
        assert row.state == "DISPATCH_BLOCKED"
    ledger = snapshot_ledger(engine)
    assert ledger["status"] == "INTENT_LEDGER"
    assert ledger["latest"]["state"] == "DISPATCH_BLOCKED"
    assert ledger["execution_eligible"] is False
    assert ledger["live_unlocked"] is False
    assert ledger["dispatch"] == "NOT_ATTEMPTED"


def test_ambiguous_unacked_send_engages_stop_and_forbids_retry(risk_environment):
    engine, _, data = risk_environment
    assess(engine, data)
    record_intent(engine, data["order"].command_id, runtime_mode="DEMO", now=data["now"])
    mark_sent_unacked(engine, data["order"].command_id, now=data["now"])
    outcome = mark_ambiguous(
        engine,
        data["order"].command_id,
        now=data["now"] + timedelta(seconds=1),
        reason="TIMEOUT",
    )
    assert outcome["retry_permitted"] is False
    assert outcome["state"] == "AMBIGUOUS"
    frozen = snapshot_freeze(engine)
    assert frozen["status"] == "ENTRIES_FROZEN"
    assert frozen["ambiguous_count"] == 1
    assert frozen["retry_permitted"] is False
    assert frozen["execution_eligible"] is False
    assert frozen["live_unlocked"] is False
    inventory = Inventory(
        login=1,
        server="TEST",
        company="TEST",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
        captured_at=NOW,
        active_orders=(),
        history_orders=(),
        deals=(),
        positions=(),
    )
    reviewed = review_inventory(
        engine,
        data["order"].command_id,
        inventory,
        now=data["now"] + timedelta(seconds=2),
        broker_order_id=None,
    )
    assert reviewed["state"] == "RESOLVED_NO_FILL"
    assert reviewed["retry_permitted"] is False
    with Session(engine) as session:
        control = session.get(m.SafetyControl, 1)
        assert control.engaged is True
        assert session.scalar(select(m.TradeRequest)).state == "RESOLVED_NO_FILL"
