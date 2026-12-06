import hashlib

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from apps.api.models import CalendarImport, NewsEvent, RiskAssessment, Signal, TradeRequest
from services.news import approval
from services.news.approval import assess_with_calendar
from services.news.storage import import_snapshot
from services.risk_engine.service import PersistentRiskManager
from services.trading_engine.baseline import BaselineScalper
from tests.integration.test_risk import risk_environment as risk_environment
from tests.strategy_helpers import configuration, context
from tests.unit.test_news import snapshot

pytestmark = pytest.mark.integration


@pytest.fixture
def environment(risk_environment, tmp_path):
    engine, _, data = risk_environment
    source = "CAL_" + data["order"].account_ref
    value = snapshot(source=source)
    raw = value.model_dump_json().encode()
    result = import_snapshot(
        engine,
        source=source,
        raw=raw,
        expected_sha256=hashlib.sha256(raw).hexdigest(),
        archive=tmp_path,
        now=data["now"],
    )
    assert result.status == "ACCEPTED"
    yield engine, data, source, tmp_path
    with Session(engine) as session:
        session.execute(delete(CalendarImport).where(CalendarImport.source == source))
        session.execute(delete(NewsEvent).where(NewsEvent.source == source))
        session.commit()


def decide(environment, *, runtime_mode="PAPER_SIMULATION"):
    engine, data, source, archive = environment
    manager = PersistentRiskManager(engine, data["config"], runtime_mode=runtime_mode)
    return assess_with_calendar(
        manager,
        data["order"],
        data["account"],
        data["positions"],
        data["market"],
        data["contract"],
        data["strategy"],
        archive=archive,
        source=source,
        now=data["now"],
    )


def test_calendar_input_is_persisted_and_never_execution_eligible(environment):
    engine, data, _, _ = environment
    result = decide(environment)
    assert result.approved and not result.execution_eligible
    with Session(engine) as session:
        row = session.scalar(
            select(RiskAssessment).where(RiskAssessment.command_id == str(data["order"].command_id))
        )
        news = row.decision_payload["evidence"]["news"]
        assert news["calendar_import_id"] and news["snapshot_artifact_sha256"]
        assert row.decision_payload["calendar_assessment"]["restricted"] is False


def test_clear_calendar_cannot_authorize_a_proposal_in_locked_runtime(environment):
    engine, data, _, _ = environment
    result = decide(environment, runtime_mode="LIVE_LOCKED")
    assert not result.approved
    assert not result.execution_eligible
    assert "MODE_LOCKED_OR_MISMATCH" in result.reason_codes
    with Session(engine) as session:
        assessment = session.scalar(
            select(RiskAssessment).where(RiskAssessment.command_id == str(data["order"].command_id))
        )
        assert assessment.decision_payload["calendar_assessment"]["restricted"] is False


def test_strategy_candidate_reaches_calendar_and_risk_without_an_order(environment):
    engine, data, _, _ = environment
    candidate = BaselineScalper(configuration()).evaluate(context()).signal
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
    data["order"] = order.model_copy(
        update={
            "direction": candidate.direction,
            "entry_price": candidate.proposed_entry,
            "stop_loss": candidate.stop_loss,
            "take_profit": candidate.take_profit,
        }
    )

    result = decide(environment, runtime_mode="LIVE_LOCKED")
    assert not result.execution_eligible
    assert not result.approved
    assert "MODE_LOCKED_OR_MISMATCH" in result.reason_codes
    assert "SIGNAL_UNAVAILABLE_OR_STALE" in result.reason_codes
    assert "SIGNAL_BINDING_MISMATCH" not in result.reason_codes
    with Session(engine) as session:
        assessment = session.scalar(
            select(RiskAssessment).where(RiskAssessment.command_id == str(order.command_id))
        )
        assert assessment.decision_payload["calendar_assessment"]["restricted"] is False
        assert (
            session.scalar(
                select(TradeRequest).where(TradeRequest.command_id == str(order.command_id))
            )
            is None
        )


def test_new_rejected_import_invalidates_in_flight_calendar(environment, monkeypatch):
    engine, data, source, archive = environment
    original = approval.StoredCalendarProvider.bound_snapshot

    def superseded(self, *, at):
        old = original(self, at=at)
        raw = b"TEST_ONLY broken refresh"
        result = import_snapshot(
            engine,
            source=source,
            raw=raw,
            expected_sha256=hashlib.sha256(raw).hexdigest(),
            archive=archive,
            now=data["now"],
        )
        assert result.status == "REJECTED"
        return old

    monkeypatch.setattr(approval.StoredCalendarProvider, "bound_snapshot", superseded)
    verdict = decide(environment)
    assert not verdict.approved
    assert "CALENDAR_SNAPSHOT_SUPERSEDED_OR_UNAVAILABLE" in verdict.reason_codes


def test_missing_calendar_persists_rejection_without_trusted_override(environment):
    engine, data, source, _ = environment
    with Session(engine) as session:
        session.execute(delete(CalendarImport).where(CalendarImport.source == source))
        session.commit()
    verdict = decide(environment)
    assert not verdict.approved and "NEWS_UNAVAILABLE" in verdict.reason_codes
    assert "CALENDAR_PROVIDER_UNAVAILABLE_OR_INVALID" in verdict.reason_codes
