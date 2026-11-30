"""The companion app's connection tokens, fight uploads and reports (V4 M5, companion/plan.md step 4).

A token is shown once and stored only as a hash; it can upload fights and list its user's fights, nothing else; a
revoked token stops at once. Fights, like recordings, are only ever seen or changed by their owner. The worker
analyses a log with the real analysis (sekiro_analysis.gamelog), on a 57 s phase-3 stretch the owner recorded.
"""
import gzip
import io
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import models as db
from app.main import app
from app.services import companion_service
from app.worker import jobs
from app.worker.analyzer import GameLogAnalyzer

LOG = Path(__file__).parent / "data" / "companion_phase3_lightning.csv.gz"
GAME = "637ACA527538C0EC6E1F136C8ED66046E95DFBDBB1F51926E134D9916398B856"
PARAMS = {"client_fight_id": "fight-0001", "app_version": "0.1.0", "game_sha256": GAME,
          "started_at": "2026-11-30T02:31:13Z"}


@pytest.fixture(autouse=True)
def recordings_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture()
def other_client(anon_client):
    other = TestClient(app)
    resp = other.post("/api/auth/register", json={"username": "other", "password": "correct-horse"})
    assert resp.status_code == 201, resp.text
    return other


def new_token(client) -> str:
    resp = client.post("/api/companion/tokens")
    assert resp.status_code == 201, resp.text
    return resp.json()["token"]


def app_client(token: str | None) -> TestClient:
    """The app: no session cookie, only the token."""
    c = TestClient(app)
    if token:
        c.headers["Authorization"] = f"Bearer {token}"
    return c


def upload(c, body=None, **params):
    return c.post("/api/companion/fights", params={**PARAMS, **params},
                  content=LOG.read_bytes() if body is None else body)


def gz(text: str) -> bytes:
    return gzip.compress(text.encode("utf-8"))


# --- version --------------------------------------------------------------------------------------------------------

def test_the_version_needs_no_login(anon_client, monkeypatch):
    monkeypatch.setenv("COMPANION_DOWNLOAD_URL", "https://example.invalid/app.zip")
    resp = anon_client.get("/api/companion/version")
    assert resp.status_code == 200
    assert resp.json() == {"min_version": "0.1.0", "download_url": "https://example.invalid/app.zip"}


# --- tokens ---------------------------------------------------------------------------------------------------------

def test_a_token_is_shown_once_and_stored_as_a_hash(client, seeded_session):
    resp = client.post("/api/companion/tokens")
    assert resp.status_code == 201
    token = resp.json()["token"]
    assert token.startswith("sbpa_") and len(token) > 40
    listed = client.get("/api/companion/tokens").json()
    assert len(listed) == 1 and "token" not in listed[0] and listed[0]["revoked"] is False
    row = seeded_session.scalar(select(db.CompanionToken))
    assert row.token_hash == companion_service.hash_token(token) and token not in row.token_hash


def test_tokens_need_login(anon_client):
    assert anon_client.post("/api/companion/tokens").status_code == 401
    assert anon_client.get("/api/companion/tokens").status_code == 401


def test_a_revoked_token_stops_at_once(client):
    token = new_token(client)
    app_ = app_client(token)
    assert app_.get("/api/companion/fights").status_code == 200
    token_id = client.get("/api/companion/tokens").json()[0]["id"]
    assert client.delete(f"/api/companion/tokens/{token_id}").status_code == 204
    assert app_.get("/api/companion/fights").status_code == 401
    assert upload(app_).status_code == 401
    assert client.get("/api/companion/tokens").json()[0]["revoked"] is True


def test_another_users_token_cannot_be_revoked(client, other_client):
    new_token(client)
    token_id = client.get("/api/companion/tokens").json()[0]["id"]
    assert other_client.delete(f"/api/companion/tokens/{token_id}").status_code == 404
    assert client.get("/api/companion/tokens").json()[0]["revoked"] is False


def test_the_token_is_accepted_only_on_the_apps_endpoints(client):
    token = new_token(client)
    app_ = app_client(token)
    assert app_.get("/api/fights").status_code == 401            # the site's list takes the session, not the token
    assert app_.get("/api/recordings").status_code == 401
    assert app_.post("/api/companion/tokens").status_code == 401


def test_the_apps_endpoints_do_not_take_the_session(client):
    assert client.get("/api/companion/fights").status_code == 401
    assert upload(client).status_code == 401


@pytest.mark.parametrize("header", ["", "Bearer", "Bearer nope", "Basic sbpa_x", "Bearer sbpa_unknown"])
def test_a_bad_authorization_is_refused(anon_client, header):
    c = TestClient(app)
    if header:
        c.headers["Authorization"] = header
    assert c.get("/api/companion/fights").status_code == 401


# --- upload ---------------------------------------------------------------------------------------------------------

def test_an_upload_is_queued_for_its_user(client, seeded_session, recordings_dir):
    resp = upload(app_client(new_token(client)))
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued" and body["report_path"] == f"/fights/{body['id']}"
    row = seeded_session.get(db.Fight, int(body["id"]))
    assert row.user.username == "tester" and row.boss.slug == "genichiro-ashina"
    assert row.game_version == "1.06" and row.game_sha256 == GAME.lower() and row.app_version == "0.1.0"
    assert (recordings_dir / row.storage_path).read_bytes() == LOG.read_bytes()
    assert row.size_bytes == LOG.stat().st_size and row.started_at is not None
    assert not list(recordings_dir.rglob("*.part"))
    listed = client.get("/api/fights").json()
    assert [f["id"] for f in listed] == [body["id"]] and listed[0]["status"] == "queued"


def test_a_retried_upload_is_stored_once(client, seeded_session, recordings_dir):
    app_ = app_client(new_token(client))
    first = upload(app_).json()
    again = upload(app_)
    assert again.status_code == 201 and again.json()["id"] == first["id"]
    assert seeded_session.scalar(select(func.count()).select_from(db.Fight)) == 1
    assert len(list((recordings_dir / "fights").rglob("*.gz"))) == 1


@pytest.mark.parametrize("params,code", [
    ({"game_sha256": "0" * 64}, "unsupported_game"),
    ({"app_version": "0.0.9"}, "app_too_old"),
    ({"app_version": "latest"}, "bad_request"),
    ({"client_fight_id": "x"}, "bad_request"),
    ({"client_fight_id": "../../etc/passwd"}, "bad_request"),
])
def test_an_unsupported_request_is_refused(client, params, code, recordings_dir):
    resp = upload(app_client(new_token(client)), **params)
    assert resp.status_code == 400 and resp.json()["detail"]["code"] == code
    assert not list(recordings_dir.rglob("*.gz*"))


def header_line() -> str:
    return ",".join(companion_service.LOG_COLUMNS) + "\r\n"


@pytest.mark.parametrize("body", [
    b"",
    b"not gzip at all",
    gzip.compress(b"t_perf,who\r\n1,wolf\r\n"),                      # other columns
    gzip.compress(header_line().encode())[:-8],                       # cut off
    gzip.compress(header_line().encode()) + gzip.compress(b"x" * 100),  # data after the end
])
def test_a_file_that_is_not_a_log_is_refused(client, body, recordings_dir):
    resp = upload(app_client(new_token(client)), body=body)
    assert resp.status_code == 400 and resp.json()["detail"]["code"] == "not_a_log"
    assert not list(recordings_dir.rglob("*.gz*"))


def test_an_upload_over_the_limit_is_refused(client, monkeypatch, recordings_dir):
    monkeypatch.setattr(companion_service, "MAX_LOG_BYTES", 1000)
    resp = upload(app_client(new_token(client)))
    assert resp.status_code == 413 and resp.json()["detail"]["code"] == "too_large"
    assert not list(recordings_dir.rglob("*.gz*"))


def test_a_log_that_inflates_too_much_is_refused(client, monkeypatch):
    # a small file that decompresses to far more than the limit: checked in pieces, never held in memory
    monkeypatch.setattr(companion_service, "MAX_LOG_TEXT_BYTES", 10_000)
    bomb = gzip.compress((header_line() + "0" * 1_000_000).encode())
    resp = upload(app_client(new_token(client)), body=bomb)
    assert resp.status_code == 413 and resp.json()["detail"]["code"] == "too_large"


def test_the_check_reads_a_large_log_in_pieces(tmp_path):
    path = tmp_path / "big.csv.gz"
    text = header_line() + ("1,2,wolf,0x1,,,,,1120,1120,0,420,0,0,0," + "ff" * 0x120 + "\r\n") * 20000
    co = zlib.compressobj(9, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
    path.write_bytes(co.compress(text.encode()) + co.flush())
    companion_service.check_log(path)            # no exception


# --- isolation ------------------------------------------------------------------------------------------------------

def test_a_fight_is_seen_only_by_its_owner(client, other_client):
    fight_id = upload(app_client(new_token(client))).json()["id"]
    assert other_client.get("/api/fights").json() == []
    assert other_client.get(f"/api/fights/{fight_id}").status_code == 404
    assert other_client.delete(f"/api/fights/{fight_id}").status_code == 404
    assert app_client(new_token(other_client)).get("/api/companion/fights").json() == []
    assert client.get(f"/api/fights/{fight_id}").status_code == 200


def test_each_token_uploads_for_its_own_user(client, other_client, seeded_session):
    upload(app_client(new_token(other_client)), client_fight_id="fight-other-01")
    owners = [f.user.username for f in seeded_session.scalars(select(db.Fight))]
    assert owners == ["other"]
    assert client.get("/api/fights").json() == []


def test_deleting_a_fight_removes_its_log(client, seeded_session, recordings_dir):
    fight_id = upload(app_client(new_token(client))).json()["id"]
    path = recordings_dir / seeded_session.get(db.Fight, int(fight_id)).storage_path
    assert client.delete(f"/api/fights/{fight_id}").status_code == 204
    assert not path.exists() and client.get(f"/api/fights/{fight_id}").status_code == 404


# --- the worker -----------------------------------------------------------------------------------------------------

def test_the_worker_analyses_a_log(client, seeded_session):
    fight_id = upload(app_client(new_token(client))).json()["id"]
    row = jobs.process_next_fight(seeded_session, GameLogAnalyzer())
    assert row is not None and row.status == "done", row.error
    assert row.analysis_version == "log-v1" and row.phase_reached == 3 and row.won is False
    assert row.from_log_start is True and row.reversals == 3 and row.chain_mismatches == 0 and row.cut_plays == 4

    report = client.get(f"/api/fights/{fight_id}").json()
    assert report["fight"]["status"] == "done" and report["fight"]["duration_s"] == pytest.approx(56.98, abs=0.01)
    assert [(f["time_s"], f["type"], f["move_id"], f["sure"]) for f in report["failures"]] == [
        (22.22, "damage", "lightning-of-tomoe-smash", True),
        (34.63, "death", "slash-combo", True),
    ]
    assert report["failures"][0]["events"] == [{"type": "damage", "time_s": 22.217}, {"type": "damage", "time_s": 22.384}]
    assert len(report["occurrences"]) == 13 and sum(o["hit"] for o in report["occurrences"]) == 2
    assert report["uncertain_failures"] == 0
    by_move = {m["move_id"]: m for m in report["by_move"]}
    assert by_move["lightning-of-tomoe-smash"]["hit"] == 1 and by_move["lightning-of-tomoe-smash"]["damage"] == 1
    assert by_move["slash-combo"]["death"] == 1
    assert sum(m["came"] for m in report["by_move"]) + report["uncertain_occurrences"] == 13
    assert app_client(new_token(client)).get("/api/companion/fights").json()[0]["status"] == "done"


def test_a_log_without_castle_genichiro_is_rejected(client, seeded_session):
    text = gzip.decompress(LOG.read_bytes()).decode("utf-8")
    lines = text.splitlines(keepends=True)
    wolf_only = lines[0] + "".join(line for line in lines[1:] if ",wolf," in line)
    upload(app_client(new_token(client)), body=gz(wolf_only))
    row = jobs.process_next_fight(seeded_session, GameLogAnalyzer())
    assert row.status == "rejected" and row.reject_code == "not_genichiro"
    assert row.failures == [] and row.occurrences == []


class BrokenAnalyzer:
    version = "broken"

    def analyze(self, log):
        raise RuntimeError("boom")


def test_a_failed_analysis_keeps_nothing(client, seeded_session):
    upload(app_client(new_token(client)))
    row = jobs.process_next_fight(seeded_session, BrokenAnalyzer())
    assert row.status == "failed" and "boom" in row.error
    assert row.failures == [] and row.occurrences == []


def test_a_move_the_boss_does_not_have_fails_the_fight(client, seeded_session):
    class Unknown:
        version = "x"

        def analyze(self, log):
            fight = GameLogAnalyzer().analyze(log)[0]
            failure = fight.failures[0].__class__(time_s=1.0, type="damage", phase=3, sure=True, move="no-such-move",
                                                   candidates=(("no-such-move", 1.0),), events=(("damage", 1.0),))
            return [fight.__class__(**{**fight.__dict__, "failures": (failure,)})]

    upload(app_client(new_token(client)))
    row = jobs.process_next_fight(seeded_session, Unknown())
    assert row.status == "failed" and "no-such-move" in row.error and row.failures == []


def test_fight_logs_go_before_videos(client, seeded_session, monkeypatch):
    upload(app_client(new_token(client)))
    seen = []
    monkeypatch.setattr(jobs, "check_next", lambda session: seen.append("check") or None)
    assert jobs.run_once(seeded_session, None, GameLogAnalyzer()) is True
    assert seen == [] and seeded_session.scalar(select(db.Fight)).status == "done"
    assert jobs.run_once(seeded_session, None, GameLogAnalyzer()) is False and seen == ["check"]


def test_without_the_log_analysis_fights_wait(client, seeded_session):
    upload(app_client(new_token(client)))
    assert jobs.run_once(seeded_session, None, None) is False
    assert seeded_session.scalar(select(db.Fight)).status == "queued"


def test_a_fight_left_half_done_goes_back_to_the_queue(client, seeded_session):
    upload(app_client(new_token(client)))
    row = seeded_session.scalar(select(db.Fight))
    row.status = "processing"
    row.failures.append(db.FightFailure(time_s=1.0, type="damage", phase=1, sure=False, candidates=[], events=[]))
    seeded_session.commit()
    jobs.recover_interrupted(seeded_session)
    assert row.status == "queued" and row.failures == []
