"""M7 on the site (research/failure_attribution/plan_m7.md step 2): each move's occurrences by the rules m7-e-v2, counted
from the stored occurrences, failures and hits. The numbers equal the research tool's on the same fights; only an
administrator gets them (owner, 2026-12-25, D6 and D7: oneself, another user and an administrator); and the summaries,
reports and M7 read one snapshot (Codex's verification, 2026-12-26)."""
import sys
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import models as db
from app.db import session as session_module
from app.db.session import get_read_db
from tests.test_admin import register, set_admin
from tests.test_companion import ISSHIN_LOG, LOG, OWL_LOG, TOMOE_LOG, analysed

REPO = Path(__file__).resolve().parents[2]
LOGS = [(LOG, "genichiro-ashina"), (OWL_LOG, "owl-father"), (ISSHIN_LOG, "isshin-sword-saint"),
        (TOMOE_LOG, "genichiro-way-of-tomoe")]
NOT_FOUND = {"detail": "Not Found"}
KIND = {"下": "strike", "发": "shot"}


@pytest.fixture(autouse=True)
def recordings_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    return tmp_path


def upload(c, seeded_session, logs, first=1):
    for n, (log, boss) in enumerate(logs, first):
        analysed(c, seeded_session, log=log, boss=boss, client_fight_id=f"fight-{n:04d}")


def place(label):
    return (KIND[label[0]], label[1]) if label else (None, None)


def research():
    """What research/game_state/occurrence_outcomes.py makes of the same four logs, read straight from the analysis:
    {boss: (fights, failures no strike caused, {move: its counts})}, in the API's terms."""
    sys.path.insert(0, str(REPO / "research/game_state"))
    import occurrence_outcomes as oo
    from sekiro_analysis.gamelog import m7_rules

    version, break_with, names, logs, rows = oo.collect([str(log) for log, _ in LOGS])
    occ, strikes, _, _ = oo.study(rows, break_with, names)
    summed = m7_rules.summarize_moves(occ, strikes)
    out = {}
    for _, slug, _, f in rows:
        fights, dangling, moves = out.get(slug, (0, 0, {}))
        out[slug] = (fights + 1, dangling + m7_rules.classify(slug, f, break_with)[1], moves)
    for boss in out:
        out[boss] = (*out[boss], [
            (r["move"], r["failed"], r["success"], r["denominator"], round(r["rate"], 9),
             (*place(r["focus"]), r["focus_count"]) if r["focus"] else None,
             (r["focus_response"]["response"], r["focus_response"]["source"], r["focus_response"]["count"])
             if r["focus_response"] else None)
            for r in m7_rules.recommend([m for m in summed if m["boss"] == boss])])
    for m in summed:
        out[m["boss"]][2][m["move"]] = {
            "occurrences": m["n"], "m6_hits": m["m6"], "counts": dict(m["counts"]), "success": m["success"],
            "denominator": m["denominator"], "rate": m["rate"],
            "positions": sorted((*place(label), n) for label, n in m["positions"].items()),
            "unknown_positions": m["unknown_positions"],
            "focus": (*place(m["focus"]), m["focus_count"]) if m["focus"] else None,
            "responses": sorted((*place(label), r, s, n) for (label, r, s), n in m["responses"].items())}
    return out


def as_research(bosses):
    return {b["boss_id"]: (b["fights"], b["failures_without_strike"], {m["move_id"]: {
        "occurrences": m["occurrences"], "m6_hits": m["m6_hits"], "counts": m["counts"], "success": m["success"],
        "denominator": m["denominator"], "rate": m["rate"],
        "positions": sorted((p["kind"], p["number"], p["count"]) for p in m["positions"]),
        "unknown_positions": m["unknown_positions"],
        "focus": (m["focus"]["kind"], m["focus"]["number"], m["focus"]["count"]) if m["focus"] else None,
        "responses": sorted((r["kind"], r["number"], r["response"], r["source"], r["count"]) for r in m["responses"])}
        for m in b["moves"]}, [
        (r["move_id"], r["failed"], r["success"], r["denominator"], round(r["rate"], 9),
         (r["focus"]["kind"], r["focus"]["number"], r["focus"]["count"]) if r["focus"] else None,
         (r["focus_response"]["response"], r["focus_response"]["source"], r["focus_response"]["count"])
         if r["focus_response"] else None)
        for r in b["recommendations"]]) for b in bosses}


def test_the_counts_equal_the_research_tools_on_the_same_fights(anon_client, seeded_session):
    chief = register("chief")
    set_admin(seeded_session, "chief")
    upload(chief, seeded_session, LOGS)
    resp = chief.get("/api/fights/practice")
    assert resp.status_code == 200, resp.text
    got = resp.json()
    assert all(b["rule"] == "m7-e-v2" for b in got)
    assert as_research(got) == research()
    isshin = next(b for b in got if b["boss_id"] == "isshin-sword-saint")
    total = Counter()
    for m in isshin["moves"]:
        total.update(m["counts"])
    # the Isshin excerpt as the handover counted it (m7_handover.md): 36 occurrences, 7 failed
    assert sum(m["occurrences"] for m in isshin["moves"]) == 36 and total["failed"] == 7


def test_only_an_administrator_gets_m7_of_oneself_or_of_a_user(anon_client, seeded_session):
    tester, chief = register("tester_a"), register("chief")
    set_admin(seeded_session, "chief")
    upload(tester, seeded_session, LOGS[:1])
    upload(chief, seeded_session, LOGS[2:], first=10)
    tester_id = tester.get("/api/auth/me").json()["id"]
    chief_id = chief.get("/api/auth/me").json()["id"]

    assert anon_client.get("/api/fights/practice").status_code == 401
    resp = tester.get("/api/fights/practice")                       # a tester, even for their own fights
    assert (resp.status_code, resp.json()) == (404, NOT_FOUND)
    for path in (f"/api/admin/users/{tester_id}/practice", f"/api/admin/users/{chief_id}/practice"):
        resp = tester.get(path)
        assert (resp.status_code, resp.json()) == (404, NOT_FOUND)
        assert anon_client.get(path).status_code == 404

    own = {b["boss_id"]: b["fights"] for b in chief.get("/api/fights/practice").json()}
    assert own == {"isshin-sword-saint": 1, "genichiro-way-of-tomoe": 1}  # the administrator's own fights only
    theirs = chief.get(f"/api/admin/users/{tester_id}/practice")
    assert theirs.status_code == 200
    assert {b["boss_id"]: b["fights"] for b in theirs.json()} == {"genichiro-ashina": 1}
    for missing in ("999999", "x", "-1"):
        assert chief.get(f"/api/admin/users/{missing}/practice").status_code == 404
    assert chief.post(f"/api/admin/users/{tester_id}/practice").status_code == 405     # read-only


def keys(value):
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in keys(v)}
    return set()


def test_the_ordinary_endpoints_carry_no_m7_numbers(anon_client, seeded_session):
    tester, chief = register("tester_a"), register("chief")
    set_admin(seeded_session, "chief")
    upload(tester, seeded_session, LOGS[2:3])
    fight_id = tester.get("/api/fights").json()[0]["id"]
    tester_id = tester.get("/api/auth/me").json()["id"]
    m7 = {"rule", "denominator", "focus", "unknown_positions", "failures_without_strike", "m6_hits"}
    for c, path in ((tester, "/api/fights/summary"), (tester, f"/api/fights/{fight_id}"),
                    (chief, f"/api/admin/fights/{fight_id}"), (chief, f"/api/admin/users/{tester_id}/summary")):
        resp = c.get(path)
        assert resp.status_code == 200, path
        assert not keys(resp.json()) & m7, path


def test_the_reading_endpoints_read_one_snapshot():
    """The summaries, the reports and M7 take get_read_db(): every query of a request in one REPEATABLE READ, read-only
    transaction, so a fight the worker finishes or a user deletes halfway through is in all of a response or in none."""
    reading = {("GET", "/api/fights/summary"), ("GET", "/api/fights/practice"), ("GET", "/api/fights/{fight_id}"),
               ("GET", "/api/admin/fights/{fight_id}"), ("GET", "/api/admin/users/{user_id}/summary"),
               ("GET", "/api/admin/users/{user_id}/practice")}
    from app.routers import admin, fights

    found = set()
    for route in fights.router.routes + admin.router.routes:      # the app wraps included routers
        for method in route.methods:
            if (method, route.path) in reading:
                assert any(d.call is get_read_db for d in route.dependant.dependencies), route.path
                found.add((method, route.path))
    assert found == reading


def test_a_read_session_does_not_see_what_another_commits_after_its_first_query(engine, monkeypatch):
    """The read session as production makes it (get_read_db() on the test database): REPEATABLE READ and read-only. A
    user another connection commits after its first query is not in its second, as a fight finished by the worker would
    not be. The row is removed afterwards; nothing else is written."""
    monkeypatch.setattr(session_module, "get_engine", lambda: engine)
    session_module.get_read_sessionmaker.cache_clear()
    name = "snapshot-probe"
    reads = get_read_db()
    reader = next(reads)
    try:
        assert reader.execute(text("SHOW transaction_isolation")).scalar() == "repeatable read"
        assert reader.execute(text("SHOW transaction_read_only")).scalar() == "on"
        before = reader.scalar(select(func.count()).select_from(db.User))
        with Session(engine) as writer:
            writer.add(db.User(username=name, password_hash="x"))
            writer.commit()
        try:
            assert reader.scalar(select(func.count()).select_from(db.User)) == before
            with Session(engine) as fresh:
                assert fresh.scalar(select(func.count()).select_from(db.User)) == before + 1
        finally:
            with Session(engine) as writer:
                writer.query(db.User).filter(db.User.username == name).delete()
                writer.commit()
    finally:
        reads.close()
        session_module.get_read_sessionmaker.cache_clear()


# ---- the recommendations (owner, 2026-12-25, D2-D4), on counts made up to reach each threshold ----------------------

def summed(slug, failed, perfect=0, guarded=0, avoided=0, unhandled=0, focus=None, focus_count=0, responses=None,
           out_of_reach=0):
    """One move as m7_rules.summarize_moves() gives it."""
    from collections import Counter as C
    success = perfect + guarded + avoided + out_of_reach
    counts = C({"failed": failed, "handled_perfect": perfect, "handled_guarded": guarded, "avoided": avoided,
                "unhandled": unhandled, "out_of_reach": out_of_reach})
    return {"boss": "b", "move": slug, "n": success + failed + unhandled + 2, "m6": 0, "counts": +counts,
            "success": success, "denominator": success + failed + unhandled,
            "rate": success / (success + failed + unhandled) if slug and success + failed >= 5 else None,
            "positions": C(), "unknown_positions": 0, "focus": focus, "focus_count": focus_count,
            "responses": C(responses or {})}


def test_the_moves_to_practise_are_ranked_by_failures_then_the_lower_rate_three_at_most():
    from sekiro_analysis.gamelog import m7_rules
    moves = [summed("a", 2, perfect=8), summed("b", 5, perfect=5), summed("c", 5, perfect=1), summed("d", 3, perfect=10),
             summed("e", 1, perfect=2),     # successes and failures 3: no rate, not ranked
             summed("f", 0, perfect=9),     # no failure
             summed(None, 9, perfect=9)]    # the move is not certain
    assert [r["move"] for r in m7_rules.recommend(moves)] == ["c", "b", "d"]   # c and b fail 5: c's rate is lower
    assert [r["move"] for r in m7_rules.recommend([summed("y", 2, perfect=4), summed("x", 2, perfect=4)])] == ["x", "y"]
    [r] = m7_rules.recommend([summed("g", 4, perfect=3, guarded=2, avoided=1, unhandled=2, out_of_reach=2)])
    assert (r["success"], r["denominator"], r["occurrences"]) == (8, 14, 16)           # 3 + 2 + 1 + 2; 8 + 4 + 2
    assert (r["perfect"], r["guarded"], r["avoided"], r["out_of_reach"], r["failed"], r["unhandled"]) == (3, 2, 1, 2, 4, 2)
    assert r["rate"] == 8 / 14


def test_the_response_on_the_focus_strike_needs_a_strict_majority_there_and_a_verdict_or_an_inference():
    from sekiro_analysis.gamelog import m7_rules
    s5, s1 = ("下", 5), ("下", 1)
    [r] = m7_rules.recommend([summed("x", 9, perfect=3, focus=s5, focus_count=6, responses={
        (s5, "dodge", "inferred"): 4, (s5, "deflect", "verdict"): 2, (s1, "none", "inferred"): 3})])
    assert (r["focus"], r["focus_count"]) == (s5, 6)
    assert r["focus_response"] == {"response": "dodge", "source": "inferred", "count": 4}
    for responses in ({(s5, "dodge", "inferred"): 3, (s5, "deflect", "verdict"): 3},       # 3 of 6 is not more than half
                      {(s5, "deflect", "unverified"): 5, (s5, "dodge", "inferred"): 1},    # to check is not a fact
                      {(s5, "dodge", "inferred"): 2, (s1, "dodge", "inferred"): 4}):       # elsewhere does not count
        [r] = m7_rules.recommend([summed("x", 9, perfect=3, focus=s5, focus_count=6, responses=responses)])
        assert r["focus_response"] is None, responses
    [r] = m7_rules.recommend([summed("w", 9, perfect=3)])
    assert r["focus"] is None and r["focus_response"] is None


# ---- m7-e-v2 (owner, 2026-12-26): listed actions that never reach Wolf count as handled -----------------------------

def strike(anim, response="none", outcomes=("no_contact",)):
    from types import SimpleNamespace
    return SimpleNamespace(time_s=1.0, end_s=1.2, phase=1, occurrence=0, animation=anim, kind="bullet", number=1,
                           response=response, outcomes=tuple(outcomes), contact_s=None, repress=None, flags=(), failure=None)


def test_a_listed_action_that_never_reached_wolf_counts_as_handled_whatever_he_did():
    from types import SimpleNamespace
    from sekiro_analysis.gamelog import m7_rules

    def evaluate(move, *hits):
        fight = SimpleNamespace(hits=list(hits), failures=[],
                                occurrences=[SimpleNamespace(moves=(move,) if move else ("a", "b"), hit=False)])
        [c], _ = m7_rules.classify("owl-father", fight, 0.0)
        return c["m7"]
    assert m7_rules.reach("owl-father", "firecrackers") == {3010, 3064}
    assert evaluate("firecrackers", strike(3010)) == "out_of_reach"                     # running away, standing far off
    assert evaluate("firecrackers", strike(3064, "attack")) == "out_of_reach"
    assert evaluate("firecrackers", strike(3010, "dodge")) == "avoided"                 # a step dodge stays avoided
    assert evaluate("shuriken-throw", strike(3009)) == "not_reached"                    # a shuriken can be deflected
    assert evaluate(None, strike(3010)) == "not_reached"                               # the move is not certain
    assert "out_of_reach" in m7_rules.SUCCESS and "not_reached" not in m7_rules.SUCCESS


def test_every_listed_action_is_an_action_of_its_move_in_the_owner_approved_tables():
    import csv
    from sekiro_analysis.gamelog import attribution, bosses, m7_rules
    gt = REPO / "research/ground_truth/semantic"
    actions = set()
    for name, boss in (("owl_father", "owl-father"), ("genichiro_tomoe", "genichiro-way-of-tomoe"),
                       ("sword_saint_isshin", "isshin-sword-saint")):
        with (gt / f"{name}_actions.csv").open(encoding="utf-8") as fh:
            actions |= {(boss, r["move_slug"], int(r["anim"])) for r in csv.DictReader(fh)}
    slug = {m["zh"]: m["slug"] for m in attribution._tables(bosses.get("genichiro-ashina")).moves}
    with (gt / "genichiro_v2_actions.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            for zh in (r["proposed_move"] or r["current_moves"]).split(" / "):
                if zh.strip() in slug:
                    actions.add(("genichiro-ashina", slug[zh.strip()], int(r["anim"])))
    assert len(m7_rules.OUT_OF_REACH) == 40
    assert m7_rules.OUT_OF_REACH <= actions, sorted(m7_rules.OUT_OF_REACH - actions)
