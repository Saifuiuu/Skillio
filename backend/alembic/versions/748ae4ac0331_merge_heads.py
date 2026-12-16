"""merge heads

Revision ID: 748ae4ac0331
Revises: 8b2d22e10d9f, dd44ee55ff66
Create Date: 2026-12-14 10:45:19.829224

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '748ae4ac0331'
down_revision: Union[str, Sequence[str], None] = ('8b2d22e10d9f', 'dd44ee55ff66')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
