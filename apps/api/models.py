"""Persistence contracts. No table insertion authorizes execution."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is not None:
            if value.utcoffset() is None:
                raise ValueError("An aware timestamp is required")
            return value.astimezone(UTC)
        return None


class FiniteDecimal(TypeDecorator[Decimal]):
    impl = Numeric(24, 10)
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> Decimal | None:
        if value is not None and (not isinstance(value, Decimal) or not value.is_finite()):
            raise ValueError("Financial values must be finite Decimal instances")
        return value


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=func.now())


class SystemEvent(Base):
    __tablename__ = "system_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(80))
    message: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccountSnapshot(Record, Base):
    __tablename__ = "account_snapshots"
    account_ref: Mapped[str] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(80))
    mode: Mapped[str] = mapped_column(String(24))
    currency: Mapped[str] = mapped_column(String(3))
    balance: Mapped[Decimal] = mapped_column(FiniteDecimal())
    equity: Mapped[Decimal] = mapped_column(FiniteDecimal())
    free_margin: Mapped[Decimal] = mapped_column(FiniteDecimal())
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    available_at: Mapped[datetime] = mapped_column(UTCDateTime())
    __table_args__ = (
        CheckConstraint(
            "mode IN ('BACKTEST','PAPER_SIMULATION','DEMO','LIVE')", name="ck_account_mode"
        ),
        CheckConstraint("available_at >= observed_at", name="ck_account_availability"),
    )


class InstrumentSpec(Record, Base):
    __tablename__ = "instrument_specs"
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    base_currency: Mapped[str] = mapped_column(String(3))
    quote_currency: Mapped[str] = mapped_column(String(3))
    account_currency: Mapped[str] = mapped_column(String(3))
    source: Mapped[str] = mapped_column(String(80))
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    tick_size: Mapped[Decimal] = mapped_column(FiniteDecimal())
    tick_value: Mapped[Decimal] = mapped_column(FiniteDecimal())
    contract_size: Mapped[Decimal] = mapped_column(FiniteDecimal())
    volume_min: Mapped[Decimal] = mapped_column(FiniteDecimal())
    volume_max: Mapped[Decimal] = mapped_column(FiniteDecimal())
    volume_step: Mapped[Decimal] = mapped_column(FiniteDecimal())
    __table_args__ = (
        CheckConstraint(
            "tick_size > 0 AND tick_value > 0 AND contract_size > 0 AND volume_min > 0 AND volume_max >= volume_min AND volume_step > 0",
            name="ck_instrument_specs_positive",
        ),
    )


class MarketDataReference(Record, Base):
    __tablename__ = "market_data_references"
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    source: Mapped[str] = mapped_column(String(80))
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    timeframe: Mapped[str] = mapped_column(String(16))
    price_basis: Mapped[str] = mapped_column(String(8))
    historical: Mapped[bool] = mapped_column(Boolean)
    completed: Mapped[bool] = mapped_column(Boolean)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    available_at: Mapped[datetime] = mapped_column(UTCDateTime())
    __table_args__ = (
        CheckConstraint(
            "price_basis IN ('BID','ASK','MID','TICK','BID_ASK')", name="ck_price_basis"
        ),
        CheckConstraint("available_at >= observed_at", name="ck_market_availability"),
    )


class StrategyVersion(Record, Base):
    __tablename__ = "strategy_versions"
    strategy_id: Mapped[str] = mapped_column(String(100))
    version: Mapped[str] = mapped_column(String(40))
    hypothesis: Mapped[str] = mapped_column(String(2000))
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON)
    validation_status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    __table_args__ = (
        UniqueConstraint("strategy_id", "version", name="uq_strategy_version"),
        CheckConstraint(
            "validation_status IN ('DRAFT','VALIDATED','APPROVED','REJECTED')",
            name="ck_strategy_validation",
        ),
    )


class ModelVersion(Record, Base):
    __tablename__ = "model_versions"
    model_id: Mapped[str] = mapped_column(String(100))
    version: Mapped[str] = mapped_column(String(40))
    strategy_version_id: Mapped[int] = mapped_column(ForeignKey("strategy_versions.id"))
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    prediction_target: Mapped[str] = mapped_column(String(500))
    validation_status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    __table_args__ = (
        UniqueConstraint("model_id", "version", name="uq_model_version"),
        CheckConstraint(
            "validation_status IN ('DRAFT','VALIDATED','APPROVED','REJECTED')",
            name="ck_model_validation",
        ),
    )


class Signal(Record, Base):
    __tablename__ = "signals"
    origin_mode: Mapped[str] = mapped_column(String(24), server_default="UNSPECIFIED")
    input_available_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    strategy_version_id: Mapped[int] = mapped_column(ForeignKey("strategy_versions.id"))
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"))
    market_data_reference_id: Mapped[int] = mapped_column(ForeignKey("market_data_references.id"))
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    direction: Mapped[str] = mapped_column(String(4))
    decision_at: Mapped[datetime] = mapped_column(UTCDateTime())
    entry_price: Mapped[Decimal] = mapped_column(FiniteDecimal())
    stop_loss: Mapped[Decimal] = mapped_column(FiniteDecimal())
    take_profit: Mapped[Decimal] = mapped_column(FiniteDecimal())
    explanation: Mapped[str] = mapped_column(String(2000))
    reason_codes: Mapped[list[str]] = mapped_column(JSON)
    __table_args__ = (
        CheckConstraint("direction IN ('BUY','SELL')", name="ck_signal_side"),
        CheckConstraint(
            "origin_mode IN ('UNSPECIFIED','BACKTEST','PAPER_SIMULATION','DEMO','LIVE')",
            name="ck_signal_origin",
        ),
        CheckConstraint(
            "origin_mode <> 'BACKTEST' OR (input_available_at IS NOT NULL AND input_available_at <= decision_at)",
            name="ck_signal_input_availability",
        ),
        CheckConstraint(
            "entry_price > 0 AND stop_loss > 0 AND take_profit > 0", name="ck_signal_prices"
        ),
    )


class NewsEvent(Record, Base):
    __tablename__ = "news_events"
    source: Mapped[str] = mapped_column(String(80))
    source_event_id: Mapped[str] = mapped_column(String(100))
    revision: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(500))
    currency: Mapped[str] = mapped_column(String(3), index=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), index=True)
    original_source_time: Mapped[str] = mapped_column(String(100))
    source_timezone: Mapped[str | None] = mapped_column(String(80))
    impact: Mapped[str] = mapped_column(String(16))
    forecast: Mapped[str | None] = mapped_column(String(100))
    previous: Mapped[str | None] = mapped_column(String(100))
    actual: Mapped[str | None] = mapped_column(String(100))
    release_status: Mapped[str] = mapped_column(String(24))
    retrieved_at: Mapped[datetime] = mapped_column(UTCDateTime())
    valid_until: Mapped[datetime] = mapped_column(UTCDateTime())
    known_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    released_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    state_verified: Mapped[bool] = mapped_column(Boolean, server_default="false")
    validation_status: Mapped[str] = mapped_column(String(24))
    __table_args__ = (
        UniqueConstraint("source", "source_event_id", "revision", name="uq_news_revision"),
        CheckConstraint("revision > 0 AND valid_until >= retrieved_at", name="ck_news_validity"),
        CheckConstraint("impact IN ('LOW','MEDIUM','HIGH','UNKNOWN')", name="ck_news_impact"),
    )


class RiskAssessment(Record, Base):
    __tablename__ = "risk_assessments"
    command_id: Mapped[str | None] = mapped_column(String(36))
    request_sha256: Mapped[str | None] = mapped_column(String(64))
    decision_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    signal_id: Mapped[int] = mapped_column(ForeignKey("signals.id"), index=True)
    account_snapshot_id: Mapped[int | None] = mapped_column(ForeignKey("account_snapshots.id"))
    configuration_version: Mapped[str] = mapped_column(String(80))
    approved: Mapped[bool] = mapped_column(Boolean)
    reason_codes: Mapped[list[str]] = mapped_column(JSON)
    explanation: Mapped[str] = mapped_column(String(2000))
    intended_loss: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    approved_volume: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    __table_args__ = (
        UniqueConstraint("command_id", name="uq_risk_command"),
        CheckConstraint(
            "NOT approved OR (intended_loss > 0 AND approved_volume > 0 AND intended_loss IS NOT NULL AND approved_volume IS NOT NULL)",
            name="ck_risk_approved_values",
        ),
    )


class TradeRequest(Record, Base):
    __tablename__ = "trade_requests"
    command_id: Mapped[str] = mapped_column(String(36), unique=True)
    risk_assessment_id: Mapped[int] = mapped_column(ForeignKey("risk_assessments.id"), unique=True)
    mode: Mapped[str] = mapped_column(String(24))
    symbol: Mapped[str] = mapped_column(String(40))
    state: Mapped[str] = mapped_column(String(40))
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime())
    __table_args__ = (
        CheckConstraint(
            "mode IN ('BACKTEST','PAPER_SIMULATION','DEMO','LIVE')", name="ck_request_mode"
        ),
    )


class OrderTransition(Record, Base):
    __tablename__ = "order_transitions"
    trade_request_id: Mapped[int] = mapped_column(ForeignKey("trade_requests.id"), index=True)
    from_state: Mapped[str | None] = mapped_column(String(40))
    to_state: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(String(500))
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())


class ExecutionReport(Record, Base):
    __tablename__ = "execution_reports"
    trade_request_id: Mapped[int] = mapped_column(ForeignKey("trade_requests.id"), index=True)
    broker_order_id: Mapped[str | None] = mapped_column(String(100))
    broker_deal_id: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(40))
    broker_return_code: Mapped[str] = mapped_column(String(80))
    fill_price: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    filled_volume: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    fees: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    response_at: Mapped[datetime] = mapped_column(UTCDateTime())
    execution_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class PositionSnapshot(Record, Base):
    __tablename__ = "position_snapshots"
    account_snapshot_id: Mapped[int] = mapped_column(ForeignKey("account_snapshots.id"), index=True)
    broker_position_id: Mapped[str] = mapped_column(String(100))
    symbol: Mapped[str] = mapped_column(String(40))
    direction: Mapped[str] = mapped_column(String(4))
    volume: Mapped[Decimal] = mapped_column(FiniteDecimal())
    stop_loss: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    unrealized_pnl: Mapped[Decimal] = mapped_column(FiniteDecimal())
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    __table_args__ = (
        CheckConstraint(
            "volume > 0 AND direction IN ('BUY','SELL')", name="ck_position_volume_side"
        ),
        UniqueConstraint("account_snapshot_id", "broker_position_id", name="uq_position_snapshot"),
    )


class ClosedTrade(Record, Base):
    __tablename__ = "closed_trades"
    trade_request_id: Mapped[int] = mapped_column(ForeignKey("trade_requests.id"), index=True)
    broker_position_id: Mapped[str] = mapped_column(String(100))
    net_pnl: Mapped[Decimal] = mapped_column(FiniteDecimal())
    fees: Mapped[Decimal] = mapped_column(FiniteDecimal())
    opened_at: Mapped[datetime] = mapped_column(UTCDateTime())
    closed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    __table_args__ = (CheckConstraint("closed_at >= opened_at", name="ck_trade_time"),)


class BacktestRun(Record, Base):
    __tablename__ = "backtest_runs"
    strategy_version_id: Mapped[int] = mapped_column(ForeignKey("strategy_versions.id"))
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"))
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    ended_at: Mapped[datetime] = mapped_column(UTCDateTime())
    evaluation_split: Mapped[str] = mapped_column(String(24))
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON)
    cost_assumptions: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24))
    __table_args__ = (
        CheckConstraint("ended_at > started_at", name="ck_backtest_range"),
        CheckConstraint(
            "evaluation_split IN ('TRAIN','VALIDATION','TEST','WALK_FORWARD')",
            name="ck_backtest_split",
        ),
    )


class PerformanceMetric(Record, Base):
    __tablename__ = "performance_metrics"
    backtest_run_id: Mapped[int] = mapped_column(ForeignKey("backtest_runs.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    value: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    unit: Mapped[str] = mapped_column(String(40))
    sample_count: Mapped[int] = mapped_column(Integer)
    segment: Mapped[str] = mapped_column(String(100))
    __table_args__ = (
        CheckConstraint("sample_count >= 0", name="ck_metric_sample_count"),
        UniqueConstraint("backtest_run_id", "name", "segment", name="uq_run_metric"),
    )


class AuditRecord(Record, Base):
    __tablename__ = "audit_records"
    actor: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(100))
    target: Mapped[str] = mapped_column(String(100))
    explanation: Mapped[str] = mapped_column(String(1000))


class UserSetting(Record, Base):
    __tablename__ = "user_settings"
    user_ref: Mapped[str] = mapped_column(String(100), unique=True)
    display_timezone: Mapped[str] = mapped_column(String(80))
    # No credentials, arbitrary secret-bearing blobs, or live activation flags.


class HistoricalDataset(Record, Base):
    __tablename__ = "historical_datasets"
    identity_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    manifest_sha256: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(80))
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    price_basis: Mapped[str] = mapped_column(String(8))
    timeframe: Mapped[str | None] = mapped_column(String(16))
    period_start: Mapped[datetime] = mapped_column(UTCDateTime())
    period_end: Mapped[datetime] = mapped_column(UTCDateTime())
    retrieved_at: Mapped[datetime] = mapped_column(UTCDateTime())
    validation_status: Mapped[str] = mapped_column(String(16))
    validator_version: Mapped[str] = mapped_column(String(16))
    row_count: Mapped[int] = mapped_column(Integer)
    error_count: Mapped[int] = mapped_column(Integer)
    issue_codes: Mapped[list[str]] = mapped_column(JSON)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSON)
    validation_report: Mapped[dict[str, Any]] = mapped_column(JSON)
    market_data_reference_id: Mapped[int | None] = mapped_column(
        ForeignKey("market_data_references.id"), unique=True
    )
    __table_args__ = (
        CheckConstraint(
            "kind IN ('CANDLES','TICKS') AND price_basis IN ('BID','ASK','MID','BID_ASK')",
            name="ck_dataset_kind_basis",
        ),
        CheckConstraint(
            "period_end > period_start AND row_count >= 0 AND error_count >= 0",
            name="ck_dataset_dimensions",
        ),
        CheckConstraint(
            "(validation_status = 'ACCEPTED' AND error_count = 0 AND row_count > 0 AND market_data_reference_id IS NOT NULL) OR (validation_status = 'REJECTED' AND error_count > 0 AND market_data_reference_id IS NULL)",
            name="ck_dataset_validation",
        ),
    )


class HistoricalCandle(Record, Base):
    __tablename__ = "historical_candles"
    dataset_id: Mapped[int] = mapped_column(ForeignKey("historical_datasets.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    opened_at: Mapped[datetime] = mapped_column(UTCDateTime())
    closed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    available_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    completed: Mapped[bool] = mapped_column(Boolean)
    bid_open: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    bid_high: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    bid_low: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    bid_close: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    ask_open: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    ask_high: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    ask_low: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    ask_close: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    mid_open: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    mid_high: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    mid_low: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    mid_close: Mapped[Decimal | None] = mapped_column(FiniteDecimal())
    __table_args__ = (
        UniqueConstraint("dataset_id", "opened_at", name="uq_dataset_candle_time"),
        UniqueConstraint("dataset_id", "sequence", name="uq_dataset_candle_sequence"),
        CheckConstraint(
            "sequence > 0 AND completed AND closed_at > opened_at AND available_at >= closed_at",
            name="ck_candle_time",
        ),
    )


class HistoricalTick(Record, Base):
    __tablename__ = "historical_ticks"
    dataset_id: Mapped[int] = mapped_column(ForeignKey("historical_datasets.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    available_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    bid: Mapped[Decimal] = mapped_column(FiniteDecimal())
    ask: Mapped[Decimal] = mapped_column(FiniteDecimal())
    __table_args__ = (
        UniqueConstraint("dataset_id", "observed_at", name="uq_dataset_tick_time"),
        UniqueConstraint("dataset_id", "sequence", name="uq_dataset_tick_sequence"),
        CheckConstraint(
            "sequence > 0 AND available_at >= observed_at AND bid > 0 AND ask >= bid AND bid < 'Infinity'::numeric AND ask < 'Infinity'::numeric",
            name="ck_tick_quote_time",
        ),
    )


class StrategyReplay(Record, Base):
    __tablename__ = "strategy_replays"
    identity_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("historical_datasets.id"))
    strategy_version_id: Mapped[int] = mapped_column(ForeignKey("strategy_versions.id"))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    ended_at: Mapped[datetime] = mapped_column(UTCDateTime())
    evaluated_count: Mapped[int] = mapped_column(Integer)
    candidate_count: Mapped[int] = mapped_column(Integer)
    no_setup_count: Mapped[int] = mapped_column(Integer)
    ineligible_count: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(24))
    report: Mapped[dict[str, Any]] = mapped_column(JSON)
    __table_args__ = (
        CheckConstraint(
            "ended_at > started_at AND evaluated_count >= 0 AND candidate_count >= 0 AND no_setup_count >= 0 AND ineligible_count >= 0 AND evaluated_count = candidate_count + no_setup_count + ineligible_count",
            name="ck_replay_counts",
        ),
        CheckConstraint("status = 'TECHNICAL_REPLAY_ONLY'", name="ck_replay_status"),
    )


class StrategyEvaluation(Record, Base):
    __tablename__ = "strategy_evaluations"
    replay_id: Mapped[int] = mapped_column(ForeignKey("strategy_replays.id"), index=True)
    decision_at: Mapped[datetime] = mapped_column(UTCDateTime())
    outcome: Mapped[str] = mapped_column(String(16))
    reason_codes: Mapped[list[str]] = mapped_column(JSON)
    explanation: Mapped[str] = mapped_column(String(2000))
    indicators: Mapped[dict[str, str]] = mapped_column(JSON)
    input_sequences: Mapped[list[int]] = mapped_column(JSON)
    signal_id: Mapped[int | None] = mapped_column(ForeignKey("signals.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("replay_id", "decision_at", name="uq_replay_decision"),
        CheckConstraint(
            "(outcome = 'CANDIDATE' AND signal_id IS NOT NULL) OR (outcome IN ('NO_SETUP','INELIGIBLE') AND signal_id IS NULL)",
            name="ck_evaluation_signal",
        ),
    )


class SafetyControl(Base):
    __tablename__ = "safety_control"
    id: Mapped[int] = mapped_column(primary_key=True)
    engaged: Mapped[bool] = mapped_column(Boolean)
    generation: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=func.now())
    __table_args__ = (CheckConstraint("id = 1 AND generation >= 0", name="ck_safety_singleton"),)


class RiskAccountState(Record, Base):
    __tablename__ = "risk_account_states"
    account_ref: Mapped[str] = mapped_column(String(100), unique=True)
    currency: Mapped[str] = mapped_column(String(3))
    mode: Mapped[str] = mapped_column(String(24))
    tracking_epoch: Mapped[datetime] = mapped_column(UTCDateTime())
    day_utc: Mapped[date] = mapped_column(Date)
    opening_equity: Mapped[Decimal] = mapped_column(FiniteDecimal())
    opening_cashflow: Mapped[Decimal] = mapped_column(FiniteDecimal())
    peak_adjusted_equity: Mapped[Decimal] = mapped_column(FiniteDecimal())
    daily_latched: Mapped[bool] = mapped_column(Boolean)
    drawdown_latched: Mapped[bool] = mapped_column(Boolean)
    last_observed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_snapshot_id: Mapped[int] = mapped_column(ForeignKey("account_snapshots.id"))
    __table_args__ = (
        CheckConstraint(
            "opening_equity > 0 AND peak_adjusted_equity > 0", name="ck_risk_baseline_values"
        ),
    )


class RiskReservation(Record, Base):
    __tablename__ = "risk_reservations"
    assessment_id: Mapped[int] = mapped_column(ForeignKey("risk_assessments.id"), unique=True)
    account_state_id: Mapped[int] = mapped_column(ForeignKey("risk_account_states.id"), index=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("signals.id"))
    intended_loss: Mapped[Decimal] = mapped_column(FiniteDecimal())
    margin_required: Mapped[Decimal] = mapped_column(FiniteDecimal())
    control_generation: Mapped[int] = mapped_column(Integer)
    __table_args__ = (
        UniqueConstraint("account_state_id", "signal_id", name="uq_account_signal_reservation"),
        CheckConstraint("intended_loss > 0 AND margin_required >= 0", name="ck_reservation_values"),
    )


class ModelStudy(Record, Base):
    __tablename__ = "model_studies"
    study_key: Mapped[str] = mapped_column(String(64))
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    input_sha256: Mapped[str] = mapped_column(String(64))
    implementation_sha256: Mapped[str] = mapped_column(String(64))
    test_start: Mapped[datetime] = mapped_column(UTCDateTime())
    test_end: Mapped[datetime] = mapped_column(UTCDateTime())
    state: Mapped[str] = mapped_column(String(24))
    artifact_sha256: Mapped[str | None] = mapped_column(String(64))
    report: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    failure_code: Mapped[str | None] = mapped_column(String(100))
    __table_args__ = (
        UniqueConstraint("study_key", name="uq_model_studies_study_key"),
        CheckConstraint("test_end > test_start", name="ck_model_study_interval"),
        CheckConstraint("state IN ('RESERVED','EVALUATED','FAILED')", name="ck_model_study_state"),
        CheckConstraint(
            "(state = 'EVALUATED' AND artifact_sha256 IS NOT NULL AND report IS NOT NULL) OR (state <> 'EVALUATED' AND artifact_sha256 IS NULL AND report IS NULL)",
            name="ck_model_study_artifact",
        ),
    )


class CalendarImport(Record, Base):
    __tablename__ = "calendar_imports"
    source: Mapped[str] = mapped_column(String(80), index=True)
    artifact_sha256: Mapped[str] = mapped_column(String(64), index=True)
    imported_at: Mapped[datetime] = mapped_column(UTCDateTime())
    retrieved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    validation_status: Mapped[str] = mapped_column(String(16))
    failure_code: Mapped[str | None] = mapped_column(String(100))
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    __table_args__ = (
        CheckConstraint(
            "validation_status IN ('ACCEPTED','REJECTED')", name="ck_calendar_import_status"
        ),
        CheckConstraint(
            "(validation_status = 'ACCEPTED' AND payload IS NOT NULL AND retrieved_at IS NOT NULL AND failure_code IS NULL) OR (validation_status = 'REJECTED' AND payload IS NULL AND failure_code IS NOT NULL)",
            name="ck_calendar_import_payload",
        ),
    )
