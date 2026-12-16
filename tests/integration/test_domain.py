from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from apps.api import models as m
from apps.api.config import Settings
from apps.api.dashboard import RESOURCES, VIEWS
from apps.api.main import create_app


def client_for(engine: Engine, url: str) -> TestClient:
    return TestClient(
        create_app(Settings(_env_file=None, database_url=url, app_env="testing"), engine)
    )


@pytest.mark.integration
def test_every_view_reads_empty_database_and_never_enables_trading(
    database: tuple[Engine, str],
) -> None:
    engine, url = database
    with client_for(engine, url) as client:
        for view in VIEWS:
            response = client.get(f"/api/views/{view}")
            assert response.status_code == 200
            data = response.json()
            assert data["trading_eligible"] is False
            assert set(data["collections"]) == set(VIEWS[view])
            assert all(v["records"] == [] for v in data["collections"].values())
            assert "database_url" not in data["configuration"]
            assert "alpaca_api_key" not in data["configuration"]
            assert "alpaca_secret_key" not in data["configuration"]
            assert data["configuration"]["openbb"].startswith("Optional research import")
            assert data["configuration"]["alpaca_keys"].startswith("not configured")
        assert client.get("/api/records/unknown").status_code == 404
        assert client.get("/api/views/unknown").status_code == 404
        for query in ["limit=0", "limit=101", "before=0", "before=abc"]:
            assert client.get(f"/api/records/accounts?{query}").status_code == 422
        for path in [
            "/api/views/settings",
            "/api/records/orders",
            "/api/live/enable",
            "/api/kill-switch",
        ]:
            assert client.post(path, json={"mode": "LIVE_ENABLED"}).status_code in {404, 405}


@pytest.mark.integration
def test_persisted_domain_roundtrip_and_integrity(database: tuple[Engine, str]) -> None:
    engine, url = database
    now = datetime.now(UTC)
    token = uuid4().hex
    rows: list[m.Base] = []

    def save(session: Session, row: m.Base) -> None:
        session.add(row)
        session.flush()
        rows.append(row)

    try:
        with Session(engine, expire_on_commit=False) as session:
            account = m.AccountSnapshot(
                account_ref="TEST_ONLY_PRIVATE_" + token,
                source="TEST_ONLY",
                mode="PAPER_SIMULATION",
                currency="USD",
                balance=Decimal("123.1234567890"),
                equity=Decimal("120.1234567890"),
                free_margin=Decimal("100"),
                observed_at=now,
                available_at=now,
            )
            save(session, account)
            instrument = m.InstrumentSpec(
                symbol="TEST_ONLY",
                base_currency="EUR",
                quote_currency="USD",
                account_currency="USD",
                source="TEST_ONLY",
                observed_at=now,
                tick_size=Decimal("0.00001"),
                tick_value=Decimal("1"),
                contract_size=Decimal("100000"),
                volume_min=Decimal("0.01"),
                volume_max=Decimal("100"),
                volume_step=Decimal("0.01"),
            )
            save(session, instrument)
            market = m.MarketDataReference(
                symbol="TEST_ONLY",
                source="TEST_ONLY",
                artifact_sha256="a" * 64,
                timeframe="M1",
                price_basis="ASK",
                historical=True,
                completed=True,
                observed_at=now,
                available_at=now,
            )
            save(session, market)
            strategy = m.StrategyVersion(
                strategy_id=token,
                version="test",
                hypothesis="TEST_ONLY: no trading hypothesis",
                configuration={},
                validation_status="DRAFT",
            )
            save(session, strategy)
            model = m.ModelVersion(
                model_id=token,
                version="test",
                strategy_version_id=strategy.id,
                artifact_sha256="b" * 64,
                prediction_target="TEST_ONLY",
                validation_status="DRAFT",
            )
            save(session, model)
            signal = m.Signal(
                strategy_version_id=strategy.id,
                model_version_id=model.id,
                market_data_reference_id=market.id,
                symbol="TEST_ONLY",
                direction="BUY",
                decision_at=now,
                entry_price=Decimal("1.1"),
                stop_loss=Decimal("1.0"),
                take_profit=Decimal("1.2"),
                explanation="TEST_ONLY",
                reason_codes=["TEST_ONLY"],
            )
            save(session, signal)
            news = m.NewsEvent(
                source="TEST_ONLY",
                source_event_id=token,
                revision=1,
                title="TEST_ONLY synthetic event",
                currency="USD",
                scheduled_at=now,
                original_source_time=now.isoformat(),
                source_timezone="UTC",
                impact="HIGH",
                forecast=None,
                previous=None,
                actual=None,
                release_status="UNVERIFIED",
                retrieved_at=now,
                valid_until=now + timedelta(minutes=10),
                validation_status="UNVERIFIED",
            )
            save(session, news)
            risk = m.RiskAssessment(
                signal_id=signal.id,
                account_snapshot_id=account.id,
                configuration_version="TEST_ONLY",
                approved=False,
                reason_codes=["TEST_ONLY"],
                explanation="Rejected test fixture",
                intended_loss=None,
                approved_volume=None,
                expires_at=now,
            )
            save(session, risk)
            # A stored request is historical evidence, never an executable command.
            order = m.TradeRequest(
                command_id=str(uuid4()),
                risk_assessment_id=risk.id,
                mode="PAPER_SIMULATION",
                symbol="TEST_ONLY",
                state="RISK_REJECTED",
                requested_at=now,
            )
            save(session, order)
            save(
                session,
                m.OrderTransition(
                    trade_request_id=order.id,
                    from_state="RISK_CHECK_PENDING",
                    to_state="RISK_REJECTED",
                    reason="TEST_ONLY",
                    observed_at=now,
                ),
            )
            save(
                session,
                m.ExecutionReport(
                    trade_request_id=order.id,
                    broker_order_id=None,
                    broker_deal_id=None,
                    state="ORDER_REJECTED",
                    broker_return_code="TEST_ONLY",
                    fill_price=None,
                    filled_volume=None,
                    fees=None,
                    response_at=now,
                    execution_at=None,
                ),
            )
            save(
                session,
                m.PositionSnapshot(
                    account_snapshot_id=account.id,
                    broker_position_id=token,
                    symbol="TEST_ONLY",
                    direction="BUY",
                    volume=Decimal("0.01"),
                    stop_loss=Decimal("1"),
                    unrealized_pnl=Decimal("-0.10"),
                    observed_at=now,
                ),
            )
            save(
                session,
                m.ClosedTrade(
                    trade_request_id=order.id,
                    broker_position_id=token,
                    net_pnl=Decimal("-1"),
                    fees=Decimal("0.1"),
                    opened_at=now,
                    closed_at=now,
                ),
            )
            run = m.BacktestRun(
                strategy_version_id=strategy.id,
                model_version_id=model.id,
                dataset_sha256="c" * 64,
                started_at=now - timedelta(days=1),
                ended_at=now,
                evaluation_split="TEST",
                configuration={},
                cost_assumptions={"spread": "TEST_ONLY"},
                status="TEST_ONLY",
            )
            save(session, run)
            save(
                session,
                m.PerformanceMetric(
                    backtest_run_id=run.id,
                    name="TEST_ONLY",
                    value=None,
                    unit="USD",
                    sample_count=0,
                    segment="TEST_ONLY",
                ),
            )
            save(session, m.SystemEvent(code="TEST_ONLY", message=token))
            save(
                session,
                m.AuditRecord(
                    actor="TEST_ONLY", action="TEST_ONLY", target=token, explanation="TEST_ONLY"
                ),
            )
            save(session, m.UserSetting(user_ref=token, display_timezone="Africa/Accra"))
            session.commit()
        with client_for(engine, url) as client:
            for name in RESOURCES:
                response = client.get(f"/api/records/{name}")
                assert response.status_code == 200, name
                assert len(response.json()["records"]) == (
                    0
                    if name in {"datasets", "replays", "evaluations", "loss_states", "reservations"}
                    else 1
                ), name
            data = client.get("/api/views/overview").json()
            stored = data["collections"]["accounts"]["records"][0]
            assert stored["balance"] == "123.1234567890"
            assert stored["mode"] == "PAPER_SIMULATION"
            assert "account_ref" not in stored
            assert "TEST_ONLY_PRIVATE" not in str(data)
            assert data["trading_eligible"] is False
            assert client.get("/api/records/news").json()["records"][0]["actual"] is None
        # Database constraints reject duplicate commands and orphan signals.
        with Session(engine) as session:
            session.add(
                m.TradeRequest(
                    command_id=order.command_id,
                    risk_assessment_id=risk.id,
                    mode="PAPER_SIMULATION",
                    symbol="TEST_ONLY",
                    state="RISK_REJECTED",
                    requested_at=now,
                )
            )
            with pytest.raises(IntegrityError):
                session.flush()
        with Session(engine) as session:
            session.add(
                m.PositionSnapshot(
                    account_snapshot_id=account.id,
                    broker_position_id="INVALID",
                    symbol="TEST_ONLY",
                    direction="BUY",
                    volume=Decimal("-1"),
                    stop_loss=None,
                    unrealized_pnl=Decimal("0"),
                    observed_at=now,
                )
            )
            with pytest.raises(IntegrityError):
                session.flush()
        with Session(engine) as session:
            session.add(
                m.AccountSnapshot(
                    account_ref=token,
                    source="TEST_ONLY",
                    mode="DEMO",
                    currency="USD",
                    balance=Decimal("1"),
                    equity=Decimal("1"),
                    free_margin=Decimal("1"),
                    observed_at=now.replace(tzinfo=None),
                    available_at=now,
                )
            )
            with pytest.raises(StatementError):
                session.flush()
    finally:
        with Session(engine) as session:
            for row in reversed(rows):
                session.execute(
                    delete(type(row)).where(getattr(type(row), "id") == getattr(row, "id"))
                )
            session.commit()


@pytest.mark.integration
def test_cursor_pagination_does_not_repeat_rows(database: tuple[Engine, str]) -> None:
    engine, url = database
    token = uuid4().hex
    with Session(engine) as session:
        session.add_all([m.SystemEvent(code="PAGE_TEST", message=token) for _ in range(5)])
        session.commit()
    try:
        with client_for(engine, url) as client:
            ids = []
            cursor = None
            for _ in range(3):
                response = client.get(
                    "/api/records/events",
                    params={"limit": 2, **({"before": cursor} if cursor else {})},
                ).json()
                ids.extend(row["id"] for row in response["records"])
                cursor = response["next_before"]
            assert len(ids) == 5 and len(set(ids)) == 5
            assert ids == sorted(ids, reverse=True) and cursor is None
    finally:
        with Session(engine) as session:
            session.execute(delete(m.SystemEvent).where(m.SystemEvent.message == token))
            session.commit()


@pytest.mark.integration
def test_domain_migration_roundtrip_preserves_foundation(database: tuple[Engine, str]) -> None:
    import os
    import subprocess

    engine, url = database
    token = uuid4().hex
    env = {**os.environ, "DATABASE_URL": url}
    with Session(engine) as session:
        session.add(m.SystemEvent(code="MIGRATION_TEST", message=token))
        session.commit()
    try:
        subprocess.run([".venv/bin/alembic", "downgrade", "0001_foundation"], env=env, check=True)
        with client_for(engine, url) as client:
            assert client.get("/health/ready").status_code == 503
            result = client.get("/api/views/overview")
            assert result.status_code == 503
            assert "Stored data unavailable" in result.text
        subprocess.run([".venv/bin/alembic", "upgrade", "head"], env=env, check=True)
        subprocess.run([".venv/bin/alembic", "check"], env=env, check=True)
        with Session(engine) as session:
            assert session.scalar(select(m.SystemEvent.id).where(m.SystemEvent.message == token))
        with client_for(engine, url) as client:
            assert client.get("/health/ready").status_code == 200
    finally:
        subprocess.run([".venv/bin/alembic", "upgrade", "head"], env=env, check=True)
        with Session(engine) as session:
            session.execute(delete(m.SystemEvent).where(m.SystemEvent.message == token))
            session.commit()


@pytest.mark.integration
@pytest.mark.parametrize("value", [Decimal("NaN"), Decimal("Infinity"), 1.1])
def test_financial_model_refuses_nonfinite_values_and_binary_floats(
    database: tuple[Engine, str], value: object
) -> None:
    engine, _ = database
    now = datetime.now(UTC)
    with Session(engine) as session:
        session.add(
            m.AccountSnapshot(
                account_ref="TEST_ONLY",
                source="TEST_ONLY",
                mode="PAPER_SIMULATION",
                currency="USD",
                balance=value,
                equity=Decimal("1"),
                free_margin=Decimal("1"),
                observed_at=now,
                available_at=now,
            )
        )
        with pytest.raises(StatementError):
            session.flush()
