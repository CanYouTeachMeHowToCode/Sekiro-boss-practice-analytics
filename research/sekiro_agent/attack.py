"""When Wolf strikes at the Way of Tomoe, walks up to him and gives the deathblow (A5). Asked at every sample at which the defence
(defend.py) has nothing to press. No key code here.

As hard as it goes without costing an answer (the owner, 2026-12-31: as strong as possible first, and less where it costs a guard):
Wolf strikes whenever the game lets him and the boss is within reach, except where in some recorded play of what the boss is doing
now his next attack came before Wolf could have answered it again (openings.csv, from opening_table.py). An announced attack is no
reason to wait as long as its first blow is that far away.
"""
import csv
import math
from pathlib import Path

from .defend import FRAME, FREE_S, LATENCY, ON_FOOT, SWINGS
from sekiro_analysis.gamelog import responses

with open(Path(__file__).with_name("openings.csv"), encoding="utf-8") as _f:
    OPENINGS = {}
    for _r in csv.DictReader(_f):
        OPENINGS.setdefault(int(_r["anim"]), []).append((float(_r["from"]), float(_r["to"] or math.inf)))
# In 21 recorded fights a first swing met him 383 times in 402 from up to 3.5 m (Wolf leaps in while locked on), one out of a deflect 157
# in 158; the next one of a chain 255 in 266 from up to 2.5 m, and 9 in 12 beyond.
SWING_M, CHAIN_M = 3.3, 2.6
CHAINS = {50300020, 50300030} | {a for a, (state, cls, _) in responses.wolf_classes().items()
                                 if cls in ("own_attack", "own_attack_deflected") and "Release" in state}
# No blow in the air: another follows it, and one more on landing. A landing itself is over in .05 s.
AIR = {a for a, (state, cls, _) in responses.wolf_classes().items() if cls in ("jump", "jump_kick") and not state.startswith("Land")}
STEP_S, STEP_EXTRA_S = 0.7, 0.2     # a swing out of a step takes this much longer than any other
AGAIN_S = 0.25                      # a press that did nothing is given up after this
STAND_S = 0.35                      # no walking when a blow is this near: the stick is at rest for a step into a thrust
# His posture is broken: from when the key gives the deathblow. After a deflect or a Mikiri the game itself draws Wolf in and waits for the
# key; the recorded deathblows began from .28 and .52 s on, and one not asked for within 1 s was lost. After his own swing Wolf has to be near:
# they began from .12 s on, from up to 1.65 m.
DOWN = {12100: 0.25, 13100: 0.45, 8300: 0.12}
KILL_M = 1.7


def opening(anim, age, extra=0.0):
    """Whether a swing begun when this animation of his is so old lets Wolf answer whatever came next in every recorded play."""
    return any(a <= age and age + extra <= b for a, b in OPENINGS.get(anim, ()))


def may_swing(anim, start, now):
    """Whether the game takes a swing from Wolf's animation if the key goes down now."""
    return anim in ON_FOOT or anim not in AIR and any(start + a + FRAME - LATENCY <= now < start + b for a, b in SWINGS.get(anim, ()))


class Attacker:
    def __init__(self, defender):
        self.defender, self.struck = defender, -math.inf        # when the attack key last went down

    def step(self):
        """("attack" or "walk" or "", why)"""
        d = self.defender
        _, _, wolf, _, ms, far = d.seen
        blocked = d._blocked(*d.seen, math.inf)
        if blocked:
            return "", blocked
        now, (anim, start), began = d.last + ms / 1000, d.his, d.clocks["wolf"][1]
        ready = now >= self.struck + AGAIN_S and (d.pressed is None or now >= d.pressed + FREE_S)
        if anim in DOWN:
            if anim == 8300 and far > KILL_M:
                return "walk", "deathblow"
            if not ready or now - start < DOWN[anim] - LATENCY:
                return "", "deathblow"
            self.struck = d.pressed = now               # one key at a time: the next one waits until this one is up
            return "attack", "deathblow"
        coming = [b for b in d.open if not b.off and not b.met]
        if any(b.pressed is not None or b.opens <= now for b in coming):
            return "", "blow"
        reach = CHAIN_M if wolf.anim in CHAINS else SWING_M
        if far > reach:
            return ("", "blow") if any(b.lo - now < STAND_S for b in coming) else ("walk", "far")
        after_step = STEP_EXTRA_S * (responses.wolf_class(wolf.anim) == "step" and now - began < STEP_S)
        if not opening(anim, now - start, after_step):
            return "", "no opening"
        if not ready or not may_swing(wolf.anim, began, now):
            return "", wolf.state
        self.struck = d.pressed = now
        return "attack", "swing"
