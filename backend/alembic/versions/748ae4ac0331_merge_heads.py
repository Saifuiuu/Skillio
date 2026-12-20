"""merge heads

Revision ID: 748ae4ac0331
Revises: 8b2d22e10d9f, dd44ee55ff66
Create Date: 2026-12-14 10:45:19.829224

"""
from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = '748ae4ac0331'
down_revision: str | Sequence[str] | None = ('8b2d22e10d9f', 'dd44ee55ff66')
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
