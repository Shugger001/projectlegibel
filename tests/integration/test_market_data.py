from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api import models as m
from apps.api.config import Settings
from apps.api.main import create_app
from services.market_data import store
from services.market_data.repository import PostgresHistoricalReader
from tests.market_helpers import NOW, START, candles, csv_bytes, manifest, ticks


@pytest.mark.integration
def test_accepted_import_is_idempotent_and_point_in_time(importer: Any) -> None:
    engine, url, archive, load = importer
    rows = candles()
    rows[1]["available_at"] = (START + timedelta(minutes=5)).isoformat()
    raw = csv_bytes(rows)
    result = load(raw, manifest())
    assert result.report.status == "ACCEPTED"
    repeat = load(raw, manifest())
    assert repeat.duplicate and repeat.dataset_id == result.dataset_id
    with Session(engine) as session:
        dataset = session.get(m.HistoricalDataset, result.dataset_id)
        assert dataset is not None and store.verify_artifacts(dataset, archive)
        assert (
            session.scalar(
                select(func.count())
                .select_from(m.HistoricalCandle)
                .where(m.HistoricalCandle.dataset_id == result.dataset_id)
            )
            == 3
        )
        reader = PostgresHistoricalReader(session, archive)
        assert reader.read(result.dataset_id, decision_at=START) == []
        early = reader.read(result.dataset_id, decision_at=START + timedelta(minutes=3))
        assert [r.sequence for r in early] == [1, 3]  # delayed candle 2 remains unavailable
        assert len(reader.read(result.dataset_id, decision_at=NOW)) == 3
        assert (
            reader.read(result.dataset_id, decision_at=NOW, after_sequence=1, limit=1)[0].sequence
            == 2
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(m.AuditRecord)
                .where(m.AuditRecord.target == f"dataset:{result.dataset_id}")
            )
            == 1
        )
    with TestClient(
        create_app(Settings(_env_file=None, database_url=url), engine, archive)
    ) as client:
        response = client.get(
            f"/api/market-data/datasets/{result.dataset_id}/observations",
            params={"decision_at": (START + timedelta(minutes=3)).isoformat()},
        )
        assert response.status_code == 200
        assert [r["sequence"] for r in response.json()["records"]] == [1, 3]
        assert response.json()["live_eligible"] is False
        assert response.json()["records"][0]["observation"]["bid"]["open"] == "1.1000000000"
        report = client.get(f"/api/market-data/datasets/{result.dataset_id}/report").json()
        assert report["artifacts_intact"] is True
        assert report["report"]["execution_price_coverage"] == "BID_ASK"
        view = client.get("/api/views/market").json()
        assert any(
            row["id"] == result.dataset_id for row in view["collections"]["datasets"]["records"]
        )
        assert client.post("/api/market-data/import", json={}).status_code == 404
        assert (
            client.get(
                f"/api/market-data/datasets/{result.dataset_id}/observations",
                params={"decision_at": "2026-11-02T12:00:00"},
            ).status_code
            == 422
        )


@pytest.mark.integration
def test_rejected_import_has_no_usable_prices(importer: Any) -> None:
    engine, url, archive, load = importer
    rows = candles()
    rows.pop(1)
    result = load(csv_bytes(rows), manifest())
    assert result.report.status == "REJECTED"
    with Session(engine) as session:
        dataset = session.get(m.HistoricalDataset, result.dataset_id)
        assert dataset.market_data_reference_id is None
        assert (
            session.scalar(
                select(func.count())
                .select_from(m.HistoricalCandle)
                .where(m.HistoricalCandle.dataset_id == result.dataset_id)
            )
            == 0
        )
        with pytest.raises(ValueError, match="quarantined"):
            PostgresHistoricalReader(session, archive).read(result.dataset_id, decision_at=NOW)
    with TestClient(
        create_app(Settings(_env_file=None, database_url=url), engine, archive)
    ) as client:
        assert (
            client.get(
                f"/api/market-data/datasets/{result.dataset_id}/observations",
                params={"decision_at": NOW.isoformat()},
            ).status_code
            == 409
        )
        assert (
            client.get(f"/api/market-data/datasets/{result.dataset_id}/report").json()["report"][
                "status"
            ]
            == "REJECTED"
        )


@pytest.mark.integration
def test_integrity_failures_block_research_reads(importer: Any) -> None:
    engine, _, archive, load = importer
    result = load(csv_bytes(candles()), manifest())
    with Session(engine) as session:
        dataset = session.get(m.HistoricalDataset, result.dataset_id)
        (archive / (dataset.artifact_sha256 + ".csv")).write_bytes(b"TEST_ONLY corrupted source")
        assert store.verify_artifacts(dataset, archive) is False
        with pytest.raises(ValueError, match="corrupted"):
            PostgresHistoricalReader(session, archive).read(result.dataset_id, decision_at=NOW)
        with pytest.raises(ValueError, match="integrity"):
            load(csv_bytes(candles()), manifest())


@pytest.mark.integration
def test_tick_import_does_not_become_a_live_feed(importer: Any) -> None:
    engine, _, archive, load = importer
    result = load(
        csv_bytes(ticks()),
        manifest(kind="TICKS", timeframe=None, period_end=START + timedelta(minutes=1)),
    )
    assert result.report.status == "ACCEPTED" and result.report.live_eligible is False
    with Session(engine) as session:
        data = PostgresHistoricalReader(session, archive).read(
            result.dataset_id, decision_at=START + timedelta(seconds=30)
        )
        assert len(data) == 2 and data[0].observation.bid > 0


@pytest.mark.integration
def test_identical_concurrent_imports_have_one_commit(importer: Any) -> None:
    engine, _, _, load = importer
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(load, csv_bytes(candles()), manifest()) for _ in range(2)]
        results = [f.result() for f in futures]
    assert results[0].dataset_id == results[1].dataset_id
    assert sum(not result.duplicate for result in results) == 1


@pytest.mark.integration
def test_failure_rolls_back_observations_audit_and_reference(
    importer: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, _, _, load = importer
    with Session(engine) as session:
        before = {
            table: session.scalar(select(func.count()).select_from(table))
            for table in [
                m.HistoricalDataset,
                m.HistoricalCandle,
                m.MarketDataReference,
                m.AuditRecord,
            ]
        }

    def fail(**kwargs: object):
        raise RuntimeError("TEST_ONLY injected audit-path failure")

    monkeypatch.setattr(store, "SystemEvent", fail)
    with pytest.raises(RuntimeError):
        load(csv_bytes(candles()), manifest())
    with Session(engine) as session:
        for table, count in before.items():
            assert session.scalar(select(func.count()).select_from(table)) == count
