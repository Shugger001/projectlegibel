from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from apps.api.calendar import create_calendar_router
from apps.api.config import Settings
from apps.api.dashboard import create_dashboard_router
from apps.api.logging import configure_logging
from apps.api.market_data import create_market_data_router
from apps.api.research import create_research_router
from apps.api.risk import create_risk_router
from packages.shared_schemas.database import SCHEMA_REVISION
from scripts.legibel import public_status as runtime_status
from services.mt5_bridge.baseline import baseline_status
from services.mt5_bridge.inventory import inventory_status
from services.mt5_bridge.review_log import history as review_history
from services.mt5_bridge.transport import status as bridge_status


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    archive: Path | None = None,
    *,
    calendar_archive: Path | None = None,
) -> FastAPI:
    config = settings or Settings()  # type: ignore[call-arg]
    db = (
        engine
        if engine is not None
        else create_engine(
            config.database_url.get_secret_value(),
            pool_pre_ping=True,
            pool_timeout=2,
            pool_size=5,
            max_overflow=0,
            hide_parameters=True,
            connect_args={"connect_timeout": 2, "options": "-c statement_timeout=2000"},
        )
    )
    logger = configure_logging()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info("api_started")
        yield
        db.dispose()
        logger.info("api_stopped")

    app = FastAPI(title="Project Legibel", version="0.5.0", lifespan=lifespan)
    app.include_router(create_dashboard_router(db, config))
    app.include_router(create_research_router(db, config))
    app.include_router(create_risk_router(db))
    app.include_router(
        create_calendar_router(
            db, calendar_archive or Path(__file__).resolve().parents[2] / ".local/calendar"
        )
    )
    app.include_router(
        create_market_data_router(
            db, archive or Path(__file__).resolve().parents[2] / ".local/market-data"
        )
    )

    @app.get("/api/bridge/status")
    def read_bridge_status() -> dict[str, object]:
        return bridge_status(
            Path(__file__).resolve().parents[2] / ".local/bridge/telemetry.sqlite",
            datetime.now(UTC),
        )

    @app.get("/api/bridge/inventory")
    def read_inventory_status() -> dict[str, object]:
        return inventory_status(
            Path(__file__).resolve().parents[2] / ".local/bridge/inventory.sqlite",
            datetime.now(UTC),
        )

    @app.get("/api/bridge/baseline")
    def read_baseline_status() -> dict[str, object]:
        folder = Path(__file__).resolve().parents[2] / ".local/bridge"
        return baseline_status(
            folder / "pairing.json",
            folder / "telemetry.sqlite",
            folder / "inventory.sqlite",
            folder / "baseline.json",
            datetime.now(UTC),
        )

    @app.get("/api/bridge/reviews")
    def read_review_history() -> dict[str, object]:
        return review_history(
            Path(__file__).resolve().parents[2] / ".local/bridge", datetime.now(UTC)
        )

    @app.get("/api/runtime/status")
    def read_runtime_status() -> dict[str, object]:
        return runtime_status()

    @app.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "alive"}

    @app.get("/health/ready")
    def ready() -> JSONResponse:
        database_ready = False
        try:
            with db.connect() as connection:
                # Readiness also requires the current foundation migration.
                database_ready = (
                    connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                    == SCHEMA_REVISION
                )
        except Exception:
            logger.warning("database_unavailable")
        return JSONResponse(
            status_code=200 if database_ready else 503,
            content={
                "status": "ready" if database_ready else "unavailable",
                "database": "connected" if database_ready else "unavailable",
                "mode": config.trading_mode,
                "trading_eligible": False,
                "restrictions": [
                    "EXECUTION_NOT_IMPLEMENTED",
                    "BRIDGE_UNAVAILABLE",
                    "CALENDAR_UNAVAILABLE",
                ]
                + ([] if database_ready else ["DATABASE_UNAVAILABLE"]),
                "bridge": "unavailable",
                "calendar": "unavailable",
                "checked_at": datetime.now(UTC).isoformat(),
            },
        )

    return app
