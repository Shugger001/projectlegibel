"""Persistent offline model holdout reservations; never trading approval."""

import sqlalchemy as sa
from alembic import op

revision = "0006_models"
down_revision = "0005_risk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_studies",
        sa.Column("study_key", sa.String(64), nullable=False),
        sa.Column("dataset_sha256", sa.String(64), nullable=False),
        sa.Column("input_sha256", sa.String(64), nullable=False),
        sa.Column("implementation_sha256", sa.String(64), nullable=False),
        sa.Column("test_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("test_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=True),
        sa.Column("report", sa.JSON(), nullable=True),
        sa.Column("failure_code", sa.String(100), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("study_key", name="uq_model_studies_study_key"),
        sa.CheckConstraint("test_end > test_start", name="ck_model_study_interval"),
        sa.CheckConstraint(
            "state IN ('RESERVED','EVALUATED','FAILED')", name="ck_model_study_state"
        ),
        sa.CheckConstraint(
            "(state = 'EVALUATED' AND artifact_sha256 IS NOT NULL AND report IS NOT NULL) OR (state <> 'EVALUATED' AND artifact_sha256 IS NULL AND report IS NULL)",
            name="ck_model_study_artifact",
        ),
    )


def downgrade() -> None:
    op.drop_table("model_studies")
