"""add companion tokens and fights

V4 M5 (companion/plan.md, step 4): the companion app's connection tokens (only their SHA-256 hashes), the fights it
uploads, and the move occurrences and failures the worker finds in each fight's log. The logs stay on disk; only their
metadata and paths are stored. No existing table changes.

Revision ID: 554620fb7f17
Revises: b8d4f2a6c913
Create Date: 2026-11-30 01:00:27.909902

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '554620fb7f17'
down_revision: Union[str, Sequence[str], None] = 'b8d4f2a6c913'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('companion_tokens',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_index(op.f('ix_companion_tokens_user_id'), 'companion_tokens', ['user_id'], unique=False)
    op.create_table('fights',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('boss_id', sa.Integer(), nullable=False),
    sa.Column('token_id', sa.Integer(), nullable=True),
    sa.Column('client_fight_id', sa.String(length=64), nullable=False),
    sa.Column('app_version', sa.String(length=20), nullable=False),
    sa.Column('game_sha256', sa.String(length=64), nullable=False),
    sa.Column('game_version', sa.String(length=20), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('storage_path', sa.Text(), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='queued', nullable=False),
    sa.Column('reject_code', sa.String(length=40), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('duration_s', sa.Float(), nullable=True),
    sa.Column('won', sa.Boolean(), nullable=True),
    sa.Column('phase_reached', sa.Integer(), nullable=True),
    sa.Column('from_log_start', sa.Boolean(), nullable=True),
    sa.Column('cut_plays', sa.Integer(), nullable=True),
    sa.Column('reversals', sa.Integer(), nullable=True),
    sa.Column('chain_mismatches', sa.Integer(), nullable=True),
    sa.Column('analysis_version', sa.String(length=40), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status = 'rejected' OR reject_code IS NULL", name='ck_fights_reject_code_only_if_rejected'),
    sa.CheckConstraint("status IN ('queued', 'processing', 'rejected', 'done', 'failed')", name='ck_fights_status'),
    sa.CheckConstraint('phase_reached IS NULL OR phase_reached BETWEEN 1 AND 3', name='ck_fights_phase_reached'),
    sa.ForeignKeyConstraint(['boss_id'], ['bosses.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['token_id'], ['companion_tokens.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'client_fight_id', name='uq_fights_user_id_client_fight_id')
    )
    op.create_index('ix_fights_status', 'fights', ['status'], unique=False)
    op.create_index('ix_fights_user_id_created_at', 'fights', ['user_id', 'created_at'], unique=False)
    op.create_table('fight_failures',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('fight_id', sa.Integer(), nullable=False),
    sa.Column('time_s', sa.Float(), nullable=False),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('phase', sa.Integer(), nullable=False),
    sa.Column('sure', sa.Boolean(), nullable=False),
    sa.Column('move_id', sa.Integer(), nullable=True),
    sa.Column('candidates', sa.JSON(), nullable=False),
    sa.Column('events', sa.JSON(), nullable=False),
    sa.CheckConstraint("type IN ('damage', 'posture_break', 'death')", name='ck_fight_failures_type'),
    sa.CheckConstraint('sure OR move_id IS NULL', name='ck_fight_failures_move_only_if_sure'),
    sa.ForeignKeyConstraint(['fight_id'], ['fights.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['move_id'], ['moves.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_fight_failures_fight_id'), 'fight_failures', ['fight_id'], unique=False)
    op.create_table('fight_occurrences',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('fight_id', sa.Integer(), nullable=False),
    sa.Column('start_s', sa.Float(), nullable=False),
    sa.Column('end_s', sa.Float(), nullable=False),
    sa.Column('first_damage_s', sa.Float(), nullable=False),
    sa.Column('phase', sa.Integer(), nullable=False),
    sa.Column('move_id', sa.Integer(), nullable=True),
    sa.Column('candidates', sa.JSON(), nullable=False),
    sa.Column('animations', sa.JSON(), nullable=False),
    sa.Column('hit', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['fight_id'], ['fights.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['move_id'], ['moves.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_fight_occurrences_fight_id'), 'fight_occurrences', ['fight_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_fight_occurrences_fight_id'), table_name='fight_occurrences')
    op.drop_table('fight_occurrences')
    op.drop_index(op.f('ix_fight_failures_fight_id'), table_name='fight_failures')
    op.drop_table('fight_failures')
    op.drop_index('ix_fights_user_id_created_at', table_name='fights')
    op.drop_index('ix_fights_status', table_name='fights')
    op.drop_table('fights')
    op.drop_index(op.f('ix_companion_tokens_user_id'), table_name='companion_tokens')
    op.drop_table('companion_tokens')
