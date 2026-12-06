import json
import logging
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from apps.api.config import Settings
from apps.api.logging import SafeJsonFormatter
from apps.api.main import create_app


def settings(**kwargs: object) -> Settings:
    return Settings(_env_file=None, database_url="postgresql+psycopg://localhost/test", **kwargs)


@pytest.mark.parametrize(
    "field,value",
    [
        ("trading_mode", "LIVE_ENABLED"),
        ("trading_mode", "bogus"),
        ("max_risk_per_trade_percent", 0),
        ("max_risk_per_trade_percent", 1.1),
        ("daily_loss_limit_percent", 3.1),
        ("daily_loss_limit_percent", "NaN"),
        ("api_host", "0.0.0.0"),
        ("max_drawdown_percent", 101),
    ],
)
def test_unsafe_configuration_rejected(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        settings(**{field: value})


def test_missing_database_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize("url", ["sqlite:///local.db", "not a url"])
def test_only_postgres(url: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=url)


def test_database_failure_is_safe() -> None:
    engine = MagicMock()
    engine.connect.side_effect = RuntimeError("postgresql://password-do-not-log")
    with TestClient(create_app(settings(), engine)) as client:
        assert client.get("/health/live").json() == {"status": "alive"}
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json()["trading_eligible"] is False
        assert "password-do-not-log" not in response.text
        assert client.post("/orders", json={}).status_code == 404
    engine.dispose.assert_called_once()


def test_log_drops_arbitrary_secret_messages() -> None:
    record = logging.LogRecord("test", logging.ERROR, "", 0, "password-secret", (), None)
    formatted = SafeJsonFormatter().format(record)
    assert "password-secret" not in formatted
    assert json.loads(formatted)["event"] == "application_event"


def test_dashboard_failure_does_not_look_like_empty_data() -> None:
    engine = MagicMock()
    engine.connect.side_effect = RuntimeError("secret-db-error")
    with TestClient(create_app(settings(), engine)) as client:
        for path in ["/api/views/overview", "/api/records/accounts"]:
            response = client.get(path)
            assert response.status_code == 503
            assert "secret-db-error" not in response.text
            assert "records" not in response.json()
        config = client.get("/api/views/settings")
        assert config.status_code == 503


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_nonfinite_financial_values_cannot_be_reported(value: str) -> None:
    from decimal import Decimal

    from apps.api.dashboard import serialize

    with pytest.raises(ValueError):
        serialize(Decimal(value))
