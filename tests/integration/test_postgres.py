import os
import subprocess

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from apps.api.config import Settings
from apps.api.main import create_app
from tests.interpreter import ALEMBIC


@pytest.mark.integration
def test_migration_persistence_and_readiness() -> None:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required for real PostgreSQL verification")
    # Never migrate or write to a developer/production database by mistake.
    from sqlalchemy.engine import make_url

    parsed = make_url(url)
    assert parsed.database == "legibel_test" and parsed.username == "legibel_test"
    env = {**os.environ, "DATABASE_URL": url}
    subprocess.run([*ALEMBIC, "upgrade", "head"], env=env, check=True)
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO system_events(code,message) VALUES ('TEST','integration')")
            )
        with engine.connect() as conn:
            assert (
                conn.execute(
                    text("SELECT count(*) FROM system_events WHERE code='TEST'")
                ).scalar_one()
                >= 1
            )
        config = Settings(_env_file=None, database_url=url, app_env="testing")
        with TestClient(create_app(config)) as client:
            result = client.get("/health/ready")
            assert result.status_code == 200
            assert result.json()["database"] == "connected"
            assert result.json()["trading_eligible"] is False
        subprocess.run([*ALEMBIC, "check"], env=env, check=True)
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM system_events WHERE code='TEST'"))
        engine.dispose()
