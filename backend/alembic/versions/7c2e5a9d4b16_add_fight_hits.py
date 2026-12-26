"""add fight_hits

M8 on the site (research/failure_attribution/plan_m8_product.md, item 2): every hit of a fight the companion app sent,
with Wolf's response and its outcomes, linked to its move occurrence and its failure. fights.hits_version says whether
a fight has had the per-hit analysis (the analysis version cannot: fights analysed before it are log-v2 too), and the
events and verdicts that fall to no hit are kept. Existing rows get no hits and NULLs: their reports read as before.

Revision ID: 7c2e5a9d4b16
Revises: a6d0c4e81f93
Create Date: 2026-12-21 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7c2e5a9d4b16'
down_revision: Union[str, Sequence[str], None] = 'a6d0c4e81f93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('fights', sa.Column('hits_version', sa.String(length=40), nullable=True))
    op.add_column('fights', sa.Column('unmatched_responses', sa.JSON(), nullable=True))
    op.add_column('fight_failures', sa.Column('unmatched', sa.JSON(), nullable=True))
    op.create_table('fight_hits',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('fight_id', sa.Integer(), nullable=False),
    sa.Column('occurrence_id', sa.Integer(), nullable=False),
    sa.Column('failure_id', sa.Integer(), nullable=True),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('animation', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('phase', sa.Integer(), nullable=False),
    sa.Column('start_s', sa.Float(), nullable=False),
    sa.Column('end_s', sa.Float(), nullable=False),
    sa.Column('contact_s', sa.Float(), nullable=True),
    sa.Column('response', sa.String(length=20), nullable=False),
    sa.Column('tool', sa.Integer(), nullable=True),
    sa.Column('outcomes', sa.JSON(), nullable=False),
    sa.Column('press_anim', sa.Integer(), nullable=True),
    sa.Column('press_s', sa.Float(), nullable=True),
    sa.Column('press_window', sa.Boolean(), nullable=True),
    sa.Column('repress', sa.String(length=20), nullable=True),
    sa.Column('flags', sa.JSON(), nullable=False),
    sa.CheckConstraint("kind IN ('attack', 'bullet')", name='ck_fight_hits_kind'),
    sa.ForeignKeyConstraint(['failure_id'], ['fight_failures.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['fight_id'], ['fights.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['occurrence_id'], ['fight_occurrences.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('fight_id', 'occurrence_id', 'animation', 'number', 'start_s', name='uq_fight_hits_hit')
    )
    op.create_index(op.f('ix_fight_hits_failure_id'), 'fight_hits', ['failure_id'], unique=False)
    op.create_index(op.f('ix_fight_hits_fight_id'), 'fight_hits', ['fight_id'], unique=False)
    op.create_index(op.f('ix_fight_hits_occurrence_id'), 'fight_hits', ['occurrence_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_fight_hits_occurrence_id'), table_name='fight_hits')
    op.drop_index(op.f('ix_fight_hits_fight_id'), table_name='fight_hits')
    op.drop_index(op.f('ix_fight_hits_failure_id'), table_name='fight_hits')
    op.drop_table('fight_hits')
    op.drop_column('fight_failures', 'unmatched')
    op.drop_column('fights', 'unmatched_responses')
    op.drop_column('fights', 'hits_version')
