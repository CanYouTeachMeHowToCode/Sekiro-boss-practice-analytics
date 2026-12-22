"""The read-only admin view (owner decision, 2026-11-18): an admin sees every user's recordings, reports and clips;
for everyone else the admin paths do not exist, and nothing about the owners' own view changes."""

import logging
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import models as db
from app.main import app
from scripts.set_admin import SetAdminError, set_admin

VIDEO = b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 4
NOT_FOUND = {"detail": "Not Found"}


@pytest.fixture(autouse=True)
def recordings_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    return tmp_path


def register(username):
    """A new logged-in user with its own cookie jar, sharing the test database."""
    c = TestClient(app)
    resp = c.post("/api/auth/register", json={"username": username, "password": "correct-horse"})
    assert resp.status_code == 201, resp.text
    return c


@pytest.fixture()
def admin_client(anon_client, seeded_session):
    c = register("chief")
    set_admin(seeded_session, "chief")
    return c


@pytest.fixture()
def other_client(anon_client):
    return register("other")


def upload(client, filename="fight.mp4"):
    resp = client.post(f"/api/recordings?filename={filename}", content=VIDEO)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def add_failure_with_clip(session, recording_id, recordings_dir):
    rec = session.get(db.Recording, int(recording_id))
    move = session.scalar(select(db.Move).where(db.Move.boss_id == rec.boss_id, db.Move.slug == "floating-passage"))
    (recordings_dir / "clip.mp4").write_bytes(VIDEO)
    failure = db.RecordingFailure(
        recording=rec, time_s=12.5, type="damage", phase=1, sure=True, move=move,
        candidates=[{"move": "floating-passage", "score": 0.21}], events=[{"type": "damage", "time_s": 12.5}],
        clip_path="clip.mp4",
    )
    rec.status = "done"
    rec.progress = 1.0
    session.add(failure)
    session.flush()
    return failure


# --- who is an admin -----------------------------------------------------------


def test_me_says_whether_the_user_is_an_admin(client, seeded_session):
    assert client.get("/api/auth/me").json()["is_admin"] is False
    set_admin(seeded_session, "tester")
    assert client.get("/api/auth/me").json()["is_admin"] is True
    set_admin(seeded_session, "tester", admin=False)
    assert client.get("/api/auth/me").json()["is_admin"] is False


def test_no_api_makes_anyone_an_admin(anon_client):
    resp = anon_client.post(
        "/api/auth/register", json={"username": "sneaky", "password": "correct-horse", "is_admin": True}
    )
    assert resp.status_code == 201 and resp.json()["is_admin"] is False
    resp = anon_client.patch("/api/auth/me", json={"preferred_language": "en", "is_admin": True})
    assert resp.status_code == 200 and resp.json()["is_admin"] is False
    assert anon_client.get("/api/auth/me").json()["is_admin"] is False


def test_set_admin_needs_an_existing_user(seeded_session):
    with pytest.raises(SetAdminError):
        set_admin(seeded_session, "nobody")


# --- what an admin sees ------------------------------------------------------------


def test_admin_lists_every_users_recordings_waiting_ones_first(admin_client, client, other_client, seeded_session):
    old_done = upload(client, "old.mp4")
    queued = upload(other_client, "queued.mp4")
    processing = upload(client, "processing.mp4")
    new_rejected = upload(other_client, "rejected.mp4")
    start = datetime(2026, 11, 18, 6, 0, tzinfo=timezone.utc)
    settings = {
        old_done: ("done", 0),
        processing: ("processing", 1),
        queued: ("queued", 2),
        new_rejected: ("rejected", 3),
    }
    for rec_id, (status, minutes) in settings.items():
        row = seeded_session.get(db.Recording, int(rec_id))
        row.status = status
        row.created_at = start + timedelta(minutes=minutes)
        if status == "rejected":
            row.reject_code = "not_sekiro"
        if status == "processing":
            row.progress = 0.4
    seeded_session.flush()

    rows = admin_client.get("/api/admin/recordings").json()
    # waiting or being analysed first, in the worker's order (oldest first); then the rest, newest first
    assert [r["id"] for r in rows] == [processing, queued, new_rejected, old_done]
    by_id = {r["id"]: r for r in rows}
    assert by_id[queued]["owner"] == "other" and by_id[processing]["owner"] == "tester"
    assert by_id[processing]["progress"] == 0.4
    assert by_id[new_rejected]["reject_code"] == "not_sekiro"


def test_admin_opens_any_users_report_and_clip(admin_client, client, seeded_session, recordings_dir):
    rec_id = upload(client)
    failure = add_failure_with_clip(seeded_session, rec_id, recordings_dir)

    report = admin_client.get(f"/api/admin/recordings/{rec_id}")
    assert report.status_code == 200
    body = report.json()
    assert body["owner"] == "tester"
    assert body["recording"]["status"] == "done"
    # the same report the owner gets, plus whose it is
    own = client.get(f"/api/recordings/{rec_id}").json()
    assert {k: v for k, v in body.items() if k != "owner"} == own

    clip = admin_client.get(f"/api/admin/recordings/{rec_id}/failures/{failure.id}/clip")
    assert clip.status_code == 200 and clip.content == VIDEO
    part = admin_client.get(
        f"/api/admin/recordings/{rec_id}/failures/{failure.id}/clip", headers={"Range": "bytes=10-19"}
    )
    assert part.status_code == 206 and part.content == VIDEO[10:20]


@pytest.mark.parametrize("bad_id", ["abc", "999999"])
def test_unknown_recordings_are_not_found_for_the_admin(admin_client, bad_id):
    assert admin_client.get(f"/api/admin/recordings/{bad_id}").json() == NOT_FOUND
    assert admin_client.get(f"/api/admin/recordings/{bad_id}/failures/1/clip").json() == NOT_FOUND


def test_a_failure_of_another_recording_is_not_found_through_this_one(admin_client, client, seeded_session, recordings_dir):
    first = upload(client)
    second = upload(client)
    failure = add_failure_with_clip(seeded_session, second, recordings_dir)
    resp = admin_client.get(f"/api/admin/recordings/{first}/failures/{failure.id}/clip")
    assert resp.status_code == 404


def test_the_admin_view_changes_nothing(admin_client, client, seeded_session):
    rec_id = upload(client)
    # no admin endpoint deletes or changes
    for method in ("delete", "patch", "put", "post"):
        assert getattr(admin_client, method)(f"/api/admin/recordings/{rec_id}").status_code == 405
    # the owners' own API still treats another user's recording as missing, admin or not
    assert admin_client.delete(f"/api/recordings/{rec_id}").status_code == 404
    assert admin_client.get(f"/api/recordings/{rec_id}").status_code == 404
    assert admin_client.get("/api/recordings").json() == []
    assert client.get(f"/api/recordings/{rec_id}").status_code == 200


def test_admin_views_are_logged(admin_client, client, seeded_session, recordings_dir, caplog, monkeypatch):
    # The migration tests run Alembic in this process, and its logging setup disables the loggers that exist by then;
    # the server runs Alembic in a process of its own before starting the app.
    monkeypatch.setattr(logging.getLogger("app.admin"), "disabled", False)
    rec_id = upload(client)
    failure = add_failure_with_clip(seeded_session, rec_id, recordings_dir)
    with caplog.at_level(logging.INFO, logger="app.admin"):
        admin_client.get(f"/api/admin/recordings/{rec_id}")
        admin_client.get(f"/api/admin/recordings/{rec_id}/failures/{failure.id}/clip")
    lines = [r.getMessage() for r in caplog.records if r.name == "app.admin"]
    assert lines == [
        f"admin chief viewed the report of recording {rec_id} (owner tester)",
        f"admin chief viewed clip {failure.id} of recording {rec_id}",
    ]


# --- everyone else -----------------------------------------------------------------


def test_the_admin_view_does_not_exist_for_anyone_else(client, anon_client, seeded_session, recordings_dir):
    rec_id = upload(client)
    failure = add_failure_with_clip(seeded_session, rec_id, recordings_dir)
    logged_out = TestClient(app)
    paths = [
        "/api/admin/recordings",
        f"/api/admin/recordings/{rec_id}",
        f"/api/admin/recordings/{rec_id}/failures/{failure.id}/clip",
    ]
    # the same answer as a path that does not exist
    assert logged_out.get("/api/admin/no-such-path").json() == NOT_FOUND
    for who in (client, logged_out):
        for path in paths:
            resp = who.get(path)
            assert (resp.status_code, resp.json()) == (404, NOT_FOUND), (path, resp.text)


def test_an_admin_who_is_no_longer_one_loses_the_view(admin_client, seeded_session):
    assert admin_client.get("/api/admin/recordings").status_code == 200
    set_admin(seeded_session, "chief", admin=False)
    assert admin_client.get("/api/admin/recordings").json() == NOT_FOUND


# --- the companion app's fights (V4 M5) -----------------------------------------------------------------------------

LOG = __import__("pathlib").Path(__file__).parent / "data" / "companion_phase3_lightning.csv.gz"
GAME = "637aca527538c0ec6e1f136c8ed66046e95dfbdbb1f51926e134d9916398b856"


def upload_fight(user_client, client_fight_id="fight-0001"):
    """A fight sent by the companion app with a connection token of `user_client`'s user."""
    token = user_client.post("/api/companion/tokens").json()["token"]
    app_client = TestClient(app)
    app_client.headers["Authorization"] = f"Bearer {token}"
    resp = app_client.post("/api/companion/fights", content=LOG.read_bytes(),
                           params={"client_fight_id": client_fight_id, "app_version": "0.1.0", "game_sha256": GAME})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_admin_lists_every_users_fights_waiting_ones_first(admin_client, client, other_client, seeded_session):
    from app.worker import jobs
    from app.worker.analyzer import GameLogAnalyzer

    first = upload_fight(client, "fight-first-01")
    jobs.process_next_fight(seeded_session, GameLogAnalyzer())          # done
    waiting = upload_fight(other_client, "fight-other-01")             # still queued
    rows = admin_client.get("/api/admin/fights").json()
    assert [(r["id"], r["owner"], r["status"]) for r in rows] == [(waiting, "other", "queued"), (first, "tester", "done")]
    done = rows[1]
    assert done["chain_mismatches"] == 0 and done["reversals"] == 3 and done["cut_plays"] == 4 and done["error"] is None
    assert done["size_bytes"] == LOG.stat().st_size


def test_admin_opens_any_users_fight_report(admin_client, client, seeded_session, caplog, monkeypatch):
    from app.worker import jobs
    from app.worker.analyzer import GameLogAnalyzer

    monkeypatch.setattr(logging.getLogger("app.admin"), "disabled", False)
    fight_id = upload_fight(client)
    jobs.process_next_fight(seeded_session, GameLogAnalyzer())
    with caplog.at_level(logging.INFO, logger="app.admin"):
        report = admin_client.get(f"/api/admin/fights/{fight_id}").json()
    assert report["owner"] == "tester" and report["chain_mismatches"] == 0
    mine = client.get(f"/api/fights/{fight_id}").json()
    per_hit = ("hits", "by_move_hits")
    assert {k: v for k, v in report.items() if k not in per_hit} == {
        **{k: v for k, v in mine.items() if k not in per_hit}, "owner": "tester", "error": None, "cut_plays": 4,
        "reversals": 3, "chain_mismatches": 0, "video_offset_s": None, "video_matched": None, "video_error": None}
    # the same hits; only the admin gets the inferred and unverified responses (owner, 2026-12-21)
    hidden = [h for h in mine["hits"] if h["source"] != "verdict"]
    assert hidden and all(h["response"] is None for h in hidden) and all(h["response"] for h in report["hits"])
    assert [{k: v for k, v in h.items() if k in ("id", "failure_id", "outcomes", "source")} for h in report["hits"]] == \
        [{k: v for k, v in h.items() if k in ("id", "failure_id", "outcomes", "source")} for h in mine["hits"]]
    assert [r.getMessage() for r in caplog.records if r.name == "app.admin"] == [
        f"admin chief viewed the report of fight {fight_id} (owner tester)"]


def test_the_admin_fight_view_changes_nothing_and_shows_a_failure(admin_client, client, seeded_session):
    fight_id = upload_fight(client)
    for method in ("delete", "patch", "put", "post"):
        assert getattr(admin_client, method)(f"/api/admin/fights/{fight_id}").status_code == 405
    assert admin_client.get(f"/api/fights/{fight_id}").status_code == 404      # the owners' API: not the admin's fight
    assert admin_client.delete(f"/api/fights/{fight_id}").status_code == 404
    row = seeded_session.get(db.Fight, int(fight_id))
    row.status, row.error = "failed", "ValueError: boom"
    seeded_session.flush()
    assert admin_client.get(f"/api/admin/fights/{fight_id}").json()["error"] == "ValueError: boom"
    assert "error" not in client.get(f"/api/fights/{fight_id}").json()["fight"]


@pytest.mark.parametrize("bad_id", ["999999", "abc", "-1"])
def test_unknown_fights_are_not_found_for_the_admin(admin_client, bad_id):
    assert admin_client.get(f"/api/admin/fights/{bad_id}").json() == NOT_FOUND


def test_the_admin_fight_view_does_not_exist_for_anyone_else(client, anon_client, seeded_session):
    fight_id = upload_fight(client)
    logged_out = TestClient(app)
    for who in (client, logged_out):
        for path in ("/api/admin/fights", f"/api/admin/fights/{fight_id}"):
            resp = who.get(path)
            assert (resp.status_code, resp.json()) == (404, NOT_FOUND), (path, resp.text)


def test_admin_reads_the_logs_the_app_sent(admin_client, client, other_client, seeded_session, caplog, monkeypatch):
    import gzip as gz

    token = client.post("/api/companion/tokens").json()["token"]
    app_ = TestClient(app)
    app_.headers["Authorization"] = f"Bearer {token}"
    log_id = app_.post("/api/companion/logs?app_version=0.2.1", content=gz.compress(b"app 0.2.1 started\n")).json()["id"]

    [listed] = admin_client.get("/api/admin/companion-logs").json()
    assert listed["id"] == log_id and listed["owner"] == "tester" and listed["app_version"] == "0.2.1"
    assert listed["size_bytes"] == len(b"app 0.2.1 started\n")
    monkeypatch.setattr(logging.getLogger("app.admin"), "disabled", False)
    with caplog.at_level(logging.INFO, logger="app.admin"):
        resp = admin_client.get(f"/api/admin/companion-logs/{log_id}")
    assert resp.status_code == 200 and resp.text == "app 0.2.1 started\n"
    assert resp.headers["content-type"].startswith("text/plain")
    assert f"admin chief viewed companion log {log_id} (owner tester)" in caplog.text

    # nobody else reads them, the sender included
    for c in (client, other_client):
        assert c.get("/api/admin/companion-logs").status_code == 404
        assert c.get(f"/api/admin/companion-logs/{log_id}").status_code == 404
    assert admin_client.get("/api/admin/companion-logs/999999").status_code == 404
    assert admin_client.get("/api/admin/companion-logs/x").status_code == 404


# --- one user's summary (owner, 2026-12-01) ------------------------------------

def test_admin_reads_one_users_summary_and_only_theirs(admin_client, client, other_client, seeded_session,
                                                       recordings_dir, caplog, monkeypatch):
    from app.worker import jobs
    from app.worker.analyzer import GameLogAnalyzer

    # the tester: one fight and two recordings (one analysed with a sure and an unsure failure, one waiting)
    upload_fight(client)
    done = upload(client)
    add_failure_with_clip(seeded_session, done, recordings_dir)
    rec = seeded_session.get(db.Recording, int(done))
    seeded_session.add(db.RecordingFailure(recording=rec, time_s=40.0, type="death", phase=2, sure=False, move=None,
                                           candidates=[], events=[{"type": "death", "time_s": 40.0}]))
    upload(client, filename="waiting.mp4")
    # someone else: a fight and an analysed recording, never in the tester's summary
    upload_fight(other_client, client_fight_id="fight-other-1")
    add_failure_with_clip(seeded_session, upload(other_client), recordings_dir)
    seeded_session.commit()
    for _ in range(2):
        jobs.process_next_fight(seeded_session, GameLogAnalyzer())

    users = {u["username"]: u for u in admin_client.get("/api/admin/users").json()}
    assert users["tester"] == {"id": users["tester"]["id"], "username": "tester", "is_admin": False,
                               "recordings": 2, "fights": 1}
    assert users["chief"]["is_admin"] is True and users["chief"]["recordings"] == 0

    monkeypatch.setattr(logging.getLogger("app.admin"), "disabled", False)
    with caplog.at_level(logging.INFO, logger="app.admin"):
        summary = admin_client.get(f"/api/admin/users/{users['tester']['id']}/summary").json()
    assert f"admin chief viewed the summary of user {users['tester']['id']} (tester)" in caplog.text
    assert summary["username"] == "tester"
    # the fights: what the tester's own Summary page shows, and the hits' inferred responses too
    mine = client.get("/api/fights/summary").json()
    assert [{k: v for k, v in f.items() if k != "by_move_hits"} for f in summary["fights"]] == \
        [{k: v for k, v in f.items() if k != "by_move_hits"} for f in mine]
    assert [[m["hits"] for m in f["by_move_hits"]] for f in summary["fights"]] == \
        [[m["hits"] for m in f["by_move_hits"]] for f in mine]
    assert all("other" not in m["responses"] for f in summary["fights"] for m in f["by_move_hits"])
    assert any("other" in m["responses"] for f in mine for m in f["by_move_hits"])
    assert [f["fights"] for f in summary["fights"]] == [1]
    # the recordings: failure counts of the analysed one only, the unsure failure apart
    [recordings] = summary["recordings"]
    assert recordings["boss_id"] == "genichiro-ashina" and recordings["recordings"] == 1
    assert recordings["by_move"] == [{"move_id": "floating-passage", "damage": 1, "posture_break": 0, "death": 0, "total": 1}]
    assert recordings["uncertain"] == 1


def test_a_user_without_data_has_an_empty_summary(admin_client, client):
    tester = next(u for u in admin_client.get("/api/admin/users").json() if u["username"] == "tester")
    summary = admin_client.get(f"/api/admin/users/{tester['id']}/summary").json()
    assert summary["fights"] == [] and summary["recordings"] == []


@pytest.mark.parametrize("user_id", ["999999", "x", "-1"])
def test_unknown_users_are_not_found_for_the_admin(admin_client, user_id):
    assert admin_client.get(f"/api/admin/users/{user_id}/summary").status_code == 404


def test_only_an_admin_reads_user_summaries(admin_client, client, other_client):
    tester = next(u for u in admin_client.get("/api/admin/users").json() if u["username"] == "tester")
    for c in (client, other_client, TestClient(app)):                 # the user themselves, someone else, logged out
        assert c.get("/api/admin/users").status_code == 404
        assert c.get(f"/api/admin/users/{tester['id']}/summary").status_code == 404
