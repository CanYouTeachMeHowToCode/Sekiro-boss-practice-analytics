"""A simulated fight for the A3 tests: his attacks run as scripted, and Wolf answers the key the way the game does.

Wolf follows the game's own tables (wolf_guard.csv, wolf_presses.csv) frame by frame, 60 a second: whether a press is taken,
which raise it plays, how long that deflects, what a blow then does to him, and when he can act again. Nothing here comes from
defend.py's plans. The log is sampled at 120 Hz like a live one. No game, no window, no key."""
import random
from types import SimpleNamespace

import test_synthetic as syn
from research.sekiro_agent import defend, shadow
from sekiro_analysis.gamelog import responses

F, IDLE, LOWER, AUTO, LAYER, STRUCK = syn.F, 0, 50203010, 50203002, responses.REPRESS, 50206200
SMALL, MIDDLE, LARGE, RECOIL = 50130101, 50130201, 50130301, 50139910
DEFLECTS = {3016: MIDDLE, 3019: MIDDLE, 3015: MIDDLE, 3030: LARGE, 3045: LARGE, 3032: RECOIL, (3092, 7): RECOIL} | dict.fromkeys(defend.ARROWS, MIDDLE)
BLOCK, HIT = 50120101, 100202
FOURTH = set(defend.REACH)      # this blow mostly falls short: by default it does, and he stands farther off just then
RAISES = {50203000: 50203005, 50203002: 50203005, 50203005: 50203006, 50203006: 50203007, 50203007: 50203007}
PRESSES = responses.PRESSES


class Arena:
    """attacks: [(when, animation)] or [(when, animation, broken off after)]; wolf: [(when, animation)] the player's own moves;
    lag(animation, blow) -> when the blow arrives after its window opens, or None if it does not reach him; slow: added to the
    latency of the key, in s; dist(t): how far apart they stand, which an arrow has to fly. met: every contact in order, (when,
    animation, blow, what came of it, whether only the protection stopped it)."""

    def __init__(self, attacks, wolf=(), lag=None, seed=0, slow=0.0, front=lambda t: True, locked=lambda t: True, dist=None):
        self.rng = random.Random(seed)
        self.attacks = [(s, a, *(rest or [9.0])) for s, a, *rest in attacks]
        self.lag = lag or (lambda anim, blow: None if (anim, blow) in FOURTH else self.arrives(anim, blow))
        self.wolf, self.slow, self.front, self.locked, self.dist = sorted(wolf), slow, front, locked, dist or self.near
        self.short = set()                          # the fourth blows that fall short: when they come
        self.far = 2.0                              # how far off he stands when the blow being scripted begins
        self.phase = self.rng.uniform(0, F)         # where the game's frames fall on the sampling clock
        self.boss_log, self.wolf_log = syn.Log(t0=0.0), syn.Log(t0=0.0)
        self.t, self.n = 0.0, 0                     # the sampling clock, the game's frame
        self.anim, self.began, self.layer, self.auto = IDLE, 0, None, None       # Wolf: animation, frame it began, layer, raise to come
        self.keys, self.blows, self.shown, self.results, self.met, self.done, self.gone = [], [], [], {}, [], [], False

    def arrives(self, anim, blow):
        return self.rng.uniform(*defend.contact(anim, blow, self.far))

    def near(self, t):
        return 3.3 if any(-0.25 < t - s < 0.1 for s in self.short) else 2.0

    # ---- Wolf, one frame of the game
    def begin(self, anim):
        self.anim, self.began, self.auto = anim, self.n, None
        if anim in RAISES or anim == STRUCK:
            self.layer = None                       # only a new raise ends the protection's animation

    def playing(self):
        return self.layer is not None and (self.n - self.layer) * F < 1.0

    def press(self, key, way=""):
        """The key goes down now: the game reads it at its next frame, and Wolf shows it a frame after that (measured)."""
        self.done.append(dict(threat=list(key), branch=way, down=[self.t, self.t, 1], up=[self.t + .05, self.t + .05, 1]))
        self.push(self.t)

    def push(self, t):
        frame = -int(-(t + self.slow + 0.003 - self.phase) // F) + 1
        self.keys.append((frame, frame + 3))        # held for 50 ms: three frames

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
                    self.layer, self.auto = self.n, self.began + round(layer[1] / F)
            else:
                self.begin(STRUCK if struck and struck[0] - 1e-6 <= e < struck[1] else AUTO if self.anim // 10_000_000 == 5 else 50203000)
        else:
            return False
        return True

    def open(self):
        """Whether a blow that lands in this frame is deflected perfectly, whether Wolf at least guards, and whether only the
        protection is up."""
        since = lambda n: (self.n - n) * F
        window = PRESSES.get(self.anim)
        perfect = bool(window and window[0] - 1e-6 <= since(self.began) < window[1] - 1e-6)
        kept = self.layer is not None and since(self.layer) < 0.3 - 1e-6
        guarded = self.anim in RAISES or self.anim == STRUCK or responses.wolf_class(self.anim) == "deflect"
        return perfect or kept, guarded, kept and not perfect

    def frame(self):
        now = self.n * F + self.phase
        for when, anim in self.wolf:
            if now - F < when <= now:
                self.begin(anim)
        e = (self.n - self.began) * F
        ends = defend.GUARDS[self.anim][0][-1][1] if self.anim in defend.GUARDS else 9e9
        if self.anim in RAISES and e >= 0.3 - 1e-6:
            self.begin(LOWER)
        elif e >= ends - 1e-6:
            self.begin(IDLE)
        elif self.auto is not None and self.n >= self.auto:
            self.begin(AUTO)
        for k in list(self.keys):
            if k[0] <= self.n and (self.n >= k[1] or self.guard((self.n - self.began) * F)):
                self.keys.remove(k)
        here = next(((i, s, a, cut) for i, (s, a, cut) in reversed(list(enumerate(self.attacks))) if s <= now < s + min(cut, self.length(a))), None)
        fresh = here is not None and now - F < here[1]
        if fresh:                                   # its clock stands at one frame after this one
            for blow, w in defend.BLOWS.get(here[2], ()):
                if w < here[3]:
                    self.far = self.dist(now - F + w)
                    if (arrives := self.lag(here[2], blow)) is not None:
                        self.blows.append((now - F + w + arrives, here[0], here[2], blow))
                    elif (here[2], blow) in FOURTH:
                        self.short.add(now - F + w)
        for blow in [b for b in self.blows if b[0] <= now]:
            self.blows.remove(blow)
            perfect, guarded, kept = self.open()
            self.results[blow[1:]] = what = "deflect" if perfect else "guard" if guarded else "hit"
            self.met.append((round(self.n * F, 3), *blow[2:], what, kept))
            self.shown.append((self.n + self.rng.choice((0, 1, 2, 2, 2)), {
                "deflect": DEFLECTS.get(blow[2:], DEFLECTS.get(blow[2], SMALL)), "guard": BLOCK, "hit": HIT}[what]))
        for due in [x for x in self.shown if x[0] <= self.n]:       # his body answers up to two frames later
            self.shown.remove(due)
            self.begin(due[1])
        self.boss_log.frame(here[2] if here else 405010, restart=(here[2],) if fresh else ())
        layers = [LAYER] if self.playing() else []
        self.wolf_log.frame(self.anim, 790040, *layers, restart=[a for a, n in ((self.anim, self.began), (LAYER, self.layer)) if n == self.n])
        self.n += 1

    @staticmethod
    def length(anim):
        return defend.BLOWS[anim][-1][1] + 0.6 if anim in defend.BLOWS else 2.0

    # ---- the game reader, as the live program sees it
    def frames(self, end=None):
        end = end or max(s + min(cut, self.length(a)) for s, a, cut in self.attacks) + 1.0
        i = 0
        while self.t < end:
            while self.n * F + self.phase <= self.t:
                self.frame()
            if self.wolf_log.rows:
                common = dict.fromkeys(shadow.FIELDS[:-1], "")
                common.update(t_perf=f"{self.t:.4f}", locked="1" if self.locked(self.t) else "0", hp="800", hpmax="800",
                              post="200", postmax="200", x="0", y="0", z="0", fg="1" if self.front(self.t) else "0", slot=str(i))
                w, b = self.wolf_log.rows[-1], self.boss_log.rows[-1]
                yield [dict(common, who="wolf", chr="0xB", raw=w["raw"]),
                       dict(common, who="boss", entity=b["entity"], chr="0xA", raw=b["raw"], x=str(self.dist(self.t)))], \
                    SimpleNamespace(start=self.t)
            i += 1
            self.t = i / 120

    def run(self):
        """The decisions of a Defender carried out at once. Returns it."""
        d = defend.Defender()
        for rows, _ in self.frames():
            blow, _ = d.step(rows, lambda: 1.0)
            if blow:
                self.press(blow.key, blow.way)
        return d
