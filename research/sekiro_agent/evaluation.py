"""Post-session comparison only. M8 describes the observed player, never a simulated result."""
from collections import Counter

from . import replay
from .dry_run import ATTACK

MATCH_S = 2 / 60  # observed vs interpolated window start, on the same log clock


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


def summarize(records, observed):
    """Keep cancellations, misses and unknowns. Join only reciprocal unique matches."""
    by_key = {}
    counts = Counter()
    for r in records:
        if r.get("sent") is not False:
            raise ValueError("unexpected send flag")
        key, kind = tuple(r["key"]), r["kind"]
        counts[kind] += 1
        if kind == "stop":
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
            # A comparison on the player's actual trajectory, not a replay of a counterfactual.
            if human["contact"] is not None and row["sim_down"] is not None:
                row["sim_lead_to_human_contact_s"] = human["contact"] - row["sim_down"]
    pairs = Counter(k[:-1] for k, h in by_key.items()
                    if h["result"] == "reached" and h["sim_down"] is not None)
    coverage = ("both_simulated" if 2 in pairs.values() else "partial" if pairs
                else "reached_without_simulation" if candidates else "no_reached_3004")
    return dict(counts=dict(counts), hits=list(by_key.values()), coverage=coverage,
                m8_unmatched=[h for i, h in enumerate(observed) if i not in matched],
                simulated_then_reached=sum(h["sim_down"] is not None and h["result"] == "reached"
                                           for h in by_key.values()),
                sent=0, agent_deflect_rate=None)
