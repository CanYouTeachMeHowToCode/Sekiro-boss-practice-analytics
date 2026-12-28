"""add moves.clip_sha256 and moves.clip_same_as_id

Move clips (owner, 2026-12-27): a short clip of each move on the moveset, cut from the owner's own recordings and picked
by the owner. The video stays in a folder on the server (MOVE_CLIPS_DIR), never in the repository or the database; a
move stores only its file's SHA-256, set by the seed sync from seed/move_clips.json. Tomoe Genichiro's moves show castle
Genichiro's clips: clip_same_as_id names the move whose clip it is. No existing row changes; every move starts without
a clip.

Revision ID: 9b4e1c7a2d35
Revises: 7c2e5a9d4b16
Create Date: 2026-12-27 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9b4e1c7a2d35'
down_revision: Union[str, Sequence[str], None] = '7c2e5a9d4b16'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('moves', sa.Column('clip_sha256', sa.String(length=64), nullable=True))
    op.add_column('moves', sa.Column('clip_same_as_id', sa.Integer(), nullable=True))
    op.create_foreign_key('moves_clip_same_as_id_fkey', 'moves', 'moves', ['clip_same_as_id'], ['id'],
                          ondelete='SET NULL')
    op.create_check_constraint('ck_moves_clip_sha256', 'moves', "clip_sha256 IS NULL OR clip_sha256 ~ '^[0-9a-f]{64}$'")
    op.create_check_constraint('ck_moves_clip_same_as_has_clip', 'moves',
                               'clip_same_as_id IS NULL OR clip_sha256 IS NOT NULL')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_moves_clip_same_as_has_clip', 'moves', type_='check')
    op.drop_constraint('ck_moves_clip_sha256', 'moves', type_='check')
    op.drop_constraint('moves_clip_same_as_id_fkey', 'moves', type_='foreignkey')
    op.drop_column('moves', 'clip_same_as_id')
    op.drop_column('moves', 'clip_sha256')
