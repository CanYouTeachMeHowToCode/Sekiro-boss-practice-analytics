from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth import get_current_user, not_found
from app.db import models
from app.db.session import get_db, get_read_db
from app.models.fight import Fight, FightReport, FightSummary
from app.models.practice import BossPractice
from app.services import companion_service, practice_service

# The fights the companion app uploaded, on the site (V4 M5). Every endpoint requires login and only ever covers the
# current user's fights; another user's fight is a 404.
router = APIRouter(prefix="/api/fights", tags=["fights"])


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Fight not found")


@router.get("", response_model=list[Fight])
def list_fights(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return companion_service.list_fights(db, user.id)


@router.get("/summary", response_model=list[FightSummary])
def summary(user: models.User = Depends(get_current_user), db: Session = Depends(get_read_db)):
    """All of the user's analysed fights added up, one entry per boss (declared before /{fight_id}). Only an
    administrator gets the inferred and unverified responses of the hits (owner, 2026-12-21)."""
    return companion_service.summarize_fights(db, user.id, full=user.is_admin)


@router.get("/practice", response_model=list[BossPractice])
def practice(user: models.User = Depends(get_current_user), db: Session = Depends(get_read_db)):
    """M7 of the user's own fights (research/failure_attribution/plan_m7.md step 2), declared before /{fight_id}. Only
    an administrator's for now (owner, 2026-12-25, D6): for anyone else a 404, as for a path that does not exist."""
    if not user.is_admin:
        raise not_found()
    return practice_service.practice(db, user.id)


@router.get("/{fight_id}", response_model=FightReport)
def get_report(fight_id: str, user: models.User = Depends(get_current_user), db: Session = Depends(get_read_db)):
    report = companion_service.get_report(db, user.id, fight_id, full=user.is_admin)
    if report is None:
        raise _not_found()
    return report


@router.delete("/{fight_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_fight(fight_id: str, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not companion_service.delete_fight(db, user.id, fight_id):
        raise _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{fight_id}/recording", response_model=Fight, status_code=status.HTTP_202_ACCEPTED)
async def attach_recording(
    fight_id: str,
    request: Request,
    filename: str = Query(..., description="The video's file name; its extension says the format."),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The recording of this fight, for a clip of each failure (owner decision, 2026-11-30). The body is the video
    itself, streamed to disk; the worker checks it is this fight, cuts the clips and deletes the video."""
    declared = request.headers.get("content-length")
    try:
        upload = companion_service.FightVideoUpload(db, user.id, fight_id, filename,
                                                    int(declared) if declared and declared.isdigit() else None)
    except LookupError:
        raise _not_found() from None
    except companion_service.UploadError as exc:
        code = 413 if exc.code == "too_large" else 409 if exc.code in ("busy", "not_analysed") else 400
        raise HTTPException(status_code=code, detail={"code": exc.code, "message": str(exc)}) from exc
    try:
        async for chunk in request.stream():
            upload.write(chunk)
        return upload.finish(db)
    except companion_service.UploadError as exc:
        code = 413 if exc.code == "too_large" else 400
        raise HTTPException(status_code=code, detail={"code": exc.code, "message": str(exc)}) from exc
    except Exception:
        upload.abort()
        raise


@router.get("/{fight_id}/failures/{failure_id}/clip")
def get_clip(fight_id: str, failure_id: str, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The failure's clip from the attached recording; Range requests are supported, so the browser can seek."""
    path = companion_service.clip_path(db, user.id, fight_id, failure_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Clip not found")
    return FileResponse(path, media_type="video/mp4")
