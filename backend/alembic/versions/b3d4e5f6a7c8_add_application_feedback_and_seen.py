"""add employer_note and status_seen_at to applications

Revision ID: b3d4e5f6a7c8
Revises: f9e8d7c6b5a4
Create Date: 2027-01-02 16:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b3d4e5f6a7c8"
down_revision: str | Sequence[str] | None = "f9e8d7c6b5a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("applications", sa.Column("employer_note", sa.Text(), nullable=True))
    op.add_column(
        "applications",
        sa.Column("status_seen_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("applications", "status_seen_at")
    op.drop_column("applications", "employer_note")
