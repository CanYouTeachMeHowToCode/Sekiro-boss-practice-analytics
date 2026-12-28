import os
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db import models as db
from app.models.boss import Boss, BossMove, BossPhase, BossSummary


def get_all_bosses(session: Session) -> list[BossSummary]:
    rows = session.scalars(select(db.Boss).order_by(db.Boss.position, db.Boss.id))
    return [
        BossSummary(
            id=b.slug, name=b.name, name_zh=b.name_zh, location=b.location, location_zh=b.location_zh, crest=b.crest
        )
        for b in rows
    ]


def get_boss_row(session: Session, boss_slug: str) -> db.Boss | None:
    return session.scalar(select(db.Boss).where(db.Boss.slug == boss_slug))


def get_boss(session: Session, boss_slug: str) -> Boss | None:
    boss = session.scalar(
        select(db.Boss)
        .where(db.Boss.slug == boss_slug)
        .options(
            selectinload(db.Boss.game),
            selectinload(db.Boss.phases).selectinload(db.BossPhase.move_links).selectinload(db.PhaseMove.move)
            .selectinload(db.Move.clip_same_as).selectinload(db.Move.boss),
        )
    )
    if boss is None:
        return None
    return Boss(
        id=boss.slug,
        name=boss.name,
        name_zh=boss.name_zh,
        game=boss.game.slug,
        location=boss.location,
        location_zh=boss.location_zh,
        source_name=boss.source_name,
        source_url=boss.source_url,
        crest=boss.crest,
        phases=[
            BossPhase(
                phase_number=phase.phase_number,
                name=phase.name,
                name_zh=phase.name_zh,
                moves=[
                    BossMove(
                        id=link.move.slug,
                        name=link.move.name,
                        move_type=link.move.move_type,
                        description=link.move.description,
                        telegraph=link.move.telegraph,
                        counter=link.move.counter,
                        common_mistakes=link.move.common_mistakes,
                        name_zh=link.move.name_zh,
                        description_zh=link.move.description_zh,
                        telegraph_zh=link.move.telegraph_zh,
                        counter_zh=link.move.counter_zh,
                        common_mistakes_zh=link.move.common_mistakes_zh,
                        source_name=link.move.source_name,
                        source_url=link.move.source_url,
                        name_zh_source=link.move.name_zh_source,
                        name_zh_source_url=link.move.name_zh_source_url,
                        has_clip=link.move.clip_sha256 is not None,
                        clip_same_as=(f"{link.move.clip_same_as.boss.slug}/{link.move.clip_same_as.slug}"
                                      if link.move.clip_same_as else None),
                    )
                    for link in phase.move_links
                ],
            )
            for phase in boss.phases
        ],
    )


def move_clips_dir() -> Path:
    """Where the move clips are, named <sha256>.mp4: a folder on the server, never in the image (deploy/README.md)."""
    return Path(os.environ.get("MOVE_CLIPS_DIR", "data/move-clips"))


def move_clip_path(session: Session, boss_slug: str, move_slug: str) -> Path | None:
    """The file of a move's clip, or None when the move has no clip or its file is not there. The path comes from the
    database's hash only, never from the request."""
    sha = session.scalar(
        select(db.Move.clip_sha256).join(db.Boss, db.Move.boss_id == db.Boss.id)
        .where(db.Boss.slug == boss_slug, db.Move.slug == move_slug))
    if sha is None:
        return None
    path = move_clips_dir() / f"{sha}.mp4"
    return path if path.is_file() else None


def get_move_row(session: Session, boss_id: int, move_slug: str) -> db.Move | None:
    return session.scalar(select(db.Move).where(db.Move.boss_id == boss_id, db.Move.slug == move_slug))


def phase_exists(session: Session, boss_id: int, phase_number: int) -> bool:
    return (
        session.scalar(
            select(db.BossPhase.id).where(db.BossPhase.boss_id == boss_id, db.BossPhase.phase_number == phase_number)
        )
        is not None
    )


def move_appears_in_phase(session: Session, boss_id: int, phase_number: int, move_id: int) -> bool:
    return (
        session.scalar(
            select(db.PhaseMove.move_id)
            .join(db.BossPhase)
            .where(
                db.BossPhase.boss_id == boss_id,
                db.BossPhase.phase_number == phase_number,
                db.PhaseMove.move_id == move_id,
            )
        )
        is not None
    )


def final_phase_number(session: Session, boss_id: int) -> int:
    return session.scalar(select(func.max(db.BossPhase.phase_number)).where(db.BossPhase.boss_id == boss_id))
