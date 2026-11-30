"""Add a per-day claim for scheduled aggregation runs.

Revision ID: bb22cc33dd44
Revises: aa11bb22cc33
Create Date: 2026-03-20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "bb22cc33dd44"
down_revision: str | Sequence[str] | None = "aa11bb22cc33"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "aggregation_runs",
        sa.Column("scheduled_for", sa.Date(), nullable=True),
    )
    op.create_index(
        "ix_aggregation_runs_scheduled_for",
        "aggregation_runs",
        ["scheduled_for"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_aggregation_runs_scheduled_for",
        table_name="aggregation_runs",
    )
    op.drop_column("aggregation_runs", "scheduled_for")
