from decimal import Decimal
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="forbid")
    app_env: Literal["development", "testing", "production"] = "development"
    database_url: SecretStr
    trading_mode: Literal["BACKTEST", "PAPER_SIMULATION", "DEMO", "LIVE_LOCKED"] = "LIVE_LOCKED"
    max_risk_per_trade_percent: Decimal = Field(default=Decimal("1.0"), gt=0, le=1)
    daily_loss_limit_percent: Decimal = Field(default=Decimal("3.0"), gt=0, le=3)
    max_drawdown_percent: Decimal = Field(default=Decimal("10"), gt=0, le=100)
    api_host: Literal["127.0.0.1"] = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1024, le=65535)
    alpaca_api_key: SecretStr | None = None
    alpaca_secret_key: SecretStr | None = None
    alpaca_paper_trade: bool = True

    @field_validator("database_url")
    @classmethod
    def postgres_only(cls, value: SecretStr) -> SecretStr:
        try:
            url = make_url(value.get_secret_value())
            valid = url.drivername == "postgresql+psycopg" and bool(url.database)
        except Exception:
            valid = False
        if not valid:
            raise ValueError("A PostgreSQL psycopg database URL is required")
        return value
