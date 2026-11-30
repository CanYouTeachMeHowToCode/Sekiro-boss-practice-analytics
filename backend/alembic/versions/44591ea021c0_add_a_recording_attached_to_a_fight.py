"""add a recording attached to a fight

A player may attach the recording of a fight to its report for a clip of each failure (owner decision, 2026-11-30).
The fight gets the recording's state (the video is kept only until its clips are cut) and where the fight is in it;
each failure gets its clip. Nullable columns only: existing fights have no recording.

Revision ID: 44591ea021c0
Revises: 554620fb7f17
Create Date: 2026-11-30 02:54:26.662203

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '44591ea021c0'
down_revision: Union[str, Sequence[str], None] = '554620fb7f17'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('fight_failures', sa.Column('clip_path', sa.Text(), nullable=True))
    op.add_column('fight_failures', sa.Column('clip_start_s', sa.Float(), nullable=True))
    op.add_column('fights', sa.Column('video_status', sa.String(length=20), nullable=True))
    op.add_column('fights', sa.Column('video_reject_code', sa.String(length=40), nullable=True))
    op.add_column('fights', sa.Column('video_path', sa.Text(), nullable=True))
    op.add_column('fights', sa.Column('video_offset_s', sa.Float(), nullable=True))
    op.add_column('fights', sa.Column('video_matched', sa.Integer(), nullable=True))
    op.add_column('fights', sa.Column('video_error', sa.Text(), nullable=True))
    op.create_check_constraint(
        'ck_fights_video_status', 'fights',
        "video_status IS NULL OR video_status IN ('uploaded', 'aligning', 'attached', 'rejected', 'failed')",
    )
    op.create_check_constraint(
        'ck_fights_video_reject_code_only_if_rejected', 'fights',
        "video_status = 'rejected' OR video_reject_code IS NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_fights_video_reject_code_only_if_rejected', 'fights', type_='check')
    op.drop_constraint('ck_fights_video_status', 'fights', type_='check')
    op.drop_column('fights', 'video_error')
    op.drop_column('fights', 'video_matched')
    op.drop_column('fights', 'video_offset_s')
    op.drop_column('fights', 'video_path')
    op.drop_column('fights', 'video_reject_code')
    op.drop_column('fights', 'video_status')
    op.drop_column('fight_failures', 'clip_start_s')
    op.drop_column('fight_failures', 'clip_path')
