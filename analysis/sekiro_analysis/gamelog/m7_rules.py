"""M7 rules on M8 facts (rules m7-e-v1: research/failure_attribution/m7_handover.md, decided by the owner 2026-12-22;
plan_m7.md step 1 moved them here from research/game_state so the research tools and the site share one copy).
Inputs are the strikes of ONE occurrence, in opening order, as (index, hit) pairs: fights.Hit or anything with its
fields. Keep contact order for reasoning and opening order for labels. No log I/O or timing advice here; only the
standard library, like the rest of gamelog.
"""
import csv
from collections import Counter
from math import isfinite
from pathlib import Path

RULES = "m7-e-v1"

VERDICTS = {"deflect", "guard", "mikiri", "lightning"}
AVOIDS = {"dodge", "jump"}
OUTCOMES = ("failed", "punished", "unverified", "handled_perfect", "handled_guarded",
            "met", "avoided", "not_reached", "no_strike")
SUCCESS = ("handled_perfect", "handled_guarded", "avoided")
MIN_OBSERVATIONS = 5
MIN_FAILURES = 5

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


def outcome(hits, role):
    """Original occurrence classification, before applying option E to 'met'."""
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
    return "avoided" if any(h.response in AVOIDS for _, h in hits) else "not_reached"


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
