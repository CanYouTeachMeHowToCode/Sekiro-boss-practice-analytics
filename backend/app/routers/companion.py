"""The companion app's side of the site (V4 M5, companion/plan.md step 4).

/api/companion/tokens   the account page: create, list and revoke connection tokens (login required)
/api/companion/fights   the app: upload a fight's log, list the user's fights (connection token required)
/api/companion/version  the app, when it starts: the oldest version the site accepts (no login)
/api/companion/logs     the app: send its own log for the private test's administrator (connection token required)

The app's endpoints take only the token, never the session cookie, so a deployment can let them past a shared site
password (companion/plan.md step 6) without opening anything else.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.auth import get_companion_token, get_current_user
from app.db import models
from app.db.session import get_db
from app.models.fight import CompanionToken, CompanionVersion, Fight, NewCompanionToken, SentLog, UploadedFight
from app.services import companion_service

router = APIRouter(prefix="/api/companion", tags=["companion"])


@router.get("/version", response_model=CompanionVersion)
def version():
    return companion_service.version_info()


@router.post("/tokens", response_model=NewCompanionToken, status_code=status.HTTP_201_CREATED)
def create_token(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The token is in this response only; the site keeps just its hash."""
    return companion_service.create_token(db, user.id)


@router.get("/tokens", response_model=list[CompanionToken])
def list_tokens(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return companion_service.list_tokens(db, user.id)


@router.delete("/tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_token(token_id: str, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not companion_service.revoke_token(db, user.id, token_id):
        raise HTTPException(status_code=404, detail="Token not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/fights", response_model=UploadedFight, status_code=status.HTTP_201_CREATED)
async def upload_fight(
    request: Request,
    response: Response,
    client_fight_id: str = Query(..., description="The app's id for this fight; a retry with the same id is stored once."),
    app_version: str = Query(...),
    game_sha256: str = Query(..., description="SHA-256 of the player's sekiro.exe"),
    started_at: datetime | None = Query(None, description="When the fight started, by the player's clock"),
    boss: str = Query(companion_service.DEFAULT_FIGHT_BOSS,
                      description="The boss the app recorded (its slug); apps before 0.3.0 send none: castle Genichiro"),
    token: models.CompanionToken = Depends(get_companion_token),
    db: Session = Depends(get_db),
):
    """The request body is the fight's log, gzip-compressed, streamed to disk as it arrives."""
    declared = request.headers.get("content-length")
    try:
        game_version = companion_service.check_upload_request(client_fight_id, app_version, game_sha256, boss)
        upload = companion_service.LogUpload(token.user_id, int(declared) if declared and declared.isdigit() else None)
        try:
            async for chunk in request.stream():
                upload.write(chunk)
        except companion_service.UploadError:
            raise
        except Exception:
            upload.abort()
            raise
        result = upload.finish(db, token, client_fight_id, app_version, game_sha256, game_version, started_at, boss)
    except companion_service.UploadError as exc:
        code = 413 if exc.code == "too_large" else 400
        raise HTTPException(status_code=code, detail={"code": exc.code, "message": str(exc)}) from exc
    return result


@router.get("/fights", response_model=list[Fight])
def list_fights(token: models.CompanionToken = Depends(get_companion_token), db: Session = Depends(get_db)):
    return companion_service.list_fights(db, token.user_id)


@router.post("/logs", response_model=SentLog, status_code=status.HTTP_201_CREATED)
async def send_log(
    request: Request,
    app_version: str = Query(...),
    token: models.CompanionToken = Depends(get_companion_token),
    db: Session = Depends(get_db),
):
    """The app's own log (gzip-compressed text), sent by the user for the private test's administrator (app 0.2.1)."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > companion_service.MAX_APP_LOG_BYTES:
            raise HTTPException(status_code=413, detail={"code": "too_large", "message": "The log is larger than the limit"})
    try:
        return companion_service.receive_app_log(db, token, app_version, bytes(body))
    except companion_service.UploadError as exc:
        code = 413 if exc.code == "too_large" else 400
        raise HTTPException(status_code=code, detail={"code": exc.code, "message": str(exc)}) from exc

