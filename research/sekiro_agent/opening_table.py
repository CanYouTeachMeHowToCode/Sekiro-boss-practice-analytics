"""When a swing of Wolf's cannot cost him an answer: writes openings.csv from recorded fights.

    python -B research/sekiro_agent/opening_table.py LOG...       companion logs or this program's own recordings, local

A swing takes the guard, the step and the jump from Wolf until 0.717 s after its beginning: its first part lasts 0.217 s, and
the second lets them through 0.5 s after that (wolf_guard.csv). For every animation of the Way of Tomoe (c7110, in phase 3 of
castle Genichiro too) and every frame of it: how soon did his next attack come, whichever animation it belonged to, in the
recorded play where it came soonest? Where that was always late enough for its answer, a swing may be ordered:
  from, to    seconds from the animation's beginning; empty "to": as long as it goes on, as standing about does
  plays       how many recorded plays were still in it when the stretch began
"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from research.sekiro_agent import defend                                    # noqa: E402
from sekiro_analysis.gamelog import fights                                  # noqa: E402

OUT = Path(__file__).with_name("openings.csv")
HIS = {"1120830", "1110801", "1110891"}         # the placements that move with his animations
KEY_S = 0.037 + 0.009                           # the slowest press of 30, and a sample's delay
GRAB = {3009, 4110}                             # he reaches for Wolf nearly all the time: no swing then
NEED_S = KEY_S + 0.717 + 2 * defend.FRAME       # the answer begins a frame after it is let through and a frame before the blow
FRAME = defend.FRAME
LATER = 3                                       # frames: a follow-up that never came later than a moment may yet come a little later
LONG_S = 8.0                                    # an animation recorded this long goes on for as long as he likes
NEXT = 9                                        # this one and the next eight: more than he begins in NEED_S


def openings(anim):
    """When each of its windows opens, less what its answer needs beyond a guard."""
    return [s - defend.WINDOW.get(defend.ANSWER.get(anim), (0,))[0] for _, s in defend.BLOWS.get(anim, ())]


def plays(path):
    """[(animation, how long he was in it, the openings to come counted from its beginning)]: its own and those of what he began next,
    also of what was broken off before them, because the next time it may not be."""
    begun, prev, times = defaultdict(list), {}, {}
    with fights.open_log(path) as f:
        for r in csv.DictReader(f):
            who = r.get("entity")
            if who not in HIS or not r.get("raw"):
                continue
            t, now = float(r["t_perf"]), fights.entries(r["raw"])
            if who in prev and now != prev[who]:
                begun[who] += [(t - next(e for a, _, e in now if a == x), x) for x in fights.started(prev[who], now) if x not in defend.LAYERS]
            prev[who], times[who] = now, t
    out = []
    for who, his in begun.items():
        ends = [t for t, _ in his[1:]] + [times[who]]
        out += [(a, end - t, sorted(u + s - t for u, b in his[i:i + NEXT] for s in openings(b)))
                for i, ((t, a), end) in enumerate(zip(his[:-1], ends))]
    return out


def table(recorded):
    """[(animation, from, to, plays)]"""
    by, out = defaultdict(list), []
    for anim, length, opens in recorded:
        if anim not in GRAB:
            by[anim].append((length, opens))
    for anim, his in sorted(by.items()):
        longest, spans, since = max(n for n, _ in his), [], None
        for i in range(int(min(longest, LONG_S) / FRAME) + 1):
            age = i * FRAME
            still = [o for n, o in his if n > age]
            safe = still and all(o - age >= NEED_S for opens in still for o in opens if o > age)
            if safe and since is None:
                since = [age, age, len(still)]
            elif safe:
                since[1] = age
            if since and (not safe or age + FRAME > min(longest, LONG_S)):
                spans.append(since)
                since = None
        spans = [(a + LATER * FRAME * (a > 0), math.inf if b + 2 * FRAME > LONG_S else b - FRAME, n) for a, b, n in spans]
        out += [(anim, f"{a:.3f}", "" if b == math.inf else f"{b:.3f}", n) for a, b, n in spans if b > a]
    return out


if __name__ == "__main__":
    with ProcessPoolExecutor(8) as pool:
        recorded = [p for found in pool.map(plays, sys.argv[1:]) for p in found]
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(("anim", "from", "to", "plays"))
        w.writerows(table(recorded))
    print(len(recorded), "plays of", len({a for a, _, _ in recorded}), "animations")
