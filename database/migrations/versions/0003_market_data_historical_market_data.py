"""historical_market_data"""

import sqlalchemy as sa
from alembic import op

revision = "0003_market_data"
down_revision = "0002_domain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_price_basis", "market_data_references", type_="check")
    op.create_check_constraint(
        "ck_price_basis",
        "market_data_references",
        "price_basis IN ('BID','ASK','MID','TICK','BID_ASK')",
    )
    op.create_table(
        "historical_datasets",
        sa.Column("identity_sha256", sa.String(length=64), nullable=False),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("price_basis", sa.String(length=8), nullable=False),
        sa.Column("timeframe", sa.String(length=16), nullable=True),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("validation_status", sa.String(length=16), nullable=False),
        sa.Column("validator_version", sa.String(length=16), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("issue_codes", sa.JSON(), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("validation_report", sa.JSON(), nullable=False),
        sa.Column("market_data_reference_id", sa.Integer(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(validation_status = 'ACCEPTED' AND error_count = 0 AND row_count > 0 AND market_data_reference_id IS NOT NULL) OR (validation_status = 'REJECTED' AND error_count > 0 AND market_data_reference_id IS NULL)",
            name="ck_dataset_validation",
        ),
        sa.CheckConstraint(
            "kind IN ('CANDLES','TICKS') AND price_basis IN ('BID','ASK','MID','BID_ASK')",
            name="ck_dataset_kind_basis",
        ),
        sa.CheckConstraint(
            "period_end > period_start AND row_count >= 0 AND error_count >= 0",
            name="ck_dataset_dimensions",
        ),
        sa.ForeignKeyConstraint(
            ["market_data_reference_id"],
            ["market_data_references.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("identity_sha256"),
        sa.UniqueConstraint("market_data_reference_id"),
    )
    op.create_index(
        op.f("ix_historical_datasets_symbol"), "historical_datasets", ["symbol"], unique=False
    )
    op.create_table(
        "historical_candles",
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("bid_open", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("bid_high", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("bid_low", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("bid_close", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("ask_open", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("ask_high", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("ask_low", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("ask_close", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("mid_open", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("mid_high", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("mid_low", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("mid_close", sa.Numeric(precision=24, scale=10), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "sequence > 0 AND completed AND closed_at > opened_at AND available_at >= closed_at",
            name="ck_candle_time",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["historical_datasets.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "opened_at", name="uq_dataset_candle_time"),
        sa.UniqueConstraint("dataset_id", "sequence", name="uq_dataset_candle_sequence"),
    )
    op.create_index(
        op.f("ix_historical_candles_available_at"),
        "historical_candles",
        ["available_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_historical_candles_dataset_id"), "historical_candles", ["dataset_id"], unique=False
    )
    op.create_table(
        "historical_ticks",
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("bid", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("ask", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "sequence > 0 AND available_at >= observed_at AND bid > 0 AND ask >= bid AND bid < 'Infinity'::numeric AND ask < 'Infinity'::numeric",
            name="ck_tick_quote_time",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["historical_datasets.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "observed_at", name="uq_dataset_tick_time"),
        sa.UniqueConstraint("dataset_id", "sequence", name="uq_dataset_tick_sequence"),
    )
    op.create_index(
        op.f("ix_historical_ticks_available_at"), "historical_ticks", ["available_at"], unique=False
    )
    op.create_index(
        op.f("ix_historical_ticks_dataset_id"), "historical_ticks", ["dataset_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_historical_ticks_dataset_id"), table_name="historical_ticks")
    op.drop_index(op.f("ix_historical_ticks_available_at"), table_name="historical_ticks")
    op.drop_table("historical_ticks")
    op.drop_index(op.f("ix_historical_candles_dataset_id"), table_name="historical_candles")
    op.drop_index(op.f("ix_historical_candles_available_at"), table_name="historical_candles")
    op.drop_table("historical_candles")
    op.drop_index(op.f("ix_historical_datasets_symbol"), table_name="historical_datasets")
    op.drop_table("historical_datasets")

    op.drop_constraint("ck_price_basis", "market_data_references", type_="check")
    op.create_check_constraint(
        "ck_price_basis", "market_data_references", "price_basis IN ('BID','ASK','MID','TICK')"
    )
