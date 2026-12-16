from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal as D
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from apps.api import models as m
from services.risk_engine.service import PersistentRiskManager, RiskStateUnavailable, engage_stop
from tests.interpreter import PYTHON
from tests.risk_helpers import inputs


@pytest.fixture
def risk_environment(database: Any):
    engine, url = database
    data = inputs()
    ref = "TEST_ONLY_" + uuid4().hex
    with Session(engine, expire_on_commit=False) as session:
        audits = set(session.scalars(select(m.AuditRecord.id)))
        events = set(session.scalars(select(m.SystemEvent.id)))
        control = session.get(m.SafetyControl, 1)
        original = (control.engaged, control.generation, control.reason, control.updated_at)
        control.engaged = False
        strategy = m.StrategyVersion(
            strategy_id=ref,
            version="TEST_ONLY",
            hypothesis="TEST_ONLY simulated risk approval fixture",
            configuration={},
            validation_status="APPROVED",
        )
        session.add(strategy)
        session.flush()
        model = m.ModelVersion(
            model_id=ref,
            version="TEST_ONLY",
            strategy_version_id=strategy.id,
            artifact_sha256="a" * 64,
            prediction_target="TEST_ONLY",
            validation_status="APPROVED",
        )
        reference = m.MarketDataReference(
            symbol="TEST_EURUSD",
            source="TEST_ONLY",
            artifact_sha256="b" * 64,
            timeframe="M1",
            price_basis="BID_ASK",
            historical=True,
            completed=True,
            observed_at=data["now"],
            available_at=data["now"],
        )
        session.add_all([model, reference])
        session.flush()
        signal = m.Signal(
            strategy_version_id=strategy.id,
            model_version_id=model.id,
            market_data_reference_id=reference.id,
            origin_mode="PAPER_SIMULATION",
            input_available_at=data["now"],
            symbol="TEST_EURUSD",
            direction="BUY",
            decision_at=data["now"],
            entry_price=data["order"].entry_price,
            stop_loss=data["order"].stop_loss,
            take_profit=data["order"].take_profit,
            explanation="TEST_ONLY",
            reason_codes=["TEST_ONLY"],
        )
        snapshot = m.AccountSnapshot(
            account_ref=ref,
            source="TEST_ONLY",
            mode="PAPER_SIMULATION",
            currency="USD",
            balance=D(10000),
            equity=D(10000),
            free_margin=D(10000),
            observed_at=data["now"],
            available_at=data["now"],
        )
        session.add_all([signal, snapshot])
        session.flush()
        session.commit()
        ids = (strategy.id, model.id, reference.id)
    data["order"] = data["order"].model_copy(update={"account_ref": ref, "signal_id": signal.id})
    data["account"] = data["account"].model_copy(
        update={"account_ref": ref, "snapshot_id": snapshot.id}
    )
    data["contract"] = data["contract"].model_copy(update={"account_ref": ref})
    data["positions"] = data["positions"].model_copy(update={"account_ref": ref})
    data["strategy"] = data["strategy"].model_copy(
        update={"strategy_version_id": strategy.id, "model_version_id": model.id}
    )
    yield engine, url, data
    with Session(engine) as session:
        signal_ids = list(
            session.scalars(select(m.Signal.id).where(m.Signal.strategy_version_id == ids[0]))
        )
        states = list(
            session.scalars(
                select(m.RiskAccountState.id).where(m.RiskAccountState.account_ref == ref)
            )
        )
        session.execute(
            delete(m.RiskReservation).where(m.RiskReservation.account_state_id.in_(states))
        )
        assessment_ids = list(
            session.scalars(
                select(m.RiskAssessment.id).where(m.RiskAssessment.signal_id.in_(signal_ids))
            )
        )
        request_ids = list(
            session.scalars(
                select(m.TradeRequest.id).where(
                    m.TradeRequest.risk_assessment_id.in_(assessment_ids)
                )
            )
        )
        session.execute(
            delete(m.OrderTransition).where(m.OrderTransition.trade_request_id.in_(request_ids))
        )
        session.execute(
            delete(m.ExecutionReport).where(m.ExecutionReport.trade_request_id.in_(request_ids))
        )
        session.execute(delete(m.TradeRequest).where(m.TradeRequest.id.in_(request_ids)))
        session.execute(delete(m.RiskAssessment).where(m.RiskAssessment.signal_id.in_(signal_ids)))
        session.execute(delete(m.RiskAccountState).where(m.RiskAccountState.id.in_(states)))
        session.execute(delete(m.Signal).where(m.Signal.id.in_(signal_ids)))
        session.execute(delete(m.ModelVersion).where(m.ModelVersion.id == ids[1]))
        session.execute(delete(m.StrategyVersion).where(m.StrategyVersion.id == ids[0]))
        session.execute(delete(m.MarketDataReference).where(m.MarketDataReference.id == ids[2]))
        session.execute(delete(m.AccountSnapshot).where(m.AccountSnapshot.account_ref == ref))
        session.execute(delete(m.AuditRecord).where(m.AuditRecord.id.not_in(audits)))
        session.execute(delete(m.SystemEvent).where(m.SystemEvent.id.not_in(events)))
        control = session.get(m.SafetyControl, 1)
        control.engaged, control.generation, control.reason, control.updated_at = original
        session.commit()


def assess(engine: Any, data: dict[str, Any]):
    manager = PersistentRiskManager(engine, data["config"], runtime_mode=data["runtime_mode"])
    return manager.assess(
        data["order"],
        data["account"],
        data["positions"],
        data["market"],
        data["news"],
        data["contract"],
        data["strategy"],
        now=data["now"],
    )


def mark(
    engine: Any,
    data: dict[str, Any],
    equity: D,
    *,
    day: int = 0,
    cashflow: D = D(0),
    opening_verified: bool = True,
):
    now = data["now"] + timedelta(days=day, seconds=1)
    with Session(engine, expire_on_commit=False) as session:
        snapshot = m.AccountSnapshot(
            account_ref=data["order"].account_ref,
            source="TEST_ONLY",
            mode="PAPER_SIMULATION",
            currency="USD",
            balance=equity,
            equity=equity,
            free_margin=equity,
            observed_at=now,
            available_at=now,
        )
        session.add(snapshot)
        session.commit()
    updated = {**data, "now": now}
    updated["order"] = data["order"].model_copy(
        update={"command_id": uuid4(), "created_at": now, "expires_at": now + timedelta(seconds=30)}
    )
    updated["account"] = data["account"].model_copy(
        update={
            "snapshot_id": snapshot.id,
            "equity": equity,
            "free_margin": equity,
            "observed_at": now,
            "cumulative_cashflow": cashflow,
            "opening_day": now.date(),
            "opening_verified": opening_verified,
        }
    )
    if day:
        updated["account"] = updated["account"].model_copy(
            update={"opening_equity": equity, "opening_cashflow": cashflow}
        )
    return updated


@pytest.mark.integration
def test_approval_reservation_and_duplicates_survive_manager_restart(risk_environment: Any) -> None:
    engine, _, data = risk_environment
    result = assess(engine, data)
    assert result.approved and result.execution_eligible is False
    repeated = assess(engine, data)
    assert not repeated.approved and "DUPLICATE_ORDER" in repeated.reason_codes
    different = {**data, "order": data["order"].model_copy(update={"command_id": uuid4()})}
    assert not assess(engine, different).approved
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(m.RiskReservation)) == 1
        assert session.scalar(select(func.count()).select_from(m.TradeRequest)) == 0


@pytest.mark.integration
def test_daily_latch_survives_recovery_restart_and_missing_rollover_proof(
    risk_environment: Any,
) -> None:
    engine, _, data = risk_environment
    breached = mark(engine, data, D(9700))
    assert "DAILY_LOSS_LIMIT" in assess(engine, breached).reason_codes
    recovered = mark(engine, breached, D(10000))
    assert "DAILY_LOSS_LIMIT" in assess(engine, recovered).reason_codes
    rollover = mark(engine, recovered, D(10000), day=1, opening_verified=False)
    assert "DAY_OPENING_EVIDENCE_REQUIRED" in assess(engine, rollover).reason_codes
    with Session(engine) as session:
        state = session.scalar(select(m.RiskAccountState))
        assert state.daily_latched and state.day_utc == data["now"].date()


@pytest.mark.integration
def test_drawdown_latch_is_not_cleared_by_new_daily_baseline(risk_environment: Any) -> None:
    engine, _, data = risk_environment
    breached = mark(engine, data, D(8500))
    assert "DRAWDOWN_LIMIT" in assess(engine, breached).reason_codes
    tomorrow = mark(engine, breached, D(10000), day=1)
    assert "DRAWDOWN_LIMIT" in assess(engine, tomorrow).reason_codes
    with Session(engine) as session:
        state = session.scalar(select(m.RiskAccountState))
        assert state.drawdown_latched and not state.daily_latched


@pytest.mark.integration
def test_stop_is_independent_of_model_evidence_and_idempotent(risk_environment: Any) -> None:
    engine, _, data = risk_environment
    first = engage_stop(engine, reason="TEST_ONLY emergency", now=data["now"])
    assert engage_stop(engine, reason="TEST_ONLY repeated", now=data["now"]) == first
    data["strategy"] = None
    result = assess(engine, data)
    assert not result.approved and "EMERGENCY_STOP_ACTIVE" in result.reason_codes


@pytest.mark.integration
def test_concurrent_requests_cannot_spend_same_exposure_capacity(risk_environment: Any) -> None:
    engine, _, data = risk_environment
    with Session(engine) as session:
        original = session.get(m.Signal, data["order"].signal_id)
        other = m.Signal(
            strategy_version_id=original.strategy_version_id,
            model_version_id=original.model_version_id,
            market_data_reference_id=original.market_data_reference_id,
            origin_mode=original.origin_mode,
            input_available_at=original.input_available_at,
            symbol=original.symbol,
            direction=original.direction,
            decision_at=original.decision_at,
            entry_price=original.entry_price,
            stop_loss=original.stop_loss,
            take_profit=original.take_profit,
            explanation="TEST_ONLY",
            reason_codes=["TEST_ONLY"],
        )
        session.add(other)
        session.flush()
        identifier = other.id
        session.commit()
    second = {
        **data,
        "order": data["order"].model_copy(update={"command_id": uuid4(), "signal_id": identifier}),
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda values: assess(engine, values), [data, second]))
    assert sum(result.approved for result in results) == 1


@pytest.mark.integration
def test_failure_cannot_return_or_persist_approval(
    risk_environment: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import services.risk_engine.service as service

    engine, _, data = risk_environment

    def fail(**kwargs: object):
        raise RuntimeError("TEST_ONLY persistence failure")

    monkeypatch.setattr(service, "SystemEvent", fail)
    with pytest.raises(RiskStateUnavailable):
        assess(engine, data)
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(m.RiskAssessment)) == 0
        assert session.scalar(select(func.count()).select_from(m.RiskReservation)) == 0
        assert session.scalar(select(func.count()).select_from(m.RiskAccountState)) == 0


@pytest.mark.integration
def test_changed_signal_or_account_evidence_is_rejected(risk_environment: Any) -> None:
    engine, _, data = risk_environment
    changed = {**data, "order": data["order"].model_copy(update={"take_profit": D("1.104")})}
    assert "SIGNAL_BINDING_MISMATCH" in assess(engine, changed).reason_codes
    changed = {
        **data,
        "order": data["order"].model_copy(update={"command_id": uuid4()}),
        "account": data["account"].model_copy(update={"equity": D(11000)}),
    }
    assert "ACCOUNT_SNAPSHOT_MISMATCH" in assess(engine, changed).reason_codes


@pytest.mark.integration
def test_future_signal_cannot_be_approved(risk_environment: Any) -> None:
    engine, _, data = risk_environment
    with Session(engine) as session:
        signal = session.get(m.Signal, data["order"].signal_id)
        signal.input_available_at = data["now"] + timedelta(seconds=1)
        session.commit()
    assert "SIGNAL_UNAVAILABLE_OR_STALE" in assess(engine, data).reason_codes


@pytest.mark.integration
def test_status_api_is_read_only_and_reflects_durable_stop(risk_environment: Any) -> None:
    from fastapi.testclient import TestClient

    from apps.api.config import Settings
    from apps.api.main import create_app

    engine, url, data = risk_environment
    engage_stop(engine, reason="TEST_ONLY status check", now=data["now"])
    with TestClient(create_app(Settings(_env_file=None, database_url=url), engine)) as client:
        response = client.get("/api/risk/status")
        assert response.status_code == 200 and response.json()["emergency_stop_engaged"] is True
        assert response.json()["execution_eligible"] is False
        assert client.post("/api/risk/resume", json={}).status_code == 404
        assert client.post("/api/risk/approve", json={}).status_code == 404


@pytest.mark.integration
def test_emergency_cli_persists_stop(risk_environment: Any) -> None:
    import os
    import subprocess

    engine, url, _ = risk_environment
    result = subprocess.run(
        [
            PYTHON,
            "scripts/risk_control.py",
            "engage",
            "--reason",
            "TEST_ONLY CLI emergency",
        ],
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0 and "Emergency stop engaged" in result.stdout
    with Session(engine) as session:
        assert session.get(m.SafetyControl, 1).engaged is True


@pytest.mark.integration
def test_waiting_for_lock_does_not_freeze_quote_freshness(
    risk_environment: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import services.risk_engine.service as service

    engine, _, data = risk_environment
    readings = iter([0, 3, 3, 3, 3])
    monkeypatch.setattr(service, "monotonic", lambda: next(readings, 3))
    result = assess(engine, data)
    assert not result.approved and "QUOTE_STALE_OR_UNAVAILABLE" in result.reason_codes
