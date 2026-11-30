from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import models
from app.db.session import get_db
from app.models.fight import Fight, FightReport
from app.services import companion_service

# The fights the companion app uploaded, on the site (V4 M5). Every endpoint requires login and only ever covers the
# current user's fights; another user's fight is a 404.
router = APIRouter(prefix="/api/fights", tags=["fights"])


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Fight not found")


@router.get("", response_model=list[Fight])
def list_fights(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return companion_service.list_fights(db, user.id)


@router.get("/{fight_id}", response_model=FightReport)
def get_report(fight_id: str, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    report = companion_service.get_report(db, user.id, fight_id)
    if report is None:
        raise _not_found()
    return report


@router.delete("/{fight_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_fight(fight_id: str, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not companion_service.delete_fight(db, user.id, fight_id):
        raise _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
