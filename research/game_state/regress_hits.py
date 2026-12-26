"""The everyday regression of the log analysis (owner, 2026-12-19): what a change of the code does to every hit and
failure of the logs at hand, with no video and no person's answers. It is a comparison of two versions, not an
accuracy: a hit both versions read the same way can be wrong in both. The formal M8 measurement stays the frozen,
blind procedure of plan_m8.md; nothing here is part of it or replaces it.

Usage (the research venv or any Python with the analysis's libraries; run each version from its own checkout):
    python -I regress_hits.py snapshot <out.json> [--logs <list.txt>] [--exclude <text> ...] [--analysis <dir>]
    python -I regress_hits.py diff <old.json> <new.json> [--budget 10] [--segments 3] [--seed 20261219]
        [--segments-from <text> ...]

snapshot analyses, with the analysis package of the checkout it is run from (or --analysis: the analysis/ folder of
another checkout, such as a frozen version's worktree), the logs of the repository's test data
(backend/tests/data) and those a local list names (one path or glob per line; # comments). Logs with the same content
are read once; a path holding any --exclude text is left out (the M8 recordings of a round not yet scored go there:
they are the next blind set). It keeps, per fight, every hit (time, animation, number, kind, response, flags,
outcomes, re-press basis, failure) and every failure (type, time, move, hits), and Wolf's own item costs.

diff lists what the new snapshot answers differently: hits added, missing or duplicated, responses, outcomes, flags
and failure links that changed (a link is the failure's type and time, not its number, so a failure added earlier
does not move the later links), failures added, removed or given another move, item costs. Changes in one fight less
than INCIDENT_S apart are one incident, named by its most upstream change (UPSTREAM: an item cost before the failure it
lets through); incidents with the same cause (that change's kind, boss, animation and values) form one group, shown
once by its earliest incident. The groups that change failures or what is counted come first. At most --budget groups
are put forward for a look, the rest are listed as left open (not looked at, not right). --segments draws that many stretches of 20 s at random (seeded) from the new snapshot's
fights, for a look for hits the program missed, which no comparison can show; --segments-from keeps them to logs whose
name holds one of the texts (the logs with a recording).

Every field of a hit is compared (Codex's review of 2026-12-22; owner, 2026-12-25): response, outcomes, flags, re-press
basis (a verdict that becomes unverified changes what a tester sees), kind (Strike n or Shot n), the move of its
occurrence, prosthetic tool or combat art, the press and its window, its phase, and the contact, press and window-end
times within TIME_TOL (phase and end since 2026-12-26: M7's option E is keyed by the phase, and its account of what came
before a failure uses the end of a missed window; Codex's verification of 2026-12-26). Every hit under one key (time,
animation, number) is compared, row by row, and a key holding more or fewer hits than before is reported either way.
Snapshots taken before a field was kept are compared on what they keep, and the report says so. A change of meaning
that moves no field past its tolerance (two contacts within a frame trading places as a failure's first cause) is M7's
to see: a version that changes the analysis also compares occurrence_outcomes.py's JSON before and after.
"""
import argparse
import glob
import gzip
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SLUGS = ("genichiro-ashina", "genichiro-way-of-tomoe", "isshin-sword-saint", "owl-father")
SEGMENT_S = 20.0
INCIDENT_S = 3.0            # changes in one fight closer than this are one incident
# hit fields kept by snapshot, in this order; move to press_window since 2026-12-25, phase and end_s since 2026-12-26
# (older snapshots lack them)
HIT = ("time_s", "animation", "number", "kind", "response", "flags", "outcomes", "contact_s", "press_s", "repress", "failure",
       "move", "tool", "press", "press_window", "phase", "end_s")
EXACT = ("response", "outcomes", "flags", "repress", "kind", "move", "tool", "press", "press_window", "phase")
TIMED = ("contact_s", "press_s", "end_s")
TIME_TOL = 1 / 60 + 0.005     # a frame and 5 ms: two readings of one moment


def log_paths(listing=None, exclude=()):
    paths = sorted(glob.glob(str(REPO / "backend/tests/data/*.csv.gz")))
    if listing:
        for line in Path(listing).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                paths += sorted(glob.glob(line))
    return [p for p in dict.fromkeys(paths) if not any(x in p.replace("\\", "/") for x in exclude)]


def content(path):
    """(SHA-256 of the text, header, entity IDs in it)."""
    op = gzip.open if str(path).endswith(".gz") else open
    h, ents, head = hashlib.sha256(), set(), None
    with op(path, "rt", encoding="utf-8", newline="") as fh:
        for line in fh:
            h.update(line.encode("utf-8"))
            if head is None:
                head = line
                continue
            parts = line.split(",", 6)
            if len(parts) > 4 and parts[4].isdigit():
                ents.add(int(parts[4]))
    return h.hexdigest(), head or "", ents


def snapshot(paths, analysis=None):
    sys.path.insert(0, str(analysis or REPO / "analysis"))
    from sekiro_analysis.gamelog import VERSION, bosses, fights
    entities = {slug: set(bosses.get(slug).characters) for slug in SLUGS}
    out, seen = {"analysis": VERSION, "logs": [], "fights": []}, set()
    for p in paths:
        digest, head, ents = content(p)
        if digest in seen or "t_perf" not in head:
            continue
        seen.add(digest)
        name = f"{Path(p).name}#{digest[:8]}"
        out["logs"].append(name)
        for slug in SLUGS:
            if not ents & entities[slug]:
                continue
            for n, f in enumerate(fights.analyze(p, slug)):
                out["fights"].append({
                    "log": name, "boss": slug, "fight": n, "duration_s": round(f.duration_s, 3),
                    "failures": [[x.type, x.time_s, x.move, list(x.hits)] for x in f.failures],
                    "own_costs": [list(c) for c in f.own_costs],
                    "hits": [_hit_row(f, h) for h in f.hits]})
    return out


def _hit_row(fight, h):
    """A hit's values in the order of HIT; its move is its occurrence's (several slugs when the move is not certain)."""
    row = []
    for k in HIT:
        if k == "move":
            row.append("/".join(fight.occurrences[h.occurrence].moves))
        elif k in ("flags", "outcomes"):
            row.append(list(getattr(h, k)))
        else:
            row.append(getattr(h, k, None))
    return row


# ------------------------------------------------------------------------------------------------------------ diff


def _hits(fight):
    """{(time, animation, number): [hit, ...]}, each hit's failure given as the failure's (type, time)."""
    who = {i: (x[0], x[1]) for i, x in enumerate(fight["failures"])}
    keyed = defaultdict(list)
    for h in fight["hits"]:
        d = dict(zip(HIT, h))
        d["failure"] = who.get(d["failure"]) if d["failure"] is not None else None
        keyed[(round(h[0], 3), h[1], h[2])].append(d)
    return keyed


def changes(old, new):
    """[(kind, cause, place)]: place = (log, boss, fight, time); cause = what makes two changes the same."""
    key = lambda f: (f["log"], f["boss"], f["fight"])  # noqa: E731
    O, N = {key(f): f for f in old["fights"]}, {key(f): f for f in new["fights"]}
    out = []
    for k in sorted(set(O) | set(N)):
        if k not in N or k not in O:
            out.append(("fight removed" if k not in N else "fight added", (k[1],), (*k, 0.0)))
            continue
        a, b = O[k], N[k]
        fa = {(x[0], x[1]): x[2] for x in a["failures"]}
        fb = {(x[0], x[1]): x[2] for x in b["failures"]}
        for t in sorted(set(fa) | set(fb), key=lambda x: x[1]):
            if t not in fb:
                out.append(("failure removed", (k[1], t[0], fa[t]), (*k, t[1])))
            elif t not in fa:
                out.append(("failure added", (k[1], t[0], fb[t]), (*k, t[1])))
            elif fa[t] != fb[t]:
                out.append(("failure move changed", (k[1], fa[t], fb[t]), (*k, t[1])))
        ca, cb = {tuple(c) for c in a["own_costs"]}, {tuple(c) for c in b["own_costs"]}
        for c in sorted(ca ^ cb):
            out.append(("item cost removed" if c in ca else "item cost added", (k[1], c[1]), (*k, c[0])))
        ha, hb = _hits(a), _hits(b)
        for hk in sorted(set(ha) | set(hb)):
            if hk not in hb:
                out.append(("hit missing", (k[1], hk[1]), (*k, hk[0])))
                continue
            if hk not in ha:
                out.append(("hit added", (k[1], hk[1]), (*k, hk[0])))
                continue
            if len(hb[hk]) != len(ha[hk]):
                out.append(("hit duplicated" if len(hb[hk]) > len(ha[hk]) else "duplicate removed", (k[1], hk[1]),
                            (*k, hk[0])))
            for x, y in zip(ha[hk], hb[hk]):                    # every hit under the key, in order
                for field in ("response", "outcomes", "flags", "failure", *[f for f in (*EXACT, *TIMED)
                                                                             if f not in ("response", "outcomes", "flags")]):
                    if field not in x or field not in y:
                        continue                                # an older snapshot did not keep it
                    va, vb = x[field], y[field]
                    if field in TIMED:
                        if (va is None) == (vb is None) and (va is None or abs(va - vb) <= TIME_TOL):
                            continue
                        out.append((f"{field} changed", (k[1], hk[1]), (*k, hk[0])))   # grouped by animation, not times
                    elif va != vb:
                        vals = (va, vb) if field != "failure" else (va is not None, vb is not None)
                        out.append((f"{field} changed" if field != "failure" else "failure link changed",
                                    (k[1], hk[1], *map(str, vals)), (*k, hk[0])))
    return out


# the most upstream first: an incident is named by the first of these it holds
UPSTREAM = ("fight added", "fight removed", "item cost removed", "item cost added", "hit missing", "hit added",
            "hit duplicated", "duplicate removed", "move changed", "kind changed", "phase changed", "response changed",
            "repress changed", "flags changed", "tool changed", "outcomes changed", "contact_s changed",
            "failure link changed", "failure added", "failure removed", "failure move changed", "press changed",
            "press_window changed", "press_s changed", "end_s changed")
# the changes of failures or of what is counted and shown: what a tester sees (a re-press basis can make a verdict
# unverified), the per-move tables (the move, Strike or Shot) and the time a failure's "From" line shows (contact)
FIRST = {"fight added", "fight removed", "item cost removed", "item cost added", "hit missing", "hit added",
         "hit duplicated", "duplicate removed", "failure link changed", "failure added", "failure removed",
         "failure move changed", "move changed", "kind changed", "phase changed", "repress changed", "contact_s changed"}


def incidents(found):
    """[(the leading change, [its changes])]: changes of one fight less than INCIDENT_S apart, in time order; the
    leading change is the most upstream (UPSTREAM), the earliest of that kind."""
    out = []
    for c in sorted(found, key=lambda c: c[2]):
        if out and out[-1][-1][2][:3] == c[2][:3] and c[2][3] - out[-1][-1][2][3] < INCIDENT_S:
            out[-1].append(c)
        else:
            out.append([c])
    return [(min(cs, key=lambda c: (UPSTREAM.index(c[0]), c[2])), cs) for cs in out]


def groups(found):
    """[(kind, cause, [incidents in order])]: incidents led by the same change; the groups that change failures or what
    is counted first, then the largest."""
    g = defaultdict(list)
    for lead, cs in incidents(found):
        g[(lead[0], lead[1])].append((lead[2], cs))
    order = lambda item: (not any(c[0] in FIRST for _, cs in item[1] for c in cs), -len(item[1]), item[1][0][0])  # noqa: E731
    return [(kind, cause, sorted(incs, key=lambda x: x[0])) for (kind, cause), incs in sorted(g.items(), key=order)]


def segments(new, n, seed, length=SEGMENT_S, only=()):
    """n stretches of `length` seconds drawn at random from the new snapshot's fights: (log, boss, fight, from, to,
    the hits the program found in it)."""
    rng = random.Random(seed)
    fights = [f for f in new["fights"] if f["duration_s"] >= length and (not only or any(x in f["log"] for x in only))]
    out = []
    for f in rng.sample(fights, min(n, len(fights))):
        start = round(rng.uniform(0, f["duration_s"] - length), 1)
        hits = [h for h in f["hits"] if start <= h[0] < start + length]
        out.append((f["log"], f["boss"], f["fight"], start, start + length, len(hits)))
    return out


def report(old, new, budget=10, n_segments=3, seed=20261219, only=()):
    found = changes(old, new)
    gs = groups(found)
    n_inc = sum(len(incs) for _, _, incs in gs)
    hits = sum(len(f["hits"]) for f in new["fights"])
    lines = [f"logs {len(old['logs'])} -> {len(new['logs'])}, fights {len(old['fights'])} -> {len(new['fights'])}, "
             f"hits in the new snapshot {hits}",
             "a comparison of two versions, not an accuracy: what both read the same way is not checked here",
             f"changes {len(found)} in {n_inc} incidents, {len(gs)} groups: "
             + ", ".join(f"{k} {v}" for k, v in Counter(c[0] for c in found).most_common())]
    kept = {len(h) for f in old["fights"] for h in f["hits"]}
    if kept and min(kept) < len(HIT):
        lines.append(f"the old snapshot keeps no {', '.join(HIT[min(kept):])} per hit: not compared; take a new baseline "
                     "with this version")
    if found:
        first = min(found, key=lambda c: c[2])
        lines.append(f"first change: {first[0]} {first[1]} at {first[2][0]} {first[2][1]} fight {first[2][2]} {first[2][3]:.3f} s")
    for i, (kind, cause, incs) in enumerate(gs):
        tag = "LOOK" if i < budget else "open"
        (log, boss, fight, t), cs = incs[0]
        then = ", ".join(sorted({c[0] for c in cs} - {kind}))
        more = "; also " + ", ".join(f"{p[0]} f{p[2]} {p[3]:.2f}" for p, _ in incs[1:4]) + (" ..." if len(incs) > 4 else "") \
            if len(incs) > 1 else ""
        lines.append(f"[{tag}] {kind} x{len(incs)} {cause}: {log} {boss} fight {fight} at {t:.3f} s"
                     + (f" (then {then})" if then else "") + more)
    if len(gs) > budget:
        lines.append(f"{len(gs) - budget} groups left open after the budget of {budget}: not looked at, not right")
    for s in segments(new, n_segments, seed, only=only):
        lines.append(f"[segment] {s[0]} {s[1]} fight {s[2]} {s[3]:.1f}-{s[4]:.1f} s: {s[5]} hits found; look for any missed")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    sp = sub.add_parser("snapshot")
    sp.add_argument("out")
    sp.add_argument("--logs", help="a local list of log paths or globs")
    sp.add_argument("--exclude", nargs="*", default=[], help="leave out paths holding any of these texts")
    sp.add_argument("--analysis", help="the analysis/ folder of the version to snapshot (default: this checkout's)")
    dp = sub.add_parser("diff")
    dp.add_argument("old")
    dp.add_argument("new")
    dp.add_argument("--budget", type=int, default=10)
    dp.add_argument("--segments", type=int, default=3)
    dp.add_argument("--seed", type=int, default=20261219)
    dp.add_argument("--segments-from", nargs="*", default=[], help="draw the stretches only from logs named so")
    a = ap.parse_args(argv)
    if a.mode == "snapshot":
        snap = snapshot(log_paths(a.logs, a.exclude), a.analysis)
        snap["analysis_dir"] = str(a.analysis or REPO / "analysis")
        Path(a.out).write_text(json.dumps(snap), encoding="utf-8")
        print(f"{len(snap['logs'])} logs, {len(snap['fights'])} fights, "
              f"{sum(len(f['hits']) for f in snap['fights'])} hits -> {a.out}")
        return 0
    old, new = (json.loads(Path(p).read_text(encoding="utf-8")) for p in (a.old, a.new))
    print(report(old, new, a.budget, a.segments, a.seed, a.segments_from))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
