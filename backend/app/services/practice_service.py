"""M7 on the site (research/failure_attribution/plan_m7.md step 2; owner decisions D1-D7, 2026-12-25): each move's
occurrences evaluated by the rules m7-e-v2, computed when asked from the stored occurrences, failures and hits, with no
table of its own and no new analysis (D1). The rules are the analysis package's (gamelog/m7_rules.py: classify() and
summarize_moves()), the same code research/game_state/occurrence_outcomes.py runs, so the numbers are the same."""
from collections import defaultdict
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as db
from app.models.practice import (BossPractice, FocusResponse, MovePractice, PositionResponse, Recommendation,
                                 StrikePosition)

KIND = {"下": "strike", "发": "shot"}           # m7_rules.label(): 下 a strike, 发 a shot


def _fights(session: Session, user_id: int) -> list[tuple[str, SimpleNamespace]]:
    """The user's done fights with the per-hit analysis, each rebuilt as m7_rules.classify() reads a fights.Fight: its
    hits in the order they began (each with its occurrence's and its failure's index), its failures (events and hits)
    and its occurrences (moves and M6's hit). A hit links to one failure here (fight_hits.failure_id) where the analysis
    can list it under two: on the 80 local fights (2026-12-26) this changed no M7 number. Four queries: the session is
    get_read_db()'s, one snapshot."""
    done = (db.Fight.user_id == user_id) & (db.Fight.status == "done") & db.Fight.hits_version.is_not(None)
    fights = session.execute(
        select(db.Fight.id, db.Boss.slug).join(db.Boss, db.Fight.boss_id == db.Boss.id).where(done)
        .order_by(db.Fight.id)).all()
    occurrences = session.execute(
        select(db.FightOccurrence.id, db.FightOccurrence.fight_id, db.Move.slug, db.FightOccurrence.candidates,
               db.FightOccurrence.hit)
        .join(db.Fight, db.FightOccurrence.fight_id == db.Fight.id)
        .outerjoin(db.Move, db.FightOccurrence.move_id == db.Move.id)
        .where(done).order_by(db.FightOccurrence.fight_id, db.FightOccurrence.start_s, db.FightOccurrence.id)).all()
    failures = session.execute(
        select(db.FightFailure.id, db.FightFailure.fight_id, db.FightFailure.events)
        .join(db.Fight, db.FightFailure.fight_id == db.Fight.id)
        .where(done).order_by(db.FightFailure.fight_id, db.FightFailure.time_s, db.FightFailure.id)).all()
    hits = session.execute(
        select(db.FightHit).join(db.Fight, db.FightHit.fight_id == db.Fight.id)
        .where(done).order_by(db.FightHit.fight_id, db.FightHit.start_s, db.FightHit.id)).scalars().all()
    rebuilt = {fight_id: SimpleNamespace(hits=[], failures=[], occurrences=[]) for fight_id, _ in fights}
    occurrence_at, failure_at = {}, {}
    for occurrence_id, fight_id, slug, candidates, hit in occurrences:
        f = rebuilt[fight_id]
        occurrence_at[occurrence_id] = len(f.occurrences)
        f.occurrences.append(SimpleNamespace(moves=(slug,) if slug else tuple(candidates or ()), hit=hit))
    for failure_id, fight_id, events in failures:
        f = rebuilt[fight_id]
        failure_at[failure_id] = len(f.failures)
        f.failures.append(SimpleNamespace(events=tuple((e["type"], e["time_s"]) for e in events or ()), hits=[]))
    for h in hits:
        f = rebuilt[h.fight_id]
        k = failure_at.get(h.failure_id) if h.failure_id is not None else None
        if k is not None:
            f.failures[k].hits.append(len(f.hits))
        f.hits.append(SimpleNamespace(
            time_s=h.start_s, end_s=h.end_s, phase=h.phase, occurrence=occurrence_at[h.occurrence_id],
            animation=h.animation, kind=h.kind, number=h.number, response=h.response, outcomes=tuple(h.outcomes or ()),
            contact_s=h.contact_s, repress=h.repress, flags=tuple(h.flags or ()), failure=k))
    return [(slug, rebuilt[fight_id]) for fight_id, slug in fights]


def _place(label) -> dict:
    return {"kind": KIND[label[0]], "number": label[1]} if label else {"kind": None, "number": None}


def practice(session: Session, user_id: int) -> list[BossPractice]:
    """M7 of one user's fights, one entry per boss: each move's evaluations, rate, the places of its failures and the
    focus, and the responses on the first causes, by m7_rules.summarize_moves(). Only an administrator's (D6)."""
    from sekiro_analysis.gamelog import attribution, m7_rules     # the analysis package (D1: the API image carries it)

    occurrences, failed = [], []
    bosses = defaultdict(lambda: {"fights": 0, "dangling": 0})
    for boss, fight in _fights(session, user_id):
        found, dangling = m7_rules.classify(boss, fight, attribution.BREAK_WITH)
        bosses[boss]["fights"] += 1
        bosses[boss]["dangling"] += dangling
        for c in found:
            o = {"boss": boss, "move": c["move"], "m7": c["m7"], "m6_hit": c["m6_hit"]}
            occurrences.append(o)
            if c["failure"] is not None:
                failed.append({**o, "strikes": len(c["hits"]), **c["failure"]})
    moves, summed = defaultdict(list), defaultdict(list)
    for m in m7_rules.summarize_moves(occurrences, failed):
        summed[m["boss"]].append(m)
        moves[m["boss"]].append(MovePractice(
            move_id=m["move"], occurrences=m["n"], m6_hits=m["m6"], counts=dict(m["counts"]), success=m["success"],
            denominator=m["denominator"], rate=m["rate"],
            positions=[StrikePosition(**_place(label), count=n) for label, n in m["positions"].most_common()],
            unknown_positions=m["unknown_positions"],
            focus=StrikePosition(**_place(m["focus"]), count=m["focus_count"]) if m["focus"] else None,
            responses=[PositionResponse(**_place(label), response=response, source=source, count=n)
                       for (label, response, source), n in m["responses"].items()]))
    return [BossPractice(boss_id=boss, rule=m7_rules.RULES, fights=b["fights"], failures_without_strike=b["dangling"],
                         moves=moves[boss], recommendations=[_recommendation(r) for r in m7_rules.recommend(summed[boss])])
            for boss, b in sorted(bosses.items())]


def _recommendation(r: dict) -> Recommendation:
    return Recommendation(
        **{k: r[k] for k in ("occurrences", "failed", "unhandled", "perfect", "guarded", "avoided", "out_of_reach",
                             "success", "denominator", "rate")},
        move_id=r["move"],
        focus=StrikePosition(**_place(r["focus"]), count=r["focus_count"]) if r["focus"] else None,
        focus_response=FocusResponse(**r["focus_response"]) if r["focus_response"] else None)
