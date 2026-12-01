"""add the companion app's logs sent to the administrator

Revision ID: 7c1e5a9d2b40
Revises: 44591ea021c0
Create Date: 2026-12-01

The companion app (0.2.1) can send its own log for the private test's administrator (owner, 2026-12-01). One row per
log sent; the gzip file stays on disk under RECORDINGS_DIR.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "7c1e5a9d2b40"
down_revision: Union[str, Sequence[str], None] = "44591ea021c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "companion_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_id", sa.Integer(), nullable=True),
        sa.Column("app_version", sa.String(length=20), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["token_id"], ["companion_tokens.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_companion_logs_user_id"), "companion_logs", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_companion_logs_user_id"), table_name="companion_logs")
    op.drop_table("companion_logs")
