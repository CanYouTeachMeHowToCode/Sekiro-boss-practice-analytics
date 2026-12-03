"""rebuild owl father moves

The Owl (Father) moveset was rebuilt from engine evidence by the action that hits (research/ground_truth/semantic/
owl_father_actions.md, approved by the project owner on 2026-12-02). Three moves of the old list do not exist any more,
and seed sync never deletes moves, so this migration decides what happens to their manual attempts, as CLAUDE.md section
45 requires (owner decisions, 2026-12-02):

- shadowfall was the perilous thrust with the two slashes after it. The thrust is now its own move, shadowrush, and
  shadowfall is only the slashes. The old row becomes shadowrush, so its attempts stay with the thrust; the seed adds a new
  shadowfall.
- fire-owl-shadowfall and double-slash-perilous-sweep were split into several moves. Nothing tells which part hit, so their
  attempts become "not sure", and the moves are deleted.

Revision ID: d2f7a9c41e68
Revises: 7c1e5a9d2b40
Create Date: 2026-12-03 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'd2f7a9c41e68'
down_revision: Union[str, Sequence[str], None] = '7c1e5a9d2b40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OWL = "(SELECT id FROM bosses WHERE slug = 'owl-father')"
SPLIT = "('fire-owl-shadowfall', 'double-slash-perilous-sweep')"


def upgrade() -> None:
    """Upgrade data. A fresh database has no moves yet (the seed is synced after the migrations), and nothing happens."""
    op.execute(
        f"""
        UPDATE moves SET slug = 'shadowrush'
        WHERE boss_id = {OWL} AND slug = 'shadowfall'
          AND NOT EXISTS (SELECT 1 FROM moves m WHERE m.boss_id = {OWL} AND m.slug = 'shadowrush')
        """
    )
    op.execute(
        f"""
        UPDATE attempts SET failure_move_id = NULL, failure_category = 'not_sure'
        WHERE failure_move_id IN (SELECT id FROM moves WHERE boss_id = {OWL} AND slug IN {SPLIT})
        """
    )
    op.execute(f"DELETE FROM moves WHERE boss_id = {OWL} AND slug IN {SPLIT}")


def downgrade() -> None:
    """Downgrade data: the thrust is shadowfall again, with the attempts of both moves.

    The "not sure" attempts stay as they are: nothing tells which move they had. The older seed re-creates the two deleted
    moves on its next sync.
    """
    op.execute(
        f"""
        UPDATE attempts SET failure_move_id = r.id
        FROM moves s, moves r
        WHERE attempts.failure_move_id = s.id
          AND s.boss_id = {OWL} AND s.slug = 'shadowfall'
          AND r.boss_id = {OWL} AND r.slug = 'shadowrush'
        """
    )
    op.execute(
        f"""
        DELETE FROM moves WHERE boss_id = {OWL} AND slug = 'shadowfall'
          AND EXISTS (SELECT 1 FROM moves m WHERE m.boss_id = {OWL} AND m.slug = 'shadowrush')
        """
    )
    op.execute(f"UPDATE moves SET slug = 'shadowfall' WHERE boss_id = {OWL} AND slug = 'shadowrush'")
