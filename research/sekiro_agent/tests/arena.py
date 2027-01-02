"""A simulated fight for the A3 to A5 tests: his attacks run as scripted, and Wolf answers the keys the way the game does.

Wolf follows the game's own tables (wolf_guard.csv, wolf_presses.csv) frame by frame, 60 a second: whether a press is taken,
which raise it plays, how long that deflects, what a blow then does to him, and when he can act again. A step counters a thrust
while it carries its own effect, the Mortal Blade passes him while the step is invincible, and a jump is over a sweep as soon as any
jump in the recordings was. A second jump in the air is a kick, which throws him up again if it lands. The guard with the attack is the Sakura
Dance, which lightning cannot hurt. Some blows throw him down, and then only a step gets him up soon. Owl's bird strikes beside him, and when he
vanishes the lock-on is gone. Nothing here comes from defend.py's plans. The log is sampled at 120 Hz like a live one. No game, no window, no key."""
import random
from types import SimpleNamespace

import test_synthetic as syn
from research.sekiro_agent import attack, defend, foes, shadow
from sekiro_analysis.gamelog import responses

F, IDLE, LOWER, AUTO, LAYER, STRUCK = syn.F, 0, 50203010, 50203002, responses.REPRESS, 50206200
SMALL, MIDDLE, LARGE, RECOIL = 50130101, 50130201, 50130301, 50139910
OVER, OVER_BLOCK = 50130000, 50120000       # a quick arrow: played over whatever Wolf does, which goes on
# What a deflect of his blows gives Wolf in the recordings where it is not a small one, for the animation or one blow of it. An arrow: a middle one.
DEFLECTS = {3005: MIDDLE, 3016: MIDDLE, 3019: MIDDLE, 3015: MIDDLE, 3037: MIDDLE, 3030: LARGE, 3045: LARGE, 3032: RECOIL, (3092, 7): RECOIL,
            (3028, 7): RECOIL, (3041, 3): RECOIL, 3023: 50130700, (3044, 1): SMALL, (3044, 2): OVER, (3044, 3): OVER}
# The same for Isshin, whose numbers mean other attacks. His full moon and his heavy shot hold Wolf for a second, his overhead cut for 1.3 s.
SPEAR = foes.SETS[1] + 3000
ISSHINS = dict.fromkeys((3002, 3006, 3009, 3041, 3045, 3071, 3072, *(SPEAR + a for a in (2, 21, 22, 24, 65, 90)), (SPEAR + 13, 1), (SPEAR + 20, 3),
                         (SPEAR + 20, 4)), MIDDLE) | dict.fromkeys((SPEAR + a for a in (4, 7, 9, 12, 60, 66)), LARGE) | \
    dict.fromkeys((3044, SPEAR + 19, SPEAR + 31, SPEAR + 32), 50130700) | dict.fromkeys((3011, SPEAR + 27), 50139900) | \
    {(SPEAR + a, n): SMALL if n == 1 else OVER for a in (18, 23) for n in (1, 2, 3)}
# And for Owl: his heavy slash, his kick, the blows that end what he began with others, and what he strikes with out of nowhere.
OWLS = dict.fromkeys(foes.OWL.arrows, SMALL) | {3003: LARGE, 3028: MIDDLE, 3017: 50130700, (3018, 2): 50130700} | dict.fromkeys((3035, 3036, 3038), 50139930)
BLOCK, HIT = 50120101, 100202
# The second strike of the Dragon Flash throws Wolf down. Left alone he lies there, and then gets up: how long each lasts, and what follows.
# The first of his spear draw (100400, which costs no HP) leaves him there too.
THROWN, LIES = {(3045, 3): 100300}, {100300: (2.767, 100310), 100310: (1.1, 100320), 100320: (1.6, IDLE), 100400: (0.433, 100420), 100420: (1.35, 100310)}
STEP_UP = 206110
STEP, FORWARD, BACK, JUMP, AIRBORNE, LANDING, LANDED, MIKIRI = 213300, 213301, 213302, 201001, 201011, 201050, 201040, 228511800
KICK, BOUNCE, FALLEN, ALIGHTED = 213100, 213115, 200020, 201140        # the second jump, off his head, down again after a miss and after a hit
# The Sakura Dance: ready, its three turns, falling, landed; how long each lasts (the last: until he may stand), and for how long lightning does
# nothing to him (SpEffect 141001). What a lightning he catches looks like: played over it.
DANCE, TURNS, SINKS, ALIGHTS = 110316700, 110316710, 110316730, 110316740
DANCES, PROOF, CAUGHT = {DANCE: (0.42, TURNS), TURNS: (1.7, SINKS), SINKS: (0.15, ALIGHTS)}, {DANCE: 0.5, TURNS: 1.1}, 100002
COUNTERS = {213300: 0.4, 213301: 0.4}       # the steps with the effects 100254 and 100366: none to the sides or back
# A step is invincible (TAE event 954) for .3 s with the stick at rest or forward, else for .2 s. In 1,061 recorded steps, what still hit
# him showed in the 1st frame of the step, or from the 20th (14th) on, but for two attacks of other kinds (Owl's firecrackers, 3022).
# Of 166 steps up from the ground, those got one in the 1st frame and one in the 38th.
UNTOUCHED = {213300: 19, 213301: 19, 213302: 13, 213303: 13, 213304: 13, 206110: 37}
# A swing of a tapped key: its first part, the frames it lasts, and its second, in which it strikes; and which one follows what, 50300000 if not
# here. One in `wolf` is of a key held down: its first part goes on.
RUN = 400
SWINGS = {50300000: (13, 50300100), 50300010: (13, 50300110), 50304011: (13, 50304111), 50304012: (13, 50304112), 50305000: (13, 50305100),
          50313000: (25, 50313100), 50313001: (25, 50313101)}
FOLLOWS = {50300100: 50300010, 50300110: 50300020, 50300020: 50300030, 50304111: 50300010, 50304112: 50300010, 50305100: 50300010,
           50130101: 50304011, 50130102: 50304012, 50140000: 50305000, 213300: 50313000, 213301: 50313001, BOUNCE: 50308000, 50308000: 50308010}
STRIKES = {50300100: 14, 50300110: 8, 50300020: 26, 50300030: 20, 50304111: 8, 50304112: 8, 50305100: 8, 50313100: 8, 50313101: 8, 50308000: 10,
           50308010: 10}
# His guard and his deflect of a blow of Wolf's: how soon he can attack after it (the shortest recorded), and what Wolf's sword then does to him
PARRIES = {8400: (0.15, 50140000), 8401: (0.15, 50140000), 8500: (0.25, 50150000), 8501: (0.25, 50150000)}
ISSHIN_PARRIES = {s + a: x for s in foes.SETS for a, x in {8400: (0.11, 50150000), 8401: (0.11, 50150001), 8500: (0.21, 50140001), 8501: (0.21, 50140000)}.items()}
OWL_PARRIES = {8400: (0.20, 50150000), 8401: (0.21, 50150001), 8500: (0.31, 50140001), 8501: (0.30, 50140000)}
LATE_S = 0.030                              # an order this old is not carried out any more (tomoe_3004.py)
OVER_S, UP_S, DOWN_S = 0.067, 0.17, 0.98    # the latest jump over a sweep, his feet off the ground, landing: after a jump began
# A kick lands this long after it began, from up to so far; without that he is down this long after it began; a bounce brings him down later.
LANDS_S, REACHES_M, FALLS_S, FLIES_S = (0.316, 0.7), 3.5, 0.73, 1.15
AWAY_S = 0.75               # a step back takes Wolf out of the third and fourth of the seven for this long: of 46 recorded ones, all
BACKS_M, WALL_M = 2.2, 1.2  # so much farther off he stands by then (109 recorded ones, the median), and the one that a wall stopped
# The recorded passages of 3092 whose fourth blow was deflected and whose fifth and sixth met Wolf: how many frames after its window opened
# each of the seven came (None: it did not reach him). Wolf's reaction begins a frame after a blow, by the clocks of the animations themselves.
SEVEN = [(1, 1, 2, 1, 0, 1, 1), (1, 1, 1, 2, 0, 1, 3), (1, 1, None, 0, 0, 1, 3), (1, 1, 0, 2, 1, 1, 3), (3, None, 4, 3, 3, 2, None),
         (3, 2, 4, 3, 3, 3, 6), (1, 0, 0, 2, 1, 1, 2), (1, 1, 2, 1, 1, 1, 3), (1, 1, 2, 1, 0, 1, 3), (1, 0, 1, 1, 0, 1, 3), (1, 1, 1, 2, 1, 2, 3),
         (3, 3, 5, 4, 3, 4, 6), (3, 2, 4, 3, 3, 3, 5), (2, 2, 4, 3, 3, 3, 5), (4, None, 4, 3, 3, 3, 6), (4, None, 4, 3, 3, 3, 5)]
# His four quick arrows are late or early together: from the first to the third of 28 recorded volleys that changed by .028 s at most.
VOLLEY = foes.CASTLE, 3044
# A lightning of his that the dance caught goes back at him from its third turn on. Then he lies there: what that looks like, and for how long. Not if
# the first turn, so long after it began at the soonest, met him in the air: then he parries the third.
SENT_S, STRUNG, TURN_S = 1.35, (8210, 3.0), 0.466
# A window counted in frames from the raise's beginning to the reaction's: it holds from the 2nd to 1 more than it has frames; the one after
# that did 16 times in 20, the next 1 in 12. Not in the 1st, whatever Wolf's own animation shows: 34 of 37 such blows were not deflected.
TAIL = .8, .08
STANCE, LOOP_S = 41500, 2.0                 # castle Genichiro's standing loop, beneath whatever he does
RAISES = {50203000: 50203005, 50203002: 50203005, 50203005: 50203006, 50203006: 50203007, 50203007: 50203007}
PRESSES = responses.PRESSES


class Arena:
    """foe: which body of his. attacks: [(when, animation)] or [(when, animation, broken off after)]; wolf: [(when, animation)] the player's own moves;
    lag(animation, blow) -> when the blow arrives after its window opens, or None if it does not reach him; slow: added to the
    latency of the key, in s; dist(t): how far apart they stand, which an arrow has to fly; stick: the step his left stick gives,
    213300 at rest; parries: [(8400, 8401, 8500 or 8501, the attack he begins next)], what he does about Wolf's own blows, one after the
    other, unless he is in an attack of his own. met: every contact in order, (when, animation, blow, what came of it, whether only the
    protection stopped it); lock_m: from how near the lock-on key works. locked can be a list of one truth value, which that key turns;
    thunder: whether a lightning sent back throws him down, whatever he has begun meanwhile.
    reels: [an animation or None], what he falls into at each kick, one after the other (None: his sweep goes on); stance: [(from, to)], when his
    standing loop runs beneath, written after his move in each frame as the game does; wall: one behind Wolf stops his steps back, which then take him
    out of the third of the seven only; beside: [(when, animation)] of who strikes beside him."""

    def __init__(self, attacks, wolf=(), lag=None, seed=0, slow=0.0, front=lambda t: True, locked=lambda t: True, dist=None, stick=STEP,
                 parries=(), lock_m=21.4, reels=(), foe=foes.TOMOE, stance=(), wall=False, thunder=False, beside=()):
        self.rng, self.foe = random.Random(seed), foe
        self.fourth = {b for b, m in foe.short.items() if m < foes.REACH_M}        # these mostly fall short: by default they do, and he stands farther off then
        self.away, self.backs = {(a, n) for a, _ in foe.back for n in ((3,) if wall else (3, 4))}, WALL_M if wall else BACKS_M
        self.attacks = [(s, a, *(rest or [9.0])) for s, a, *rest in attacks]
        self.lag = lag or (lambda anim, blow: None if (anim, blow) in self.fourth else self.arrives(anim, blow))
        self.wolf, self.slow, self.front, self.locked, self.dist, self.stick = sorted(wolf), slow, front, locked, dist or self.near, stick
        self.short = set()                          # the fourth blows that fall short: when they come
        self.far = 2.0                              # how far off he stands when the blow being scripted begins
        self.phase = self.rng.uniform(0, F)         # where the game's frames fall on the sampling clock
        self.boss_log, self.wolf_log = syn.Log(t0=0.0, entity=foe.entity), syn.Log(t0=0.0)
        self.t, self.n = 0.0, 0                     # the sampling clock, the game's frame
        self.anim, self.began, self.layer, self.auto = IDLE, 0, None, None       # Wolf: animation, frame it began, layer, raise to come
        self.fading = None                          # the layer a raise has just ended, which still holds in the raise's first frame
        self.backed = None                          # the frame his last step back began in
        self.over = None                            # an arrow's overlay: (animation, the frame it began in)
        self.tapped, self.parries, self.busy = False, list(parries), 0.0        # is the swing he is in the program's; until when a key is down
        self.walking, self.walks, self.strikes = False, [], []      # W: down now, every change; every blow of Wolf's own sword
        self.keys, self.blows, self.shown, self.results, self.met, self.done, self.gone = [], [], [], {}, [], [], False
        self.acts = []                              # everything Wolf began: (when, animation)
        self.kicks, self.reels, self.kicked, self.down = [], list(reels), None, None      # kicks that landed; when one lands, and when Wolf does
        self.lock, self.lock_m = locked if isinstance(locked, list) else None, lock_m
        self.stance, self.thunder, self.sent, self.volley = list(stance), thunder, None, 0.0
        self.reactions, self.recoils = {foes.ISSHIN: (ISSHINS, ISSHIN_PARRIES), foes.OWL: (OWLS, OWL_PARRIES)}.get(foe, (DEFLECTS, PARRIES))
        self.beside, self.unseen = sorted(beside), False                # unseen: nothing can lock on to him now
        self.beside_log = syn.Log(t0=0.0, entity=foe.helpers[0].entity) if foe.helpers else None
        if self.lock:
            self.locked = lambda t: self.lock[0]

    def arrives(self, anim, blow):
        lo, hi = self.foe.contact(anim, blow, self.far)
        if (self.foe, anim) == VOLLEY:
            self.volley = self.rng.uniform(-1, 1) if blow == 1 else self.volley
            return (lo + hi) / 2 + (hi - lo) / 4 * (self.volley + self.rng.uniform(-1, 1))
        return self.rng.uniform(lo, hi)

    def passage(self, came=None):
        """The lag of a Floating Passage from so near that its fourth blow meets Wolf: the seven come as in a recorded one, from as far."""
        came = came or self.rng.choice(SEVEN)
        self.dist = lambda t: 2.5 if came[4] > 2 else 1.5

        def lag(anim, blow):
            other, before = self.foe.like.get(anim, (anim, 0))
            if other != 3092:
                return self.arrives(anim, blow)
            frames = came[before + blow - 1]
            return None if frames is None else (frames - 0.5) * F
        return lag

    def near(self, t):
        return 3.3 if any(-0.25 < t - s < 0.1 for s in self.short) else 2.0

    def apart(self, t):
        """How far off he stands now, with what a step back has just added to it, until he has come after Wolf."""
        since = 9.0 if self.backed is None else t - self.backed * F - self.phase
        return self.dist(t) + self.backs * max(0.0, min(1.0, since / 0.25, (AWAY_S - since) / 0.2))

    # ---- Wolf, one frame of the game
    def begin(self, anim):
        self.anim, self.began, self.auto, self.tapped = anim, self.n, None, False
        self.acts.append((self.n * F, anim))
        if anim in RAISES or anim == STRUCK:
            self.fading, self.layer = self.layer, None      # only a new raise ends the protection's animation

    def playing(self):
        return self.layer is not None and (self.n - self.layer) * F < 1.0

    def press(self, key, way="", which="guard"):
        """The key goes down as soon as the last one is up, S or W 20 ms before L, K 20 ms before U: the game reads it at its next frame, and
        Wolf shows it a frame after that (measured)."""
        two = which in ("step back", "step forward", "dance")
        t, row = max(self.t, self.busy) + defend.LEAD_S * two, dict(threat=list(key), branch=way, key=which)
        self.done.append(row)
        if self.busy - self.t > LATE_S:
            row["skipped"] = "too late"
            return
        row.update(down=[t, t, 1], up=[t + defend.HOLD_S] * 2 + [1])
        self.busy = t + defend.HOLD_S
        if which == "dance":
            self.push(t - defend.LEAD_S)
        self.push(t, which)

    def walk(self, on):
        if on != self.walking:
            self.walking = on
            self.walks.append((round(self.t, 3), on))

    def push(self, t, which="guard"):
        frame = -int(-(t + self.slow + 0.003 - self.phase) // F) + 1
        self.keys.append((frame, frame + 3, which)) # held for 50 ms: three frames

    def taken(self, which, e):
        """A press reaches Wolf e seconds into his animation. True if the game takes it."""
        if which == "guard":
            return self.guard(e)
        if which == "dance":
            if self.anim in RAISES:
                self.begin(DANCE)
            return self.anim == DANCE
        if which == "attack":
            free = self.anim in defend.ON_FOOT or any(a - 1e-6 <= e < b for a, b in defend.SWINGS.get(self.anim, ()))
            if free:
                self.begin(FOLLOWS.get(None if self.anim in COUNTERS and e >= attack.STEP_S else self.anim, 50300000))
                self.tapped = True
            return free
        if which == "lock":
            if self.lock and not self.unseen and self.dist(self.t) <= self.lock_m:
                self.lock[0] = not self.lock[0]
            return True
        if which == "jump" and self.anim == AIRBORNE:
            if e < 0.1 - 1e-6:
                return False
            self.begin(KICK)
            self.kicked, self.down = self.n + round(self.rng.uniform(*LANDS_S) / F), self.n + round(FALLS_S / F)
            return True
        free = self.anim in defend.ON_FOOT or any(a - 1e-6 <= e < b for a, b in defend.MOVES.get(self.anim, ()))
        if free:
            self.begin(STEP_UP if self.anim in LIES and which != "jump" else {"step": self.stick, "step back": BACK, "step forward": FORWARD, "jump": JUMP}[which])
            self.backed = self.n if self.anim == BACK else self.backed
        return free

    def guard(self, e):
        """A press reaches Wolf e seconds into his animation. True if the game takes it."""
        if self.anim in defend.ON_FOOT:
            self.begin(50203000)
        elif self.anim in RAISES and e < 0.3 - 1e-6:
            if e < 0.2 - 1e-6:
                return False
            self.begin(RAISES[self.anim])
        elif self.anim in defend.GUARDS:
            accept, layer, struck = defend.GUARDS[self.anim]
            if not any(a - 1e-6 <= e < b for a, b in accept):
                return False
            if layer and layer[0] - 1e-6 <= e < layer[1] - 1e-6:
                if not self.playing():              # one that still plays is not renewed: the press does nothing
                    self.layer, self.auto = self.n, self.began + round(layer[1] / F) + self.rng.choice((0, 1, 1))      # seen after the short ones
            else:
                self.begin(STRUCK if struck and struck[0] - 1e-6 <= e < struck[1] else AUTO if self.anim // 10_000_000 == 5 else 50203000)
        else:
            return False
        return True

    def holds(self, n, window):
        """Whether a raise or a protection that began in frame n stops a blow whose reaction begins in the next frame."""
        age = self.n + 1 - n - round(window[0] / F)
        past = age - 2 - round((window[1] - window[0]) / F)
        return 2 <= age and past < 0 or 0 <= past < 2 and self.rng.random() < TAIL[past]

    def open(self):
        """Whether a blow is deflected perfectly now, whether Wolf at least guards, and whether only the protection is up."""
        window = PRESSES.get(self.anim)
        perfect = bool(window and self.holds(self.began, window))
        kept = self.layer is not None and self.holds(self.layer, PRESSES[LAYER]) or \
            self.fading is not None and self.n == self.began and self.holds(self.fading, PRESSES[LAYER])
        guarded = self.anim in RAISES or self.anim == STRUCK or responses.wolf_class(self.anim) == "deflect"
        return perfect or kept, guarded, kept and not perfect

    def meets(self, anim, blow):
        """What a blow that landed a frame ago does, and whether only the protection stops it."""
        (perfect, guarded, kept), answer, e = self.open(), self.foe.answers(anim, blow), (self.n - 1 - self.began) * F
        if (anim, blow) in self.away and self.backed is not None and 2 <= self.n + 1 - self.backed <= AWAY_S / F:
            return "away", False
        if answer == "jump":
            return "jumped" if self.anim in (AIRBORNE, KICK, BOUNCE) or self.anim == JUMP and e >= OVER_S - 1e-6 else "hit", False
        if answer == "step" and self.anim != STEP_UP:
            return "mikiri" if 0 < e < COUNTERS.get(self.anim, 0) - 1e-6 else "hit", False
        if answer == "dance" and self.anim in PROOF:
            return "caught" if (e > 0 or self.anim == TURNS) and e < PROOF[self.anim] else "hit", False
        untouched = 2 <= self.n + 1 - self.began <= UNTOUCHED.get(self.anim, 0)
        if untouched and answer != "guard" or answer in ("dodge", "slip", "back", "dance") and (anim, blow) not in self.foe.guarded:
            return "dodged" if untouched else "hit", False                              # a guard stops the others
        return "deflect" if perfect else "guard" if guarded else "hit", kept

    def frame(self):
        now = self.n * F + self.phase
        for when, anim in self.wolf:
            if now - F < when <= now:
                self.begin(anim)
        e = (self.n - self.began) * F
        ends = defend.GUARDS[self.anim][0][-1][1] if self.anim in defend.GUARDS else 9e9
        if self.anim in RAISES and e >= 0.3 - 1e-6:
            self.begin(LOWER)
        elif self.anim in DANCES and e >= DANCES[self.anim][0] - 1e-6:
            self.begin(DANCES[self.anim][1])
        elif self.anim in LIES and e >= LIES[self.anim][0] - 1e-6:
            self.begin(LIES[self.anim][1])
        elif self.tapped and self.anim in SWINGS and self.n - self.began >= SWINGS[self.anim][0]:
            self.begin(SWINGS[self.anim][1])
        elif self.anim == (IDLE if self.walking else RUN):
            self.begin(RUN if self.walking else IDLE)
        elif self.anim == JUMP and e >= UP_S or self.anim == AIRBORNE and e >= DOWN_S - UP_S:
            self.begin(AIRBORNE if self.anim == JUMP else LANDING)
        elif self.anim == LANDING and self.n - self.began >= 3:
            self.begin(LANDED)
        elif self.down is not None and self.n >= self.down:
            self.down = None
            if self.anim in (KICK, BOUNCE, 50308000, 50308010):
                self.begin(FALLEN if self.anim == KICK else ALIGHTED)
        elif e >= ends - 1e-6:
            self.begin(IDLE)
        elif self.auto is not None and self.n >= self.auto and not self.shown:      # a blow's reaction goes before it
            self.begin(AUTO)
        for k in list(self.keys):
            if k[0] <= self.n and (self.n >= k[1] or self.taken(k[2], (self.n - self.began) * F)):
                self.keys.remove(k)
        here = next(((i, s, a, cut) for i, (s, a, cut) in reversed(list(enumerate(self.attacks))) if s <= now < s + min(cut, self.length(a))), None)
        fresh = here is not None and now - F < here[1]
        if fresh:                                   # its clock stands at one frame after this one
            for blow, w in self.foe.blows.get(here[2], ()):
                if w < here[3]:
                    self.far = self.dist(now - F + w)
                    if (arrives := self.lag(here[2], blow)) is not None:
                        self.blows.append((now - F + w + arrives, here[0], here[2], blow))
                    elif (here[2], blow) in self.fourth:
                        self.short.add(now - F + w)
        self.unseen = here is not None and now - here[1] >= self.foe.gone.get(here[2], 99.0)
        if self.lock and self.unseen and here[2] != 3007:           # there the lock-on holds, but does not show
            self.lock[0] = False
        if self.beside_log:
            when, other = next((x for x in reversed(self.beside) if x[0] <= now), (-9.0, 20000))
            if now - F < when:
                self.blows += [(now - F + w + self.rng.uniform(*self.foe.helpers[0].contact(other, n)), -1, other, n)
                               for n, w in self.foe.helpers[0].blows.get(other, ())]
            self.beside_log.frame(other, restart=[other] if now - F < when else [])
        if self.sent is not None and self.n >= self.sent:
            self.sent = None
            if here:
                self.attacks[here[0]] = (*here[1:3], now - here[1])
            self.attacks.append((now + 0.001, here[2] // foes.SETS[1] * foes.SETS[1] + STRUNG[0] if here else STRUNG[0], STRUNG[1]))
            self.attacks.sort()
            self.blows = [b for b in self.blows if b[0] <= now]
        if self.kicked is not None and self.n >= self.kicked:
            self.kicked = None
            if self.anim == KICK and here and self.dist(now) <= REACHES_M:
                self.kicks.append(round(self.n * F, 3))
                self.begin(BOUNCE)
                self.down = self.n + round(FLIES_S / F)
                if his := self.reels.pop(0) if self.reels else None:
                    self.attacks[here[0]] = (*here[1:3], now - here[1])
                    self.attacks.insert(here[0] + 1, (now + 0.001, his, 9.0))
                    self.blows = [b for b in self.blows if b[0] <= now]             # nothing more of what he was doing
        for blow in [b for b in self.blows if b[0] <= now - F]:
            self.blows.remove(blow)
            what, kept = self.meets(*blow[2:])
            self.results[blow[1:]] = what
            self.met.append((round(self.n * F, 3), *blow[2:], what, kept))
            if what == "caught" and self.thunder:
                danced = next(t for t, a in reversed(self.acts) if a == DANCE)
                window = dict(self.foe.blows[blow[2]])[blow[3]] + self.foe.lands.get(blow[2:], -9.0)
                if danced + self.phase + TURN_S >= self.attacks[blow[1]][0] + window:
                    self.sent = round((danced + SENT_S) / F)
            big = self.reactions.get(blow[2:], self.reactions.get(blow[2], MIDDLE if blow[2] in self.foe.arrows else SMALL))
            shows = {"deflect": big, "guard": OVER_BLOCK if big == OVER else BLOCK, "hit": THROWN.get(blow[2:], HIT), "mikiri": MIKIRI, "caught": CAUGHT}
            if what in shows:
                self.shown.append((self.n + 1, shows[what]))
        if self.n - self.began == STRIKES.get(self.anim):
            self.strikes.append(round(self.n * F, 3))
            if here and self.foe.swats and self.anim in (50308000, 50308010):       # he parries it, and that is the end of what he had begun
                self.attacks[here[0]], self.blows = (*here[1:3], now - here[1]), []
            if self.parries and not (here and here[2] in self.foe.blows):
                his, then = self.parries.pop(0)
                wait, thrown = self.recoils[his]
                if here:
                    self.attacks[here[0]] = (*here[1:3], now - here[1])
                self.attacks += [(now + 0.001, his, wait), (now + 0.001 + wait, then, 9.0)]
                self.begin(thrown)
        for due in [x for x in self.shown if x[0] <= self.n]:       # his body answers in the next frame, a jump not at all
            self.shown.remove(due)
            if due[1] in (OVER, OVER_BLOCK, CAUGHT):
                self.over = due[1], self.n
            else:
                self.begin(due[1])
        beneath = [STANCE] * any(a <= now < b for a, b in self.stance)
        again = [STANCE] * (self.boss_log.at.get(STANCE, 0.0) >= LOOP_S - 1e-6)
        self.boss_log.frame(here[2] if here else 405010, *beneath, restart=([here[2]] if fresh else []) + again)
        over, since = self.over or (None, None)
        layers = [LAYER] * self.playing() + [over] * (over is not None and self.n - since < 20)
        self.wolf_log.frame(self.anim, 790040, *layers, restart=[a for a, n in ((self.anim, self.began), (LAYER, self.layer), (over, since)) if n == self.n])
        self.n += 1

    def length(self, anim):
        blows = self.foe.blows.get(anim)
        return blows[-1][1] + (1.35 if self.foe.answers(anim, blows[-1][0]) == "jump" else 0.6) if blows else 30.0 if anim in attack.KNEELS else 2.0

    # ---- the game reader, as the live program sees it
    def frames(self, end=None):
        end = end or max(s + min(cut, self.length(a)) for s, a, cut in self.attacks) + 1.0
        i = 0
        while self.t < end:
            while self.n * F + self.phase <= self.t:
                self.frame()
            if self.wolf_log.rows:
                common = dict.fromkeys(shadow.FIELDS[:-1], "")
                common.update(t_perf=f"{self.t:.4f}", locked="1" if self.locked(self.t) and not self.unseen else "0", hp="800", hpmax="800",
                              post="200", postmax="200", x="0", y="0", z="0", fg="1" if self.front(self.t) else "0", slot=str(i))
                w, b = self.wolf_log.rows[-1], self.boss_log.rows[-1]
                yield [dict(common, who="wolf", chr="0xB", raw=w["raw"]),
                       dict(common, who="boss", entity=b["entity"], chr="0xA", raw=b["raw"], x=str(self.apart(self.t))),
                       *(dict(common, who="boss", entity=x.entity, chr="0xC", raw=x.rows[-1]["raw"], x="12", locked="0")
                         for x in (self.beside_log,) if x)], SimpleNamespace(start=self.t)
            i += 1
            self.t = i / 120

    def run(self, attacks=False, end=None, d=None, seen=lambda rows: rows):
        """The decisions of a Defender (a new one with the Sakura Dance equipped, or one that has fought already), and if asked for those of an
        Attacker, carried out at once. seen(rows): what the reader shows them. Returns the Defender."""
        d = d or defend.Defender(lambda: True)
        a = attack.Attacker(d) if attacks else None
        for rows, _ in map(lambda x: (seen(x[0]), x[1]), self.frames(end)):
            blow, _ = d.step(rows, lambda: 1.0)
            if blow:
                self.press(blow.key, blow.way, defend.button(blow.answer))
            elif a:
                act, why = a.step()
                if act not in ("", "walk"):
                    self.press((), why, act)
                self.walk(act == "walk")
        return d
