"""Add configurable source chains, run triggers, and global run claims.

Revision ID: cc33dd44ee55
Revises: bb22cc33dd44
Create Date: 2026-11-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "cc33dd44ee55"
down_revision: str | Sequence[str] | None = "bb22cc33dd44"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "aggregation_runs",
        sa.Column("trigger", sa.String(length=16), server_default="manual", nullable=False),
    )
    op.add_column(
        "aggregated_job_sources",
        sa.Column("last_snapshot_on", sa.Date(), nullable=True),
    )
    op.create_table(
        "aggregation_source_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_key", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("needs_config", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "auto_enable_on_resolve",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "adapters", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "needs_attention", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("attention_reason", sa.Text(), nullable=True),
        sa.Column(
            "consecutive_failures", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column("is_paused", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_key", name="uq_aggregation_source_records_key"),
    )
    op.create_index(
        "ix_aggregation_source_records_enabled",
        "aggregation_source_records",
        ["enabled"],
    )
    op.create_index(
        "ix_aggregation_source_records_needs_attention",
        "aggregation_source_records",
        ["needs_attention"],
    )
    op.create_table(
        "aggregation_locks",
        sa.Column("lock_name", sa.String(length=40), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_startup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("lock_name"),
    )


def downgrade() -> None:
    op.drop_table("aggregation_locks")
    op.drop_index(
        "ix_aggregation_source_records_needs_attention",
        table_name="aggregation_source_records",
    )
    op.drop_index(
        "ix_aggregation_source_records_enabled",
        table_name="aggregation_source_records",
    )
    op.drop_table("aggregation_source_records")
    op.drop_column("aggregated_job_sources", "last_snapshot_on")
    op.drop_column("aggregation_runs", "trigger")
