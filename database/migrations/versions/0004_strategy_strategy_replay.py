"""strategy_replay"""

import sqlalchemy as sa
from alembic import op

revision = "0004_strategy"
down_revision = "0003_market_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_replays",
        sa.Column("identity_sha256", sa.String(length=64), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("strategy_version_id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluated_count", sa.Integer(), nullable=False),
        sa.Column("candidate_count", sa.Integer(), nullable=False),
        sa.Column("no_setup_count", sa.Integer(), nullable=False),
        sa.Column("ineligible_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status = 'TECHNICAL_REPLAY_ONLY'", name="ck_replay_status"),
        sa.CheckConstraint(
            "ended_at > started_at AND evaluated_count >= 0 AND candidate_count >= 0 AND no_setup_count >= 0 AND ineligible_count >= 0 AND evaluated_count = candidate_count + no_setup_count + ineligible_count",
            name="ck_replay_counts",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["historical_datasets.id"],
        ),
        sa.ForeignKeyConstraint(
            ["strategy_version_id"],
            ["strategy_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("identity_sha256"),
    )
    op.create_table(
        "strategy_evaluations",
        sa.Column("replay_id", sa.Integer(), nullable=False),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("reason_codes", sa.JSON(), nullable=False),
        sa.Column("explanation", sa.String(length=2000), nullable=False),
        sa.Column("indicators", sa.JSON(), nullable=False),
        sa.Column("input_sequences", sa.JSON(), nullable=False),
        sa.Column("signal_id", sa.Integer(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(outcome = 'CANDIDATE' AND signal_id IS NOT NULL) OR (outcome IN ('NO_SETUP','INELIGIBLE') AND signal_id IS NULL)",
            name="ck_evaluation_signal",
        ),
        sa.ForeignKeyConstraint(
            ["replay_id"],
            ["strategy_replays.id"],
        ),
        sa.ForeignKeyConstraint(
            ["signal_id"],
            ["signals.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("replay_id", "decision_at", name="uq_replay_decision"),
        sa.UniqueConstraint("signal_id"),
    )
    op.create_index(
        op.f("ix_strategy_evaluations_replay_id"),
        "strategy_evaluations",
        ["replay_id"],
        unique=False,
    )
    op.add_column(
        "signals",
        sa.Column(
            "origin_mode", sa.String(length=24), server_default="UNSPECIFIED", nullable=False
        ),
    )
    op.add_column(
        "signals", sa.Column("input_available_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.create_check_constraint(
        "ck_signal_origin",
        "signals",
        "origin_mode IN ('UNSPECIFIED','BACKTEST','PAPER_SIMULATION','DEMO','LIVE')",
    )
    op.create_check_constraint(
        "ck_signal_input_availability",
        "signals",
        "origin_mode <> 'BACKTEST' OR (input_available_at IS NOT NULL AND input_available_at <= decision_at)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_signal_input_availability", "signals", type_="check")
    op.drop_constraint("ck_signal_origin", "signals", type_="check")
    op.drop_column("signals", "input_available_at")
    op.drop_column("signals", "origin_mode")
    op.drop_index(op.f("ix_strategy_evaluations_replay_id"), table_name="strategy_evaluations")
    op.drop_table("strategy_evaluations")
    op.drop_table("strategy_replays")
