import logging

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.auth import get_admin_user, not_found
from app.db import models
from app.db.session import get_db, get_read_db
from app.models.fight import AdminCompanionLog, AdminFight, AdminFightReport, AdminUser, AdminUserSummary
from app.models.practice import BossPractice
from app.models.recording import AdminRecording, AdminRecordingReport
from app.services import admin_service

# The read-only admin view (owner decision, 2026-11-18): GET only. For anyone but an admin every path here is a 404,
# exactly like a path that does not exist.
router = APIRouter(prefix="/api/admin", tags=["admin"])

log = logging.getLogger("app.admin")


@router.get("/recordings", response_model=list[AdminRecording])
def list_recordings(admin: models.User = Depends(get_admin_user), db: Session = Depends(get_db)):
    return admin_service.list_recordings(db)


@router.get("/recordings/{recording_id}", response_model=AdminRecordingReport)
def get_report(recording_id: str, admin: models.User = Depends(get_admin_user), db: Session = Depends(get_db)):
    report = admin_service.get_report(db, recording_id)
    if report is None:
        raise not_found()
    log.info("admin %s viewed the report of recording %s (owner %s)", admin.username, recording_id, report.owner)
    return report


@router.get("/recordings/{recording_id}/failures/{failure_id}/clip")
def get_clip(
    recording_id: str, failure_id: str, admin: models.User = Depends(get_admin_user), db: Session = Depends(get_db)
):
    path = admin_service.clip_path(db, recording_id, failure_id)
    if path is None:
        raise not_found()
    log.info("admin %s viewed clip %s of recording %s", admin.username, failure_id, recording_id)
    return FileResponse(path, media_type="video/mp4")


@router.get("/fights", response_model=list[AdminFight])
def list_fights(admin: models.User = Depends(get_admin_user), db: Session = Depends(get_db)):
    return admin_service.list_fights(db)


@router.get("/fights/{fight_id}", response_model=AdminFightReport)
def get_fight_report(fight_id: str, admin: models.User = Depends(get_admin_user), db: Session = Depends(get_read_db)):
    report = admin_service.get_fight_report(db, fight_id)
    if report is None:
        raise not_found()
    log.info("admin %s viewed the report of fight %s (owner %s)", admin.username, fight_id, report.owner)
    return report


@router.get("/fights/{fight_id}/failures/{failure_id}/clip")
def get_fight_clip(
    fight_id: str, failure_id: str, admin: models.User = Depends(get_admin_user), db: Session = Depends(get_db)
):
    path = admin_service.fight_clip_path(db, fight_id, failure_id)
    if path is None:
        raise not_found()
    log.info("admin %s viewed clip %s of fight %s", admin.username, failure_id, fight_id)
    return FileResponse(path, media_type="video/mp4")


@router.get("/companion-logs", response_model=list[AdminCompanionLog])
def list_companion_logs(admin: models.User = Depends(get_admin_user), db: Session = Depends(get_db)):
    return admin_service.list_app_logs(db)


@router.get("/companion-logs/{log_id}", response_class=PlainTextResponse)
def get_companion_log(log_id: str, admin: models.User = Depends(get_admin_user), db: Session = Depends(get_db)):
    found = admin_service.app_log_text(db, log_id)
    if found is None:
        raise not_found()
    owner, text = found
    log.info("admin %s viewed companion log %s (owner %s)", admin.username, log_id, owner)
    return PlainTextResponse(text)


@router.get("/users", response_model=list[AdminUser])
def list_users(admin: models.User = Depends(get_admin_user), db: Session = Depends(get_db)):
    return admin_service.list_users(db)


@router.get("/users/{user_id}/summary", response_model=AdminUserSummary)
def user_summary(user_id: str, admin: models.User = Depends(get_admin_user), db: Session = Depends(get_read_db)):
    """One user's fights and recordings summed up, read-only (owner, 2026-12-01)."""
    summary = admin_service.summarize_user(db, user_id)
    if summary is None:
        raise not_found()
    log.info("admin %s viewed the summary of user %s (%s)", admin.username, user_id, summary.username)
    return summary


@router.get("/users/{user_id}/practice", response_model=list[BossPractice])
def user_practice(user_id: str, admin: models.User = Depends(get_admin_user), db: Session = Depends(get_read_db)):
    """M7 of one user's fights, read-only (plan_m7.md step 2; owner, 2026-12-25, D6)."""
    found = admin_service.user_practice(db, user_id)
    if found is None:
        raise not_found()
    username, practice = found
    log.info("admin %s viewed the practice counts of user %s (%s)", admin.username, user_id, username)
    return practice
