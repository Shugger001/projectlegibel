import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.models import Signal, TradeRequest
from services.demo_integration.workflow import assess_candidate
from services.risk_engine.service import PersistentRiskManager
from services.trading_engine.baseline import BaselineScalper
from tests.integration.test_calendar_risk import environment as environment
from tests.integration.test_risk import risk_environment as risk_environment
from tests.strategy_helpers import configuration, context

pytestmark = pytest.mark.integration


def test_integrated_review_uses_current_evidence_without_dispatch(environment):
    engine, data, source, archive = environment
    decision = BaselineScalper(configuration()).evaluate(context())
    candidate = decision.signal
    assert candidate is not None
    order = data["order"]
    with Session(engine) as session, session.begin():
        signal = session.get(Signal, order.signal_id)
        signal.direction = candidate.direction
        signal.entry_price = candidate.proposed_entry
        signal.stop_loss = candidate.stop_loss
        signal.take_profit = candidate.take_profit
        signal.decision_at = candidate.decision_at
        signal.input_available_at = candidate.input_available_at
    order = order.model_copy(
        update={
            "direction": candidate.direction,
            "entry_price": candidate.proposed_entry,
            "stop_loss": candidate.stop_loss,
            "take_profit": candidate.take_profit,
        }
    )
    manager = PersistentRiskManager(engine, data["config"], runtime_mode="LIVE_LOCKED")
    report = assess_candidate(
        manager,
        order,
        data["account"],
        data["positions"],
        data["market"],
        data["contract"],
        data["strategy"],
        decision,
        archive=archive,
        source=source,
        now=data["now"],
    )
    assert report["dispatch"] == "NOT_ATTEMPTED"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["calendar_evidence"] == "CURRENT"
    assert report["broker_evidence"] == "STALE_OR_UNAVAILABLE"
    assert report["risk"]["approved"] is False
    assert "MODE_LOCKED_OR_MISMATCH" in report["risk"]["reason_codes"]
    assert report["intent"]["state"] == "RISK_REJECTED"
    assert report["intent"]["dispatch"] == "NOT_ATTEMPTED"
    assert report["socratic"]["status"] == "INCOMPLETE"
    assert report["socratic"]["execution_eligible"] is False
    with Session(engine) as session:
        found = session.scalar(
            select(TradeRequest).where(TradeRequest.command_id == str(order.command_id))
        )
        assert found is not None
        assert found.state == "RISK_REJECTED"
