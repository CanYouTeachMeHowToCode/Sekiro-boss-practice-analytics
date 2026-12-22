"""scripts/reanalyze.py: a recording goes back to the worker's queue, keeping its video and nothing else; a fight the
companion app sent, keeping its log."""

import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.db import models as db
from scripts.reanalyze import ReanalyzeError, reanalyze, reanalyze_fight


@pytest.fixture()
def recordings_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    return tmp_path


def analysed_recording(session, make_user, recordings_dir, status="done"):
    user = make_user("wolf")
    video = recordings_dir / str(user.id) / "fight.mp4"
    clips = recordings_dir / str(user.id) / "fight_clips"
    clips.mkdir(parents=True)
    video.write_bytes(b"the video")
    (clips / "1.mp4").write_bytes(b"a clip")
    boss = session.scalar(select(db.Boss).where(db.Boss.slug == "genichiro-ashina"))
    row = db.Recording(user=user, boss=boss, original_filename="fight.mp4", storage_path=f"{user.id}/fight.mp4",
                       size_bytes=9, sha256="0" * 64, status=status, progress=1.0 if status == "done" else 0.4,
                       width=2560, height=1440, fps=30.0, duration_s=241.0, pipeline_version="v2")
    if status == "rejected":
        row.reject_code, row.progress = "not_sekiro", 0.0
    session.add(row)
    session.flush()
    session.add(db.RecordingFailure(recording=row, time_s=2.0, type="damage", phase=1, sure=False,
                                    candidates=[{"move": "floating-passage", "score": -1.0}],
                                    events=[{"type": "damage", "time_s": 2.0}], clip_path=f"{user.id}/fight_clips/1.mp4"))
    session.flush()
    return row, video, clips


@pytest.mark.parametrize("status", ["done", "failed", "rejected"])
def test_reanalyze_sends_a_finished_recording_back_keeping_only_its_video(seeded_session, make_user, recordings_dir, status):
    row, video, clips = analysed_recording(seeded_session, make_user, recordings_dir, status)

    reanalyze(seeded_session, row.id)

    seeded_session.refresh(row)
    assert (row.status, row.progress, row.reject_code, row.error, row.processed_at, row.pipeline_version) == (
        "uploaded", 0.0, None, None, None, None)
    assert row.failures == []
    assert video.read_bytes() == b"the video"
    assert not clips.exists()


@pytest.mark.parametrize("status", ["checking", "processing"])
def test_reanalyze_leaves_a_recording_the_worker_is_on(seeded_session, make_user, recordings_dir, status):
    row, video, clips = analysed_recording(seeded_session, make_user, recordings_dir, status)
    with pytest.raises(ReanalyzeError, match=status):
        reanalyze(seeded_session, row.id)
    assert row.status == status and clips.exists() and len(row.failures) == 1


def test_reanalyze_needs_an_existing_recording(seeded_session):
    with pytest.raises(ReanalyzeError):
        reanalyze(seeded_session, 999999)


# --- fights the companion app sent ---------------------------------------------------------------------------------

ISSHIN_LOG = Path(__file__).parent / "data" / "isshin_phases_lightning.csv.gz"


def analysed_fight(session, make_user, recordings_dir):
    from app.worker import jobs
    from app.worker.analyzer import GameLogAnalyzer

    user = make_user("wolf")
    log = recordings_dir / "fights" / str(user.id) / "isshin.csv.gz"
    log.parent.mkdir(parents=True)
    shutil.copy(ISSHIN_LOG, log)
    boss = session.scalar(select(db.Boss).where(db.Boss.slug == "isshin-sword-saint"))
    row = db.Fight(user=user, boss=boss, client_fight_id="fight-1", app_version="0.4.0", game_sha256="0" * 64,
                   game_version="1.06", storage_path=log.relative_to(recordings_dir).as_posix(),
                   size_bytes=log.stat().st_size, sha256="0" * 64)
    session.add(row)
    session.commit()
    assert jobs.process_next_fight(session, GameLogAnalyzer()).status == "done"
    return row


def test_reanalyze_sends_a_fight_back_to_the_queue_and_the_worker_analyses_it_again(seeded_session, make_user,
                                                                                    recordings_dir):
    from app.worker import jobs
    from app.worker.analyzer import GameLogAnalyzer

    row = analysed_fight(seeded_session, make_user, recordings_dir)
    before = [(f.time_s, f.move.slug) for f in row.failures]
    hits = [(h.start_s, h.response, h.failure.time_s if h.failure else None) for h in row.hits]
    assert before and row.occurrences and row.phase_reached == 3 and hits and row.hits_version == "log-v2"

    reanalyze_fight(seeded_session, row.id)
    seeded_session.refresh(row)
    assert (row.status, row.failures, row.occurrences, row.phase_reached, row.won, row.analysis_version) == (
        "queued", [], [], None, None, None)
    assert (row.hits, row.hits_version, row.unmatched_responses) == ([], None, None)
    for table in (db.FightFailure, db.FightOccurrence, db.FightHit):
        assert seeded_session.scalar(select(func.count()).select_from(table)) == 0

    assert jobs.process_next_fight(seeded_session, GameLogAnalyzer()).status == "done"
    seeded_session.refresh(row)
    assert [(f.time_s, f.move.slug) for f in row.failures] == before
    assert [(h.start_s, h.response, h.failure.time_s if h.failure else None) for h in row.hits] == hits


def test_reanalyze_leaves_a_fight_the_worker_is_on_or_one_with_clips(seeded_session, make_user, recordings_dir):
    row = analysed_fight(seeded_session, make_user, recordings_dir)
    row.video_status = "attached"
    seeded_session.commit()
    with pytest.raises(ReanalyzeError, match="recording attached"):
        reanalyze_fight(seeded_session, row.id)
    row.video_status, row.status = None, "processing"
    seeded_session.commit()
    with pytest.raises(ReanalyzeError, match="processing"):
        reanalyze_fight(seeded_session, row.id)
    assert row.failures
    with pytest.raises(ReanalyzeError):
        reanalyze_fight(seeded_session, 999999)
