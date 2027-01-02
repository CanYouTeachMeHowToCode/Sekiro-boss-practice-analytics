"""When Wolf strikes at the boss, walks up to him, kicks off his head and gives the deathblow, and how he locks on to him (A5).
Asked at every sample at which the defence (defend.py) has nothing to press. No key code here.

As hard as it goes without costing an answer (the owner, 2026-12-31: as strong as possible first, and less where it costs a guard):
Wolf strikes whenever the game lets him and the boss is within reach, except where in some recorded play of what the boss is doing
now his next attack came before Wolf could have answered it again (openings.csv, from opening_table.py). An announced attack is no
reason to wait as long as its first blow is that far away.
"""
import csv
import math
from pathlib import Path

from .defend import DOWNED, FRAME, FREE_S, LATENCY, MOVES, ON_FOOT, SWINGS
from .foes import SETS
from sekiro_analysis.gamelog import responses

with open(Path(__file__).with_name("openings.csv"), encoding="utf-8") as _f:
    OPENINGS = {}                   # the body's entity -> his animation -> [(from, to), ...]
    for _r in csv.DictReader(_f):
        OPENINGS.setdefault(int(_r["entity"]), {}).setdefault(int(_r["anim"]), []).append((float(_r["from"]), float(_r["to"] or math.inf)))
# In 21 recorded fights a first swing met him 383 times in 402 from up to 3.5 m (Wolf leaps in while locked on), one out of a deflect 157
# in 158; the next one of a chain 255 in 266 from up to 2.5 m, and 9 in 12 beyond.
SWING_M, CHAIN_M = 3.3, 2.6
CHAINS = {50300020, 50300030} | {a for a, (state, cls, _) in responses.wolf_classes().items()
                                 if cls in ("own_attack", "own_attack_deflected") and "Release" in state}
# Over a sweep a second jump kicks him in the head: 340 posture, as much as two deflects, and he reels. Of the kicks begun within .14 s after Wolf
# left the ground 26 in 31 landed, of the later ones 43 in 45, all 19 between .19 and .31 s among them; the one from more than 3.5 m did not. Wolf
# lost no HP in the 2 s after any of the 102 recorded jumps. A kick throws him up again, and a blow of his from there met him 54 times in 59, from
# up to 3.8 m.
RISING, BOUNCE = {201010, 201011, *range(201110, 201118)}, range(213110, 213116)
KICK_S, KICK_M, BOUNCE_M = (0.2, 0.3), 3.5, 3.8
# No other blow in the air, nor out of a dance. A landing itself is over in .05 s, that of a dance in .2 s.
AIR = {a for a, (state, cls, _) in responses.wolf_classes().items()
       if cls in ("jump", "jump_kick", "combat_art") and not state.startswith("Land") and a not in BOUNCE}
STEP_S, STEP_EXTRA_S = 0.95, 0.2    # a swing out of a step takes this much longer than any other: seen up to .93 s after the step began
AGAIN_S, PATIENT_S = 0.25, 1.5      # a press that did nothing is given up after this; the last blow for Isshin is not tried again any sooner
STAND_S = 0.35                      # no walking when a blow is this near: the stick is at rest for a step into a thrust
# His posture is broken: from when the key gives the deathblow. After a deflect or a Mikiri the game itself draws Wolf in and waits for the
# key; the recorded deathblows began from .28 and .52 s on, and one not asked for within 1 s was lost. After his own swing (8300, or
# 8550 and 8551 if he was guarding), and once after a deflect of Owl's (8650), Wolf has to be near: they began from .10 s on, from up to
# 1.65 m. After a kick the key draws him in from the air (13500), and gives the deathblow .45 s later. The last one leaves him 1 HP and one
# more scene (20200), in which he waits for the end: the 16 recorded ones began from 1.10 s on. Isshin then kneels and waits once more (21000),
# for as long as it takes: the three recorded ones began 1.43, 1.92 and 2.04 s later, from in front of him. A key at 1.0 s was only a swing, and
# that took Wolf round to his side, where 45 more in 20 s did nothing.
SWUNG = {s + a: 0.12 for s in SETS for a in (8300, 8550, 8551, 8650, 8651)}
BROKEN = {s + a: x for s in SETS for a, x in ((12100, 0.25), (13100, 0.45))} | SWUNG
KNEELS = {s + 21000: 2.0 for s in SETS}
DOWN = BROKEN | KNEELS | {s + a: x for s in SETS for a, x in ((13500, 0.4), (20200, 1.0))}
KILL_M = 1.7
# Nobody is locked on. The key goes down once that has been so for LOST_S and Wolf can move. If it does nothing for LOCK_S, he steps to where the
# camera looks, and it goes down again STEP_WAIT_S later; nearer than LOCK_M without the step. In the recordings it worked from up to 21.4 m.
# Neither is pressed while he is out of sight (Foe.gone) or a blow is near: a guard is taken .4 s after such a step at the soonest.
LOST_S, LOCK_S, STEP_WAIT_S, LOCK_M = 0.1, 0.3, 0.5, 12.0


def opening(foe, anim, age, extra=0.0):
    """Whether a swing begun when this animation of his is so old lets Wolf answer whatever came next in every recorded play."""
    return any(a <= age and age + extra <= b for a, b in OPENINGS[foe.entity].get(anim, ()))


def taken(spans, anim, start, now):
    """Whether the game takes a key from Wolf's animation if it goes down now: spans is SWINGS or MOVES, for a swing or a step."""
    return anim in ON_FOOT or any(start + a + FRAME - LATENCY <= now < start + b for a, b in spans.get(anim, ()))


def may_swing(anim, start, now):
    return anim not in AIR and taken(SWINGS, anim, start, now)


class Attacker:
    def __init__(self, defender):
        self.defender, self.struck = defender, -math.inf        # when a key of its own last went down
        self.lost, self.wait, self.tried = math.inf, -math.inf, False   # unlocked since; no lock-on before; did the last one do nothing?

    def step(self):
        """(what to press: "attack", "jump", "lock" or "step forward", or "walk", or "", why)"""
        d = self.defender
        _, _, wolf, _, ms, far = d.seen
        blocked, now, (anim, start) = d._blocked(*d.seen, math.inf), d.last + ms / 1000, d.his
        if blocked != "unlocked":
            self.lost, self.tried = math.inf, False
        elif anim not in DOWN or anim in KNEELS and far > KILL_M and not self.tried:       # a deathblow needs no lock-on, the way to him does
            return self._lock_on(now, wolf, far)
        if blocked not in ("", "unlocked"):
            return "", blocked
        began = d.clocks["wolf"][1]
        ready = now >= self.struck + AGAIN_S and (d.pressed is None or now >= d.pressed + FREE_S)
        if anim in DOWN:
            if anim in SWUNG | KNEELS and far > KILL_M and wolf.anim not in BOUNCE:
                return "walk", "deathblow"
            if not ready or now - start < DOWN[anim] - LATENCY or anim in KNEELS and now < self.struck + PATIENT_S:
                return "", "deathblow"
            return self._press("attack", "deathblow", now)
        coming = [b for b in d.open if not b.off and not b.met]
        if wolf.anim in DOWNED:
            answered = coming and not min(coming, key=lambda b: b.lo).why       # the defence has its answer, and its time is yet to come
            return self._press("step", "get up", now) if ready and not answered and taken(MOVES, wolf.anim, began, now) else ("", "down")
        if d.foe.head and "jump" in {d.foe.answers(anim, n) for n, _ in d.foe.blows.get(anim, ())} and wolf.anim in RISING \
                and self.struck < began and far <= KICK_M and began + KICK_S[0] <= now + LATENCY <= began + KICK_S[1] and ready:
            return self._press("jump", "kick", now)
        if any(b.pressed is not None or b.opens <= now and b.lo - now < STAND_S for b in coming):       # what he threw may lie there for a while
            return "", "blow"
        if any(b.key[1] != d.foe.entity for b in coming):       # from who strikes beside him: none of his own may come with it
            return "", "beside"
        reach = BOUNCE_M if wolf.anim in BOUNCE else CHAIN_M if wolf.anim in CHAINS else SWING_M
        if far > reach:
            return ("", "blow") if coming and anim in d.foe.still or any(b.lo - now < STAND_S for b in coming) else ("walk", "far")
        after_step = STEP_EXTRA_S * (responses.wolf_class(wolf.anim) == "step" and now - began < STEP_S)
        if not (opening(d.foe, anim, now - start, after_step) or d.foe.swats and wolf.anim in BOUNCE):
            return "", "no opening"
        if not ready or not may_swing(wolf.anim, began, now):
            return "", wolf.state
        return self._press("attack", "swing", now)

    def _press(self, key, why, now):
        self.struck = self.defender.pressed = now       # one key at a time: the next one waits until this one is up
        return key, why

    def _lock_on(self, now, wolf, far):
        """He is there and everything else is as it should be, but nobody is locked on."""
        d, self.lost, stepping = self.defender, min(self.lost, now), self.tried and far > LOCK_M
        free = taken(MOVES, wolf.anim, d.clocks["wolf"][1], now) if stepping else \
            wolf.anim in ON_FOOT or wolf.state not in ("busy", "unknown")           # not in a scene, nor getting up from the dead
        gone = now - d.his[1] >= d.foe.gone.get(d.his[0], math.inf)
        near = now + (STEP_WAIT_S if stepping else STAND_S)
        if gone or not free or now < max(self.lost + LOST_S, self.wait) or any(not b.off and not b.met and b.lo < near for b in d.open):
            return "", "unlocked"
        self.tried, self.wait = not stepping, now + (STEP_WAIT_S if stepping else LOCK_S)
        return self._press("step forward" if stepping else "lock", "unlocked", now)
