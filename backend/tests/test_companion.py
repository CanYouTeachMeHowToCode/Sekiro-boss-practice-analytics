"""The companion app's connection tokens, fight uploads and reports (V4 M5, companion/plan.md step 4).

A token is shown once and stored only as a hash; it can upload fights and list its user's fights, nothing else; a
revoked token stops at once. Fights, like recordings, are only ever seen or changed by their owner. The worker
analyses a log with the real analysis (sekiro_analysis.gamelog), on a 57 s phase-3 stretch the owner recorded.
"""
import dataclasses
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
    ({"boss": "guardian-ape"}, "unsupported_boss"),  # a boss of the site the log analysis does not know yet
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
    assert row.analysis_version == "log-v2" and row.phase_reached == 3 and row.won is False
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


OWL_LOG = Path(__file__).parent / "data" / "owl_father_phase_change.csv.gz"


def test_the_worker_analyses_an_owl_log_with_his_moves(client, seeded_session):
    fight_id = upload(app_client(new_token(client)), body=OWL_LOG.read_bytes(), boss="owl-father",
                      app_version="0.3.0").json()["id"]
    row = jobs.process_next_fight(seeded_session, GameLogAnalyzer())
    assert row is not None and row.status == "done", row.error
    assert row.boss.slug == "owl-father" and row.phase_reached == 2 and row.won is False and row.chain_mismatches == 0

    report = client.get(f"/api/fights/{fight_id}").json()
    assert report["fight"]["boss_id"] == "owl-father"
    assert [(f["type"], f["move_id"], f["sure"]) for f in report["failures"]] == [
        ("death", "mikiri-counter", True),
        ("damage", "slash-combo", True),
        ("posture_break", "backflip-shuriken", True),
    ]
    assert "fire-owl" in {o["move_id"] for o in report["occurrences"]}          # the bird's moves count too
    (summary,) = client.get("/api/fights/summary").json()
    assert summary["boss_id"] == "owl-father" and summary["fights"] == 1


ISSHIN_LOG = Path(__file__).parent / "data" / "isshin_phases_lightning.csv.gz"
TOMOE_LOG = Path(__file__).parent / "data" / "tomoe_mortal_blade.csv.gz"


def test_the_worker_analyses_isshin_and_tomoe_logs_with_their_own_moves(client, seeded_session):
    """Both joined the site once they passed their measurement (plan_sword_saint_isshin.md step 7, owner 2026-12-09)."""
    c = app_client(new_token(client))
    isshin_id = upload(c, body=ISSHIN_LOG.read_bytes(), boss="isshin-sword-saint", app_version="0.4.0",
                       client_fight_id="fight-isshin").json()["id"]
    tomoe_id = upload(c, body=TOMOE_LOG.read_bytes(), boss="genichiro-way-of-tomoe", app_version="0.4.0",
                      client_fight_id="fight-tomoe").json()["id"]
    for _ in range(2):
        row = jobs.process_next_fight(seeded_session, GameLogAnalyzer())
        assert row is not None and row.status == "done", row.error

    isshin = client.get(f"/api/fights/{isshin_id}").json()
    assert isshin["fight"]["boss_id"] == "isshin-sword-saint"
    assert (isshin["fight"]["phase_reached"], isshin["fight"]["won"]) == (3, False)
    assert [f["move_id"] for f in isshin["failures"]][:2] == ["counter-slash-sword-spear", "counter-slash-sword-spear"]
    tomoe = client.get(f"/api/fights/{tomoe_id}").json()
    assert tomoe["fight"]["boss_id"] == "genichiro-way-of-tomoe"
    assert [(f["type"], f["move_id"]) for f in tomoe["failures"]] == [("damage", "mortal-blade")]
    assert {s["boss_id"] for s in client.get("/api/fights/summary").json()} == {"isshin-sword-saint",
                                                                                 "genichiro-way-of-tomoe"}

def test_a_log_without_castle_genichiro_is_rejected(client, seeded_session):
    text = gzip.decompress(LOG.read_bytes()).decode("utf-8")
    lines = text.splitlines(keepends=True)
    wolf_only = lines[0] + "".join(line for line in lines[1:] if ",wolf," in line)
    upload(app_client(new_token(client)), body=gz(wolf_only))
    row = jobs.process_next_fight(seeded_session, GameLogAnalyzer())
    assert row.status == "rejected" and row.reject_code == "not_genichiro"
    assert row.failures == [] and row.occurrences == [] and row.hits == [] and row.hits_version is None


class BrokenAnalyzer:
    version = "broken"

    def analyze(self, log, boss):
        raise RuntimeError("boom")


def test_a_failed_analysis_keeps_nothing(client, seeded_session):
    upload(app_client(new_token(client)))
    row = jobs.process_next_fight(seeded_session, BrokenAnalyzer())
    assert row.status == "failed" and "boom" in row.error
    assert row.failures == [] and row.occurrences == [] and row.hits == [] and row.hits_version is None


def test_a_move_the_boss_does_not_have_fails_the_fight(client, seeded_session):
    class Unknown:
        version = "x"

        def analyze(self, log, boss):
            fight = GameLogAnalyzer().analyze(log, boss)[0]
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
    row.hits_version = "log-v2"
    seeded_session.commit()
    jobs.recover_interrupted(seeded_session)
    assert row.status == "queued" and row.failures == [] and row.hits == [] and row.hits_version is None


# --- the hits of a fight (M8 on the site: research/failure_attribution/plan_m8_product.md, item 2) -------------------

EXCERPTS = [(LOG, "genichiro-ashina", "0.1.0"), (OWL_LOG, "owl-father", "0.3.0"),
            (ISSHIN_LOG, "isshin-sword-saint", "0.4.0"), (TOMOE_LOG, "genichiro-way-of-tomoe", "0.4.0")]


def analysed(client, seeded_session, log=LOG, boss="genichiro-ashina", app_version="0.4.0", analyzer=None, **params):
    """A fight the app uploaded and the worker analysed: its row."""
    fight_id = upload(app_client(new_token(client)), body=log.read_bytes(), boss=boss, app_version=app_version,
                      **params).json()["id"]
    row = jobs.process_next_fight(seeded_session, analyzer or GameLogAnalyzer())
    assert row is not None and row.id == int(fight_id)
    return row


def stored(row):
    """Each stored hit, with the times of the occurrence and the failure rows it is linked to."""
    return [(h.start_s, h.number, h.animation, h.kind, h.phase, h.response, h.outcomes, h.contact_s, h.press_s,
             h.occurrence.start_s, h.failure.time_s if h.failure else None) for h in row.hits]


def expected(fight):
    """The same of the analysis's hits, through its own indexes."""
    return [(h.time_s, h.number, h.animation, h.kind, h.phase, h.response, list(h.outcomes), h.contact_s, h.press_s,
             fight.occurrences[h.occurrence].start_s, fight.failures[h.failure].time_s if h.failure is not None else None)
            for h in fight.hits]


@pytest.mark.parametrize("log,boss,app_version", EXCERPTS, ids=[b for _, b, _ in EXCERPTS])
def test_the_worker_stores_every_hit_linked_to_its_own_occurrence_and_failure(client, seeded_session, log, boss,
                                                                              app_version):
    row = analysed(client, seeded_session, log, boss, app_version)
    fight = GameLogAnalyzer().analyze(log, boss)[0]
    assert row.status == "done" and row.hits_version == row.analysis_version == "log-v2", row.error
    assert len(row.hits) == len(fight.hits) > 0 and stored(row) == expected(fight)
    assert len(row.failures) == len(fight.failures) and len(row.occurrences) == len(fight.occurrences)
    assert [f.unmatched for f in row.failures] == [[] for _ in fight.failures] and row.unmatched_responses == []


def test_the_quad_shot_and_two_hits_of_one_failure_as_in_the_plan(client, seeded_session):
    """The examples of plan_m8_product.md section 1: Isshin's quad shot, three shots deflected and the fourth guarded at
    a cost, a failure; Owl's slash combo, two hits whose damage is one failure."""
    isshin = analysed(client, seeded_session, ISSHIN_LOG, "isshin-sword-saint", client_fight_id="fight-isshin")
    shots = [h for h in isshin.hits if h.animation == 100003018][:4]
    assert [(h.number, h.kind, h.response, h.outcomes) for h in shots] == [
        (1, "bullet", "deflect", ["contact"]), (2, "bullet", "deflect", ["contact"]),
        (3, "bullet", "deflect", ["contact"]), (4, "bullet", "guard", ["damage"])]
    assert len({h.occurrence_id for h in shots}) == 1 and [h.failure_id is not None for h in shots] == [False] * 3 + [True]
    assert shots[3].failure.move.slug == "quad-shot" and shots[3].failure.time_s == pytest.approx(89.42, abs=0.01)
    assert all(h.start_s < h.contact_s for h in shots)                  # a shot: fired, then it met Wolf

    owl = analysed(client, seeded_session, OWL_LOG, "owl-father", "0.3.0", client_fight_id="fight-owl")
    combo = [h for h in owl.hits if h.failure and h.failure.time_s == pytest.approx(65.72, abs=0.01)]
    assert [(h.animation, h.response, h.outcomes) for h in combo] == [(3000, "none", ["damage"]),
                                                                       (3001, "guard", ["damage"])]
    assert len({h.failure_id for h in combo}) == 1 and len(combo[0].failure.events) == 2


def test_hits_name_the_rows_made_for_them_whatever_order_those_are_stored_in(client, seeded_session):
    """Review 1 of plan item 1: failures and occurrences are stored sorted by time, so a place among the stored ones is
    not the analysis's index. Here the analysis lists its last failure and last occurrence first, and the hit names them."""
    class LastFirst:
        version = "log-v2"

        def analyze(self, log, boss):
            fight = GameLogAnalyzer().analyze(log, boss)[0]
            hit = dataclasses.replace(fight.hits[0], occurrence=0, failure=0)
            return [dataclasses.replace(fight, failures=fight.failures[::-1], occurrences=fight.occurrences[::-1],
                                        hits=(hit,))]

    row = analysed(client, seeded_session, analyzer=LastFirst())
    assert row.status == "done", row.error
    (hit,) = row.hits
    assert len(row.failures) > 1 and hit.failure.time_s == max(f.time_s for f in row.failures)
    assert len(row.occurrences) > 1 and hit.occurrence.start_s == max(o.start_s for o in row.occurrences)


def test_a_fight_analysed_twice_is_stored_once(client, seeded_session):
    row = analysed(client, seeded_session)
    first = (stored(row), len(row.failures), len(row.occurrences))
    row.status = "queued"                       # back in the queue without scripts/reanalyze.py, as a retry would be
    seeded_session.commit()
    assert jobs.process_next_fight(seeded_session, GameLogAnalyzer()).status == "done"
    seeded_session.refresh(row)
    assert (stored(row), len(row.failures), len(row.occurrences)) == first
    assert seeded_session.scalar(select(func.count()).select_from(db.FightHit)) == len(row.hits) > 0


def test_a_failed_analysis_keeps_nothing_of_an_earlier_one_either(client, seeded_session):
    row = analysed(client, seeded_session)
    assert row.hits and row.hits_version
    row.status = "queued"
    seeded_session.commit()
    assert jobs.process_next_fight(seeded_session, BrokenAnalyzer()).status == "failed"
    seeded_session.refresh(row)
    assert (row.failures, row.occurrences, row.hits, row.hits_version, row.analysis_version) == ([], [], [], None, None)
    assert seeded_session.scalar(select(func.count()).select_from(db.FightHit)) == 0


def test_a_hit_naming_a_failure_that_is_not_there_fails_the_fight(client, seeded_session):
    class Inconsistent:
        version = "log-v2"

        def analyze(self, log, boss):
            fight = GameLogAnalyzer().analyze(log, boss)[0]
            hit = dataclasses.replace(fight.hits[-1], failure=len(fight.failures))
            return [dataclasses.replace(fight, hits=(*fight.hits[:-1], hit))]

    row = analysed(client, seeded_session, analyzer=Inconsistent())
    assert row.status == "failed" and "names failure 2 of 2" in row.error
    assert (row.failures, row.occurrences, row.hits, row.hits_version) == ([], [], [], None)


def test_deleting_an_analysed_fight_leaves_no_row_of_it(client, seeded_session):
    row = analysed(client, seeded_session)
    assert row.hits and client.delete(f"/api/fights/{row.id}").status_code == 204
    for table in (db.FightHit, db.FightFailure, db.FightOccurrence):
        assert seeded_session.scalar(select(func.count()).select_from(table)) == 0


PER_HIT = ("hits_analyzed", "hits", "by_move_hits")


def without_hits(report):
    """A report without what the per-hit analysis adds to it."""
    return {**{k: v for k, v in report.items() if k not in PER_HIT},
            "failures": [{k: v for k, v in f.items() if k != "hit_ids"} for f in report["failures"]]}


def as_before_the_hits(seeded_session, row):
    """The fight as one analysed before the per-hit analysis is stored: no hits, NULL markers (the migration adds
    nothing to existing fights)."""
    row.hits.clear()
    row.hits_version = row.unmatched_responses = None
    for f in row.failures:
        f.unmatched = None
    seeded_session.commit()


def test_a_fight_analysed_before_the_hits_reads_as_before(client, seeded_session):
    """Its report is what it was, and says it has no per-hit analysis (plan section 1: "暂无逐击分析")."""
    row = analysed(client, seeded_session)
    report = client.get(f"/api/fights/{row.id}").json()
    as_before_the_hits(seeded_session, row)
    old = client.get(f"/api/fights/{row.id}").json()
    assert without_hits(old) == without_hits(report)
    assert (old["hits_analyzed"], old["hits"], old["by_move_hits"]) == (False, [], [])
    assert all(f["hit_ids"] == [] for f in old["failures"])


# --- the hits in the report and the summary (M8 on the site, item 3) -------------------------------------------------

def by_move_hits(report):
    return {m["move_id"]: m for m in report["by_move_hits"]}


def test_the_report_lists_every_hit_and_keeps_the_inferences_from_a_tester(client, seeded_session):
    """Plan section 3: each hit with its occurrence and its failure; the game's verdicts with their response; the
    inferred and unverified responses for an administrator only (owner, 2026-12-21), the outcomes for everyone."""
    row = analysed(client, seeded_session, ISSHIN_LOG, "isshin-sword-saint", client_fight_id="fight-isshin")
    report = client.get(f"/api/fights/{row.id}").json()
    hits = report["hits"]
    assert report["hits_analyzed"] is True and len(hits) == len(row.hits) == 61
    occurrences, failures = {o["id"] for o in report["occurrences"]}, {f["id"]: f for f in report["failures"]}
    assert all(h["occurrence_id"] in occurrences and h["failure_id"] in (None, *failures) for h in hits)
    for f in report["failures"]:                         # each failure lists the hits that point to it, and only those
        assert f["hit_ids"] and set(f["hit_ids"]) == {h["id"] for h in hits if h["failure_id"] == f["id"]}
    for h in hits:
        if h["source"] == "verdict":
            assert h["response"] in ("deflect", "guard", "mikiri", "lightning")
        else:
            assert (h["response"], h["tool"], h["press_s"], h["press_anim"], h["repress"], h["flags"]) == (
                None, None, None, None, None, [])
        assert h["outcomes"]
    moves = by_move_hits(report)
    assert moves["quad-shot"] == {"move_id": "quad-shot", "hits": 8, "responses": {"deflect": 6, "guard": 2},
                                  "outcomes": {"contact": 6, "damage": 2}, "sources": {"verdict": 8}, "failures": 2,
                                  "caught": 6, "touched": 0, "missed": 0, "struck": 2, "rows": []}
    assert moves["counter-slash-sword-spear"] == {
        "move_id": "counter-slash-sword-spear", "hits": 6, "responses": {"deflect": 2, "other": 4},
        "outcomes": {"damage": 2, "no_contact": 2, "contact": 2}, "sources": {"verdict": 2, "other": 4}, "failures": 2,
        "caught": 2, "touched": 0, "missed": 2, "struck": 2, "rows": []}
    quad = next(m for m in report["by_move"] if m["move_id"] == "quad-shot")     # M6's counts, apart and unchanged
    assert (quad["came"], quad["hit"], quad["damage"]) == (2, 2, 2)


def test_an_administrator_gets_every_response_in_their_own_report_and_summary(client, seeded_session):
    row = analysed(client, seeded_session, ISSHIN_LOG, "isshin-sword-saint", client_fight_id="fight-isshin")
    row.user.is_admin = True
    seeded_session.commit()
    report = client.get(f"/api/fights/{row.id}").json()
    assert all(h["response"] for h in report["hits"])
    counter = by_move_hits(report)["counter-slash-sword-spear"]
    assert counter["responses"] == {"none": 1, "dodge": 2, "deflect": 2, "attack": 1}
    assert counter["sources"] == {"verdict": 2, "inferred": 4}
    # each response with the results of its hits, the administrator's alone (owner, 2026-12-26)
    assert {(r["response"], r["source"]): (r["caught"], r["touched"], r["missed"], r["struck"]) for r in counter["rows"]} \
        == {("deflect", "verdict"): (2, 0, 0, 0), ("dodge", "inferred"): (0, 0, 2, 0),
            ("attack", "inferred"): (0, 0, 0, 1), ("none", "inferred"): (0, 0, 0, 1)}
    (summary,) = client.get("/api/fights/summary").json()
    assert {m["move_id"]: m for m in summary["by_move_hits"]}["counter-slash-sword-spear"]["responses"] == \
        counter["responses"]


def test_each_hit_falls_to_one_result_of_the_bar():
    """Owner, 2026-12-26: a tester's table shows each move's hits as one bar of four results. Caught: settled by the
    game (deflect, guard, Mikiri, lightning) and no failure; touched: it met Wolf at no cost with no settled verdict;
    missed: it never met him; struck: it fell to a failure. The rows of response by result are the administrator's."""
    hits = [("m", "deflect", None, [], ["contact"], None),            # caught
            ("m", "lightning", None, ["art"], ["damage"], None),      # caught: a reversal's own HP is no failure
            ("m", "lightning", None, ["unknown"], ["damage"], None),  # caught: HP lost, no failure, though unverified
            ("m", "deflect", "unsettled", [], ["contact"], None),     # touched: no settled verdict
            ("m", "none", None, [], ["contact"], None),               # touched: met at no cost, no verdict
            ("m", "dodge", None, [], ["no_contact"], None),           # missed
            ("m", "guard", None, [], ["damage"], 7),                  # struck: guarded, still lost HP
            ("m", "none", None, [], ["damage", "death"], 8)]          # struck
    [tester], [admin] = companion_service.count_hits(hits, False), companion_service.count_hits(hits, True)
    for m in (tester, admin):
        assert (m.caught, m.touched, m.missed, m.struck) == (3, 2, 1, 2)
        assert m.caught + m.touched + m.missed + m.struck == m.hits
    assert tester.rows == []
    assert {(r.response, r.source): (r.caught, r.touched, r.missed, r.struck) for r in admin.rows} == {
        ("deflect", "verdict"): (1, 0, 0, 0), ("lightning", "verdict"): (1, 0, 0, 0), ("lightning", "unverified"): (1, 0, 0, 0),
        ("deflect", "unverified"): (0, 1, 0, 0), ("none", "inferred"): (0, 1, 0, 1),
        ("dodge", "inferred"): (0, 0, 1, 0), ("guard", "verdict"): (0, 0, 0, 1)}


EVIDENCE = ("tool", "press_anim", "press_s", "press_window", "repress")


def test_a_tester_gets_only_the_games_verdict_and_the_outcomes_of_each_hit(client, seeded_session):
    """Owner, 2026-12-21 and 2026-12-25: for a viewer who is not an administrator the server sends a hit's outcomes and,
    when the game settled it, its response, and nothing of the evidence behind it. This log's Sakura Dance lightning at
    42.816 s carries the combat art (tool 1103, flag art) and every guard its press; a tester gets none of them."""
    row = analysed(client, seeded_session)
    report = client.get(f"/api/fights/{row.id}").json()
    art = next(h for h in report["hits"] if h["response"] == "lightning" and abs(h["start_s"] - 42.816) < 0.05)
    assert art["source"] == "verdict" and art["outcomes"]
    for h in report["hits"]:
        assert all(h[k] is None for k in EVIDENCE) and h["flags"] == []
        assert (h["response"] is not None) == (h["source"] == "verdict")
    row.user.is_admin = True
    seeded_session.commit()
    full = {h["id"]: h for h in client.get(f"/api/fights/{row.id}").json()["hits"]}
    assert (full[art["id"]]["tool"], full[art["id"]]["flags"]) == (1103, ["art"])
    assert any(h["press_anim"] is not None for h in full.values())


def test_a_response_a_death_hid_is_to_check(client, seeded_session):
    """Owner, 2026-12-25: when Wolf's death hid his deflect or guard (flag died) the response comes from a rule, not
    from the game's animation, so it is unverified: the administrator sees it marked so, a tester gets no response and
    counts it under other."""
    class DeathHid:
        version = "log-v2"

        def analyze(self, log, boss):
            fight = GameLogAnalyzer().analyze(log, boss)[0]
            k = next(i for i, h in enumerate(fight.hits) if h.response == "deflect" and not h.flags)
            hit = dataclasses.replace(fight.hits[k], flags=("died",))
            return [dataclasses.replace(fight, hits=(*fight.hits[:k], hit, *fight.hits[k + 1:]))]

    assert companion_service.hit_source("deflect", None, ["died"]) is companion_service.HitSource.UNVERIFIED
    row = analysed(client, seeded_session, analyzer=DeathHid())
    died = next(h for h in row.hits if "died" in h.flags)
    report = client.get(f"/api/fights/{row.id}").json()
    hit = next(h for h in report["hits"] if h["id"] == str(died.id))
    assert (hit["source"], hit["response"], hit["flags"]) == ("unverified", None, [])
    move = died.occurrence.move.slug
    counted = by_move_hits(report)[move]
    assert counted["sources"].get("other", 0) >= 1 and counted["responses"].get("other", 0) >= 1
    row.user.is_admin = True
    seeded_session.commit()
    full = next(h for h in client.get(f"/api/fights/{row.id}").json()["hits"] if h["id"] == str(died.id))
    assert (full["source"], full["response"], full["flags"]) == ("unverified", "deflect", ["died"])


def test_two_hits_of_one_failure_are_both_listed_and_the_failure_counted_once(client, seeded_session):
    row = analysed(client, seeded_session, OWL_LOG, "owl-father", "0.3.0", client_fight_id="fight-owl")
    report = client.get(f"/api/fights/{row.id}").json()
    combo = next(f for f in report["failures"] if f["time_s"] == pytest.approx(65.72, abs=0.01))
    assert len(combo["hit_ids"]) == 2 and len(combo["events"]) == 2
    move_of = {o["id"]: o["move_id"] for o in report["occurrences"]}
    mine = [h for h in report["hits"] if move_of[h["occurrence_id"]] == "slash-combo"]
    slash = by_move_hits(report)["slash-combo"]
    assert slash["failures"] == len({h["failure_id"] for h in mine if h["failure_id"]})
    assert slash["outcomes"]["damage"] == sum("damage" in h["outcomes"] for h in mine) > slash["failures"]


def test_a_fight_whose_hits_were_analysed_and_none_came_says_so(client, seeded_session):
    """Plan section 1: "本场没有到达判定的攻击", only when the per-hit analysis was done."""
    row = analysed(client, seeded_session)
    row.hits.clear()
    seeded_session.commit()
    report = client.get(f"/api/fights/{row.id}").json()
    assert (report["hits_analyzed"], report["hits"], report["by_move_hits"]) == (True, [], [])


def test_the_hits_of_an_occurrence_whose_move_is_not_certain_are_counted_apart(client, seeded_session):
    row = analysed(client, seeded_session, ISSHIN_LOG, "isshin-sword-saint", client_fight_id="fight-isshin")
    shots = [h for h in row.hits if h.animation == 100003018][:4]
    occurrence = shots[0].occurrence
    occurrence.candidates, occurrence.move = [occurrence.move.slug, "counter-slash-sword-spear"], None
    seeded_session.commit()
    moves = by_move_hits(client.get(f"/api/fights/{row.id}").json())
    assert moves[None]["hits"] == 4 and moves["quad-shot"]["hits"] == 4
    assert list(moves)[-1] is None                       # the uncertain ones last


def test_a_hit_with_two_outcomes_counts_under_both(client, seeded_session):
    row = analysed(client, seeded_session, ISSHIN_LOG, "isshin-sword-saint", client_fight_id="fight-isshin")
    shot = [h for h in row.hits if h.animation == 100003018][3]
    shot.outcomes = ["damage", "death"]
    seeded_session.commit()
    quad = by_move_hits(client.get(f"/api/fights/{row.id}").json())["quad-shot"]
    assert quad["hits"] == 8 and quad["outcomes"] == {"contact": 6, "damage": 2, "death": 1}


def test_the_summary_counts_hits_only_from_fights_that_had_the_per_hit_analysis(client, other_client, seeded_session):
    """Plan section 3.4: the per-hit part counts the fights that had it and says how many; the occurrence counts are
    M6's, over every analysed fight; nothing is filled in for the others."""
    first = analysed(client, seeded_session)
    second = analysed(client, seeded_session, client_fight_id="fight-0002")
    as_before_the_hits(seeded_session, second)
    (summary,) = client.get("/api/fights/summary").json()
    assert (summary["fights"], summary["hits_fights"]) == (2, 1)
    assert sum(m["hits"] for m in summary["by_move_hits"]) == len(first.hits) > 0
    assert sum(m["came"] for m in summary["by_move"]) + summary["uncertain_occurrences"] == 2 * len(first.occurrences)
    report = client.get(f"/api/fights/{first.id}").json()
    assert summary["by_move_hits"] == report["by_move_hits"]              # one fight with hits: the same counts
    assert other_client.get("/api/fights/summary").json() == []
    assert other_client.get(f"/api/fights/{first.id}").status_code == 404


# --- a recording attached to a fight for clips ------------------------------------------------------------------------

from sekiro_analysis.gamelog.align import Alignment  # noqa: E402

from app.worker import checks, media  # noqa: E402

VIDEO = b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 4


def analysed_fight(client, seeded_session):
    fight_id = upload(app_client(new_token(client))).json()["id"]
    jobs.process_next_fight(seeded_session, GameLogAnalyzer())
    return fight_id


def attach(client, fight_id, body=VIDEO, filename="fight.mp4"):
    return client.post(f"/api/fights/{fight_id}/recording?filename={filename}", content=body)


class FakeAligner:
    def __init__(self, result=(Alignment(offset_s=5.0, matched=6, considered=6), None), error=None):
        self.result, self.error, self.calls = result, error, []

    def align(self, log, video, boss):
        self.calls.append((log, video))
        if self.error:
            raise self.error
        return self.result


@pytest.fixture()
def fake_media(monkeypatch):
    """ffprobe and the clip cutter, without ffmpeg: a 60 s 1080p60 video, and clips that are small files."""
    cut = []
    monkeypatch.setattr(media, "probe", lambda path: media.VideoInfo(1920, 1080, 60.0, 60.0))
    monkeypatch.setattr(checks, "format_problem", lambda info: None)

    def cut_clip(video, start, end, out):
        cut.append((round(start, 3), round(end, 3)))
        out.write_bytes(b"clip")
    monkeypatch.setattr(media, "cut_clip", cut_clip)
    return cut


def test_a_recording_goes_only_to_the_users_own_analysed_fight(client, other_client, seeded_session, recordings_dir):
    queued = upload(app_client(new_token(client))).json()["id"]
    assert attach(client, queued).json()["detail"]["code"] == "not_analysed"
    jobs.process_next_fight(seeded_session, GameLogAnalyzer())
    assert attach(other_client, queued).status_code == 404
    assert attach(client, queued, filename="fight.txt").json()["detail"]["code"] == "unsupported_type"
    resp = attach(client, queued)
    assert resp.status_code == 202 and resp.json()["video_status"] == "uploaded"
    row = seeded_session.get(db.Fight, int(queued))
    assert (recordings_dir / row.video_path).read_bytes() == VIDEO
    assert attach(client, queued).status_code == 409                  # one at a time
    assert client.get(f"/api/fights/{queued}").json()["fight"]["video_status"] == "uploaded"


def test_the_worker_cuts_a_clip_of_each_failure_and_keeps_only_the_clips(client, other_client, seeded_session,
                                                                          recordings_dir, fake_media):
    fight_id = analysed_fight(client, seeded_session)
    attach(client, fight_id)
    aligner = FakeAligner()
    row = jobs.align_next_video(seeded_session, aligner)
    assert row.video_status == "attached" and row.video_offset_s == 5.0 and row.video_matched == 6
    assert row.video_path is None and not list((recordings_dir / "fights").rglob("*-video-*"))   # the video is gone
    # the failures at 22.22 s and 34.63 s: video time = fight time + 5, from 3 s before to 2 s after
    assert fake_media == [(24.22, 29.22), (36.63, 41.63)]
    report = client.get(f"/api/fights/{fight_id}").json()
    assert [(f["has_clip"], f["clip_start_s"]) for f in report["failures"]] == [(True, 19.22), (True, 31.63)]
    failure_id = report["failures"][0]["id"]
    assert client.get(f"/api/fights/{fight_id}/failures/{failure_id}/clip").content == b"clip"
    assert other_client.get(f"/api/fights/{fight_id}/failures/{failure_id}/clip").status_code == 404


def test_a_recording_of_something_else_is_turned_away(client, seeded_session, recordings_dir, fake_media):
    fight_id = analysed_fight(client, seeded_session)
    attach(client, fight_id)
    row = jobs.align_next_video(seeded_session, FakeAligner(result=(None, "not_this_fight")))
    assert row.video_status == "rejected" and row.video_reject_code == "not_this_fight"
    assert row.video_path is None and fake_media == [] and not list((recordings_dir / "fights").rglob("*-video-*"))
    assert all(not f["has_clip"] for f in client.get(f"/api/fights/{fight_id}").json()["failures"])
    # another try is allowed
    assert attach(client, fight_id).status_code == 202


def test_a_recording_in_an_unsupported_format_is_turned_away_before_lining_up(client, seeded_session, monkeypatch):
    fight_id = analysed_fight(client, seeded_session)
    attach(client, fight_id)
    monkeypatch.setattr(media, "probe", lambda path: media.VideoInfo(1920, 1080, 60.0, 900.0))
    aligner = FakeAligner()
    row = jobs.align_next_video(seeded_session, aligner)
    assert row.video_status == "rejected" and row.video_reject_code == "too_long" and aligner.calls == []


def test_a_failed_alignment_keeps_nothing(client, seeded_session, recordings_dir, fake_media):
    fight_id = analysed_fight(client, seeded_session)
    attach(client, fight_id)
    row = jobs.align_next_video(seeded_session, FakeAligner(error=RuntimeError("boom")))
    assert row.video_status == "failed" and "boom" in row.video_error and row.video_path is None
    assert not list((recordings_dir / "fights").rglob("*-video-*"))
    assert all(f.clip_path is None for f in row.failures)


def test_a_new_recording_replaces_the_clips_and_deleting_the_fight_removes_them(client, seeded_session, recordings_dir,
                                                                               fake_media):
    fight_id = analysed_fight(client, seeded_session)
    attach(client, fight_id)
    jobs.align_next_video(seeded_session, FakeAligner())
    clips = list((recordings_dir / "fights").rglob("*-clips/*.mp4"))
    assert len(clips) == 2
    attach(client, fight_id)
    assert not any(c.exists() for c in clips)
    assert all(not f["has_clip"] for f in client.get(f"/api/fights/{fight_id}").json()["failures"])
    jobs.align_next_video(seeded_session, FakeAligner())
    assert client.delete(f"/api/fights/{fight_id}").status_code == 204
    assert [p for p in (recordings_dir / "fights").rglob("*") if p.is_file()] == []    # log, clips: all gone


def test_a_recording_left_half_done_goes_back(client, seeded_session):
    fight_id = analysed_fight(client, seeded_session)
    attach(client, fight_id)
    row = seeded_session.get(db.Fight, int(fight_id))
    row.video_status = "aligning"
    seeded_session.commit()
    jobs.recover_interrupted(seeded_session)
    assert row.video_status == "uploaded"


def test_recordings_wait_without_an_aligner(client, seeded_session):
    fight_id = analysed_fight(client, seeded_session)
    attach(client, fight_id)
    assert jobs.run_once(seeded_session, None, GameLogAnalyzer(), None) is False
    assert seeded_session.get(db.Fight, int(fight_id)).video_status == "uploaded"


# --- the summary of all fights (owner, 2026-11-30) ------------------------------------------------------------------

COUNTS = ("came", "hit", "damage", "posture_break", "death")


def test_moves_are_counted_only_when_certain():
    by_move, uncertain_occurrences, uncertain_failures = companion_service.count_moves(
        [("a", True), ("a", False), (None, True)],
        [("a", True, "death"), ("a", False, "damage"), (None, False, "posture_break")])
    assert [(m.move_id, m.came, m.hit, m.damage, m.posture_break, m.death) for m in by_move] == [("a", 2, 1, 0, 0, 1)]
    assert uncertain_occurrences == 1
    assert uncertain_failures.model_dump() == {"damage": 1, "posture_break": 1, "death": 0}


def test_the_summary_adds_up_the_users_analysed_fights(client, other_client, seeded_session):
    mine = app_client(new_token(client))
    ids = [upload(mine, client_fight_id=f"fight-000{n}", started_at=f"2026-11-30T0{n}:00:00Z").json()["id"]
           for n in (1, 2)]
    upload(app_client(new_token(other_client)), client_fight_id="fight-other-01")
    upload(mine, client_fight_id="fight-0003")  # left waiting: not in the summary
    for _ in range(3):
        jobs.process_next_fight(seeded_session, GameLogAnalyzer())

    [summary] = client.get("/api/fights/summary").json()
    assert summary["boss_id"] == "genichiro-ashina" and summary["fights"] == 2 and summary["won"] == 0
    assert summary["first_at"].startswith("2026-11-30T01:00") and summary["last_at"].startswith("2026-11-30T02:00")

    # the same numbers as the two reports added together
    reports = [client.get(f"/api/fights/{i}").json() for i in ids]
    expected: dict[str, dict[str, int]] = {}
    for report in reports:
        for m in report["by_move"]:
            row = expected.setdefault(m["move_id"], dict.fromkeys(COUNTS, 0))
            for key in COUNTS:
                row[key] += m[key]
    assert {m["move_id"]: {key: m[key] for key in COUNTS} for m in summary["by_move"]} == expected
    assert summary["uncertain_occurrences"] == sum(r["uncertain_occurrences"] for r in reports)
    assert sum(summary["uncertain_failures"].values()) == sum(r["uncertain_failures"] for r in reports)
    by_move = {m["move_id"]: m for m in summary["by_move"]}
    assert by_move["slash-combo"]["death"] == 2 and by_move["lightning-of-tomoe-smash"]["damage"] == 2

    # the other user sees only their own fight
    [theirs] = other_client.get("/api/fights/summary").json()
    assert theirs["fights"] == 1


def test_the_summary_is_empty_without_analysed_fights(client):
    upload(app_client(new_token(client)))
    assert client.get("/api/fights/summary").json() == []


def test_the_summary_needs_the_users_session(client):
    assert app_client(None).get("/api/fights/summary").status_code == 401       # no session
    assert app_client(new_token(client)).get("/api/fights/summary").status_code == 401


# --- the app's own log, sent for the administrator (app 0.2.1, owner 2026-12-01) ------------------------------------

def send_log(c, body: bytes, app_version="0.2.1"):
    return c.post(f"/api/companion/logs?app_version={app_version}", content=body)


def test_the_app_sends_its_log_with_its_token(client, seeded_session, recordings_dir):
    text = "2026-12-01 04:56:00.000Z upload 82ea (1104970 bytes): TryLater, HTTP 413, 3021 ms\n"
    resp = send_log(app_client(new_token(client)), gz(text))
    assert resp.status_code == 201, resp.text
    row = seeded_session.get(db.CompanionLog, int(resp.json()["id"]))
    assert row.user.username == "tester" and row.app_version == "0.2.1" and row.size_bytes == len(text.encode())
    assert gzip.decompress((recordings_dir / row.storage_path).read_bytes()).decode() == text


@pytest.mark.parametrize("body,status,code", [
    (b"plain text, not gzip", 400, "not_a_log"),
    (gzip.compress(b"\xff\xfe not utf-8"), 400, "not_a_log"),
    (gzip.compress(b"x" * 20)[:-4], 400, "not_a_log"),                        # cut off
])
def test_a_log_that_is_not_gzip_text_is_refused(client, body, status, code):
    resp = send_log(app_client(new_token(client)), body)
    assert resp.status_code == status and resp.json()["detail"]["code"] == code


def test_a_log_over_the_limits_is_refused(client, monkeypatch):
    app_ = app_client(new_token(client))
    monkeypatch.setattr(companion_service, "MAX_APP_LOG_BYTES", 100)
    assert send_log(app_, gzip.compress(bytes(range(256)) * 4)).status_code == 413
    monkeypatch.setattr(companion_service, "MAX_APP_LOG_BYTES", 1024**2)
    monkeypatch.setattr(companion_service, "MAX_APP_LOG_TEXT_BYTES", 1000)
    resp = send_log(app_, gz("x" * 5000))
    assert resp.status_code == 413 and resp.json()["detail"]["code"] == "too_large"


def test_sending_a_log_needs_the_apps_token(client):
    assert send_log(app_client(None), gz("x\n")).status_code == 401
    assert send_log(client, gz("x\n")).status_code == 401               # the session is not enough
    assert send_log(app_client(new_token(client)), gz("x\n"), app_version="new").status_code == 400
