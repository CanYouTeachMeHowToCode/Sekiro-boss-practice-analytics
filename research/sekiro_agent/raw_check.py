"""Does the program follow his attacks in the raw records of real fights? A new boss goes through this before his first live fight.

    python -B research/sekiro_agent/raw_check.py LOG...       companion logs or this program's own recordings, local

For every body of foes.py:
  known      of the recorded blows that met Wolf (the product's analysis), how many the program expected without a break from
             LEAD_S before they did, or from the start of an animation that strikes sooner. One that foes.py leaves out because it
             comes together with another counts as that one; the others it leaves out are listed
  beneath    what he began while an attack of his went on to its blow. Only defend.LAYERS belong here: of anything else the
             program thinks that he broke the attack off
Castle Genichiro had not been through this before his first live fight, and his standing loop took all of Wolf's HP (2026-12-31).
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from itertools import groupby
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from research.sekiro_agent import defend, foes                              # noqa: E402
from sekiro_analysis.gamelog import fights                                  # noqa: E402

LEAD_S = 0.25
SOON_S = 2 * defend.FRAME                       # an animation is seen a frame after it began
SAME_S = 0.5                                    # the product's time of a blow and the program's are this near (3022: when to step away from it)


def study(path):
    """([(entity, animation, blow, when, expected all the time)], {(entity, what began beneath an attack that went on): how often})"""
    bodies, defender, here = {str(f.entity): f for f in foes.FOES}, defend.Defender(), set()
    zero, expected, pairs = None, {}, {}
    with fights.open_log(path) as f:
        for t, rows in groupby(csv.DictReader(f), key=lambda r: float(r["t_perf"])):
            rows = [dict(r, fg=r.get("fg") or "1") for r in rows]
            zero, here = t if zero is None else zero, here | {r["entity"] for r in rows if r["entity"] in bodies}
            defender.step(rows, lambda: 0.5)
            for b in defender.open:
                turns = expected.setdefault(b.key, [])
                if not turns or turns[-1][1] is b.off:          # it came into sight, was given up, or was taken up again
                    turns.append((t, not b.off))
            for foe in (defender.foe, *defender.foe.helpers):
                plays = defender.trackers[foe].plays()
                for *attack, anim, elapsed in plays:
                    due = min((w for _, w in foe.blows.get(anim, ()) if w > elapsed), default=None)
                    for *_, number, other, _ in plays:
                        if number > attack[2]:
                            pair = pairs.get((*attack, number)) or (due is not None and pairs.setdefault((*attack, number), [other, due, elapsed]))
                            if pair:
                                pair[2] = elapsed
    met = []
    for boss in {bodies[e].boss.slug: bodies[e].boss for e in sorted(here)}.values():
        for fight in fights.analyze(path, boss):
            for h in fight.hits:
                if h.contact_s is None:
                    continue
                char = next(c for c, first, last in boss.phases if first <= h.phase <= last)
                foe = next(f for f in foes.FOES if f.boss.slug == boss.slug and f.character == char)
                opened, contact = (zero + fight.start_s + s for s in (h.time_s, h.contact_s))
                mine = h.number in dict(foe.blows.get(h.animation, ()))
                blow = min((b for b in defender.blows.values() if b.key[1] in {f.entity for f in (foe, *foe.helpers)} and b.key[3] == h.animation
                            and (b.key[4] == h.number or not mine)), key=lambda b: abs(b.opens - opened), default=None)
                known = False if mine else None
                if blow and abs(blow.opens - opened) < SAME_S:
                    window = dict(foes.BODIES[blow.key[1]].blows[h.animation])[blow.key[4]]
                    since = max(contact - LEAD_S, blow.opens - window + SOON_S)
                    turns = expected[blow.key]
                    known = [on for t, on in turns if t <= since][-1:] == [True] and all(on for t, on in turns if since < t <= min(blow.opens, contact))
                met.append((foe.entity, h.animation, h.number, round(contact - zero, 2), known))
    return met, Counter((k[1], other) for k, (other, due, elapsed) in pairs.items() if elapsed >= due - defend.FRAME)


if __name__ == "__main__":
    with ProcessPoolExecutor(8) as pool:
        found = list(pool.map(study, sys.argv[1:]))
    beneath = sum((b for _, b in found), Counter())
    for foe in foes.FOES:
        met = [(path, m) for path, (got, _) in zip(sys.argv[1:], found) for m in got if m[0] == foe.entity]
        print(f"{foe.name} {foe.entity}: {len(met)} blows met Wolf, {sum(m[-1] is True for _, m in met)} known in time")
        for (anim, blow), n in sorted(Counter(m[1:3] for _, m in met if m[-1] is None).items()):
            print(f"    left out of foes.py: {anim} blow {blow}, {n} times")
        for path, (_, anim, blow, when, known) in met:
            if known is False:
                print(f"    not known: {anim} blow {blow} at {when} s in {path}")
        for (entity, anim), n in sorted(beneath.items()):
            if entity == foe.entity:
                print(f"    began beneath an attack that went on: {anim}, {n} times{'' if anim in defend.LAYERS else '   <- not in defend.LAYERS'}")
