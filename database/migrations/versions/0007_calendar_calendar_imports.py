"""Audited calendar imports and explicit unknown/released event times."""

import sqlalchemy as sa
from alembic import op

revision = "0007_calendar"
down_revision = "0006_models"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "news_events", "scheduled_at", existing_type=sa.DateTime(timezone=True), nullable=True
    )
    op.add_column("news_events", sa.Column("known_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "news_events", sa.Column("released_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "news_events",
        sa.Column("state_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_table(
        "calendar_imports",
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("validation_status", sa.String(16), nullable=False),
        sa.Column("failure_code", sa.String(100), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "validation_status IN ('ACCEPTED','REJECTED')", name="ck_calendar_import_status"
        ),
        sa.CheckConstraint(
            "(validation_status = 'ACCEPTED' AND payload IS NOT NULL AND retrieved_at IS NOT NULL AND failure_code IS NULL) OR (validation_status = 'REJECTED' AND payload IS NULL AND failure_code IS NOT NULL)",
            name="ck_calendar_import_payload",
        ),
    )
    op.create_index("ix_calendar_imports_source", "calendar_imports", ["source"])
    op.create_index("ix_calendar_imports_artifact_sha256", "calendar_imports", ["artifact_sha256"])


def downgrade() -> None:
    op.drop_table("calendar_imports")
    op.drop_column("news_events", "state_verified")
    op.drop_column("news_events", "released_at")
    op.drop_column("news_events", "known_at")
    # Refuses if genuine unknown-time events exist; no timestamp is fabricated.
    op.alter_column(
        "news_events", "scheduled_at", existing_type=sa.DateTime(timezone=True), nullable=False
    )
