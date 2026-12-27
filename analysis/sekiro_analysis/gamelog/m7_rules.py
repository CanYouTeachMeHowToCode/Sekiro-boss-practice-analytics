"""M7 rules on M8 facts (rules m7-e-v1: research/failure_attribution/m7_handover.md, decided by the owner 2026-12-22;
plan_m7.md step 1 moved them here from research/game_state so the research tools and the site share one copy).
m7-e-v2 (owner, 2026-12-26): a strike of a listed action that never reached Wolf counts as handled, out_of_reach, whatever
he did: the actions only escaped, or best escaped (tables/m7_out_of_reach.csv: Owl's firecrackers, the grabs, the perilous
sweeps, the lightning ...). Before, such a strike counted only with a step dodge or a jump; else it was left out.
Inputs are the strikes of ONE occurrence, in opening order, as (index, hit) pairs: fights.Hit or anything with its
fields. Keep contact order for reasoning and opening order for labels. No log I/O or timing advice here; only the
standard library, like the rest of gamelog.
"""
import csv
from collections import Counter, defaultdict
from math import isfinite
from pathlib import Path

RULES = "m7-e-v2"

VERDICTS = {"deflect", "guard", "mikiri", "lightning"}
AVOIDS = {"dodge", "jump"}
OUTCOMES = ("failed", "punished", "unverified", "handled_perfect", "handled_guarded",
            "met", "avoided", "out_of_reach", "not_reached", "no_strike")
SUCCESS = ("handled_perfect", "handled_guarded", "avoided", "out_of_reach")
MIN_OBSERVATIONS = 5
MIN_FAILURES = 5
MAX_RECOMMENDATIONS = 3          # per boss (owner, 2026-12-25, D3)

# Option E. Only reviewed non-HP hits, indexed by exact product move, phase, animation, kind and number in that
# animation (not the position in the whole occurrence): tables/m7_met_stam.csv (a copy of research/ground_truth/semantic/
# m7_met_stam.csv), with the character, judge, AtkPhys and
# AtkStam the research tests check against attack_posture.csv and the extracted behavior tables. atk_stam is a design
# parameter, never the player's actual loss (0: a contact that costs nothing). c7110 3009 is the catch. Damage from 4110
# already has priority via the failure link.
MET_STAM_TABLE = Path(__file__).resolve().parent / "tables" / "m7_met_stam.csv"


def _met_stam():
    with MET_STAM_TABLE.open(encoding="utf-8", newline="") as fh:
        return {(r["boss"], r["move"], int(r["phase"]), int(r["animation"]), r["kind"], int(r["number"])): int(r["atk_stam"])
                for r in csv.DictReader(fh)}


MET_STAM = _met_stam()

# m7-e-v2 (owner, 2026-12-26): the actions whose strike counts as handled when it never reached Wolf, by boss, product move
# and animation: tables/m7_out_of_reach.csv, a copy of research/ground_truth/semantic/m7_out_of_reach.csv, each row with
# its basis. By action, not by move: a move can mix a strike to deflect with one to escape (Isshin's cross cut that turns
# into a perilous sweep).
OUT_OF_REACH_TABLE = Path(__file__).resolve().parent / "tables" / "m7_out_of_reach.csv"


def _out_of_reach():
    with OUT_OF_REACH_TABLE.open(encoding="utf-8", newline="") as fh:
        return frozenset((r["boss"], r["move"], int(r["animation"])) for r in csv.DictReader(fh))


OUT_OF_REACH = _out_of_reach()


def reach(boss, move):
    """The animations of a move whose strike counts as handled when it never reached Wolf (OUT_OF_REACH); none for a move
    that is not certain."""
    return frozenset(a for b, m, a in OUT_OF_REACH if b == boss and m == move) if move else frozenset()


def unverified(h):
    """As the site's hit_source(): unclear, a re-press nothing settled, an animation the class table lacks, or a deflect
    or guard Wolf's death hid (flag died; owner, 2026-12-25)."""
    return h.response == "unclear" or h.repress == "unsettled" or "unknown" in h.flags or "died" in h.flags


def source(h):
    if unverified(h):
        return "unverified"
    return "verdict" if h.response in VERDICTS else "inferred"


def met(h):
    return "no_contact" not in h.outcomes


def contact(h):
    t = h.contact_s
    return t if t is not None and isfinite(t) else None


def hit_role(h, broken_at, break_with):
    """The upstream failure already owns the stagger window. Never substitute a shot's launch for contact."""
    if broken_at is None:
        return "cause"
    t = contact(h)
    if t is None:
        return "cause" if "posture_break" in h.outcomes else "unknown"
    return "punish" if t > broken_at + break_with + 1e-6 else "cause"


def roles(fight, break_with):
    out = {}
    for failure in fight.failures:
        tb = min((t for kind, t in failure.events if kind == "posture_break"), default=None)
        for i in failure.hits:
            out[i] = hit_role(fight.hits[i], tb, break_with)
    return out


def outcome(hits, role, escape=frozenset()):
    """Original occurrence classification, before applying option E to 'met'. escape: reach() of the move (m7-e-v2)."""
    if not hits:
        return "no_strike"
    if any(role.get(i) == "cause" for i, _ in hits):
        return "failed"
    if any(role.get(i) == "punish" for i, _ in hits):
        return "punished"
    if any(role.get(i) == "unknown" or unverified(h) for i, h in hits):
        return "unverified"
    touched = [h for _, h in hits if met(h)]
    if touched:
        if all(h.response in VERDICTS for h in touched):
            return "handled_guarded" if any(h.response == "guard" for h in touched) else "handled_perfect"
        return "met"
    if any(h.response in AVOIDS for _, h in hits):
        return "avoided"
    return "out_of_reach" if any(h.animation in escape for _, h in hits) else "not_reached"


def label(hits, k):
    """Strike n / Shot n, counted apart in the order the windows opened (utils/hits.ts)."""
    kind = hits[k][1].kind
    n = sum(1 for _, h in hits[:k + 1] if h.kind == kind)
    return ("发" if kind == "bullet" else "下", n)


def assess_met(boss, move, hits):
    """Evaluate only contacts with no verdict. A known posture cost suffices once per
    occurrence. Ignore a neutral touch when judging other contacts, but never invent a dodge."""
    evidence = []
    verdicts = []
    for pos, (_, h) in enumerate(hits, 1):
        if not met(h):
            continue
        if h.response in VERDICTS:
            verdicts.append(h.response)
            continue
        key = (boss, move, h.phase, h.animation, h.kind, h.number)
        stam = MET_STAM.get(key) if contact(h) is not None and "contact" in h.outcomes else None
        evidence.append({"at": pos, "phase": h.phase, "animation": h.animation, "kind": h.kind,
                         "number": h.number, "contact_s": contact(h), "atk_stam": stam})
    if any(e["atk_stam"] for e in evidence):
        return "unhandled", evidence
    if any(e["atk_stam"] is None for e in evidence):
        return "met_unknown", evidence
    if verdicts:
        return ("handled_guarded" if "guard" in verdicts else "handled_perfect"), evidence
    return "neutral", evidence


def failure_detail(hits, role):
    """Count one failure per occurrence. Keep all causes, including any with missing time."""
    causes = []
    for k, (i, h) in enumerate(hits):
        if role.get(i) == "cause":
            causes.append({"at": k + 1, "label": label(hits, k), "response": h.response, "source": source(h),
                           "animation": h.animation, "number": h.number, "kind": h.kind,
                           "time_s": h.time_s, "contact_s": contact(h), "outcomes": list(h.outcomes)})
    # Stable tie-break by opening order. If a missing time can change which hit was
    # first, the failure is still certain but we cannot recommend a particular hit.
    causes.sort(key=lambda c: c["contact_s"] if c["contact_s"] is not None else float("inf"))
    if (len(causes) > 1 and causes[-1]["contact_s"] is None) or any(role.get(i) == "unknown" for i, _ in hits):
        return {"at": None, "label": None, "response": None, "source": "unverified", "outcomes": [],
                "contact_s": None, "causes": causes, "before": [], "before_hits": [], "before_handled": False}
    first = causes[0]
    t = first["contact_s"]
    before = []
    missing_time = False
    for k, (i, h) in enumerate(hits):
        if t is None:
            break
        # A projectile in flight is not a previous success. A miss has no contact
        # time: describe it only if its window was already over.
        if met(h):
            if contact(h) is None:
                if h.time_s < t:
                    missing_time = True
                continue
            if contact(h) >= t:
                continue
        elif h.end_s > t:
            continue
        before.append({"at": k + 1, "label": label(hits, k), "response": h.response, "source": source(h),
                       "met": met(h), "role": role.get(i), "time_s": contact(h) if met(h) else h.end_s})
    before.sort(key=lambda x: x["time_s"])
    clean = bool(before) and not missing_time and all(
        x["role"] is None and x["source"] != "unverified" and (not x["met"] or x["source"] == "verdict")
        for x in before
    )
    old_format = [x["response"] if x["met"] else f"{x['response']}/没碰到" for x in before]
    return {**first, "causes": causes, "before": old_format, "before_hits": before, "before_handled": clean}


def rate_counts(counts):
    success = sum(counts[k] for k in SUCCESS)
    return success, success + counts["failed"] + counts["unhandled"]


def rate_allowed(counts):
    # The existing five-observation rule uses successes and failures only.
    return sum(counts[k] for k in SUCCESS) + counts["failed"] >= MIN_OBSERVATIONS


def focus(positions, failures):
    """Only a strict majority of ALL failed occurrences of this move, including unknown positions."""
    if failures >= MIN_FAILURES:
        return next((key for key, n in positions.items() if 2 * n > failures), None)
    return None


def position_counts(strikes):
    return Counter(s["label"] for s in strikes if s["label"] is not None)


# ---- one fight's occurrences and the per-move counts: research/game_state/occurrence_outcomes.py and the site's M7
# (plan_m7.md step 2) call these, so both count the same way


def classify(boss, fight, break_with):
    """Each move occurrence of one fight, in order. fight: a fights.Fight, or anything with its hits (in the order they
    began, each with its occurrence's index and its failure's), failures (each with its events and hits) and occurrences
    (each with its moves and its M6 hit). Returns ([{occurrence, move (None when not certain), m6_hit, outcome, m7,
    met_hits, hits: [(index, hit)] in opening order, failure: failure_detail() of a failed one or None}], dangling: the
    failures with no strike that caused them)."""
    role = roles(fight, break_with)
    caused = {i for i, r in role.items() if r == "cause"}
    dangling = sum(1 for x in fight.failures if not set(x.hits) & caused)
    by_occ = defaultdict(list)
    for i, h in enumerate(fight.hits):
        by_occ[h.occurrence].append((i, h))
    out = []
    for k, o in enumerate(fight.occurrences):
        hits = sorted(by_occ.get(k, []), key=lambda ih: ih[1].time_s)
        move = o.moves[0] if len(o.moves) == 1 else None
        res = outcome(hits, role, reach(boss, move))
        evaluation, evidence = assess_met(boss, move, hits) if res == "met" else (res, [])
        out.append({"occurrence": k, "move": move, "m6_hit": o.hit, "outcome": res, "m7": evaluation,
                    "met_hits": evidence, "hits": hits, "failure": failure_detail(hits, role) if res == "failed" else None})
    return out, dangling


def tally(items):
    """The M7 counts of some occurrences (dicts with m7 and m6_hit): how many, how many M6 counted hit, each evaluation,
    the successes, the rate's denominator and the rate when rate_allowed()."""
    c = Counter(o["m7"] for o in items)
    a, b = rate_counts(c)
    return {"n": len(items), "m6": sum(o["m6_hit"] for o in items), "counts": c,
            "success": a, "denominator": b, "rate": a / b if rate_allowed(c) else None}


def summarize_moves(occurrences, failed):
    """Per (boss, move), most occurrences first: tally(); the positions of its failures (label() keys) and how many have
    none; the focus (a strict majority of all its failures, MIN_FAILURES at least, only for a known move whose failed
    occurrences had more than one strike) and its count; each (position, response, source) of the failures' first causes.
    An unknown move (None) gets no rate and no focus. occurrences: dicts with boss, move, m7 and m6_hit; failed: one per
    failed occurrence, with boss, move, strikes (its number of strikes) and failure_detail()'s label, response and
    source."""
    groups, fails = defaultdict(list), defaultdict(list)
    for o in occurrences:
        groups[o["boss"], o["move"]].append(o)
    for s in failed:
        fails[s["boss"], s["move"]].append(s)
    out = []
    for (boss, move), items in groups.items():
        ss = fails[boss, move]
        stats = tally(items)
        if not move:
            stats["rate"] = None
        positions = position_counts(ss)
        chosen = focus(positions, len(ss)) if move and any(s["strikes"] > 1 for s in ss) else None
        out.append({"boss": boss, "move": move, **stats, "positions": positions,
                    "unknown_positions": len(ss) - sum(positions.values()),
                    "focus": chosen, "focus_count": positions[chosen] if chosen else 0,
                    "responses": Counter((s["label"], s["response"], s["source"]) for s in ss)})
    return sorted(out, key=lambda x: -x["n"])


def recommend(moves, limit=MAX_RECOMMENDATIONS):
    """The moves of one boss to practise first (owner, 2026-12-25, D2-D4), from summarize_moves(): known moves with a
    rate (successes and failures at least MIN_OBSERVATIONS) and at least one failure; most failures first, the lower rate
    first on a tie, then the move's slug; at most limit. Each carries only facts that reach their thresholds, so that
    every sentence built from it can be counted back: its occurrences; the rate with what makes it (perfect, guarded,
    avoided, which is inferred, and out_of_reach, m7-e-v2; failed and unhandled in the denominator); the focus when there
    is one (a strict majority
    of all its failures, MIN_FAILURES at least) with its count; and, with its own denominator, the response on the focus
    strike when one response and source hold a strict majority of the failures there and the game settled it or it was
    inferred (an unverified one is not a fact to state)."""
    picked = [m for m in moves if m["move"] and m["rate"] is not None and m["counts"]["failed"] >= 1]
    picked.sort(key=lambda m: (-m["counts"]["failed"], m["rate"], m["move"]))
    out = []
    for m in picked[:limit]:
        c = m["counts"]
        item = {"move": m["move"], "occurrences": m["n"], "failed": c["failed"], "unhandled": c["unhandled"],
                "perfect": c["handled_perfect"], "guarded": c["handled_guarded"], "avoided": c["avoided"],
                "out_of_reach": c["out_of_reach"],
                "success": m["success"], "denominator": m["denominator"], "rate": m["rate"],
                "focus": m["focus"], "focus_count": m["focus_count"], "focus_response": None}
        if m["focus"]:
            there = Counter()
            for (place, response, source), n in m["responses"].items():
                if place == m["focus"]:
                    there[response, source] += n
            for (response, source), n in there.items():
                if source in ("verdict", "inferred") and response is not None and 2 * n > m["focus_count"]:
                    item["focus_response"] = {"response": response, "source": source, "count": n}
        out.append(item)
    return out
