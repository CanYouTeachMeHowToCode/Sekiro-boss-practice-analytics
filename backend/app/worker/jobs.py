"""The worker's steps on recordings in PostgreSQL.

    uploaded -> checking -> rejected (reject_code says why: the format)
                         -> queued -> processing -> rejected (reject_code: not a castle Genichiro fight)
                                                -> done
                                                -> failed (error says why)

Checking reads the format with ffprobe (checks.py) and needs nothing else, so a video in the wrong format is turned
away even before a pipeline is installed. Whether it is a castle Genichiro fight takes the pipeline's models, so that
check is the first part of processing.

A step claims the oldest recording in a status with SELECT ... FOR UPDATE SKIP LOCKED and moves it on in the same
transaction, so two workers never take the same recording. M3 runs one worker: when it starts, it puts back what it
was doing when it last stopped (recover_interrupted).

The companion app's fights (V4 M5) go first: a log takes seconds, so it never waits behind a 25-minute video.

    queued -> processing -> rejected (reject_code: no castle Genichiro fight in the log)
                         -> done
                         -> failed (error says why)

A recording attached to an analysed fight for clips (owner decision, 2026-11-30) goes after the uploads' format
checks: its format is checked as an upload's is, then it is lined up with the fight's log (align.py: one offset must
line up Wolf's HP drops, or it is not this fight), a clip is cut around each failure, and the video is deleted.

    video_status: uploaded -> aligning -> attached
                                       -> rejected (video_reject_code: the format, not_this_fight, too_few_hits)
                                       -> failed (video_error)
"""

import logging
import shutil
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as db
from app.services import companion_service
from app.services.recording_service import CLIP_AFTER_S, CLIP_BEFORE_S, clips_dir, recordings_dir
from app.worker import checks, media
from app.worker.analyzer import Analyzer, LogAnalyzer, VideoAligner

log = logging.getLogger(__name__)

PROGRESS_STEP = 0.01          # save the progress at most once per percent


def claim(session: Session, from_status: str, to_status: str, model=db.Recording):
    row = session.scalar(
        select(model)
        .where(model.status == from_status)
        .order_by(model.created_at, model.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if row is None:
        return None
    row.status = to_status
    session.commit()
    return row


def recover_interrupted(session: Session) -> int:
    """Puts back the recordings a stopped worker left half done: checking goes back to uploaded, processing back to
    queued with its partial results removed. Returns how many."""
    rows = list(session.scalars(select(db.Recording).where(db.Recording.status.in_(("checking", "processing")))))
    for row in rows:
        if row.status == "processing":
            row.failures.clear()
            row.progress = 0.0
            row.status = "queued"
            shutil.rmtree(clips_dir(recordings_dir() / row.storage_path), ignore_errors=True)
        else:
            row.status = "uploaded"
    fights = list(session.scalars(select(db.Fight).where(db.Fight.status == "processing")))
    for row in fights:
        clear_fight_analysis(row)
        row.status = "queued"
    videos = list(session.scalars(select(db.Fight).where(db.Fight.video_status == "aligning")))
    for row in videos:
        companion_service.remove_clips(row)
        row.video_status = "uploaded"
    session.commit()
    return len(rows) + len(fights) + len(videos)


def check_next(session: Session) -> db.Recording | None:
    """Checks the oldest uploaded recording: rejected with a reason, or queued for processing."""
    row = claim(session, "uploaded", "checking")
    if row is None:
        return None
    try:
        info = media.probe(recordings_dir() / row.storage_path)
    except media.MediaError as exc:
        log.info("recording %s is unreadable: %s", row.id, exc)
        return _reject(session, row, "unreadable")
    row.width, row.height, row.fps, row.duration_s = info.width, info.height, info.fps, info.duration_s
    problem = checks.format_problem(info)
    if problem:
        return _reject(session, row, problem)
    row.status = "queued"
    session.commit()
    log.info("recording %s queued (%dx%d, %.2f fps, %.0f s)", row.id, info.width, info.height, info.fps, info.duration_s)
    return row


def _reject(session: Session, row: db.Recording, code: str) -> db.Recording:
    row.status, row.reject_code = "rejected", code
    session.commit()
    log.info("recording %s rejected: %s", row.id, code)
    return row


def _progress_saver(session: Session, row: db.Recording) -> Callable[[float], None]:
    def save(fraction: float) -> None:
        fraction = min(max(fraction, 0.0), 0.99)       # 1 only once the results are saved
        if fraction - row.progress >= PROGRESS_STEP:
            row.progress = fraction
            session.commit()
    return save


def process_next(session: Session, analyzer: Analyzer) -> db.Recording | None:
    """Checks that the oldest queued recording is a castle Genichiro fight (rejected if not), analyses it, saves its
    failures and cuts a clip of each: done, or failed with the error, keeping none of its partial results."""
    row = claim(session, "queued", "processing")
    if row is None:
        return None
    recording_id, video = row.id, recordings_dir() / row.storage_path
    try:
        problem = analyzer.check(video)
        if problem:
            row.status, row.reject_code, row.progress = "rejected", problem, 0.0
            session.commit()
            log.info("recording %s rejected by the upload check: %s", recording_id, problem)
            return row
        found = analyzer.analyze(video, _progress_saver(session, row))
        moves = {m.slug: m for m in session.scalars(select(db.Move).where(db.Move.boss_id == row.boss_id))}
        for f in found:
            move = moves.get(f.move) if f.sure and f.move else None
            if f.sure and move is None:
                raise ValueError(f"the analysis named a move this boss does not have: {f.move!r}")
            row.failures.append(db.RecordingFailure(
                time_s=f.time_s, type=f.type, phase=f.phase, sure=f.sure, move=move,
                candidates=[{"move": slug, "score": score} for slug, score in f.candidates],
                events=[{"type": kind, "time_s": t} for kind, t in f.events],
            ))
        session.flush()
        end_of_video = row.duration_s if row.duration_s else float("inf")
        for failure in row.failures:
            clip = clips_dir(video) / f"{failure.id}.mp4"
            media.cut_clip(video, failure.time_s - CLIP_BEFORE_S, min(end_of_video, failure.time_s + CLIP_AFTER_S), clip)
            failure.clip_path = clip.relative_to(recordings_dir()).as_posix()
        row.status, row.progress, row.pipeline_version = "done", 1.0, analyzer.version
        row.processed_at = datetime.now(timezone.utc)
        session.commit()
        log.info("recording %s done: %d failures", recording_id, len(row.failures))
    except Exception as exc:  # noqa: BLE001 - any error fails this recording, not the worker
        session.rollback()
        shutil.rmtree(clips_dir(video), ignore_errors=True)
        row = session.get(db.Recording, recording_id)
        row.status, row.error = "failed", f"{type(exc).__name__}: {exc}"[:2000]
        session.commit()
        log.exception("recording %s failed", recording_id)
    return row


def clear_fight_analysis(row: db.Fight) -> None:
    """Removes what an analysis wrote for a fight: its failures, move occurrences and hits, the per-hit marker and the
    fight's results. The log and any attached recording stay. Done before each analysis (a fight analysed twice is
    stored once), when an analysis fails, and when a fight is sent back to be analysed again (scripts/reanalyze.py)."""
    row.hits.clear()
    row.failures.clear()
    row.occurrences.clear()
    row.hits_version = row.unmatched_responses = None
    row.duration_s = row.won = row.phase_reached = None
    row.from_log_start = row.cut_plays = row.reversals = row.chain_mismatches = None
    row.analysis_version = row.processed_at = None


def _hit_rows(fight, failure_rows: list[db.FightFailure], occurrence_rows: list[db.FightOccurrence]) -> list[db.FightHit]:
    """The fight's hits (M8), each linked to the occurrence and failure rows made from the analysis's lists in their
    order: an index of the analysis means its place in those lists, not in the stored ones, which are sorted by time
    (research/failure_attribution/plan_m8_product.md, item 1, review 1)."""
    rows = []
    for h in fight.hits:
        if not 0 <= h.occurrence < len(occurrence_rows):
            raise ValueError(f"a hit at {h.time_s} s names occurrence {h.occurrence} of {len(occurrence_rows)}")
        if h.failure is not None and not 0 <= h.failure < len(failure_rows):
            raise ValueError(f"a hit at {h.time_s} s names failure {h.failure} of {len(failure_rows)}")
        rows.append(db.FightHit(
            occurrence=occurrence_rows[h.occurrence],
            failure=failure_rows[h.failure] if h.failure is not None else None,
            number=h.number, animation=h.animation, kind=h.kind, phase=h.phase, start_s=h.time_s, end_s=h.end_s,
            contact_s=h.contact_s, response=h.response, tool=h.tool, outcomes=list(h.outcomes),
            press_anim=h.press, press_s=h.press_s, press_window=h.press_window, repress=h.repress, flags=list(h.flags),
        ))
    return rows


def process_next_fight(session: Session, analyzer: LogAnalyzer) -> db.Fight | None:
    """Analyses the oldest queued fight log: done with its failures, move occurrences and hits, rejected when the log
    holds no fight of its boss, or failed with the error, keeping none of its results. One commit writes everything
    of a done fight, the hits and their marker (Fight.hits_version) included."""
    row = claim(session, "queued", "processing", db.Fight)
    if row is None:
        return None
    fight_id = row.id
    try:
        clear_fight_analysis(row)
        found = analyzer.analyze(recordings_dir() / row.storage_path, row.boss.slug)
        if not found:
            # the code dates from when castle Genichiro was the only boss: the log holds no fight of its boss
            row.status, row.reject_code = "rejected", "not_genichiro"
            session.commit()
            log.info("fight %s rejected: no %s fight in the log", fight_id, row.boss.slug)
            return row
        if len(found) > 1:
            # the app uploads one fight per log; more means the app and the analysis split the log differently
            raise ValueError(f"the log holds {len(found)} fights, not one")
        fight = found[0]
        moves = {m.slug: m for m in session.scalars(select(db.Move).where(db.Move.boss_id == row.boss_id))}

        def move(slug):
            if slug not in moves:
                raise ValueError(f"the analysis named a move this boss does not have: {slug!r}")
            return moves[slug]
        failure_rows = [db.FightFailure(
            time_s=f.time_s, type=f.type, phase=f.phase, sure=f.sure, move=move(f.move) if f.sure else None,
            candidates=[{"move": move(slug).slug, "score": score} for slug, score in f.candidates],
            events=[{"type": kind, "time_s": t} for kind, t in f.events],
            unmatched=[{"type": kind, "time_s": t, "why": why} for kind, t, why in f.unmatched],
        ) for f in fight.failures]
        occurrence_rows = [db.FightOccurrence(
            start_s=o.start_s, end_s=o.end_s, first_damage_s=o.first_damage_s, phase=o.phase,
            move=move(o.moves[0]) if len(o.moves) == 1 else None,
            candidates=[move(slug).slug for slug in o.moves] if len(o.moves) != 1 else [],
            animations=list(o.animations), hit=o.hit,
        ) for o in fight.occurrences]
        hit_rows = _hit_rows(fight, failure_rows, occurrence_rows)
        row.failures.extend(failure_rows)
        row.occurrences.extend(occurrence_rows)
        row.hits.extend(hit_rows)
        row.hits_version = analyzer.version
        row.unmatched_responses = [{"time_s": t, "animation": a, "kind": kind} for t, a, kind in fight.unmatched_responses]
        row.duration_s, row.won, row.phase_reached = fight.duration_s, fight.won, fight.phase_reached
        row.from_log_start, row.cut_plays = fight.from_log_start, fight.cut_plays
        row.reversals, row.chain_mismatches = fight.reversals, fight.chain_mismatches
        row.status, row.analysis_version = "done", analyzer.version
        row.processed_at = datetime.now(timezone.utc)
        session.commit()
        log.info("fight %s done: %d failures, %d move occurrences, %d hits", fight_id, len(row.failures),
                 len(row.occurrences), len(row.hits))
    except Exception as exc:  # noqa: BLE001 - any error fails this fight, not the worker
        session.rollback()
        row = session.get(db.Fight, fight_id)
        clear_fight_analysis(row)               # nothing of an earlier analysis stays beside the error either
        row.status, row.error = "failed", f"{type(exc).__name__}: {exc}"[:2000]
        session.commit()
        log.exception("fight %s failed", fight_id)
    return row


def _video_rejected(session: Session, row: db.Fight, code: str) -> db.Fight:
    if row.video_path:
        (recordings_dir() / row.video_path).unlink(missing_ok=True)
    row.video_status, row.video_reject_code, row.video_path = "rejected", code, None
    session.commit()
    log.info("recording of fight %s rejected: %s", row.id, code)
    return row


def align_next_video(session: Session, aligner: VideoAligner) -> db.Fight | None:
    """Takes the oldest recording attached to a fight: checks its format, lines it up with the fight's log (rejected
    when it is not this fight), cuts a clip around each failure and deletes the video; or failed, keeping no clip."""
    row = session.scalar(
        select(db.Fight).where(db.Fight.video_status == "uploaded").order_by(db.Fight.created_at, db.Fight.id)
        .limit(1).with_for_update(skip_locked=True)
    )
    if row is None:
        return None
    row.video_status = "aligning"
    session.commit()
    fight_id, video = row.id, recordings_dir() / row.video_path
    try:
        try:
            info = media.probe(video)
        except media.MediaError:
            return _video_rejected(session, row, "unreadable")
        problem = checks.format_problem(info)
        if problem:
            return _video_rejected(session, row, problem)
        alignment, why = aligner.align(recordings_dir() / row.storage_path, video, row.boss.slug)
        if alignment is None:
            return _video_rejected(session, row, why)
        out_dir = companion_service.fight_clips_dir(row)
        out_dir.mkdir(parents=True, exist_ok=True)
        end_of_video = info.duration_s or float("inf")
        for f in row.failures:
            start = max(0.0, f.time_s + alignment.offset_s - CLIP_BEFORE_S)
            end = min(end_of_video, f.time_s + alignment.offset_s + CLIP_AFTER_S)
            if end - start < 1.0:            # the failure is outside the recording
                continue
            clip = out_dir / f"{f.id}.mp4"
            media.cut_clip(video, start, end, clip)
            f.clip_path = clip.relative_to(recordings_dir()).as_posix()
            f.clip_start_s = round(start - alignment.offset_s, 3)
        row.video_status, row.video_offset_s, row.video_matched = "attached", alignment.offset_s, alignment.matched
        row.video_path = None
        session.commit()
        video.unlink(missing_ok=True)                # only the clips stay
        log.info("recording of fight %s attached: offset %.3f s, %d of %d HP drops lined up, %d clips", fight_id,
                 alignment.offset_s, alignment.matched, alignment.considered, sum(f.clip_path is not None for f in row.failures))
    except Exception as exc:  # noqa: BLE001 - any error fails this recording, not the worker
        session.rollback()
        row = session.get(db.Fight, fight_id)
        companion_service.remove_clips(row)
        video.unlink(missing_ok=True)
        row.video_status, row.video_path, row.video_error = "failed", None, f"{type(exc).__name__}: {exc}"[:2000]
        session.commit()
        log.exception("recording of fight %s failed", fight_id)
    return row


def run_once(session: Session, analyzer: Analyzer | None, log_analyzer: LogAnalyzer | None = None,
             aligner: VideoAligner | None = None) -> bool:
    """One step of work: analyse a fight log, else check an upload, else line up a recording attached to a fight,
    else process a queued recording if a pipeline is installed. False when there was nothing to do."""
    if log_analyzer is not None and process_next_fight(session, log_analyzer) is not None:
        return True
    if check_next(session) is not None:
        return True
    if aligner is not None and align_next_video(session, aligner) is not None:
        return True
    return analyzer is not None and process_next(session, analyzer) is not None
