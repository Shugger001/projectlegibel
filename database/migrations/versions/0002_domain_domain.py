"""domain"""

import sqlalchemy as sa
from alembic import op

revision = "0002_domain"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_snapshots",
        sa.Column("account_ref", sa.String(length=100), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("mode", sa.String(length=24), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("balance", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("equity", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("free_margin", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "mode IN ('BACKTEST','PAPER_SIMULATION','DEMO','LIVE')", name="ck_account_mode"
        ),
        sa.CheckConstraint("available_at >= observed_at", name="ck_account_availability"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_account_snapshots_observed_at"), "account_snapshots", ["observed_at"], unique=False
    )
    op.create_table(
        "audit_records",
        sa.Column("actor", sa.String(length=100), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("target", sa.String(length=100), nullable=False),
        sa.Column("explanation", sa.String(length=1000), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "instrument_specs",
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("base_currency", sa.String(length=3), nullable=False),
        sa.Column("quote_currency", sa.String(length=3), nullable=False),
        sa.Column("account_currency", sa.String(length=3), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tick_size", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("tick_value", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("contract_size", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("volume_min", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("volume_max", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("volume_step", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "tick_size > 0 AND tick_value > 0 AND contract_size > 0 AND volume_min > 0 AND volume_max >= volume_min AND volume_step > 0",
            name="ck_instrument_specs_positive",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_instrument_specs_symbol"), "instrument_specs", ["symbol"], unique=False
    )
    op.create_table(
        "market_data_references",
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.Column("timeframe", sa.String(length=16), nullable=False),
        sa.Column("price_basis", sa.String(length=8), nullable=False),
        sa.Column("historical", sa.Boolean(), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("price_basis IN ('BID','ASK','MID','TICK')", name="ck_price_basis"),
        sa.CheckConstraint("available_at >= observed_at", name="ck_market_availability"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_market_data_references_symbol"), "market_data_references", ["symbol"], unique=False
    )
    op.create_table(
        "news_events",
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("source_event_id", sa.String(length=100), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("original_source_time", sa.String(length=100), nullable=False),
        sa.Column("source_timezone", sa.String(length=80), nullable=True),
        sa.Column("impact", sa.String(length=16), nullable=False),
        sa.Column("forecast", sa.String(length=100), nullable=True),
        sa.Column("previous", sa.String(length=100), nullable=True),
        sa.Column("actual", sa.String(length=100), nullable=True),
        sa.Column("release_status", sa.String(length=24), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("impact IN ('LOW','MEDIUM','HIGH','UNKNOWN')", name="ck_news_impact"),
        sa.CheckConstraint("revision > 0 AND valid_until >= retrieved_at", name="ck_news_validity"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source", "source_event_id", "revision", name="uq_news_revision"),
    )
    op.create_index(op.f("ix_news_events_currency"), "news_events", ["currency"], unique=False)
    op.create_index(
        op.f("ix_news_events_scheduled_at"), "news_events", ["scheduled_at"], unique=False
    )
    op.create_table(
        "strategy_versions",
        sa.Column("strategy_id", sa.String(length=100), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("hypothesis", sa.String(length=2000), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "validation_status IN ('DRAFT','VALIDATED','APPROVED','REJECTED')",
            name="ck_strategy_validation",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("strategy_id", "version", name="uq_strategy_version"),
    )
    op.create_table(
        "user_settings",
        sa.Column("user_ref", sa.String(length=100), nullable=False),
        sa.Column("display_timezone", sa.String(length=80), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_ref"),
    )
    op.create_table(
        "model_versions",
        sa.Column("model_id", sa.String(length=100), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("strategy_version_id", sa.Integer(), nullable=False),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.Column("prediction_target", sa.String(length=500), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "validation_status IN ('DRAFT','VALIDATED','APPROVED','REJECTED')",
            name="ck_model_validation",
        ),
        sa.ForeignKeyConstraint(
            ["strategy_version_id"],
            ["strategy_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_id", "version", name="uq_model_version"),
    )
    op.create_table(
        "position_snapshots",
        sa.Column("account_snapshot_id", sa.Integer(), nullable=False),
        sa.Column("broker_position_id", sa.String(length=100), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("direction", sa.String(length=4), nullable=False),
        sa.Column("volume", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("stop_loss", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("unrealized_pnl", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "volume > 0 AND direction IN ('BUY','SELL')", name="ck_position_volume_side"
        ),
        sa.ForeignKeyConstraint(
            ["account_snapshot_id"],
            ["account_snapshots.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "account_snapshot_id", "broker_position_id", name="uq_position_snapshot"
        ),
    )
    op.create_index(
        op.f("ix_position_snapshots_account_snapshot_id"),
        "position_snapshots",
        ["account_snapshot_id"],
        unique=False,
    )
    op.create_table(
        "backtest_runs",
        sa.Column("strategy_version_id", sa.Integer(), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=True),
        sa.Column("dataset_sha256", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluation_split", sa.String(length=24), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("cost_assumptions", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "evaluation_split IN ('TRAIN','VALIDATION','TEST','WALK_FORWARD')",
            name="ck_backtest_split",
        ),
        sa.CheckConstraint("ended_at > started_at", name="ck_backtest_range"),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["model_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["strategy_version_id"],
            ["strategy_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "signals",
        sa.Column("strategy_version_id", sa.Integer(), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=True),
        sa.Column("market_data_reference_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("direction", sa.String(length=4), nullable=False),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entry_price", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("stop_loss", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("take_profit", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("explanation", sa.String(length=2000), nullable=False),
        sa.Column("reason_codes", sa.JSON(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("direction IN ('BUY','SELL')", name="ck_signal_side"),
        sa.CheckConstraint(
            "entry_price > 0 AND stop_loss > 0 AND take_profit > 0", name="ck_signal_prices"
        ),
        sa.ForeignKeyConstraint(
            ["market_data_reference_id"],
            ["market_data_references.id"],
        ),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["model_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["strategy_version_id"],
            ["strategy_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_signals_symbol"), "signals", ["symbol"], unique=False)
    op.create_table(
        "performance_metrics",
        sa.Column("backtest_run_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("value", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("unit", sa.String(length=40), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("segment", sa.String(length=100), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("sample_count >= 0", name="ck_metric_sample_count"),
        sa.ForeignKeyConstraint(
            ["backtest_run_id"],
            ["backtest_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("backtest_run_id", "name", "segment", name="uq_run_metric"),
    )
    op.create_index(
        op.f("ix_performance_metrics_backtest_run_id"),
        "performance_metrics",
        ["backtest_run_id"],
        unique=False,
    )
    op.create_table(
        "risk_assessments",
        sa.Column("signal_id", sa.Integer(), nullable=False),
        sa.Column("account_snapshot_id", sa.Integer(), nullable=False),
        sa.Column("configuration_version", sa.String(length=80), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("reason_codes", sa.JSON(), nullable=False),
        sa.Column("explanation", sa.String(length=2000), nullable=False),
        sa.Column("intended_loss", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("approved_volume", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "NOT approved OR (intended_loss > 0 AND approved_volume > 0 AND intended_loss IS NOT NULL AND approved_volume IS NOT NULL)",
            name="ck_risk_approved_values",
        ),
        sa.ForeignKeyConstraint(
            ["account_snapshot_id"],
            ["account_snapshots.id"],
        ),
        sa.ForeignKeyConstraint(
            ["signal_id"],
            ["signals.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_risk_assessments_signal_id"), "risk_assessments", ["signal_id"], unique=False
    )
    op.create_table(
        "trade_requests",
        sa.Column("command_id", sa.String(length=36), nullable=False),
        sa.Column("risk_assessment_id", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(length=24), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("state", sa.String(length=40), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "mode IN ('BACKTEST','PAPER_SIMULATION','DEMO','LIVE')", name="ck_request_mode"
        ),
        sa.ForeignKeyConstraint(
            ["risk_assessment_id"],
            ["risk_assessments.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("command_id"),
        sa.UniqueConstraint("risk_assessment_id"),
    )
    op.create_table(
        "closed_trades",
        sa.Column("trade_request_id", sa.Integer(), nullable=False),
        sa.Column("broker_position_id", sa.String(length=100), nullable=False),
        sa.Column("net_pnl", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("fees", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("closed_at >= opened_at", name="ck_trade_time"),
        sa.ForeignKeyConstraint(
            ["trade_request_id"],
            ["trade_requests.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_closed_trades_trade_request_id"),
        "closed_trades",
        ["trade_request_id"],
        unique=False,
    )
    op.create_table(
        "execution_reports",
        sa.Column("trade_request_id", sa.Integer(), nullable=False),
        sa.Column("broker_order_id", sa.String(length=100), nullable=True),
        sa.Column("broker_deal_id", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=40), nullable=False),
        sa.Column("broker_return_code", sa.String(length=80), nullable=False),
        sa.Column("fill_price", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("filled_volume", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("fees", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("response_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("execution_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["trade_request_id"],
            ["trade_requests.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_execution_reports_trade_request_id"),
        "execution_reports",
        ["trade_request_id"],
        unique=False,
    )
    op.create_table(
        "order_transitions",
        sa.Column("trade_request_id", sa.Integer(), nullable=False),
        sa.Column("from_state", sa.String(length=40), nullable=True),
        sa.Column("to_state", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["trade_request_id"],
            ["trade_requests.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_order_transitions_trade_request_id"),
        "order_transitions",
        ["trade_request_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_order_transitions_trade_request_id"), table_name="order_transitions")
    op.drop_table("order_transitions")
    op.drop_index(op.f("ix_execution_reports_trade_request_id"), table_name="execution_reports")
    op.drop_table("execution_reports")
    op.drop_index(op.f("ix_closed_trades_trade_request_id"), table_name="closed_trades")
    op.drop_table("closed_trades")
    op.drop_table("trade_requests")
    op.drop_index(op.f("ix_risk_assessments_signal_id"), table_name="risk_assessments")
    op.drop_table("risk_assessments")
    op.drop_index(op.f("ix_performance_metrics_backtest_run_id"), table_name="performance_metrics")
    op.drop_table("performance_metrics")
    op.drop_index(op.f("ix_signals_symbol"), table_name="signals")
    op.drop_table("signals")
    op.drop_table("backtest_runs")
    op.drop_index(
        op.f("ix_position_snapshots_account_snapshot_id"), table_name="position_snapshots"
    )
    op.drop_table("position_snapshots")
    op.drop_table("model_versions")
    op.drop_table("user_settings")
    op.drop_table("strategy_versions")
    op.drop_index(op.f("ix_news_events_scheduled_at"), table_name="news_events")
    op.drop_index(op.f("ix_news_events_currency"), table_name="news_events")
    op.drop_table("news_events")
    op.drop_index(op.f("ix_market_data_references_symbol"), table_name="market_data_references")
    op.drop_table("market_data_references")
    op.drop_index(op.f("ix_instrument_specs_symbol"), table_name="instrument_specs")
    op.drop_table("instrument_specs")
    op.drop_table("audit_records")
    op.drop_index(op.f("ix_account_snapshots_observed_at"), table_name="account_snapshots")
    op.drop_table("account_snapshots")
