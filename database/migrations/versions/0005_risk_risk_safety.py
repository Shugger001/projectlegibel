"""risk_safety"""

import sqlalchemy as sa
from alembic import op

revision = "0005_risk"
down_revision = "0004_strategy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "safety_control",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("engaged", sa.Boolean(), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1 AND generation >= 0", name="ck_safety_singleton"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "risk_account_states",
        sa.Column("account_ref", sa.String(length=100), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("mode", sa.String(length=24), nullable=False),
        sa.Column("tracking_epoch", sa.DateTime(timezone=True), nullable=False),
        sa.Column("day_utc", sa.Date(), nullable=False),
        sa.Column("opening_equity", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("opening_cashflow", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("peak_adjusted_equity", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("daily_latched", sa.Boolean(), nullable=False),
        sa.Column("drawdown_latched", sa.Boolean(), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_snapshot_id", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "opening_equity > 0 AND peak_adjusted_equity > 0", name="ck_risk_baseline_values"
        ),
        sa.ForeignKeyConstraint(
            ["last_snapshot_id"],
            ["account_snapshots.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_ref"),
    )
    op.create_table(
        "risk_reservations",
        sa.Column("assessment_id", sa.Integer(), nullable=False),
        sa.Column("account_state_id", sa.Integer(), nullable=False),
        sa.Column("signal_id", sa.Integer(), nullable=False),
        sa.Column("intended_loss", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("margin_required", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("control_generation", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "intended_loss > 0 AND margin_required >= 0", name="ck_reservation_values"
        ),
        sa.ForeignKeyConstraint(
            ["account_state_id"],
            ["risk_account_states.id"],
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["risk_assessments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["signal_id"],
            ["signals.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_state_id", "signal_id", name="uq_account_signal_reservation"),
        sa.UniqueConstraint("assessment_id"),
    )
    op.create_index(
        op.f("ix_risk_reservations_account_state_id"),
        "risk_reservations",
        ["account_state_id"],
        unique=False,
    )
    op.add_column("risk_assessments", sa.Column("command_id", sa.String(length=36), nullable=True))
    op.add_column(
        "risk_assessments", sa.Column("request_sha256", sa.String(length=64), nullable=True)
    )
    op.add_column("risk_assessments", sa.Column("decision_payload", sa.JSON(), nullable=True))
    op.alter_column(
        "risk_assessments", "account_snapshot_id", existing_type=sa.INTEGER(), nullable=True
    )
    op.create_unique_constraint("uq_risk_command", "risk_assessments", ["command_id"])

    op.execute(
        "INSERT INTO safety_control(id, engaged, generation, reason) VALUES (1, true, 1, 'INITIAL_SAFETY_LOCK')"
    )


def downgrade() -> None:
    op.drop_constraint("uq_risk_command", "risk_assessments", type_="unique")
    op.alter_column(
        "risk_assessments", "account_snapshot_id", existing_type=sa.INTEGER(), nullable=False
    )
    op.drop_column("risk_assessments", "decision_payload")
    op.drop_column("risk_assessments", "request_sha256")
    op.drop_column("risk_assessments", "command_id")
    op.drop_index(op.f("ix_risk_reservations_account_state_id"), table_name="risk_reservations")
    op.drop_table("risk_reservations")
    op.drop_table("risk_account_states")
    op.drop_table("safety_control")
