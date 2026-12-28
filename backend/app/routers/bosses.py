from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import models
from app.db.session import get_db
from app.models.boss import Boss, BossSummary
from app.services import boss_service

router = APIRouter(prefix="/api/bosses", tags=["bosses"])


@router.get("", response_model=list[BossSummary])
def list_bosses(db: Session = Depends(get_db)):
    return boss_service.get_all_bosses(db)


@router.get("/{boss_id}", response_model=Boss)
def get_boss(boss_id: str, db: Session = Depends(get_db)):
    boss = boss_service.get_boss(db, boss_id)
    if boss is None:
        raise HTTPException(status_code=404, detail=f"Boss '{boss_id}' not found")
    return boss


@router.get("/{boss_id}/moves/{move_id}/clip")
def get_move_clip(boss_id: str, move_id: str, user: models.User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """A move's clip for the moveset, for a logged-in user only (owner, 2026-12-27: the clips are game footage, shown
    during the private test to logged-in users only). Range requests are supported, so the browser can seek; the
    browser checks back with the file's ETag rather than keep an old clip under the same address."""
    path = boss_service.move_clip_path(db, boss_id, move_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Clip not found")
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "private, no-cache"})
