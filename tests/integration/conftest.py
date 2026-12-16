import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from apps.api import models as m
from services.market_data import store
from services.market_data.schemas import Manifest
from tests.interpreter import ALEMBIC
from tests.market_helpers import NOW


@pytest.fixture
def database() -> Iterator[tuple[Engine, str]]:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required for real PostgreSQL verification")
    parsed = make_url(url)
    assert parsed.database == "legibel_test" and parsed.username == "legibel_test"
    subprocess.run(
        [*ALEMBIC, "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": url},
        check=True,
    )
    engine = create_engine(url)
    try:
        yield engine, url
    finally:
        engine.dispose()


@pytest.fixture
def importer(database: tuple[Engine, str], tmp_path: Path):
    engine, url = database
    imported: set[int] = set()

    def load(raw: bytes, metadata: Manifest):
        result = store.import_dataset(engine, raw=raw, manifest=metadata, archive=tmp_path, now=NOW)
        imported.add(result.dataset_id)
        return result

    yield engine, url, tmp_path, load
    with Session(engine) as session:
        references = list(
            session.scalars(
                select(m.HistoricalDataset.market_data_reference_id).where(
                    m.HistoricalDataset.id.in_(imported)
                )
            )
        )
        session.execute(
            delete(m.HistoricalCandle).where(m.HistoricalCandle.dataset_id.in_(imported))
        )
        session.execute(delete(m.HistoricalTick).where(m.HistoricalTick.dataset_id.in_(imported)))
        session.execute(delete(m.HistoricalDataset).where(m.HistoricalDataset.id.in_(imported)))
        for dataset_id in imported:
            session.execute(
                delete(m.AuditRecord).where(m.AuditRecord.target == f"dataset:{dataset_id}")
            )
            session.execute(
                delete(m.SystemEvent).where(
                    m.SystemEvent.message.like(f"Historical dataset {dataset_id}:%")
                )
            )
        session.execute(
            delete(m.MarketDataReference).where(
                m.MarketDataReference.id.in_([r for r in references if r is not None])
            )
        )
        session.commit()
