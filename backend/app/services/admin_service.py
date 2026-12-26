"""The read-only admin view of every user's recordings (owner decision, 2026-11-18) and of the fights the companion
app sent (V4 M5, owner, 2026-11-30).

A deliberate exception to per-user isolation (CLAUDE.md 7.3), for the private test: an admin may list every recording
and open any report and clip, but nothing here changes, deletes or reassigns anything. Who is an admin is checked by
the router (app.auth.get_admin_user); the reports are built by the same code as the owner's (recording_service).
"""

import gzip
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db import models as db
from app.models.fight import AdminCompanionLog, AdminFight, AdminFightReport, AdminUser, AdminUserSummary
from app.models.recording import AdminRecording, AdminRecordingReport
from app.services import companion_service, practice_service, recording_service

# statuses the worker has not finished with, listed first in the order the worker takes them
ACTIVE = ("uploaded", "checking", "queued", "processing")


def _to_admin(row: db.Recording) -> AdminRecording:
    return AdminRecording(
        **recording_service.to_schema(row).model_dump(), owner=row.user.username, error=row.error
    )


def list_recordings(session: Session) -> list[AdminRecording]:
    """Every recording: those still waiting or being analysed first, oldest first (the worker's order), then the
    rest, newest first."""
    rows = list(
        session.scalars(
            select(db.Recording).options(selectinload(db.Recording.boss), selectinload(db.Recording.user))
        )
    )
    active = sorted((r for r in rows if r.status in ACTIVE), key=lambda r: (r.created_at, r.id))
    finished = sorted((r for r in rows if r.status not in ACTIVE), key=lambda r: (r.created_at, r.id), reverse=True)
    return [_to_admin(r) for r in active + finished]


def _find(session: Session, recording_id: str) -> db.Recording | None:
    if not recording_id.isdigit():
        return None
    return session.scalar(
        recording_service.report_query()
        .options(selectinload(db.Recording.user))
        .where(db.Recording.id == int(recording_id))
    )


def get_report(session: Session, recording_id: str) -> AdminRecordingReport | None:
    """Any user's recording report, or None when there is no such recording."""
    row = _find(session, recording_id)
    if row is None:
        return None
    return AdminRecordingReport(**recording_service.build_report(row).model_dump(), owner=row.user.username)


def clip_path(session: Session, recording_id: str, failure_id: str) -> Path | None:
    """The clip of one failure of any user's recording, or None."""
    row = _find(session, recording_id)
    return recording_service.failure_clip(session, row, failure_id) if row else None


# statuses of a fight the worker has not finished with
ACTIVE_FIGHTS = ("queued", "processing")


def _checks(row: db.Fight) -> dict:
    return {"error": row.error, "cut_plays": row.cut_plays, "reversals": row.reversals,
            "chain_mismatches": row.chain_mismatches, "video_offset_s": row.video_offset_s,
            "video_matched": row.video_matched, "video_error": row.video_error}


def list_fights(session: Session) -> list[AdminFight]:
    """Every fight: those still waiting or being analysed first, oldest first (the worker's order), then the rest,
    newest first."""
    rows = list(session.scalars(select(db.Fight).options(selectinload(db.Fight.boss), selectinload(db.Fight.user))))
    active = sorted((r for r in rows if r.status in ACTIVE_FIGHTS), key=lambda r: (r.created_at, r.id))
    finished = sorted((r for r in rows if r.status not in ACTIVE_FIGHTS), key=lambda r: (r.created_at, r.id),
                      reverse=True)
    return [AdminFight(**companion_service.to_schema(r).model_dump(), owner=r.user.username, size_bytes=r.size_bytes,
                       **_checks(r))
            for r in active + finished]


def get_fight_report(session: Session, fight_id: str) -> AdminFightReport | None:
    """Any user's fight report, or None when there is no such fight."""
    if not fight_id.isdigit():
        return None
    row = session.scalar(companion_service.report_query().options(selectinload(db.Fight.user))
                         .where(db.Fight.id == int(fight_id)))
    if row is None:
        return None
    return AdminFightReport(**companion_service.build_report(row, full=True).model_dump(), owner=row.user.username,
                            **_checks(row))


def fight_clip_path(session: Session, fight_id: str, failure_id: str) -> Path | None:
    """The clip of one failure of any user's fight, or None."""
    row = session.get(db.Fight, int(fight_id)) if fight_id.isdigit() else None
    return companion_service.failure_clip(session, row, failure_id)


def list_app_logs(session: Session) -> list[AdminCompanionLog]:
    """Every log the companion app sent, newest first."""
    rows = session.scalars(select(db.CompanionLog).options(selectinload(db.CompanionLog.user))
                           .order_by(db.CompanionLog.created_at.desc(), db.CompanionLog.id.desc()))
    return [AdminCompanionLog(id=str(r.id), owner=r.user.username, app_version=r.app_version, size_bytes=r.size_bytes,
                              created_at=r.created_at) for r in rows]


def app_log_text(session: Session, log_id: str) -> tuple[str, str] | None:
    """One log the app sent, as text, with its owner's name; None when there is no such log (or its file is gone)."""
    if not log_id.isdigit():
        return None
    row = session.get(db.CompanionLog, int(log_id))
    if row is None:
        return None
    path = recording_service.recordings_dir() / row.storage_path
    if not path.is_file():
        return None
    return row.user.username, gzip.decompress(path.read_bytes()).decode("utf-8")


def list_users(session: Session) -> list[AdminUser]:
    """Every user, with how many recordings and fights they sent, those who sent the most first."""
    recordings = dict(session.execute(select(db.Recording.user_id, func.count()).group_by(db.Recording.user_id)).all())
    fights = dict(session.execute(select(db.Fight.user_id, func.count()).group_by(db.Fight.user_id)).all())
    users = [AdminUser(id=str(u.id), username=u.username, is_admin=u.is_admin, recordings=recordings.get(u.id, 0),
                       fights=fights.get(u.id, 0)) for u in session.scalars(select(db.User))]
    users.sort(key=lambda u: (-(u.recordings + u.fights), u.username))
    return users


def user_practice(session: Session, user_id: str):
    """(username, M7 of one user's fights: practice_service.practice()), only ever that user's; None when there is no
    such user."""
    if not user_id.isdigit():
        return None
    user = session.get(db.User, int(user_id))
    if user is None:
        return None
    return user.username, practice_service.practice(session, user.id)


def summarize_user(session: Session, user_id: str) -> AdminUserSummary | None:
    """One user's fights and recordings, each summed as for the user (companion_service.summarize_fights,
    recording_service.summarize_recordings), only ever that user's; None when there is no such user."""
    if not user_id.isdigit():
        return None
    user = session.get(db.User, int(user_id))
    if user is None:
        return None
    return AdminUserSummary(user_id=str(user.id), username=user.username,
                            fights=companion_service.summarize_fights(session, user.id, full=True),
                            recordings=recording_service.summarize_recordings(session, user.id))
