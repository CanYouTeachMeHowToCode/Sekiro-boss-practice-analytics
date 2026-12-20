"""add bosses.position

The site lists bosses in the order of the seed file. They were listed by id, so a boss added later (the Way of Tomoe
Genichiro, 2026-12-07) came after every older one; the owner wants him right before Isshin, the Sword Saint, whose fight
he opens. Seed sync writes each boss's place in the seed file here; until it runs, every boss is 0 and the id decides.

Revision ID: a6d0c4e81f93
Revises: f3a91c6d2b58
Create Date: 2026-12-07 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a6d0c4e81f93'
down_revision: Union[str, Sequence[str], None] = 'f3a91c6d2b58'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('bosses', sa.Column('position', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('bosses', 'position')
