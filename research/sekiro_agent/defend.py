"""Which press answers the Way of Tomoe's next blow, and when (A3, A4): the guard for his ordinary blows and arrows, a step for
his thrusts and out of his Mortal Blade, a jump for his sweeps, a step back out of the middle of the seven and away from the grab.
No key code here.

One sample in, at most one press out: Defender.step(). Times are seconds on the session's clock.

What makes the timing arithmetic:
  - his animations run with the wall clock, through contacts too (within 3 ms over a seven-blow combo), so once an attack has
    begun the moment of each of its blows is known (CONTACT);
  - his arrows fly at one speed, so the distance tells when each arrives (ARROW);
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

from . import replay, shadow
from .deflect import FRAME
from .dry_run import ENTITY, distance
from .wolf_state import GROUND, WolfTracker
from sekiro_analysis.gamelog import attribution, responses

LATENCY = 0.028                 # from the call to the guard, the middle of 19-37 ms (30 presses: 20.6-35.3 ms)
LEAD_S = 0.020                  # for a step back S goes down this long before L: the step goes where the game sees him pushed
HOLD_S = 0.050
FREE_S = HOLD_S + 2 * FRAME     # the game must see the key released before the next press
REACH_M = 4.5                   # in the owner's fights no blow met Wolf from farther than 3.98 m, 0.15 s before it
# Once the third of the seven had met Wolf, the fourth met him 14 times in 14 from 2.81 m at most, 0.11 s before its window, and once in
# 10 from 2.94 m on.
REACH = {(3092, 4): 2.95, (3028, 4): 2.95, (3040, 4): 2.95}
LAYERS = range(9000, 10000)     # 95xx-97xx and the 9999 that ends them: his body's answer to a contact, over an attack that goes on
SHOWS_S = 0.05                  # Wolf's reaction is seen this long after a contact at most
HALF_SAMPLE = 0.004             # at 120 Hz: press at the sample nearest to the plan
PAUSE_S = 0.03                  # an animation this far behind its clock was paused

# When a blow meets Wolf after its window opens, from the 253 ordinary blows that met him in ten recorded fights. Wolf's
# reaction shows 0-34 ms after the contact, so the range runs from the earliest reaction less 34 ms to the latest one; with
# fewer than five examples it is 15 ms wider on both sides. All 45 blows of the first two live runs came within these ranges.
CONTACT = {
    (3000, 1): (.074, .149), (3001, 1): (.010, .074), (3003, 1): (.033, .126), (3004, 1): (.000, .068), (3004, 2): (.007, .086),
    (3005, 1): (.000, .101), (3015, 1): (.166, .233), (3016, 1): (.000, .075), (3019, 1): (.000, .082), (3029, 1): (.000, .048),
    (3029, 2): (.026, .100), (3030, 1): (.000, .067), (3032, 1): (.001, .065), (3045, 1): (.000, .051), (3050, 1): (.059, .150),
    (3063, 1): (.033, .084), (3063, 2): (.000, .067), (3068, 1): (.015, .100), (3068, 2): (.000, .085), (3076, 1): (.117, .181),
    (3092, 1): (.000, .076), (3092, 2): (.000, .084), (3092, 3): (.018, .116), (3092, 4): (.000, .075), (3092, 5): (.000, .102),
    (3092, 6): (.000, .084), (3092, 7): (.033, .135)}
# never met so far, but the same move with the same spacing: read as (animation, blows before)
LIKE = {3028: (3092, 0), 3040: (3092, 0), 3041: (3092, 4), 3055: (3050, 0)}
UNSEEN = (.000, .100)
# His arrows fly at 60 m/s for 40 m (Bullet 71100500: 80 at first, but held to 60 at most). When one meets Wolf, beside distance /
# speed: 77 arrows from 1 to 8.7 m away, whose reactions came .009-.050 s after that.
ARROW_MPS, ARROW_M, ARROW = 60, 40, (-.025, .050)
# His thrusts, by the same rule, from the 92 that met Wolf; the leaping one and 3080 come later from farther off. For a sweep all the
# time its window is open.
CONTACT |= {(3008, 1): (.000, .150), (3025, 1): (.000, .066), (3062, 1): (.000, .100), (3080, 1): (.000, .183),
            (3007, 1): (.000, .167), (3067, 1): (.000, .167)}
# So with the Mortal Blade, where the sword itself has to meet him: 13 of 95 did, all in that time.
CONTACT |= {(3085, 1): (.000, .067), (3086, 1): (.000, .100), (3087, 1): (.000, .067)}
# He rushes in: a thrust met Wolf who had stood 6.9 m away 0.2 s before it, the Mortal Blade 5.9 m. The sweeps came from 4.4 m at most. A
# step or a jump nobody needed costs nothing: his next blow comes 1.25 s after a sweep at the earliest, 1.9 s after the Mortal Blade.
AFAR = {"step": 10.0, "dodge": 10.0, "jump": 6.0, "back": 8.0}


def contact(anim, blow, far=0.0):
    """(earliest, latest) in seconds after the blow's window opens, or after an arrow leaves the bow, `far` metres away."""
    if anim in ARROWS:
        return tuple(max(0.0, far / ARROW_MPS + x) for x in ARROW)
    other, before = LIKE.get(anim, (anim, 0))
    return CONTACT.get((other, blow + before), UNSEEN)


with open(attribution.TABLES / "genichiro_tomoe_actions.csv", encoding="utf-8") as _f:
    ACTIONS = {(r["character"], int(r["anim"])): r for r in csv.DictReader(_f)}         # the owner's approved table
_MAGIC = {(c, a) for _, c, a in responses.non_physical()}
# his ordinary melee attacks, physical only: animation -> ((blow, when its window opens), ...)
ORDINARY = {k[1]: v for k, v in replay.melee_table()[0].items() if k in ACTIONS and ACTIONS[k]["kind"] == "普通" and k not in _MAGIC}


def _blows(wanted):
    return {k[1]: tuple((n, start) for n, (_, start, _) in enumerate(responses.hit_windows(rows), 1))
            for k, rows in attribution.tables(replay.BOSS).windows.items() if k in ACTIONS and wanted(ACTIONS[k])}


# his plain arrows: animation -> ((shot, when it leaves the bow), ...)
ARROWS = _blows(lambda r: r["kind"] == "飞行物")
# what a guard is no answer to, and what is one: his perilous attacks except the grab, and the Mortal Blade, which costs HP even
# when deflected
ANSWERS = {"perilous-thrust": "step", "deaths-thrust": "step", "perilous-sweep": "jump", "mortal-blade": "dodge", "perilous-grab": "back"}
PERILOUS = _blows(lambda r: r["move_slug"] in ANSWERS and r["kind"] != "投技")       # 投技: the throw itself, once he has caught him
# The grab reaches for Wolf from .83 to 2.47 s, and he runs after him all the time. Of the six recorded ones two steps back, .77-.88 and
# 1.60-1.73 s after its beginning, got Wolf away both times.
PERILOUS[3009] = ((1, .833), (2, 1.667))
CONTACT |= {(3009, 1): (.000, .150), (3009, 2): (.000, .150)}
ANSWER = {k[1]: ANSWERS[r["move_slug"]] for k, r in ACTIONS.items() if k[1] in PERILOUS}
BLOWS = ORDINARY | ARROWS | PERILOUS


def button(answer):
    """The key for an answer: guard, step or jump, or the two of a step back. A dodge is a step too."""
    return {"dodge": "step", "back": "step back"}.get(answer, answer)


def _latency(answer):
    return LATENCY + LEAD_S * (answer == "back")


def _spans(text):
    return tuple(tuple(float(x) for x in w.split("-")) for w in text.split())


with open(Path(__file__).with_name("wolf_guard.csv"), encoding="utf-8") as _f:
    _TABLE = {int(r["anim"]): r for r in csv.DictReader(_f)}
# animation -> (where a guard press is taken, the protected stretch or None, the struck stretch or None)
GUARDS = {a: (_spans(r["accept"]), *(next(iter(_spans(r[k])), None) for k in ("layer", "struck")))
          for a, r in _TABLE.items() if r["accept"]}
# animation -> where a step or a jump is taken; none in the air, where a second jump would be a kick
MOVES = {a: _spans(r["move"]) for a, r in _TABLE.items() if r["move"] and responses.wolf_class(a) not in ("jump", "jump_kick")}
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
FIFTH, NEAR_M, ROOM_S = {(3092, 5), (3028, 5), (3041, 1)}, 1.85, 16 * FRAME
# The owner's way through the seven: the first two deflected, a step back out of the third and the fourth, and the last three deflected. The
# third and the fourth missed all 46 of their steps back that began 2 to 7 frames before the third's window, and 16 of the 29 begun 8 to
# 10 frames before it. Such a step is taken from the 18th frame of the second's deflect, and is due 22 to 26 after it. From 3.1 m on the
# fourth falls short by itself (it met Wolf from 2.93 m at most), and the third is deflected as well.
BACK, BACK_M = {(3092, 3), (3028, 3), (3040, 3)}, 3.1
OVERLAYS = {50130000, 50120000, 50142000}               # an arrow deflected or guarded, his jump attack deflected: played over
#                                                         whatever he does, which goes on underneath
MET = {"deflect": "deflect", "guard": "guard", "hit": "hit", "posture_break": "hit", "death": "hit", "grabbed": "hit",
       "mikiri": "mikiri"}
# How long after its beginning a step counters a thrust, and a jump is over a sweep. The two steps that can counter carry an effect of
# their own for 0.4 s (100254 with 100366), and Mikiri showed .067-.317 s after 149 of them. All 83 jumps, begun .067-.58 s before a
# sweep's window, were in time; .35 s is the longest without the kick that can follow in the air. A step is invincible from its second
# frame on, for .3 s with the left stick at rest or forward, for .2 s to the other sides (TAE event 954). 56 recorded steps were so for
# all the time the Mortal Blade was out, and none of them cost HP.
WINDOW = {"step": (.05, .35), "dodge": (FRAME, .2), "jump": (.067, .5), "back": (FRAME, 8 * FRAME)}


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
    spans = _closing(MOVES.get(anim, ()))
    return [Way(answer, start + a + FRAME, start + b, *WINDOW[answer]) for a, b in spans] + \
        [Way(answer, start + b, math.inf, *WINDOW[answer]) for _, b in spans[-1:]]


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
    answer: str = "guard"           # or step (into a thrust), dodge (a step too), jump, back (a step back)


class Defender:
    def __init__(self, reach=REACH_M):
        self.reach = reach
        self.tracker = replay.make_tracker(100.0)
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
        before = [self.tracker.stats[k] for k in shadow.STATE_STATS]
        self.tracker.step(frame.sample)
        steady = self.last is not None and 0 < t - self.last <= shadow.MAX_INTERVAL_S \
            and before == [self.tracker.stats[k] for k in shadow.STATE_STATS]
        self.samples, self.last = self.samples + 1, t
        wolf, far = self.wolf.step(rows), distance(rows)
        self.far = self.far if far is None else far
        self._follow(t, wolf)
        self._expect(t)
        blow = min((b for b in self.open if not b.off and not b.met and t < b.hi), key=lambda b: b.lo, default=None)
        ms = round(age(), 3)
        self.seen = frame, rows, wolf, steady, ms, far
        if blow is None or blow.pressed is not None:
            return None, ms
        reach = ARROW_M if blow.key[3] in ARROWS else AFAR.get(blow.answer) or REACH.get(blow.key[3:], self.reach)
        blow.why, blow.wolf = self._blocked(*self.seen, reach), wolf.anim
        if blow.why:
            return None, ms
        now = t + ms / 1000
        free = max(now, self.pressed + FREE_S if self.pressed is not None else now)
        plan = self._plan(blow, wolf.anim, free)
        if plan is None and blow.key[3:] in BACK and blow.answer == "back":     # too late to step out of it
            blow.answer = "guard"
            plan = self._plan(blow, wolf.anim, free)
        if plan is None:
            blow.why = wolf.state
            return None, ms
        begins, way = plan
        latency = _latency(blow.answer)
        if free > now or begins > now + latency + HALF_SAMPLE:
            return None, ms
        blow.pressed, blow.way, self.pressed = now, way.name, now
        blow.late = wolf.state if now + latency + way.opens > blow.lo else ""
        for b in self.open if blow.key[3:] in BACK and blow.answer == "back" else ():       # the same step takes him out of the next one
            if b.key == (*blow.key[:4], blow.key[4] + 1):
                b.pressed, b.way, b.answer = now, way.name, "back"
        return blow, ms

    def _plan(self, blow, anim, free):
        """(when the answer to this blow should begin, the way) from what Wolf is doing now, or None. free: when a key can go down."""
        earliest, began = free + _latency(blow.answer), self.clocks["wolf"][1]
        if blow.answer != "guard":
            hi = blow.opens + HALF_SAMPLE if blow.key[3:] in BACK else blow.hi      # their steps are timed by the window alone
            return choose(moves(blow.answer, anim, began), blow.opens if blow.key[3:] in BACK else blow.lo, hi, earliest)
        options = ways(anim, began, self.raised, self.shut)
        if blow.key[3:] in FIFTH and options and options[0].name == "protected" and earliest < options[0].last + FRAME:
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

    def _expect(self, t):
        """The blows of the attack he is in. One whose window has opened stays, whatever he does next."""
        acting = [p for p in self.tracker.plays() if p[3] not in LAYERS]
        *play, anim, elapsed = max(acting, key=lambda p: p[2], default=(0, 0, 0, 0, 0.0))
        play = tuple(play)
        start = self._time(play, anim, elapsed, t)
        self.his = anim, start
        if anim in BLOWS:
            for hit, window in BLOWS[anim]:
                key, (lo, hi) = (*play, anim, hit), contact(anim, hit, self.far)
                if key not in self.blows and start + window > t:
                    self.blows[key] = Blow(key, 0.0, 0.0, 0.0, answer=ANSWER.get(anim, "guard"))
                    self.open.append(self.blows[key])
                if key in self.blows and (anim not in ARROWS or start + window > t):    # an arrow on its way keeps its distance
                    b = self.blows[key]
                    b.opens, b.lo, b.hi = start + window, start + window + lo, start + window + hi
                    if (anim, hit) in BACK and b.pressed is None:
                        b.answer = "back" if self.far < BACK_M else "guard"
        for b in self.open:
            if b.key[:3] == play or t < b.opens:
                b.off = b.key[:3] != play
        self.open = [b for b in self.open if t <= b.hi + SHOWS_S]

    @staticmethod
    def _blocked(frame, rows, wolf, steady, ms, far, reach):
        """What forbids a press now, or "". Every sample is judged anew. "unlocked" is said only where nothing else does: then the
        lock-on key may go down (attack.py)."""
        actors = [r for r in rows if r.get("who") == "wolf" or r.get("entity") == str(ENTITY)]
        return ("focus" if frame.fg is not True else "gap" if not steady else "late" if not 0 <= ms <= shadow.MAX_AGE_S * 1000
                else "dead" if not all(r.get("hp", "").isdecimal() and int(r["hp"]) > 0 for r in actors)
                else wolf.issue or ("unknown_distance" if far is None else "far" if far > reach
                                    else "unlocked" if frame.locked.get(ENTITY) is not True else ""))
