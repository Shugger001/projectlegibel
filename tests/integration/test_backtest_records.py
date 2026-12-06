from dataclasses import asdict
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from apps.api import models as m
from apps.api.config import Settings
from apps.api.main import create_app
from services.backtesting.experiments import ExperimentCase
from services.backtesting.storage import check_holdout, holdout_key, persist_case
from services.backtesting.validation import Window
from services.trading_engine.research import register_baseline
from tests.strategy_helpers import configuration, context
from tests.unit.test_backtest_simulation import ECONOMICS, run

pytestmark = pytest.mark.integration


def test_records_are_idempotent_readable_and_holdout_config_is_frozen(database):
    engine, url = database
    with Session(engine) as session:
        before_strategies = set(session.scalars(select(m.StrategyVersion.id)))
        before_runs = set(session.scalars(select(m.BacktestRun.id)))
    strategy = register_baseline(engine, configuration())
    try:
        data = context(count=50)
        window = Window(data.candles[0].opened_at, data.decision_at)
        case = ExperimentCase("TEST", "TEST", window, Decimal(1), run())
        key = holdout_key("a" * 64, window)
        inputs = {
            "configuration_sha256": "b" * 64,
            "economics": asdict(ECONOMICS),
            "slippage": Decimal(".00001"),
        }
        with Session(engine) as session:
            check_holdout(session, key=key, configuration_sha256="b" * 64)
            identifier = persist_case(
                session,
                strategy_id=strategy,
                dataset_identity="a" * 64,
                case=case,
                artifact_sha256="c" * 64,
                inputs=inputs,
                holdout=key,
            )
            session.commit()
        with Session(engine) as session:
            assert (
                persist_case(
                    session,
                    strategy_id=strategy,
                    dataset_identity="a" * 64,
                    case=case,
                    artifact_sha256="c" * 64,
                    inputs=inputs,
                    holdout=key,
                )
                == identifier
            )
            check_holdout(session, key=key, configuration_sha256="b" * 64)
            session.commit()
        with Session(engine) as session:
            with pytest.raises(ValueError, match="different frozen configuration"):
                check_holdout(session, key=key, configuration_sha256="d" * 64)
        with Session(engine) as session:
            with pytest.raises(ValueError, match="different frozen configuration"):
                check_holdout(
                    session, key=key, configuration_sha256="b" * 64, implementation_sha256="e" * 64
                )
        with TestClient(create_app(Settings(_env_file=None, database_url=url), engine)) as client:
            response = client.get(f"/api/research/backtests/{identifier}/report")
            assert response.status_code == 200
            body = response.json()
            assert body["execution_eligible"] is False
            assert body["report"]["status"] == "RESEARCH_BLOCKED"
            assert body["report"]["result"]["performance"] is None
            assert client.get("/api/research/backtests/2147483647/report").status_code == 404
    finally:
        with Session(engine) as session:
            new_runs = set(session.scalars(select(m.BacktestRun.id))) - before_runs
            for identifier in new_runs:
                session.execute(
                    delete(m.AuditRecord).where(m.AuditRecord.target == f"backtest:{identifier}")
                )
            session.execute(delete(m.BacktestRun).where(m.BacktestRun.id.in_(new_runs)))
            if strategy not in before_strategies:
                session.execute(
                    delete(m.AuditRecord).where(m.AuditRecord.target == f"strategy:{strategy}")
                )
                session.execute(delete(m.StrategyVersion).where(m.StrategyVersion.id == strategy))
            session.commit()
