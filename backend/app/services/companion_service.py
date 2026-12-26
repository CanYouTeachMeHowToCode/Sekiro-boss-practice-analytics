"""The companion app's connection tokens, the fights it uploads, and their reports (V4 M5, companion/plan.md step 4).

Tokens: the user creates one on the account page and pastes it into the app once. It is shown only then; the
database keeps its SHA-256 hash, as for sessions. A token can upload fights and list the user's own fights, nothing
else; revoking it stops it at once. The app never sees the user's password.

Uploads: the app sends one fight's log at a time, gzip-compressed, with its own id for the fight (a retried upload of
the same fight is stored once), its version, and the SHA-256 of the player's sekiro.exe (only 1.06 is supported,
SUPPORTED_GAMES). The log is streamed to a `.part` file under RECORDINGS_DIR/fights/<user>/ and checked before it is
kept: it must be gzip, decompress to at most MAX_LOG_TEXT_BYTES (a fight of an hour is far below it; it guards the
worker's memory against a crafted file), and start with the columns the analysis reads (LOG_COLUMNS). The worker then
analyses it (app/worker/jobs.py).

Recordings for clips (owner decision, 2026-11-30): once a fight is analysed, its owner may attach the recording of
it. The worker checks the video's format, lines its HP bar up with Wolf's HP drops in the log (a video of another
attempt, another boss or anything else is turned away), cuts a clip around each failure and deletes the video, so only
the clips stay. The moves and failures always come from the log.

Every function that looks up fights takes the current user's id and only ever reads or changes that user's fights:
another user's fight behaves exactly like one that does not exist.
"""

import hashlib
import os
import re
import secrets
import shutil
import uuid
import zlib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db import models as db
from app.models.fight import (
    CompanionToken,
    CompanionVersion,
    FailureTypeCounts,
    Fight,
    FightFailure,
    FightHit,
    FightOccurrence,
    FightReport,
    FightStatus,
    FightSummary,
    HitSource,
    MoveCount,
    MoveHitCount,
    MoveHitRow,
    NewCompanionToken,
    SentLog,
    UploadedFight,
)
from app.models.recording import FailureEvent, FailureType, MoveCandidate
from app.services.recording_service import VIDEO_SUFFIXES, max_upload_bytes, recordings_dir

TOKEN_PREFIX = "sbpa_"
MAX_LOG_BYTES = 50 * 1024**2             # compressed; a 7-minute fight is about 1 MB
MAX_LOG_TEXT_BYTES = 400 * 1024**2       # decompressed
# what the analysis reads (analysis/sekiro_analysis/gamelog/fights.py), in the order the app writes them
LOG_COLUMNS = ["t_perf", "t_unix", "who", "chr", "entity", "npc_param", "think_param", "locked", "hp", "hpmax", "post",
               "postmax", "x", "y", "z", "raw"]
# sekiro.exe by SHA-256: the versions the analysis supports (the owner's 1.06, companion/plan.md)
SUPPORTED_GAMES = {"637aca527538c0ec6e1f136c8ed66046e95dfbdbb1f51926e134d9916398b856": "1.06"}
MIN_APP_VERSION = "0.1.0"
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
# the app's own log, sent for the administrator (app 0.2.1): the app sends at most about 2 MB of text, a few hundred KB
# compressed, under nginx's default 1 MB body limit
MAX_APP_LOG_BYTES = 1024**2               # compressed
MAX_APP_LOG_TEXT_BYTES = 8 * 1024**2      # decompressed
CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class UploadError(ValueError):
    """An upload that cannot be accepted; `code` is what the app shows (and the site translates)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def min_app_version() -> str:
    return os.environ.get("COMPANION_MIN_VERSION", MIN_APP_VERSION)


def version_info() -> CompanionVersion:
    return CompanionVersion(min_version=min_app_version(), download_url=os.environ.get("COMPANION_DOWNLOAD_URL") or None)


def _version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


# ---------------------------------------------------------------------------------------------------------- tokens


def _token_schema(row: db.CompanionToken) -> CompanionToken:
    return CompanionToken(id=str(row.id), created_at=row.created_at, last_used_at=row.last_used_at,
                          revoked=row.revoked_at is not None)


def create_token(session: Session, user_id: int) -> NewCompanionToken:
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = db.CompanionToken(user_id=user_id, token_hash=hash_token(token))
    session.add(row)
    session.commit()
    session.refresh(row)
    return NewCompanionToken(**_token_schema(row).model_dump(), token=token)


def list_tokens(session: Session, user_id: int) -> list[CompanionToken]:
    rows = session.scalars(select(db.CompanionToken).where(db.CompanionToken.user_id == user_id)
                           .order_by(db.CompanionToken.created_at.desc(), db.CompanionToken.id.desc()))
    return [_token_schema(r) for r in rows]


def revoke_token(session: Session, user_id: int, token_id: str) -> bool:
    if not token_id.isdigit():
        return False
    row = session.scalar(select(db.CompanionToken).where(db.CompanionToken.id == int(token_id),
                                                         db.CompanionToken.user_id == user_id))
    if row is None:
        return False
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        session.commit()
    return True


def token_owner(session: Session, token: str) -> db.CompanionToken | None:
    """The live token row for a token the app sent (None when unknown or revoked); notes when it was last used."""
    if not token.startswith(TOKEN_PREFIX):
        return None
    row = session.scalar(select(db.CompanionToken).where(db.CompanionToken.token_hash == hash_token(token)))
    if row is None or row.revoked_at is not None:
        return None
    row.last_used_at = datetime.now(timezone.utc)
    session.commit()
    return row


# --------------------------------------------------------------------------------------------------------- uploads


def fights_dir() -> Path:
    return recordings_dir() / "fights"


# The bosses whose fights the log analysis knows (sekiro_analysis.gamelog.bosses.BOSSES; the backend's tests check they
# agree, since this image does not hold the analysis package). An upload names its boss; apps before 0.3.0 name none.
FIGHT_BOSSES = ("genichiro-ashina", "owl-father", "genichiro-way-of-tomoe", "isshin-sword-saint")
DEFAULT_FIGHT_BOSS = "genichiro-ashina"


def check_upload_request(client_fight_id: str, app_version: str, game_sha256: str,
                         boss: str = DEFAULT_FIGHT_BOSS) -> str:
    """The game version of a valid upload request, or UploadError."""
    if not CLIENT_ID_RE.match(client_fight_id or ""):
        raise UploadError("bad_request", "client_fight_id must be 8-64 letters, digits or dashes")
    if not VERSION_RE.match(app_version or ""):
        raise UploadError("bad_request", "app_version must look like 1.2.3")
    if _version_tuple(app_version) < _version_tuple(min_app_version()):
        raise UploadError("app_too_old", f"This version of the app is too old; {min_app_version()} or newer is needed")
    game = SUPPORTED_GAMES.get((game_sha256 or "").lower())
    if game is None:
        raise UploadError("unsupported_game", "Only Sekiro 1.06 without mods is supported")
    if boss not in FIGHT_BOSSES:
        # not unsupported_game: an app newer than the site keeps such a log until the site knows the boss
        raise UploadError("unsupported_boss", f"The site does not analyse fights of {boss!r} yet")
    return game


def check_log(path: Path) -> None:
    """UploadError unless the file is gzip, decompresses to at most MAX_LOG_TEXT_BYTES and has the analysis's
    columns. Read in pieces, so a crafted file never has to fit in memory."""
    inflate = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
    total, head = 0, b""
    try:
        with open(path, "rb") as fh:
            while chunk := fh.read(1024 * 1024):
                piece = inflate.decompress(chunk, MAX_LOG_TEXT_BYTES + 1 - total)
                while True:
                    total += len(piece)
                    if total > MAX_LOG_TEXT_BYTES:
                        raise UploadError("too_large", "The log is larger than the limit once decompressed")
                    if len(head) < 4096:
                        head += piece[:4096 - len(head)]
                    if not inflate.unconsumed_tail:
                        break
                    piece = inflate.decompress(inflate.unconsumed_tail, MAX_LOG_TEXT_BYTES + 1 - total)
            if not inflate.eof:
                raise UploadError("not_a_log", "The log is cut off")
            # one gzip member only: the size check above read the first one, and the worker would read them all
            if inflate.unused_data:
                raise UploadError("not_a_log", "The log has data after its end")
    except zlib.error as exc:
        raise UploadError("not_a_log", "The upload is not a gzip-compressed log") from exc
    first = head.split(b"\n", 1)[0].decode("utf-8", errors="replace").strip().lstrip("﻿")
    if first.split(",") != LOG_COLUMNS:
        raise UploadError("not_a_log", "The log does not have the expected columns")


class LogUpload:
    """One fight's log being written to disk: `write` each chunk as it arrives, then `finish` to record it."""

    def __init__(self, user_id: int, declared_size: int | None):
        if declared_size is not None and declared_size > MAX_LOG_BYTES:
            raise UploadError("too_large", "The log is larger than the upload limit")
        self.user_id = user_id
        self.relative = Path("fights") / str(user_id) / f"{uuid.uuid4().hex}.csv.gz"
        self.path = recordings_dir() / self.relative
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.part = self.path.with_name(self.path.name + ".part")
        self.file = open(self.part, "wb")
        self.size, self.hash = 0, hashlib.sha256()

    def write(self, chunk: bytes) -> None:
        self.size += len(chunk)
        if self.size > MAX_LOG_BYTES:
            self.abort()
            raise UploadError("too_large", "The log is larger than the upload limit")
        self.hash.update(chunk)
        self.file.write(chunk)

    def abort(self) -> None:
        self.file.close()
        self.part.unlink(missing_ok=True)

    def finish(self, session: Session, token: db.CompanionToken, client_fight_id: str, app_version: str,
               game_sha256: str, game_version: str, started_at: datetime | None,
               boss_slug: str = DEFAULT_FIGHT_BOSS) -> UploadedFight:
        self.file.close()
        existing = session.scalar(select(db.Fight).where(db.Fight.user_id == self.user_id,
                                                         db.Fight.client_fight_id == client_fight_id))
        if existing is not None:                 # a retry of a fight already stored
            self.part.unlink(missing_ok=True)
            return _uploaded(existing)
        try:
            if self.size == 0:
                raise UploadError("not_a_log", "The upload is empty")
            check_log(self.part)
        except UploadError:
            self.part.unlink(missing_ok=True)
            raise
        os.replace(self.part, self.path)
        boss = session.scalar(select(db.Boss).where(db.Boss.slug == boss_slug))
        row = db.Fight(user_id=self.user_id, boss_id=boss.id, token_id=token.id, client_fight_id=client_fight_id,
                       app_version=app_version, game_sha256=game_sha256.lower(), game_version=game_version,
                       started_at=started_at, storage_path=self.relative.as_posix(), size_bytes=self.size,
                       sha256=self.hash.hexdigest(), status="queued")
        session.add(row)
        session.commit()
        session.refresh(row)
        return _uploaded(row)


def _uploaded(row: db.Fight) -> UploadedFight:
    return UploadedFight(id=str(row.id), status=FightStatus(row.status), report_path=f"/fights/{row.id}")


# ---------------------------------------------------------------------------------------------- fights and reports


def to_schema(row: db.Fight) -> Fight:
    return Fight(
        id=str(row.id), boss_id=row.boss.slug, status=FightStatus(row.status), reject_code=row.reject_code,
        started_at=row.started_at, duration_s=row.duration_s, won=row.won, phase_reached=row.phase_reached,
        from_log_start=row.from_log_start, app_version=row.app_version, game_version=row.game_version,
        analysis_version=row.analysis_version, created_at=row.created_at, processed_at=row.processed_at,
        video_status=row.video_status, video_reject_code=row.video_reject_code,
    )


def _own(session: Session, user_id: int, fight_id: str) -> db.Fight | None:
    if not fight_id.isdigit():
        return None
    return session.scalar(select(db.Fight).where(db.Fight.id == int(fight_id), db.Fight.user_id == user_id))


def list_fights(session: Session, user_id: int) -> list[Fight]:
    rows = session.scalars(select(db.Fight).where(db.Fight.user_id == user_id)
                           .options(selectinload(db.Fight.boss))
                           .order_by(db.Fight.created_at.desc(), db.Fight.id.desc()))
    return [to_schema(r) for r in rows]


def report_query():
    """The fight with everything its report shows (also used by the admin view)."""
    return select(db.Fight).options(
        selectinload(db.Fight.boss),
        selectinload(db.Fight.failures).selectinload(db.FightFailure.move),
        selectinload(db.Fight.occurrences).selectinload(db.FightOccurrence.move),
        selectinload(db.Fight.hits),
    )


# M8 on the site (research/failure_attribution/plan_m8_product.md, item 3). The responses that are the game's own
# settlement; every other response is inferred from what Wolf last began.
VERDICTS = frozenset({"deflect", "guard", "mikiri", "lightning"})
# the inferred and unverified responses together, as a viewer who is not an administrator gets them (owner, 2026-12-21)
OTHER = "other"


def hit_source(response: str, repress: str | None, flags) -> HitSource:
    """What a hit's response rests on (plan section 3.2): unverified when it is unclear, a deflect pressed again in the
    frame of the hit that nothing settled, an animation of Wolf's the class table lacks, or a deflect or guard his death
    hid (flag died: a rule gave the response, not the game's animation; owner, 2026-12-25); else the game's verdict or
    an inference."""
    flags = flags or ()
    if response == "unclear" or repress == "unsettled" or "unknown" in flags or "died" in flags:
        return HitSource.UNVERIFIED
    return HitSource.VERDICT if response in VERDICTS else HitSource.INFERRED


def _hit_schema(h: db.FightHit, full: bool) -> FightHit:
    """A hit for the report. An administrator gets all of it; anyone else its outcomes and, when the game settled it,
    its response, and nothing of the evidence behind it: no prosthetic tool or combat art, press, re-press basis or
    flags (owner, 2026-12-21 and 2026-12-25: decided here, not only hidden by the page)."""
    source = hit_source(h.response, h.repress, h.flags)
    if full:
        shown = {"response": h.response, "tool": h.tool, "press_anim": h.press_anim, "press_s": h.press_s,
                 "press_window": h.press_window, "repress": h.repress, "flags": list(h.flags)}
    else:
        shown = {"response": h.response} if source is HitSource.VERDICT else {}
    return FightHit(id=str(h.id), occurrence_id=str(h.occurrence_id),
                    failure_id=str(h.failure_id) if h.failure_id is not None else None, number=h.number,
                    animation=h.animation, kind=h.kind, phase=h.phase, start_s=h.start_s, end_s=h.end_s,
                    contact_s=h.contact_s, source=source, outcomes=list(h.outcomes), **shown)


RESULTS = ("caught", "touched", "missed", "struck")
SOURCES = ("verdict", "inferred", "unverified")


def hit_result(response: str, repress: str | None, flags, outcomes, failure) -> str:
    """A hit's result on the bar of a tester's table (owner, 2026-12-26): struck when it fell to a failure; missed when it
    never met Wolf; caught when the game settled it (hit_source() is a verdict) or when it cost HP and still fell to no
    failure; touched otherwise. Built from what everyone may see: the outcomes, the failure and whether the game settled
    it, never an inferred response.
    HP lost with no failure is a Lightning Reversal's cost alone: the analysis reads it from Wolf's own charge and send of
    the lightning, the game's verdict of a reversal, whatever else marks the hit unverified (an unknown animation of his
    nearby). It counts as caught, so "met, no HP lost" never holds a hit that lost HP (owner, 2026-12-26, option C after
    Codex's verification; all 49 such hits of the 80 local fights were reversals)."""
    if failure is not None:
        return "struck"
    if "no_contact" in (outcomes or ()):
        return "missed"
    if "damage" in (outcomes or ()) or hit_source(response, repress, flags) is HitSource.VERDICT:
        return "caught"
    return "touched"


def count_hits(hits, full: bool) -> list[MoveHitCount]:
    """The hits of each move's occurrences (MoveHitCount), the moves that are not certain together under None; counted
    apart from count_moves(), never joined to the occurrences or failures, so neither is counted once per hit
    (plan_m8_product.md, review 4). A fight report and the summary count this same way.

    hits: (move slug or None, response, repress, flags, outcomes, failure id or None). full: the viewer is an
    administrator; otherwise the inferred and unverified responses are counted as OTHER."""
    counts = defaultdict(lambda: {"hits": 0, "responses": Counter(), "outcomes": Counter(), "sources": Counter(),
                                  "failures": set(), "results": Counter(), "rows": defaultdict(Counter)})
    for slug, response, repress, flags, outcomes, failure in hits:
        c = counts[slug]
        source = hit_source(response, repress, flags)
        shown = full or source is HitSource.VERDICT
        result = hit_result(response, repress, flags, outcomes, failure)
        c["hits"] += 1
        c["responses"][response if shown else OTHER] += 1
        c["sources"][source.value if shown else OTHER] += 1
        c["outcomes"].update(outcomes)
        c["results"][result] += 1
        if full:
            c["rows"][(response, source.value)][result] += 1
        if failure is not None:
            c["failures"].add(failure)

    def rows_of(c):
        order = lambda kv: (SOURCES.index(kv[0][1]), -sum(kv[1].values()), kv[0][0])  # noqa: E731
        return [MoveHitRow(response=r, source=s, **{k: n[k] for k in RESULTS})
                for (r, s), n in sorted(c["rows"].items(), key=order)]

    rows = [MoveHitCount(move_id=slug, hits=c["hits"], responses=dict(c["responses"]), outcomes=dict(c["outcomes"]),
                         sources=dict(c["sources"]), failures=len(c["failures"]),
                         **{k: c["results"][k] for k in RESULTS}, rows=rows_of(c))
            for slug, c in counts.items()]
    return sorted(rows, key=lambda m: (m.move_id is None, -m.failures, -m.hits, m.move_id or ""))


def build_report(row: db.Fight, full: bool = False) -> FightReport:
    """The report of a fight. full: the viewer is an administrator, who also gets the inferred and unverified
    responses; for anyone else those hits come with their outcomes only (owner, 2026-12-21)."""
    hit_ids = defaultdict(list)
    for h in row.hits:
        if h.failure_id is not None:
            hit_ids[h.failure_id].append(str(h.id))
    failures = [
        FightFailure(
            id=str(f.id), time_s=f.time_s, type=FailureType(f.type), phase=f.phase, sure=f.sure,
            move_id=f.move.slug if f.move else None,
            candidates=[MoveCandidate(move_id=c["move"], score=c["score"]) for c in f.candidates],
            events=[FailureEvent(type=FailureType(e["type"]), time_s=e["time_s"]) for e in f.events],
            has_clip=f.clip_path is not None, clip_start_s=f.clip_start_s, hit_ids=hit_ids[f.id],
        )
        for f in row.failures
    ]
    occurrences = [
        FightOccurrence(id=str(o.id), start_s=o.start_s, end_s=o.end_s, first_damage_s=o.first_damage_s,
                        phase=o.phase, move_id=o.move.slug if o.move else None, candidates=list(o.candidates),
                        hit=o.hit)
        for o in row.occurrences
    ]
    by_move, uncertain_occurrences, uncertain_failures = count_moves(
        ((o.move_id, o.hit) for o in occurrences), ((f.move_id, f.sure, f.type.value) for f in failures))
    move_of = {o.id: (o.move.slug if o.move else None) for o in row.occurrences}
    return FightReport(
        fight=to_schema(row), failures=failures, occurrences=occurrences, by_move=by_move,
        uncertain_occurrences=uncertain_occurrences,
        uncertain_failures=uncertain_failures.damage + uncertain_failures.posture_break + uncertain_failures.death,
        hits_analyzed=row.hits_version is not None,
        hits=[_hit_schema(h, full) for h in row.hits],
        by_move_hits=count_hits(((move_of[h.occurrence_id], h.response, h.repress, h.flags, h.outcomes, h.failure_id)
                                 for h in row.hits), full),
    )


def count_moves(occurrences, failures) -> tuple[list[MoveCount], int, FailureTypeCounts]:
    """How often each move came and hit, and the failures it caused by kind; the occurrences and failures whose move is
    not certain are counted apart. A fight report and the summary of all fights count this same way.

    occurrences: (move slug or None, hit); failures: (move slug or None, sure, type)."""
    counts = defaultdict(lambda: {"came": 0, "hit": 0, "damage": 0, "posture_break": 0, "death": 0})
    uncertain_occurrences = 0
    uncertain_failures = {"damage": 0, "posture_break": 0, "death": 0}
    for slug, hit in occurrences:
        if slug:
            counts[slug]["came"] += 1
            counts[slug]["hit"] += hit
        else:
            uncertain_occurrences += 1
    for slug, sure, kind in failures:
        if not sure:
            uncertain_failures[kind] += 1
        elif slug:
            counts[slug][kind] += 1
    by_move = sorted((MoveCount(move_id=slug, **c) for slug, c in counts.items()),
                     key=lambda m: (-(m.damage + m.posture_break + m.death), -m.hit, -m.came, m.move_id))
    return by_move, uncertain_occurrences, FailureTypeCounts(**uncertain_failures)


def summarize_fights(session: Session, user_id: int, full: bool = False) -> list[FightSummary]:
    """The user's analysed fights added up, one summary per boss. Fights still waiting, rejected or failed are left out,
    as their reports have no numbers. The hits (M8) are counted from the fights that had the per-hit analysis only, in a
    query of their own (plan_m8_product.md, review 4); full: the viewer is an administrator (build_report())."""
    done = (db.Fight.user_id == user_id) & (db.Fight.status == "done")
    fights = session.execute(
        select(db.Boss.slug, db.Fight.won, func.coalesce(db.Fight.started_at, db.Fight.created_at),
               db.Fight.hits_version.is_not(None))
        .join(db.Boss, db.Fight.boss_id == db.Boss.id).where(done)).all()
    occurrences = session.execute(
        select(db.Boss.slug, db.Move.slug, db.FightOccurrence.hit)
        .select_from(db.FightOccurrence)
        .join(db.Fight, db.FightOccurrence.fight_id == db.Fight.id)
        .join(db.Boss, db.Fight.boss_id == db.Boss.id)
        .outerjoin(db.Move, db.FightOccurrence.move_id == db.Move.id).where(done)).all()
    failures = session.execute(
        select(db.Boss.slug, db.Move.slug, db.FightFailure.sure, db.FightFailure.type)
        .select_from(db.FightFailure)
        .join(db.Fight, db.FightFailure.fight_id == db.Fight.id)
        .join(db.Boss, db.Fight.boss_id == db.Boss.id)
        .outerjoin(db.Move, db.FightFailure.move_id == db.Move.id).where(done)).all()
    hits = session.execute(
        select(db.Boss.slug, db.Move.slug, db.FightHit.response, db.FightHit.repress, db.FightHit.flags,
               db.FightHit.outcomes, db.FightHit.failure_id)
        .select_from(db.FightHit)
        .join(db.FightOccurrence, db.FightHit.occurrence_id == db.FightOccurrence.id)
        .join(db.Fight, db.FightHit.fight_id == db.Fight.id)
        .join(db.Boss, db.Fight.boss_id == db.Boss.id)
        .outerjoin(db.Move, db.FightOccurrence.move_id == db.Move.id)
        .where(done & db.Fight.hits_version.is_not(None))).all()
    summaries = []
    for boss in sorted({slug for slug, _, _, _ in fights}):
        mine = [(won, at, analysed) for slug, won, at, analysed in fights if slug == boss]
        by_move, uncertain_occurrences, uncertain_failures = count_moves(
            ((move, hit) for slug, move, hit in occurrences if slug == boss),
            ((move, sure, kind) for slug, move, sure, kind in failures if slug == boss))
        times = [at for _, at, _ in mine if at is not None]
        summaries.append(FightSummary(
            boss_id=boss, fights=len(mine), won=sum(1 for won, _, _ in mine if won),
            first_at=min(times, default=None), last_at=max(times, default=None), by_move=by_move,
            uncertain_occurrences=uncertain_occurrences, uncertain_failures=uncertain_failures,
            hits_fights=sum(1 for _, _, analysed in mine if analysed),
            by_move_hits=count_hits((h[1:] for h in hits if h[0] == boss), full)))
    return summaries


def get_report(session: Session, user_id: int, fight_id: str, full: bool = False) -> FightReport | None:
    if not fight_id.isdigit():
        return None
    row = session.scalar(report_query().where(db.Fight.id == int(fight_id), db.Fight.user_id == user_id))
    return build_report(row, full) if row else None


def delete_fight(session: Session, user_id: int, fight_id: str) -> bool:
    row = _own(session, user_id, fight_id)
    if row is None:
        return False
    path = recordings_dir() / row.storage_path
    video = recordings_dir() / row.video_path if row.video_path else None
    clips = fight_clips_dir(row)
    session.delete(row)
    session.commit()
    path.unlink(missing_ok=True)
    if video:
        video.unlink(missing_ok=True)
    shutil.rmtree(clips, ignore_errors=True)
    return True


# ------------------------------------------------------------------------------------------ a recording for clips


def fight_clips_dir(row: db.Fight) -> Path:
    """Where a fight's clips go: RECORDINGS_DIR/fights/<user>/<fight>-clips/."""
    return recordings_dir() / "fights" / str(row.user_id) / f"{row.id}-clips"


def remove_clips(row: db.Fight) -> None:
    for f in row.failures:
        f.clip_path, f.clip_start_s = None, None
    shutil.rmtree(fight_clips_dir(row), ignore_errors=True)


class FightVideoUpload:
    """The recording of one of the user's analysed fights being written to disk, as a recording upload is (streamed to
    a .part file, the same formats and size limit); `finish` hands it to the worker. A new recording replaces the
    clips of the one before."""

    BUSY = ("uploaded", "aligning")

    def __init__(self, session: Session, user_id: int, fight_id: str, filename: str, declared_size: int | None):
        row = _own(session, user_id, fight_id)
        if row is None:
            raise LookupError(fight_id)
        if row.status != "done":
            raise UploadError("not_analysed", "The fight is not analysed yet")
        if row.video_status in self.BUSY:
            raise UploadError("busy", "A recording of this fight is already being matched")
        suffix = Path(Path(filename or "").name).suffix.lower()
        if suffix not in VIDEO_SUFFIXES:
            raise UploadError("unsupported_type", f"Only {', '.join(sorted(VIDEO_SUFFIXES))} files can be uploaded")
        if declared_size is not None and declared_size > max_upload_bytes():
            raise UploadError("too_large", "The recording is larger than the upload limit")
        self.row = row
        self.relative = Path("fights") / str(user_id) / f"{row.id}-video-{uuid.uuid4().hex}{suffix}"
        self.path = recordings_dir() / self.relative
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.part = self.path.with_name(self.path.name + ".part")
        self.file = open(self.part, "wb")
        self.size = 0

    def write(self, chunk: bytes) -> None:
        self.size += len(chunk)
        if self.size > max_upload_bytes():
            self.abort()
            raise UploadError("too_large", "The recording is larger than the upload limit")
        self.file.write(chunk)

    def abort(self) -> None:
        self.file.close()
        self.part.unlink(missing_ok=True)

    def finish(self, session: Session) -> Fight:
        self.file.close()
        if self.size == 0:
            self.part.unlink(missing_ok=True)
            raise UploadError("empty", "The upload is empty")
        os.replace(self.part, self.path)
        row = self.row
        if row.video_path:
            (recordings_dir() / row.video_path).unlink(missing_ok=True)
        remove_clips(row)
        row.video_path, row.video_status = self.relative.as_posix(), "uploaded"
        row.video_reject_code = row.video_offset_s = row.video_matched = row.video_error = None
        session.commit()
        return to_schema(row)


def failure_clip(session: Session, row: db.Fight | None, failure_id: str) -> Path | None:
    """The clip of one failure of `row`, or None (no such failure in this fight, or no clip)."""
    if row is None or not failure_id.isdigit():
        return None
    failure = session.scalar(select(db.FightFailure).where(db.FightFailure.id == int(failure_id),
                                                           db.FightFailure.fight_id == row.id))
    if failure is None or failure.clip_path is None:
        return None
    path = recordings_dir() / failure.clip_path
    return path if path.exists() else None


def clip_path(session: Session, user_id: int, fight_id: str, failure_id: str) -> Path | None:
    return failure_clip(session, _own(session, user_id, fight_id), failure_id)


# ------------------------------------------------------------------------------------------ the app's own log


def app_logs_dir() -> Path:
    """Where the logs the app sent are kept: RECORDINGS_DIR/companion-logs/<user>/."""
    return recordings_dir() / "companion-logs"


def receive_app_log(session: Session, token: db.CompanionToken, app_version: str, body: bytes) -> SentLog:
    """Keeps a log the app sent for the administrator: gzip-compressed UTF-8 text, within the limits."""
    if not VERSION_RE.match(app_version):
        raise UploadError("bad_request", "app_version must look like 1.2.3")
    if len(body) > MAX_APP_LOG_BYTES:
        raise UploadError("too_large", "The log is larger than the limit")
    try:
        inflate = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
        text = inflate.decompress(body, MAX_APP_LOG_TEXT_BYTES + 1)
        if len(text) > MAX_APP_LOG_TEXT_BYTES or inflate.unconsumed_tail:
            raise UploadError("too_large", "The log is larger than the limit once decompressed")
        if not inflate.eof or inflate.unused_data:
            raise UploadError("not_a_log", "The log is cut off or has data after its end")
        text.decode("utf-8")
    except (zlib.error, UnicodeDecodeError) as exc:
        raise UploadError("not_a_log", "The upload is not a gzip-compressed text log") from exc
    relative = Path("companion-logs") / str(token.user_id) / f"{uuid.uuid4().hex}.log.gz"
    path = recordings_dir() / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    row = db.CompanionLog(user_id=token.user_id, token_id=token.id, app_version=app_version, size_bytes=len(text),
                          storage_path=relative.as_posix())
    session.add(row)
    session.commit()
    return SentLog(id=str(row.id))

