"""Post-session comparison only. M8 describes the observed player, never a simulated result."""
from collections import Counter, defaultdict

from . import replay
from .dry_run import ATTACK

MATCH_S = 2 / 60  # observed vs interpolated window start, on the same log clock

INTERPRETATION = {
    "second_hit": "The second plan depends on the player's actual first-hit outcome. "
                  "Two simulated presses do not demonstrate independent control.",
    "sim_lead_to_human_contact_s": (
        "M8 contact (earliest matched event) minus virtual down. In the 14 reviewed hits, "
        "M8 contact minus the game settlement reading ranged from -0.4 to 34.2 ms. "
        "10 were about 33 ms, 3 about 17 ms (12-09 plays 96/2, 126/1 and 126/2), "
        "and the 12-20 guard 42/1 about 0 ms (HP loss). "
        "M8 contact followed A0 window arrival by 33–67 ms. No fixed frame offset."),
    "reached_after_stop": "Observed 3004 windows strictly after the stop sample. "
                          "unsimulated_reached_after_stop excludes prior virtual downs. "
                          "Neither count predicts which presses would have been approved.",
}


def observed_hits(log):
    hits = []
    for fight in replay.fights.analyze(log, replay.BOSS):
        for h in fight.hits:
            if h.animation != ATTACK or h.kind != "attack":
                continue
            contact = None if h.contact_s is None else fight.start_s + h.contact_s
            hits.append(dict(hit=h.number, window=fight.start_s + h.time_s, contact=contact,
                             player_response=h.response, outcomes=list(h.outcomes),
                             press_anim=h.press, flags=list(h.flags)))
    return hits


def play_coverage(hits):
    """Classify each playback once. Either missing window takes precedence over any virtual presses."""
    plays = defaultdict(list)
    for key, hit in hits.items():
        plays[key[:-1]].append(hit)
    complete = ("reached_without_simulation", "partial", "both_simulated")
    interrupted = "not_reached_or_interrupted"
    counts = dict.fromkeys((interrupted, *complete), 0)
    for pair in plays.values():
        if len(pair) != 2 or any(h["result"] != "reached" for h in pair):
            counts[interrupted] += 1
        else:
            counts[complete[sum(h["sim_down"] is not None for h in pair)]] += 1
    present = [label for label, n in counts.items() if n]
    if not any(h["result"] == "reached" for h in hits.values()):
        return "no_reached_3004", counts
    return ("mixed" if len(present) > 1 else present[0]), counts


def summarize(records, observed):
    """Keep cancellations, misses and unknowns. Join only reciprocal unique matches."""
    by_key = {}
    counts = Counter()
    lockout = None
    for r in records:
        if r.get("sent") is not False:
            raise ValueError("unexpected send flag")
        key, kind = tuple(r["key"]), r["kind"]
        counts[kind] += 1
        if kind == "invalid_boss_time":
            continue
        if kind == "stop":
            lockout = dict(sample=r["sample"], reason=r["reason"], blocked=r["blocked"],
                           reached_after_stop=0, unsimulated_reached_after_stop=0)
            continue
        if kind == "candidate":
            if key in by_key:
                raise ValueError("duplicate threat")
            by_key[key] = dict(key=list(key), result="pending", reached=None, first_plan=None,
                               sim_down=None, sim_up=None, reasons=Counter(), blocked=Counter())
        hit = by_key[key]
        if kind in ("reached", "unresolved", "cancelled"):
            hit["result"] = kind
            hit["end_note"] = r.get("note", "")
            if kind == "reached":
                hit["reached"] = r["t"]
                if lockout is not None and r["sample"] > lockout["sample"]:
                    lockout["reached_after_stop"] += 1
                    if hit["sim_down"] is None:
                        lockout["unsimulated_reached_after_stop"] += 1
        if kind == "decision":
            hit["reasons"][r["reason"]] += 1
            hit["blocked"].update(r["blocked"])
            if r["reason"] == "simulated":
                hit["accepted_plan"] = r["plan"]
            if r["plan"] and hit["first_plan"] is None:
                hit["first_plan"] = r["plan"]
        if kind in ("sim_down", "sim_up"):
            if hit[kind] is not None:
                raise ValueError("duplicate simulated edge")
            hit[kind] = r["at"]
            if kind == "sim_down":
                hit["branch"] = r["reason"]
                hit["scheduled_up"] = r["release_at"]
    candidates = {}
    for k, hit in by_key.items():
        down, up = hit["sim_down"], hit["sim_up"]
        if (down is None) != (up is None) or (down is not None and not down <= up <= hit["scheduled_up"]):
            raise ValueError("unpaired or late simulated release")
        if hit["result"] == "pending":
            raise ValueError("missing terminal event")
        if hit["reached"] is not None:
            candidates[k] = [i for i, o in enumerate(observed)
                             if o["hit"] == k[-1] and abs(o["window"] - hit["reached"]) <= MATCH_S]
    uses = Counter(i for ids in candidates.values() for i in ids)
    matched = set()
    for k, ids in candidates.items():
        row = by_key[k]
        row["alignment"] = "ambiguous" if ids else "unmatched"
        if len(ids) == 1 and uses[ids[0]] == 1:
            matched.add(ids[0])
            human = observed[ids[0]]
            row.update(alignment="matched", human=human)
            if human.get("player_response") in ("deflect", "guard"):
                row["player_deflect_success"] = human["player_response"] == "deflect"
            # A comparison on the player's actual trajectory, not a replay of a counterfactual.
            if human["contact"] is not None and row["sim_down"] is not None:
                row["sim_lead_to_human_contact_s"] = human["contact"] - row["sim_down"]
    coverage, coverage_by_play = play_coverage(by_key)
    return dict(counts=dict(counts), hits=list(by_key.values()), coverage=coverage,
                coverage_by_play=coverage_by_play, lockout=lockout, interpretation=INTERPRETATION,
                m8_unmatched=[h for i, h in enumerate(observed) if i not in matched],
                simulated_then_reached=sum(h["sim_down"] is not None and h["result"] == "reached"
                                           for h in by_key.values()),
                sent=0, agent_deflect_rate=None)
