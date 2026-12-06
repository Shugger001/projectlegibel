from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from apps.api import models as m
from apps.api.config import Settings
from apps.api.main import create_app
from services.trading_engine import research
from tests.market_helpers import START, csv_bytes
from tests.strategy_helpers import configuration, context


@pytest.fixture
def strategy_environment(importer: Any):
    engine, url, archive, load = importer
    with Session(engine) as session:
        before = set(session.scalars(select(m.StrategyVersion.id)))
    yield importer
    with Session(engine) as session:
        strategies = set(session.scalars(select(m.StrategyVersion.id))) - before
        runs = list(
            session.scalars(
                select(m.StrategyReplay.id).where(
                    m.StrategyReplay.strategy_version_id.in_(strategies)
                )
            )
        )
        signals = list(
            session.scalars(select(m.Signal.id).where(m.Signal.strategy_version_id.in_(strategies)))
        )
        refs = list(
            session.scalars(
                select(m.Signal.market_data_reference_id).where(m.Signal.id.in_(signals))
            )
        )
        session.execute(
            delete(m.StrategyEvaluation).where(m.StrategyEvaluation.replay_id.in_(runs))
        )
        session.execute(delete(m.StrategyReplay).where(m.StrategyReplay.id.in_(runs)))
        session.execute(delete(m.Signal).where(m.Signal.id.in_(signals)))
        session.execute(delete(m.MarketDataReference).where(m.MarketDataReference.id.in_(refs)))
        session.execute(delete(m.StrategyVersion).where(m.StrategyVersion.id.in_(strategies)))
        for run in runs:
            session.execute(delete(m.AuditRecord).where(m.AuditRecord.target == f"replay:{run}"))
            session.execute(
                delete(m.SystemEvent).where(m.SystemEvent.message.like(f"Research replay {run}:%"))
            )
        for strategy in strategies:
            session.execute(
                delete(m.AuditRecord).where(m.AuditRecord.target == f"strategy:{strategy}")
            )
        session.commit()


def dataset(load: Any, delay: bool = False, change_future: bool = False):
    ctx = context()
    rows = []
    for index, candle in enumerate(ctx.candles):
        row = {
            "opened_at": candle.opened_at.isoformat(),
            "available_at": candle.available_at.isoformat(),
            "completed": "true",
        }
        for basis in ("bid", "ask"):
            for field in ("open", "high", "low", "close"):
                value = getattr(getattr(candle, basis), field)
                if change_future and index >= 25:
                    value += __import__("decimal").Decimal("0.001")
                row[f"{basis}_{field}"] = str(value)
        if delay and index == 21:
            row["available_at"] = (START + timedelta(minutes=27)).isoformat()
        rows.append(row)
    return load(csv_bytes(rows), ctx.manifest)


@pytest.mark.integration
def test_replay_persists_research_candidates_without_orders(strategy_environment: Any) -> None:
    engine, url, archive, load = strategy_environment
    imported = dataset(load)
    result = research.replay(
        engine,
        archive,
        dataset_id=imported.dataset_id,
        config=configuration(),
        start=START + timedelta(minutes=1),
        end=START + timedelta(minutes=30),
    )
    assert (
        result["evaluated_count"] == 30
        and result["candidate_count"] == 9
        and result["ineligible_count"] == 21
    )
    assert (
        result["execution_eligible"] is False
        and result["win_rate"] is None
        and result["net_expectancy"] is None
    )
    repeat = research.replay(
        engine,
        archive,
        dataset_id=imported.dataset_id,
        config=configuration(),
        start=START + timedelta(minutes=1),
        end=START + timedelta(minutes=30),
    )
    assert repeat["duplicate"] is True and repeat["run_id"] == result["run_id"]
    with Session(engine) as session:
        signals = list(session.scalars(select(m.Signal)))
        assert len(signals) == 9 and all(
            s.origin_mode == "BACKTEST" and s.input_available_at <= s.decision_at for s in signals
        )
        assert session.scalar(select(m.StrategyVersion.validation_status)) == "DRAFT"
        assert session.scalar(select(func.count()).select_from(m.StrategyEvaluation)) == 30
        for table in (
            m.TradeRequest,
            m.RiskAssessment,
            m.ExecutionReport,
            m.BacktestRun,
            m.PerformanceMetric,
        ):
            assert session.scalar(select(func.count()).select_from(table)) == 0
        for signal in signals:
            ref = session.get(m.MarketDataReference, signal.market_data_reference_id)
            assert ref.available_at <= signal.decision_at and ref.observed_at <= ref.available_at
    with TestClient(
        create_app(Settings(_env_file=None, database_url=url), engine, archive)
    ) as client:
        report = client.get(f"/api/research/replays/{result['run_id']}/report")
        assert report.status_code == 200 and report.json()["report"]["profit_factor"] is None
        assert (
            client.get("/api/views/laboratory").json()["collections"]["replays"]["records"][0][
                "status"
            ]
            == "TECHNICAL_REPLAY_ONLY"
        )
        assert client.post("/api/research/activate", json={}).status_code == 404


@pytest.mark.integration
def test_future_changes_cannot_change_earlier_decisions(strategy_environment: Any) -> None:
    engine, _, archive, load = strategy_environment
    runs = []
    for changed in (False, True):
        imported = dataset(load, change_future=changed)
        runs.append(
            research.replay(
                engine,
                archive,
                dataset_id=imported.dataset_id,
                config=configuration(),
                start=START + timedelta(minutes=1),
                end=START + timedelta(minutes=30),
            )["run_id"]
        )
    with Session(engine) as session:
        decisions = []
        for run in runs:
            rows = session.scalars(
                select(m.StrategyEvaluation)
                .where(
                    m.StrategyEvaluation.replay_id == run,
                    m.StrategyEvaluation.decision_at <= START + timedelta(minutes=25),
                )
                .order_by(m.StrategyEvaluation.decision_at)
            )
            decisions.append(
                [
                    (r.decision_at, r.outcome, r.reason_codes, r.indicators, r.input_sequences)
                    for r in rows
                ]
            )
        assert decisions[0] == decisions[1]


@pytest.mark.integration
def test_delayed_candle_is_unusable_until_available(strategy_environment: Any) -> None:
    engine, _, archive, load = strategy_environment
    imported = dataset(load, delay=True)
    result = research.replay(
        engine,
        archive,
        dataset_id=imported.dataset_id,
        config=configuration(),
        start=START + timedelta(minutes=1),
        end=START + timedelta(minutes=30),
    )
    with Session(engine) as session:
        early = list(
            session.scalars(
                select(m.StrategyEvaluation).where(
                    m.StrategyEvaluation.replay_id == result["run_id"],
                    m.StrategyEvaluation.decision_at < START + timedelta(minutes=27),
                )
            )
        )
        assert all(r.outcome != "CANDIDATE" for r in early)
        assert all(22 not in r.input_sequences for r in early)


@pytest.mark.integration
def test_missing_data_bad_bounds_and_decision_cap_block(strategy_environment: Any) -> None:
    engine, _, archive, load = strategy_environment
    with pytest.raises(research.ResearchBlocked, match="DATASET_NOT_FOUND"):
        research.replay(
            engine,
            archive,
            dataset_id=999999999,
            config=configuration(),
            start=START,
            end=START + timedelta(minutes=30),
        )
    imported = dataset(load)
    with pytest.raises(research.ResearchBlocked, match="DECISION_LIMIT"):
        research.replay(
            engine,
            archive,
            dataset_id=imported.dataset_id,
            config=configuration(),
            start=START,
            end=START + timedelta(minutes=30),
            max_decisions=2,
        )
    with pytest.raises(research.ResearchBlocked, match="INVALID_REPLAY_BOUNDS"):
        research.replay(
            engine,
            archive,
            dataset_id=imported.dataset_id,
            config=configuration(),
            start=START.replace(tzinfo=None),
            end=START + timedelta(minutes=30),
        )


@pytest.mark.integration
def test_failed_replay_rolls_back_all_research_evidence(
    strategy_environment: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, _, archive, load = strategy_environment
    imported = dataset(load)

    def fail(**kwargs: object):
        raise RuntimeError("TEST_ONLY replay failure")

    monkeypatch.setattr(research, "SystemEvent", fail)
    with pytest.raises(RuntimeError):
        research.replay(
            engine,
            archive,
            dataset_id=imported.dataset_id,
            config=configuration(),
            start=START + timedelta(minutes=1),
            end=START + timedelta(minutes=30),
        )
    with Session(engine) as session:
        for table in (m.StrategyVersion, m.StrategyReplay, m.StrategyEvaluation, m.Signal):
            assert session.scalar(select(func.count()).select_from(table)) == 0


@pytest.mark.integration
def test_draft_registration_is_idempotent_and_never_activates(strategy_environment: Any) -> None:
    engine, _, _, _ = strategy_environment
    first = research.register_baseline(engine, configuration())
    second = research.register_baseline(engine, configuration())
    assert first == second
    with Session(engine) as session:
        registered = session.get(m.StrategyVersion, first)
        assert registered.validation_status == "DRAFT"
        assert registered.configuration["execution_eligible"] is False
