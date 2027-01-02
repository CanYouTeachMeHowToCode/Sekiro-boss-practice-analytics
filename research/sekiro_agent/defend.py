"""Which press answers the boss's next blow, and when (A3, A4): the guard for his ordinary blows and arrows, a step for his thrusts and out of
what no guard stops, a step forward past what leaves him open behind it, a jump for his sweeps, a step back out of the middle of his long combo
and away from his grab, a combat art for his lightning. What each boss does is in foes.py. No key code here.

One sample in, at most one press out: Defender.step(). Times are seconds on the session's clock.

What makes the timing arithmetic:
  - his animations run with the wall clock, through contacts too (within 3 ms over a seven-blow combo), so once an attack has
    begun the moment of each of its blows is known (Foe.met);
  - his arrows fly at one speed, so the distance tells when each arrives (Foe.speed);
  - when Wolf can raise his guard, step or jump is written in his own animations (wolf_guard.csv, from guard_table.py);
  - so is how long a raised guard deflects perfectly (wolf_presses.csv), and that pressing again while the last raise is still
    playing shortens that (SHORTER);
  - a thrust that meets him in the first part of a step is countered (Mikiri), if the left stick was at rest or pushed forward;
    the Mortal Blade passes him in the first part of any step, and no sweep has met him after a jump (WINDOW).
The answer is planned to begin so that its window holds the whole range in which the blow can arrive, a frame to spare on both
sides. Where that is impossible it is aimed at the middle of the range. One blow gets one press at most: no holding, no second
try.
"""
from collections import Counter
import csv
from dataclasses import dataclass
import math
from pathlib import Path

from . import foes, shadow
from .deflect import FRAME
from .dry_run import distance
from .threats import ThreatTracker
from .wolf_state import GROUND, WolfTracker
from sekiro_analysis.gamelog import fights, responses

LATENCY = 0.028                 # from the call to the guard, the middle of 19-37 ms (30 presses: 20.6-35.3 ms)
LEAD_S = 0.020                  # for a step back S goes down this long before L: the step goes where the game sees him pushed. So do W before L, K before U
HOLD_S = 0.050
FREE_S = HOLD_S + 2 * FRAME     # the game must see the key released before the next press
# What plays along with an attack of his, which goes on: 95xx-97xx, his body's answer to a contact, the 9999 that ends them, and 41500, castle
# Genichiro's stance in phases 1 and 2. That loop of 2 s runs beneath his moves for some seconds at a time and never by itself (12% of 43
# minutes); in 54 recorded attacks it began again before a blow that still came. Isshin has two more of the kind, while he draws his spear.
LAYERS = {41500, 41501, 41502, *(s + n for s in foes.SETS for n in range(9000, 10000))}
SHOWS_S = 0.05                  # Wolf's reaction is seen this long after a contact at most
HALF_SAMPLE = 0.004             # at 120 Hz: press at the sample nearest to the plan
PAUSE_S = 0.03                  # an animation this far behind its clock was paused


def button(answer):
    """The key for an answer: guard, step or jump, or the two of a step back, a step forward or the dance. A dodge and a slip are steps too."""
    return {"dodge": "step", "slip": "step", "through": "step forward", "back": "step back", "held": "guard"}.get(answer, answer)


def _latency(answer):
    return LATENCY + LEAD_S * (answer in ("back", "through", "dance"))


def _spans(text):
    return tuple(tuple(float(x) for x in w.split("-")) for w in text.split())


with open(Path(__file__).with_name("wolf_guard.csv"), encoding="utf-8") as _f:
    _TABLE = {int(r["anim"]): r for r in csv.DictReader(_f)}
# animation -> (where a guard press is taken, the protected stretch or None, the struck stretch or None)
GUARDS = {a: (_spans(r["accept"]), *(next(iter(_spans(r[k])), None) for k in ("layer", "struck")))
          for a, r in _TABLE.items() if r["accept"]}
# animation -> where a step or a jump is taken; none in the air, where a second jump would be a kick, before he lands
MOVES = {a: _spans(r["move"]) for a, r in _TABLE.items()
         if r["move"] and (responses.wolf_class(a) not in ("jump", "jump_kick") or responses.wolf_classes()[a][0].startswith("Land"))}
# animation -> where a swing of his sword is taken
SWINGS = {a: _spans(r["swing"]) for a, r in _TABLE.items() if r["swing"]}
# standing, walking, running, crouching: he can raise it at any time, so these animations carry no window
ON_FOOT = GROUND | {a for a, (_, cls, _) in responses.wolf_classes().items()
                    if cls == "movement" and a not in GUARDS and a % 10_000_000 < 10_000}
FRESH = responses.PRESSES[50203000]                     # 0-0.2 s
PROTECTED = responses.PRESSES[responses.REPRESS]        # 0-0.3 s: 299060, pressed in the first 0.3 s of a deflect
STRUCK = responses.PRESSES[50206200]                    # 0.5-0.7 s: the guard raised while reeling from a hit
RAISES = {50203000: 0, 50203002: 0, 50203005: 1, 50203006: 2, 50203007: 3}
SHORTER = {0: (0, .1), 1: (0, .0667), 2: None, 3: None}     # the next raise's window if the last one, of this level, still plays
AGAIN_S, FULL_S = 0.217, 0.335                          # it can be pressed from there; no raise after 0.316 s was shortened
LAYER_S = 1.0           # 299060 protects for 0.3 s but plays on this long, unless a new raise ends it, and cannot begin anew before
# When the fourth of the seven met him, the fifth and the sixth come too close behind it to have a protection each. One has to serve for both,
# and only one beginning lets it. A protection or a raise does not count yet in the frame it begins (34 of 37 blows then were not deflected),
# but from the next on, up to 1 frame past its window for certain and 2 mostly: the 20th frame. So it begins a frame before the fifth arrives.
# That one came 1 frame after its window opened from up to 1.7 m away, or at once, and 3 frames after it from 2 m on (4 from 2.8 m). The sixth
# follows it by 17 to 19 frames, and at 19 one of the two is lost. The fifth of the seven in two parts may open too late for a protection to
# be taken at all, which ends with the 17th frame of the deflect: hence ROOM_S.
NEAR_M, ROOM_S = 1.85, 16 * FRAME
# The owner's way through the seven: the first two deflected, a step back out of the third and the fourth, and the last three deflected. The
# third and the fourth missed all 46 of their steps back that began 2 to 7 frames before the third's window, and 16 of the 29 begun 8 to
# 10 frames before it. Such a step is taken from the 18th frame of the second's deflect, and is due 22 to 26 after it. From 3.1 m on the
# fourth falls short by itself (it met Wolf from 2.93 m at most), and the third is deflected as well. A wall behind Wolf can stop the step: in the
# castle one took him 2 m instead of 3, and the fourth met him (2026-12-31). A guard is taken 0.4 s after a step begins, just in time for it.
BACK_M = 3.1
OVERLAYS = {50130000, 50120000, 50142000}               # an arrow deflected or guarded, his jump attack deflected: played over
#                                                         whatever he does, which goes on underneath
MET = {"deflect": "deflect", "guard": "guard", "hit": "hit", "posture_break": "hit", "death": "hit", "grabbed": "hit",
       "mikiri": "mikiri"}
# How long after its beginning a step counters a thrust, and a jump is over a sweep. The two steps that can counter carry an effect of
# their own for 0.4 s (100254 with 100366), and Mikiri showed .067-.317 s after 149 of them. All 83 jumps, begun .067-.58 s before a
# sweep's window, were in time; .35 s is the longest without the kick that can follow in the air. A step is invincible from its second
# frame on, for .3 s with the left stick at rest or forward, for .2 s to the other sides (TAE event 954). 56 recorded steps were so for
# all the time the Mortal Blade was out, and none of them cost HP. A dodge counts on .2 s, so that the stick may point anywhere; a slip, out of
# windows longer than that, needs the .3 s. So does a step forward ("through"), for which W goes down as well.
# The Sakura Dance takes nothing from lightning from its first frame on, for 1.5 s, and its third turn, 1.35 s after it began, sends back what it
# caught. The recorded ones began up to .25 s before a window of his lightning opened: counting on .5 s plans them .14 to .21 s before it. Wolf is
# down again and free 2.5 s after it began. It strikes him too: his next blow came 3.75 s after that window at the earliest, 1.95 s without a dance.
# The first of its turns meets him TURN_S after the dance began at the soonest (33 recorded ones). If he is still in the air then, he drops out of his
# leap and is on his feet at once, in time to parry the third: of the 11 dances against Isshin's sweep two met him up to 2.00 s after it began, and that
# was so in both; from 2.02 s on never. Parried, the lightning does not throw him down. Once his next blow came just as Wolf landed: 146 HP (2027-01-01).
# So the dance waits for his landing (Foe.lands), which leaves it .03 s and more before the lightning. Our keys took it up .024 to .041 s after K.
TURN_S = .45
WINDOW = {"step": (.05, .35), "dodge": (FRAME, .2), "slip": (FRAME, .3), "jump": (.067, .5), "back": (FRAME, 8 * FRAME), "dance": (FRAME, .5),
          "through": (FRAME, .3)}
# Thrown down, or off his feet. A step gets Wolf up, and nothing touches him for .6 s: of 166 such steps one was met in its first frame and one in
# its 38th. One of them counters no thrust, but takes him through it.
DOWNED = {a for a in MOVES if a // 100 in (1003, 1004, 1007, 1027)}
UP = (FRAME, .6)
# A protection asked for in a deflect has the game raise the guard by itself when it ends, .300 or .317 s after that deflect began, and that guard
# deflects like any other. It stopped the third of castle Genichiro's four quick arrows in all 28 recorded volleys, 10 to 14 frames after it went
# up, and in one of two live ones: the other arrow, shot from 5.5 m, came 13 frames after it, was only guarded and cost 48 HP (2027-01-01). All 2,680
# recorded contacts up to 12 frames after a raise were deflected, 13 frames after it 22 in 24, then 1 in 7. A blow that is to be "held" gets no press
# if the middle of when it can arrive is no later than this after such a guard; some come a frame after that. That was so in 15 of the 33 volleys, and
# the arrow came in the 13th frame in two of those, in ten of the others. K again would take the guard away for a frame just then: 48 HP, twice.
HELD_S = FRESH[1] - FRAME / 2


@dataclass(frozen=True)
class Way:
    """A guard that begins at r, first <= r <= last, deflects perfectly from r + opens to r + closes; so with a step or a jump."""
    name: str
    first: float
    last: float
    opens: float
    closes: float


def _closing(spans):
    """The stretches in which a press is taken, each without its last frame if he cannot act right after it."""
    return [(a, b - FRAME) for a, b in spans[:-1]] + list(spans[-1:])


def ways(anim, start, raised, shut=-math.inf):
    """Every way to have the guard up from Wolf's animation `anim`, begun at `start`. raised: (when, level) of his last guard
    raise, or None. shut: until when his last protection (299060) plays on, which no press renews."""
    if anim in ON_FOOT:
        return [Way("raise", -math.inf, math.inf, *FRESH)]
    if anim in RAISES and raised:
        since, level = raised
        short = SHORTER[level]
        return ([Way("shortened", since + AGAIN_S, since + FULL_S, *short)] if short else []) + \
            [Way("raise", since + FULL_S, math.inf, *FRESH)]
    if anim not in GUARDS:
        return []
    accept, protected, struck = GUARDS[anim]
    out = []
    for a, b in _closing(accept):
        for name, stretch, window in (("protected", protected, PROTECTED), ("struck", struck, STRUCK)):
            if stretch and a <= stretch[0] < b:
                if stretch[0] > a:
                    out.append(Way("raise", start + a + FRAME, start + stretch[0], *FRESH))
                first, last = start + stretch[0] + FRAME, start + stretch[1] - FRAME
                if name == "protected" and shut > first:
                    first = shut + FRAME
                if first < last:
                    out.append(Way(name, first, last, *window))
                a = stretch[1]
        if a < b:
            out.append(Way("raise", start + a + FRAME, start + b, *FRESH))
    return out + [Way("raise", start + accept[-1][1], math.inf, *FRESH)]


def moves(answer, anim, start):
    """Every way to begin a step or a jump from Wolf's animation `anim`, begun at `start`."""
    if anim in ON_FOOT:
        return [Way(answer, -math.inf, math.inf, *WINDOW[answer])]
    spans, window = _closing(MOVES.get(anim, ())), UP if anim in DOWNED and answer in ("step", "dodge", "slip", "through") else WINDOW[answer]
    return [Way(answer, start + a + FRAME, start + b, *window) for a, b in spans] + [Way(answer, start + b, math.inf, *window) for _, b in spans[-1:]]


def choose(options, lo, hi, earliest):
    """(when the answer should begin, the way) for a blow that arrives between lo and hi, or None. earliest: the soonest it
    can begin if the key goes down now."""
    best = None
    for w in options:
        first, last = max(w.first, hi + FRAME - w.closes), min(w.last, lo - FRAME - w.opens)
        aim = max(min((first + last) / 2, w.last - 2 * HALF_SAMPLE), w.first)       # never left to the last sample
        begins = max(aim, earliest)
        covered = min(hi, begins + w.closes) - max(lo, begins + w.opens)
        if begins > w.last or covered <= 0:
            continue
        score = (covered / (hi - lo), last - first)
        if best is None or score > best[0]:
            best = score, aim, w
    return best and best[1:]


@dataclass
class Blow:
    key: tuple                      # fight, entity, play, animation, blow
    opens: float                    # its window
    lo: float                       # when it can arrive
    hi: float
    off: bool = False               # broken off before its window
    pressed: float | None = None
    way: str = ""
    met: str | None = None          # what Wolf's body showed: deflect, guard, hit, mikiri
    why: str = ""                   # what kept the program from pressing, at the last sample that asked
    wolf: int | None = None         # Wolf's animation then
    late: str = ""                  # Wolf's state at the press, if the answer could no longer begin before the blow can arrive
    answer: str = "guard"           # or step (into a thrust), dodge, slip and through (steps too, the last one forward), jump, back (a step back),
    #                                 dance (a combat art), held (nothing: the guard the game raises by itself)


class Defender:
    def __init__(self, dances=lambda: False):
        self.dances = dances        # whether Wolf has the Sakura Dance equipped, asked at each lightning of his
        self.foe = foes.FOES[0]     # the body that is there, or was last
        self.trackers = {f: ThreatTracker({f.entity: f.character}, f.character, {}, (), 0.1, fights.GONE) for f in foes.BODIES.values()}
        self.wolf = WolfTracker(OVERLAYS)
        self.stats = Counter()
        self.samples = 0
        self.last = self.pressed = self.raised = None
        self.far = 5.0              # the last distance read
        self.shut = -math.inf       # until when his last protection plays on
        self.clocks = {}            # "wolf" or one of his plays -> [animation, start, elapsed]
        self.his = 0, 0.0           # what he is doing beneath the contact layers, and since when
        self.seen = None            # the last sample as _blocked() wants it, for attack.py
        self.blows = {}             # every blow announced so far
        self.open = []              # those that may still arrive

    def step(self, rows, age=lambda: 0.0):
        """(the blow to press for at once, or None; the sample's age in ms when it was decided)"""
        t = float(rows[0]["t_perf"])
        frame = shadow.frame_of(self.samples, t, rows, self.stats)
        self.foe = foes.present(rows) or self.foe
        tracker = self.trackers[self.foe]
        before = [tracker.stats[k] for k in shadow.STATE_STATS]
        tracker.step(frame.sample)
        steady = self.last is not None and 0 < t - self.last <= shadow.MAX_INTERVAL_S \
            and before == [tracker.stats[k] for k in shadow.STATE_STATS]
        self.samples, self.last = self.samples + 1, t
        wolf, far = self.wolf.step(rows), distance(rows, self.foe.entity)
        self.far = self.far if far is None else far
        self._follow(t, wolf)
        self.his = self._expect(t, self.foe)
        for helper in self.foe.helpers:
            self.trackers[helper].step(frame.sample)
            self._expect(t, helper)
        blow = min((b for b in self.open if not b.off and not b.met and t < b.hi), key=lambda b: b.lo, default=None)
        ms = round(age(), 3)
        self.seen = frame, rows, wolf, steady, ms, far
        if blow is None or blow.pressed is not None:
            return None, ms
        body = foes.BODIES[blow.key[1]]
        blow.why, blow.wolf = self._blocked(*self.seen, body.reach(*blow.key[3:])), wolf.anim
        if blow.why not in ("", "unlocked"):            # without a lock-on he is answered all the same: a guard stops what comes from behind, too
            return None, ms
        now = t + ms / 1000
        free = max(now, self.pressed + FREE_S if self.pressed is not None else now)
        answer = blow.answer
        if answer == "held":
            blow.way = "held" if self._held(blow) else ""
            if blow.way:
                return None, ms
        plan = None if answer == "held" else self._plan(blow, answer, wolf.anim, free)
        if plan is None and (answer in ("held", "dance") or blow.key[3:] in body.back | body.guarded):
            answer = {"held": "slip", "dance": "slip"}.get(answer, "guard")             # no time for it now: the other one, as soon as that is due
            plan = self._plan(blow, answer, wolf.anim, free)
        if plan is None:
            blow.why = wolf.state
            return None, ms
        begins, way = plan
        latency = _latency(answer)
        if free > now or begins > now + latency + HALF_SAMPLE:
            return None, ms
        for b in self.open:
            if b.key == (*blow.key[:4], blow.key[4] + 1):
                if answer == "back" and blow.key[3:] in body.back:              # the same step takes him out of the next one. If a wall stops
                    b.way = way.name                                            # it, that one can reach him, and a guard is raised
                elif blow.answer == "held":                                     # he has just stepped: no second step so soon
                    b.answer = "guard"
        blow.pressed, blow.way, blow.answer, self.pressed = now, way.name, answer, now
        blow.late = wolf.state if now + latency + way.opens > blow.lo else ""
        return blow, ms

    def _held(self, blow):
        """Whether the guard that is up, or that the game will raise by itself, still deflects when this blow arrives."""
        anim, began, _ = self.clocks["wolf"]
        protected = anim in GUARDS and GUARDS[anim][1]
        if protected and began <= self.shut - LAYER_S:
            began += protected[1]
        elif anim not in (50203000, 50203002):
            return False
        return began + 2 * FRAME <= blow.lo and (blow.lo + blow.hi) / 2 <= began + HELD_S

    def _plan(self, blow, answer, anim, free):
        """(when this answer to the blow should begin, the way) from what Wolf is doing now, or None. free: when a key can go down."""
        earliest, began, foe, which = free + _latency(answer), self.clocks["wolf"][1], foes.BODIES[blow.key[1]], blow.key[3:]
        if answer == "dance":                   # it comes out of a raise of the guard, LEAD_S later; one that comes late is worth less than a step
            soonest = blow.opens + foe.lands.get(which, -math.inf) + FRAME - TURN_S
            fresh = [Way("dance", max(w.first + LEAD_S, soonest), w.last + LEAD_S, *WINDOW["dance"])
                     for w in ways(anim, began, self.raised, self.shut) if w.name == "raise"]
            plan = choose(fresh, blow.lo, blow.hi, earliest)
            return plan if plan and max(plan[0], earliest) + plan[1].opens <= blow.lo else None
        if answer != "guard":
            lo, hi = (blow.opens, blow.opens + HALF_SAMPLE) if which in foe.back else (blow.lo, blow.hi)        # those are timed by the window alone
            plan = choose(moves(answer, anim, began), lo, hi, earliest)
            return None if plan and which in foe.guarded and max(plan[0], earliest) + plan[1].opens > lo else plan      # a guard rather than a late step
        options = ways(anim, began, self.raised, self.shut)
        if which in foe.fifth and options and options[0].name == "protected" and earliest < options[0].last + FRAME:
            begins = min(blow.opens + 2 * FRAME * (self.far > NEAR_M), began + ROOM_S)
            return begins - FRAME + LATENCY, options[0]                         # the key goes down a frame before
        return choose(options, blow.lo, blow.hi, earliest)

    def _time(self, who, anim, elapsed, t):
        """When this animation began, by the earliest sample that showed it this far: a sample is up to a frame late."""
        c = self.clocks.get(who)
        if c is None or c[0] != anim or elapsed < c[2]:
            self.clocks[who] = c = [anim, t - elapsed, elapsed]
        elif elapsed > c[2]:
            c[1:] = min(c[1], t - elapsed) if t - elapsed < c[1] + PAUSE_S else t - elapsed, elapsed
        return c[1]

    def _follow(self, t, wolf):
        """Wolf's own clock, his last guard raise and protection, and what a blow did to him."""
        if wolf.anim is not None:
            self._time("wolf", wolf.anim, wolf.elapsed, self.wolf.base_seen)
        for a in wolf.starts:
            if a in RAISES:
                self.raised, self.shut = (t, RAISES[a]), -math.inf
            elif a == responses.REPRESS:
                self.shut = t + LAYER_S
            met = MET.get(responses.wolf_class(a))
            blow = next((b for b in self.open if not b.off and not b.met and b.lo - HALF_SAMPLE <= t <= b.hi + SHOWS_S), None)
            if met and blow:
                blow.met = met

    def _expect(self, t, foe):
        """The blows of the attack this body of his is in. One whose window has opened stays, whatever he does next. Returns what he is doing, and
        since when."""
        acting = [p for p in self.trackers[foe].plays() if p[3] not in LAYERS]
        *play, anim, elapsed = max(acting, key=lambda p: p[2], default=(0, foe.entity, 0, 0, 0.0))
        play = tuple(play)
        start = self._time(play, anim, elapsed, t)
        for hit, window in foe.blows.get(anim, ()):
            key, (lo, hi) = (*play, anim, hit), foe.contact(anim, hit, self.far)
            if key not in self.blows and start + window > t:
                answer = foe.answers(anim, hit)
                self.blows[key] = Blow(key, 0.0, 0.0, 0.0, answer="slip" if answer == "dance" and not self.dances() else answer)
                self.open.append(self.blows[key])
            if key in self.blows and ((anim, hit) not in foe.speed or start + window > t):      # a shot on its way keeps its distance
                b = self.blows[key]
                b.opens, b.lo, b.hi = start + window, start + window + lo, start + window + hi
                if (anim, hit) in foe.back and b.pressed is None:
                    b.answer = "back" if self.far < BACK_M else "guard"
        for b in self.open:
            if b.key[1] == foe.entity and (b.key[:3] == play or t < b.opens):
                b.off = b.key[:3] != play
        self.open = [b for b in self.open if t <= b.hi + SHOWS_S]
        return anim, start

    def _blocked(self, frame, rows, wolf, steady, ms, far, reach):
        """What forbids a press now, or "". Every sample is judged anew. "unlocked" is said only where nothing else does: then the
        lock-on key may go down (attack.py)."""
        actors = [r for r in rows if r.get("who") == "wolf" or r.get("entity") == str(self.foe.entity)]
        return ("focus" if frame.fg is not True else "gap" if not steady else "late" if not 0 <= ms <= shadow.MAX_AGE_S * 1000
                else "dead" if not all(r.get("hp", "").isdecimal() and int(r["hp"]) > 0 for r in actors)
                else wolf.issue or ("unknown_distance" if far is None else "far" if far > reach
                                    else "unlocked" if frame.locked.get(self.foe.entity) is not True else ""))
