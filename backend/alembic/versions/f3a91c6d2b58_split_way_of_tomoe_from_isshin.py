"""split the way of tomoe genichiro from isshin

The site's Isshin, the Sword Saint had the Way of Tomoe Genichiro as phase 1 and Isshin as phases 2-4. From the engine
evidence and the owner's decisions of 2026-12-07 (research/ground_truth/plan_sword_saint_isshin.md, step 5), the Way of
Tomoe Genichiro is a boss of its own, Isshin's phases are 1-3, and Isshin's moveset was rebuilt by the action that hits
(semantic/sword_saint_isshin_moveset.md). Seed sync never deletes rows and runs after the migrations, so this migration
moves the manual attempts, as CLAUDE.md section 45 requires:

- A failed attempt that ended in Isshin's phase 1 (the Way of Tomoe Genichiro) becomes a failed attempt at the new boss,
  and his five moves go with it under their new slugs. No win over him is made up for the attempts that went further.
- Isshin's other attempts move down one phase.
- Seven moves only changed their name and take over their old rows. Two dropped moves were the same as another
  (long-range-wind-attack is Dragon Flash, close-range-full-screen-sweep is Mangetsu) and give it their attempts; two
  cannot be told apart (lightning-slash, distance-slash-phase-3), and their attempts become "not sure".
- A move the new list splits by phase gives its phase 2-3 attempts to the phase 2-3 move; an attempt whose move does not
  exist in its phase any more becomes "not sure".
- Isshin's phase 4 row is deleted.

Revision ID: f3a91c6d2b58
Revises: d2f7a9c41e68
Create Date: 2026-12-07 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision: str = 'f3a91c6d2b58'
down_revision: Union[str, Sequence[str], None] = 'd2f7a9c41e68'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ISSHIN = "(SELECT id FROM bosses WHERE slug = 'isshin-sword-saint')"
TOMOE = "(SELECT id FROM bosses WHERE slug = 'genichiro-way-of-tomoe')"
TOMOE_MOVES = {  # Isshin's old phase-1 row -> the Way of Tomoe Genichiro's move
    "tomoe-mortal-blade-slash": "mortal-blade",
    "tomoe-deaths-thrust": "deaths-thrust",
    "tomoe-floating-passage": "floating-passage",
    "tomoe-perilous-attack-follow-up": "perilous-attack-follow-up",
    "tomoe-perilous-grab": "perilous-grab",
}
RENAMED = {  # old Isshin row -> its new slug
    "ashina-cross-cancel": "cross-cut-short-perilous-sweep",
    "charged-horizontal-force-wave": "mangetsu",
    "three-to-four-hit-combo": "slash-combo",
    "thrust": "perilous-thrust",
    "charged-double-projected-force": "dragon-flash-two-shockwaves",
    "lightning-spear-sweep": "lightning-sweep",
    "lightning-overhead": "lightning-cleave",
}
MERGED = {"long-range-wind-attack": "dragon-flash", "close-range-full-screen-sweep": "mangetsu"}
NOT_SURE = ("lightning-slash", "distance-slash-phase-3")
# the move of phases 2-3 that takes a phase 2-3 attempt of a phase-1 move: slug -> (English, Chinese, type)
LATER = {
    "ichimonji-double": ("ichimonji-double-phases-2-3", "Ichimonji Double (Phases 2-3)", "一文字二连（二/三阶段）", "overhead"),
    "slash-combo": ("slash-combo-phases-2-3", "Slash Combo (Phases 2-3)", "连斩（二/三阶段）", "combo"),
    "perilous-thrust": ("perilous-thrust-phases-2-3", "Perilous Thrust (Phases 2-3)", "危·突刺（二/三阶段）", "thrust"),
    "mangetsu": ("mangetsu-phases-2-3", "Mangetsu (Phases 2-3)", "满月斩（二/三阶段）", "ranged"),
    "distance-slash": ("pursuing-slash", "Pursuing Horizontal Slash", "追击横砍", "combo"),
}
PHASES = {  # the phases of each move an old attempt can have after the steps above (the approved action table)
    **{s: (1,) for s in ("dragon-flash", "ashina-cross", "cross-cut-short-perilous-sweep", "ichimonji-double", "distance-slash",
                         "mangetsu", "slash-combo", "perilous-thrust")},
    **{s: (2, 3) for s in ("leaping-slam", "retreating-sweep", "quad-shot", *(v[0] for v in LATER.values()))},
    **{s: (3,) for s in ("dragon-flash-two-shockwaves", "lightning-sweep", "lightning-cleave")},
}
OLD_ISSHIN = (  # the old seed's Isshin moves (phases 2-4), for the downgrade
    "dragon-flash", "ashina-cross", "ashina-cross-cancel", "ichimonji-double", "distance-slash", "charged-horizontal-force-wave",
    "three-to-four-hit-combo", "thrust", "long-range-wind-attack", "close-range-full-screen-sweep", "charged-double-projected-force",
    "leaping-slam", "retreating-sweep", "quad-shot", "lightning-slash", "lightning-overhead", "lightning-spear-sweep",
    "distance-slash-phase-3",
)


def move(boss: str, slug: str) -> str:
    return f"(SELECT id FROM moves WHERE boss_id = {boss} AND slug = '{slug}')"


def not_sure(where: str) -> None:
    op.execute(f"UPDATE attempts SET failure_move_id = NULL, failure_category = 'not_sure' WHERE {where}")


def rename(boss: str, old: str, new: str) -> None:
    op.execute(
        f"UPDATE moves SET slug = '{new}' WHERE boss_id = {boss} AND slug = '{old}' "
        f"AND NOT EXISTS (SELECT 1 FROM moves m WHERE m.boss_id = {boss} AND m.slug = '{new}')"
    )


def upgrade() -> None:
    """Upgrade data. A fresh database has no bosses yet (the seed is synced after the migrations), and nothing happens."""
    if op.get_bind().scalar(text("SELECT count(*) FROM bosses WHERE slug = 'isshin-sword-saint'")) == 0:
        return
    op.execute(
        f"""
        INSERT INTO bosses (game_id, slug, name, name_zh, location, location_zh)
        SELECT game_id, 'genichiro-way-of-tomoe', 'Genichiro, Way of Tomoe', '巴流 苇名弦一郎', location, location_zh
        FROM bosses WHERE slug = 'isshin-sword-saint'
          AND NOT EXISTS (SELECT 1 FROM bosses WHERE slug = 'genichiro-way-of-tomoe')
        """
    )
    # the Way of Tomoe phase: its failed attempts and its five moves move to the new boss
    op.execute(f"UPDATE attempts SET boss_id = {TOMOE} WHERE boss_id = {ISSHIN} AND phase_reached = 1 AND result = 'failed'")
    for old, new in TOMOE_MOVES.items():
        op.execute(f"DELETE FROM phase_moves WHERE move_id = {move(ISSHIN, old)}")
        op.execute(f"UPDATE moves SET boss_id = {TOMOE}, slug = '{new}' WHERE boss_id = {ISSHIN} AND slug = '{old}'")
    not_sure(f"boss_id = {TOMOE} AND failure_move_id IN (SELECT id FROM moves WHERE boss_id = {ISSHIN})")
    not_sure(f"boss_id = {ISSHIN} AND failure_move_id IN (SELECT id FROM moves WHERE boss_id = {TOMOE})")
    # Isshin's own phases are 1-3
    op.execute(f"UPDATE attempts SET phase_reached = GREATEST(phase_reached - 1, 1) WHERE boss_id = {ISSHIN}")
    for old, new in RENAMED.items():
        rename(ISSHIN, old, new)
    for old, into in MERGED.items():
        op.execute(
            f"UPDATE attempts SET failure_move_id = {move(ISSHIN, into)} "
            f"WHERE failure_move_id = {move(ISSHIN, old)} AND {move(ISSHIN, into)} IS NOT NULL"
        )
    for old in NOT_SURE:
        not_sure(f"failure_move_id = {move(ISSHIN, old)}")
    gone = ", ".join(f"'{s}'" for s in (*MERGED, *NOT_SURE))
    not_sure(f"failure_move_id IN (SELECT id FROM moves WHERE boss_id = {ISSHIN} AND slug IN ({gone}))")  # a merge without a target
    op.execute(f"DELETE FROM moves WHERE boss_id = {ISSHIN} AND slug IN ({gone})")
    # moves the new list splits by phase; the seed fills in the rest of the rows it adds here
    for first, (later, en, zh, kind) in LATER.items():
        op.execute(
            f"""
            INSERT INTO moves (boss_id, slug, name, move_type, name_zh, name_zh_source)
            SELECT {ISSHIN}, '{later}', '{en}', '{kind}', '{zh}', 'translation'
            WHERE NOT EXISTS (SELECT 1 FROM moves WHERE boss_id = {ISSHIN} AND slug = '{later}')
            """
        )
        op.execute(
            f"UPDATE attempts SET failure_move_id = {move(ISSHIN, later)} "
            f"WHERE failure_move_id = {move(ISSHIN, first)} AND phase_reached IN (2, 3)"
        )
    op.execute(
        f"UPDATE attempts SET failure_move_id = {move(ISSHIN, 'dragon-flash-two-shockwaves')} "
        f"WHERE failure_move_id = {move(ISSHIN, 'dragon-flash')} AND phase_reached = 3 "
        f"AND {move(ISSHIN, 'dragon-flash-two-shockwaves')} IS NOT NULL"
    )
    for slug, phases in PHASES.items():
        allowed = ", ".join(map(str, phases))
        not_sure(f"failure_move_id = {move(ISSHIN, slug)} AND phase_reached NOT IN ({allowed})")
    op.execute(f"DELETE FROM boss_phases WHERE boss_id = {ISSHIN} AND phase_number = 4")


def downgrade() -> None:
    """Downgrade data: the Way of Tomoe Genichiro is Isshin's phase 1 again.

    A win over the Way of Tomoe Genichiro alone has no place in the old layout, so the downgrade stops if there is one.
    Attempts with a move the old list does not have become "not sure"; a merged or "not sure" attempt stays as it is. The
    older seed re-creates the deleted moves and Isshin's phase 4 on its next sync.
    """
    bind = op.get_bind()
    if bind.scalar(text("SELECT count(*) FROM bosses WHERE slug = 'isshin-sword-saint'")) == 0:
        return
    if bind.scalar(text(f"SELECT count(*) FROM attempts WHERE boss_id = {TOMOE} AND result = 'victory'")):
        raise RuntimeError("the Way of Tomoe Genichiro has won attempts, which the old layout (Isshin's phase 1) cannot hold")
    for first, (later, *_) in LATER.items():
        op.execute(f"UPDATE attempts SET failure_move_id = {move(ISSHIN, first)} WHERE failure_move_id = {move(ISSHIN, later)}")
    for old, new in RENAMED.items():
        rename(ISSHIN, new, old)
    known = ", ".join(f"'{s}'" for s in OLD_ISSHIN)
    not_sure(f"boss_id = {ISSHIN} AND failure_move_id IN (SELECT id FROM moves WHERE boss_id = {ISSHIN} AND slug NOT IN ({known}))")
    op.execute(f"UPDATE attempts SET phase_reached = phase_reached + 1 WHERE boss_id = {ISSHIN}")
    tomoe_old = ", ".join(f"'{s}'" for s in TOMOE_MOVES.values())
    not_sure(f"boss_id = {TOMOE} AND failure_move_id IN (SELECT id FROM moves WHERE boss_id = {TOMOE} AND slug NOT IN ({tomoe_old}))")
    for old, new in TOMOE_MOVES.items():
        op.execute(f"UPDATE moves SET boss_id = {ISSHIN}, slug = '{old}' WHERE boss_id = {TOMOE} AND slug = '{new}'")
    op.execute(f"UPDATE attempts SET boss_id = {ISSHIN}, phase_reached = 1 WHERE boss_id = {TOMOE}")
    op.execute("DELETE FROM bosses WHERE slug = 'genichiro-way-of-tomoe'")
