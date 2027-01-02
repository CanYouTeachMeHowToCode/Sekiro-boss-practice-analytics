"""When a swing of Wolf's cannot cost him an answer: writes openings.csv from recorded fights.

    python -B research/sekiro_agent/opening_table.py LOG...       companion logs or this program's own recordings, local

A swing takes the guard, the step and the jump from Wolf until 0.717 s after its beginning: its first part lasts 0.217 s, and
the second lets them through 0.5 s after that (wolf_guard.csv). For every animation of a boss's body (foes.py) and every frame
of it: how soon did his next attack come, whichever animation it belonged to, in the recorded play where it came soonest? Where
that was always late enough for its answer, and of what his battle AI can begin besides (POSSIBLE), a swing may be ordered:
  entity      the body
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
from research.sekiro_agent import attack, defend, foes                      # noqa: E402
from sekiro_analysis.gamelog import fights                                  # noqa: E402

OUT = Path(__file__).with_name("openings.csv")
# body -> (the placements that move with his animations, 1110890 and 1110891 being castle Genichiro's in the Reflection of Strength; whose attacks
# count). In phase 3 of the castle he moves as the Way of Tomoe does, so there the other's own attacks count too.
RECORDED = {foes.TOMOE: ({"1120830", "1110801", "1110891"}, (foes.TOMOE,)), foes.CASTLE: ({"1110800", "1110890"}, (foes.CASTLE,)),
            foes.CASTLE_3: ({"1110801", "1110891", "1120830"}, (foes.CASTLE_3, foes.TOMOE)), foes.ISSHIN: ({"1120860"}, (foes.ISSHIN,)),
            foes.OWL: ({"1000900"}, (foes.OWL,))}
# What Isshin's battle AI can do that none of his recordings shows, or not as late: in the first animation it can begin the second attack at these
# moments. From his animations (TAE): when they let the next one in, and when they put the effect on him that makes his AI decide. One of these stays
# on him from 1.0 to 2.9 s of his long charge (3072, 3006): he breaks it off for 3077 as soon as Wolf is near. Owl, when his animation lets go of him
# at the end of an attack, can begin the quickest of those he chooses for himself, the kick (3005): at once, or a little later.
_SPEAR = foes.SETS[1] + 3000
POSSIBLE = {foes.ISSHIN: {
    3000: (3001, 1.12), 3009: (3012, 1.92, 2.08, 2.28, 2.45, 2.65), 3011: (3012, 1.92, 1.95, 2.15, 2.32, 2.52), 3013: (3003, .98), 3024: (3001, 1.32),
    3027: (3028, 1.32), 3060: (3001, 1.35), 3072: (3077, 1.3, 1.7, 2.1, 2.5, 2.95), 3006: (3077, 1.3, 1.7, 2.1, 2.5, 2.75)} |
    {_SPEAR + a: (_SPEAR + b, *when) for a, b, *when in ((1, 2, .85), (2, 10, .88), (27, 28, 1.72, 2.08, 2.28), (56, 5, 2.92), (65, 60, 1.28))},
    foes.OWL: {a: (3005, s, s + .25, s + .5) for a, s in (
        (3003, 2.67), (3005, 1.53), (3010, 2.0), (3017, 2.87), (3018, 3.17), (3025, 1.57), (3026, 3.13), (3027, 3.2), (3028, 1.4), (3033, 2.83),
        (3035, 2.13), (3036, 2.27), (3038, 2.4), (3040, 1.73), (3060, 1.77), (3063, 1.77), (3064, 1.5), (3065, 1.83), (3066, 1.43), (3068, 2.07),
        (3090, 2.47), (3091, 3.3), (13800, 2.0))}}
# Until when he can do nothing at all, from his animations (TAE), in the staggers that are too rare to be recorded in full. While castle Genichiro
# carries the effect 3710040, in 3037 before his grab and as the grab begins, his AI meets a blow of Wolf's with 3102, which throws his guard open.
HELPLESS = {foes.CASTLE: {8502: 2.3, 8503: 2.3}}
KEY_S = 0.037 + 0.009                           # the slowest press of 30, and a sample's delay
THROWS = {4100, 4110}
CALLS = {foes.OWL: {3042, 3043}}                # for his bird. He parries a blow of Wolf's now as well, and would strike back just as its fire arrives
FALLEN = {(foes.CASTLE, 3022)}                  # it came 11 times, always .8-2.3 s after Wolf's posture had broken: he cannot swing then anyway
NEED_S = KEY_S + 0.717 + 2 * defend.FRAME       # the answer begins a frame after it is let through and a frame before the blow
FRAME = defend.FRAME
LATER = 3                                       # frames: a follow-up that never came later than a moment may yet come a little later
LONG_S = 8.0                                    # an animation recorded this long goes on for as long as he likes
NEXT = 9                                        # this one and the next eight: more than he begins in NEED_S


def openings(anim, foe):
    """When each of its windows opens, less what its answer needs beyond a guard. What he threw and lies there for a second counts from STAND_S before
    it goes off."""
    body = next((f for f in RECORDED.get(foe, ((), ()))[1] if anim in f.blows), foe)
    return [] if (body, anim) in FALLEN else [s + max(0.0, body.contact(anim, n)[0] - attack.STAND_S) - defend.WINDOW.get(body.answers(anim, n), (0,))[0]
                                              for n, s in body.blows.get(anim, ())]


def plays(path, foe):
    """[(animation, how long he was in it, the openings to come counted from its beginning)]: its own and those of what he began next,
    also of what was broken off before them, because the next time it may not be; and those of who strikes beside him, meanwhile."""
    begun, prev, times, helpers = defaultdict(list), {}, {}, {str(f.entity): f for f in foe.helpers}
    with fights.open_log(path) as f:
        for r in csv.DictReader(f):
            who = r.get("entity")
            if who not in RECORDED[foe][0] | helpers.keys() or not r.get("raw"):
                continue
            t, now = float(r["t_perf"]), fights.entries(r["raw"])
            if who in prev and now != prev[who]:
                begun[who] += [(t - next(e for a, _, e in now if a == x), x) for x in fights.started(prev[who], now) if x not in defend.LAYERS]
            prev[who], times[who] = now, t
    out, beside = [], [u + s for who, f in helpers.items() for u, b in begun.pop(who, ()) for s in openings(b, f)]
    for who, his in begun.items():
        ends = [t for t, _ in his[1:]] + [times[who]]
        out += [(a, end - t, sorted([u + s - t for u, b in his[i:i + NEXT] for s in openings(b, foe)] + [u - t for u in beside if t < u < t + LONG_S]))
                for i, ((t, a), end) in enumerate(zip(his[:-1], ends))]
    return out


def table(recorded, foe):
    """[(entity, animation, from, to, plays)]. None in a grab: he reaches for Wolf nearly all the time."""
    by, out, never = defaultdict(list), [], THROWS | CALLS.get(foe, set()) | {a for a, x in foe.answer.items() if x == "back"}
    for anim, length, opens in recorded:
        if anim not in never and not (anim in foe.blows and length > LONG_S):       # no attack lasts so long: the game was paused
            by[anim].append((length, opens))
    for anim, his in sorted(by.items()):
        then, *when = POSSIBLE.get(foe, {}).get(anim, (None,))
        may = [(s, [s + o for o in openings(then, foe)]) for s in when]
        longest, spans, since = max(n for n, _ in his), [], None
        for i in range(int(min(longest, LONG_S) / FRAME) + 1):
            age = i * FRAME
            still = [o for n, o in his if n > age]
            safe = still and all(o - age >= NEED_S for opens in still + [o for n, o in may if n > age] for o in opens if o > age)
            if safe and since is None:
                since = [age, age, len(still)]
            elif safe:
                since[1] = age
            if since and (not safe or age + FRAME > min(longest, LONG_S)):
                spans.append(since)
                since = None
        spans = [(a + LATER * FRAME * (a > 0), math.inf if b + 2 * FRAME > LONG_S else b - FRAME, n) for a, b, n in spans]
        helpless = HELPLESS.get(foe, {}).get(anim)
        if helpless:
            spans = [(0.0, helpless + min(s for a in foe.blows for s in openings(a, foe)) - NEED_S, len(his))]
        out += [(foe.entity, anim, f"{a:.3f}", "" if b == math.inf else f"{b:.3f}", n) for a, b, n in spans if b > a + 1e-6]
    return out


def _plays(job):
    return plays(job[0], foes.FOES[job[1]])


if __name__ == "__main__":
    rows = []
    with ProcessPoolExecutor(8) as pool:
        for i, foe in enumerate(foes.FOES):
            recorded = [p for found in pool.map(_plays, [(path, i) for path in sys.argv[1:]]) for p in found]
            print(foe.name, foe.entity, len(recorded), "plays of", len({a for a, _, _ in recorded}), "animations")
            rows += table(recorded, foe)
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(("entity", "anim", "from", "to", "plays"))
        w.writerows(rows)
