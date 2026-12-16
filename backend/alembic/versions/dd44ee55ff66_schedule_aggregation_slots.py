"""Allow one scheduled aggregation run per configured time slot.

Revision ID: dd44ee55ff66
Revises: cc33dd44ee55
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "dd44ee55ff66"
down_revision: str | Sequence[str] | None = "cc33dd44ee55"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "aggregation_runs",
        "scheduled_for",
        existing_type=sa.Date(),
        type_=sa.DateTime(timezone=True),
        postgresql_using="scheduled_for::timestamp AT TIME ZONE 'Asia/Karachi'",
    )


def downgrade() -> None:
    op.alter_column(
        "aggregation_runs",
        "scheduled_for",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.Date(),
        postgresql_using="(scheduled_for AT TIME ZONE 'Asia/Karachi')::date",
    )
