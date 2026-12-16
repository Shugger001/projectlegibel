"""Read-only, bounded dashboard queries. No execution or configuration mutations."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, JsonValue
from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api import models as m
from apps.api.config import Settings
from packages.shared_schemas.database import SCHEMA_REVISION


@dataclass(frozen=True)
class Resource:
    model: type[m.Base]
    fields: tuple[str, ...]


# Explicit field projections prevent future internal fields leaking into responses.
RESOURCES = {
    "loss_states": Resource(
        m.RiskAccountState,
        (
            "id",
            "currency",
            "mode",
            "day_utc",
            "opening_equity",
            "opening_cashflow",
            "peak_adjusted_equity",
            "daily_latched",
            "drawdown_latched",
            "last_observed_at",
        ),
    ),
    "reservations": Resource(
        m.RiskReservation,
        (
            "id",
            "assessment_id",
            "account_state_id",
            "signal_id",
            "intended_loss",
            "margin_required",
            "control_generation",
            "created_at",
        ),
    ),
    "replays": Resource(
        m.StrategyReplay,
        (
            "id",
            "dataset_id",
            "strategy_version_id",
            "started_at",
            "ended_at",
            "status",
            "evaluated_count",
            "candidate_count",
            "no_setup_count",
            "ineligible_count",
            "created_at",
        ),
    ),
    "evaluations": Resource(
        m.StrategyEvaluation,
        (
            "id",
            "replay_id",
            "decision_at",
            "outcome",
            "reason_codes",
            "explanation",
            "indicators",
            "input_sequences",
            "signal_id",
        ),
    ),
    "datasets": Resource(
        m.HistoricalDataset,
        (
            "id",
            "source",
            "symbol",
            "kind",
            "price_basis",
            "timeframe",
            "period_start",
            "period_end",
            "retrieved_at",
            "artifact_sha256",
            "validation_status",
            "row_count",
            "error_count",
            "issue_codes",
            "validator_version",
            "created_at",
        ),
    ),
    "accounts": Resource(
        m.AccountSnapshot,
        (
            "id",
            "source",
            "mode",
            "currency",
            "balance",
            "equity",
            "free_margin",
            "observed_at",
            "available_at",
        ),
    ),
    "instruments": Resource(
        m.InstrumentSpec,
        (
            "id",
            "symbol",
            "source",
            "base_currency",
            "quote_currency",
            "account_currency",
            "tick_size",
            "tick_value",
            "volume_min",
            "volume_max",
            "volume_step",
            "observed_at",
        ),
    ),
    "market_data": Resource(
        m.MarketDataReference,
        (
            "id",
            "symbol",
            "source",
            "timeframe",
            "price_basis",
            "historical",
            "completed",
            "observed_at",
            "available_at",
        ),
    ),
    "strategies": Resource(
        m.StrategyVersion,
        ("id", "strategy_id", "version", "hypothesis", "validation_status", "created_at"),
    ),
    "models": Resource(
        m.ModelVersion,
        (
            "id",
            "model_id",
            "version",
            "strategy_version_id",
            "prediction_target",
            "validation_status",
            "created_at",
        ),
    ),
    "signals": Resource(
        m.Signal,
        (
            "id",
            "strategy_version_id",
            "model_version_id",
            "origin_mode",
            "input_available_at",
            "symbol",
            "direction",
            "decision_at",
            "entry_price",
            "stop_loss",
            "take_profit",
            "explanation",
            "reason_codes",
        ),
    ),
    "news": Resource(
        m.NewsEvent,
        (
            "id",
            "source",
            "source_event_id",
            "revision",
            "title",
            "currency",
            "scheduled_at",
            "original_source_time",
            "source_timezone",
            "impact",
            "forecast",
            "previous",
            "actual",
            "release_status",
            "retrieved_at",
            "valid_until",
            "validation_status",
        ),
    ),
    "risk": Resource(
        m.RiskAssessment,
        (
            "id",
            "signal_id",
            "account_snapshot_id",
            "approved",
            "reason_codes",
            "explanation",
            "configuration_version",
            "intended_loss",
            "approved_volume",
            "expires_at",
            "created_at",
        ),
    ),
    "orders": Resource(
        m.TradeRequest,
        ("id", "command_id", "risk_assessment_id", "mode", "symbol", "state", "requested_at"),
    ),
    "transitions": Resource(
        m.OrderTransition,
        ("id", "trade_request_id", "from_state", "to_state", "reason", "observed_at"),
    ),
    "executions": Resource(
        m.ExecutionReport,
        (
            "id",
            "trade_request_id",
            "broker_order_id",
            "broker_deal_id",
            "state",
            "broker_return_code",
            "fill_price",
            "filled_volume",
            "fees",
            "response_at",
            "execution_at",
        ),
    ),
    "positions": Resource(
        m.PositionSnapshot,
        (
            "id",
            "account_snapshot_id",
            "broker_position_id",
            "symbol",
            "direction",
            "volume",
            "stop_loss",
            "unrealized_pnl",
            "observed_at",
        ),
    ),
    "closed_trades": Resource(
        m.ClosedTrade,
        (
            "id",
            "trade_request_id",
            "broker_position_id",
            "net_pnl",
            "fees",
            "opened_at",
            "closed_at",
        ),
    ),
    "backtests": Resource(
        m.BacktestRun,
        (
            "id",
            "strategy_version_id",
            "model_version_id",
            "dataset_sha256",
            "started_at",
            "ended_at",
            "evaluation_split",
            "cost_assumptions",
            "status",
        ),
    ),
    "metrics": Resource(
        m.PerformanceMetric,
        ("id", "backtest_run_id", "name", "value", "unit", "sample_count", "segment"),
    ),
    "events": Resource(m.SystemEvent, ("id", "code", "message", "created_at")),
    "audit": Resource(
        m.AuditRecord, ("id", "actor", "action", "target", "explanation", "created_at")
    ),
}

VIEWS = {
    "overview": ("accounts", "events"),
    "market": ("datasets", "instruments", "market_data", "signals"),
    "calendar": ("news",),
    "activity": ("signals", "orders", "executions", "positions", "closed_trades", "transitions"),
    "risk": ("loss_states", "reservations", "risk"),
    "laboratory": ("strategies", "replays", "evaluations", "models", "backtests", "metrics"),
    "settings": ("audit",),
    "health": ("events",),
}


class RecordPage(BaseModel):
    records: list[dict[str, JsonValue]]
    next_before: int | None
    total: int


class DashboardView(BaseModel):
    view: str
    checked_at: datetime
    collections: dict[str, RecordPage]
    configuration: dict[str, str]
    trading_eligible: bool = False


def serialize(value: Any) -> JsonValue:
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite stored financial value")
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): serialize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [serialize(v) for v in value]
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise ValueError("Unsupported persisted value")


def require_schema(session: Session) -> None:
    if (
        session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        != SCHEMA_REVISION
    ):
        raise RuntimeError("Schema upgrade required")


def read_page(session: Session, resource: Resource, limit: int, before: int | None) -> RecordPage:
    model = resource.model
    identifier = getattr(model, "id")
    query = select(*(getattr(model, field) for field in resource.fields))
    if before is not None:
        query = query.where(identifier < before)
    rows = session.execute(query.order_by(identifier.desc()).limit(limit + 1)).mappings().all()
    records = [{key: serialize(value) for key, value in row.items()} for row in rows[:limit]]
    return RecordPage(
        records=records,
        next_before=int(rows[limit - 1]["id"]) if len(rows) > limit else None,
        total=session.scalar(select(func.count()).select_from(model)) or 0,
    )


def create_dashboard_router(engine: Engine, config: Settings) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["read-only dashboard"])

    def public_configuration() -> dict[str, str]:
        alpaca_keys = bool(
            (config.alpaca_api_key.get_secret_value() if config.alpaca_api_key else "").strip()
            and (
                config.alpaca_secret_key.get_secret_value() if config.alpaca_secret_key else ""
            ).strip()
        )
        return {
            "operating_mode": config.trading_mode,
            "maximum_intended_trade_risk_percent": str(config.max_risk_per_trade_percent),
            "daily_loss_limit_percent": str(config.daily_loss_limit_percent),
            "maximum_drawdown_percent": str(config.max_drawdown_percent),
            "daily_reset_timezone": "UTC (planned risk policy)",
            "risk_enforcement": "Independent risk module implemented; broker/account/news integration unavailable",
            "news_windows": "Not active — calendar provider unavailable",
            "openbb": "Optional research import — not a live feed or licensed evidence",
            "gs_quant": "Optional research import — not a risk engine or live unlock",
            "agent_skills": "Local SKILL.md prompts — cannot dispatch",
            "alpaca_paper_trade": (
                "true — paper observation only"
                if config.alpaca_paper_trade
                else "false — live refused"
            ),
            "alpaca_keys": (
                "present (secret withheld) — GET observation only; orders refused"
                if alpaca_keys
                else "not configured — paper observation unwired; orders refused"
            ),
            "configuration_changes": "Read-only — authenticated, audited editing pending",
        }

    @router.get("/records/{name}", response_model=RecordPage)
    def records(
        name: str,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        before: Annotated[int | None, Query(ge=1)] = None,
    ) -> RecordPage:
        if name not in RESOURCES:
            raise HTTPException(404, "Unknown collection")
        try:
            with Session(engine) as session:
                require_schema(session)
                return read_page(session, RESOURCES[name], limit, before)
        except Exception:
            raise HTTPException(
                503, "Stored data unavailable. Check database and migrations."
            ) from None

    @router.get("/views/{name}", response_model=DashboardView)
    def view(name: str) -> DashboardView:
        if name not in VIEWS:
            raise HTTPException(404, "Unknown dashboard view")
        try:
            with Session(engine) as session:
                require_schema(session)
                collections = {
                    key: read_page(session, RESOURCES[key], 20, None) for key in VIEWS[name]
                }
            return DashboardView(
                view=name,
                checked_at=datetime.now(UTC),
                collections=collections,
                configuration=public_configuration(),
            )
        except Exception:
            raise HTTPException(
                503, "Stored data unavailable. Check database and migrations."
            ) from None

    return router
