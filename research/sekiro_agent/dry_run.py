"""A2 causal path. One sample in, decisions for that sample out. No access to M8 outcomes."""
from collections import Counter
from dataclasses import asdict, replace
import math

from . import replay, shadow
from .arbiter import Arbiter
from .deflect import REACTIONS, FirstHit, Profile, propose
from .wolf_state import WolfTracker
from sekiro_analysis.gamelog import attribution

ENTITY, = replay.BOSS.characters
ATTACK = 3004
WINDOWS = {int(hit): (start, end) for kind, hit, start, end in
           attribution.tables(replay.BOSS).windows[replay.BOSS.characters[ENTITY], ATTACK] if kind == "attack"}


def distance(rows, entity=ENTITY):
    wolf = [r for r in rows if r.get("who") == "wolf"]
    boss = [r for r in rows if r.get("who") == "boss" and r.get("entity") == str(entity)]
    if len(wolf) != 1 or len(boss) != 1:
        return None
    try:
        value = math.dist(*[[float(r[k]) for k in "xyz"] for r in (wolf[0], boss[0])])
        return value if math.isfinite(value) else None
    except (KeyError, ValueError, TypeError):
        return None


def record(key, kind, **data):
    return {"key": list(key), "kind": kind, "sent": False, **data}


class DryRun:
    def __init__(self, profile=Profile(), *, reactions=REACTIONS):
        self.profile = profile
        self.reactions = reactions
        self.tracker = replay.make_tracker(100.0)  # A1's warning is a reference only
        self.wolf = WolfTracker()
        self.arbiter = Arbiter(profile)
        self.stats = Counter()
        self.samples = 0
        self.origin = self.previous = None
        self.now = 0.0
        self.first = {}
        self.progress = {}
        self.armed = False
        self.ended = False

    def _advance(self, sample, wolf):
        before = tuple(self.tracker.stats[k] for k in shadow.STATE_STATS)
        events = [e for e in self.tracker.step(sample) if e.anim == ATTACK]
        bad = any(self.tracker.stats[k] != v for k, v in zip(shadow.STATE_STATS, before))
        for e in events:
            if e.kind == "reached" and e.hit == 1:
                self.first[e.threat[:-1]] = FirstHit()
        pending = [e for e in self.tracker.pending() if e.anim == ATTACK]
        # No replay of an old play while A0 waits for several writes to confirm cancellation.
        previous, self.progress = self.progress, {}
        advanced = []
        for e in pending:
            play = e.threat[:-1]
            old, last = previous.get(play, (0.0, sample.t))
            if sample.t - last > shadow.MAX_INTERVAL_S:
                bad = True
            if e.hit == 2 and play in self.first and not wolf.issue:
                self.first[play].observe(wolf, e.elapsed_s <= WINDOWS[1][1])
            if e.elapsed_s > old and not e.note:
                last = sample.t
                advanced.append(e)
            self.progress[play] = e.elapsed_s, last
        self.first = {k: v for k, v in self.first.items() if k in self.progress}
        return events, advanced, bad

    def _offer(self, advanced, wolf, dist):
        if not advanced:
            return None, None, "no_progress"
        e = min(advanced, key=lambda e: e.window_s - e.elapsed_s)
        if len(self.progress) != 1:
            return e, None, "overlap"
        prior = self.first.get(e.threat[:-1])
        if e.threat in self.arbiter.used:
            return e, None, "already_simulated"
        if dist is None or dist > self.profile.max_distance:
            return e, None, "unknown_distance" if dist is None else "out_of_range"
        plan, reason = propose(e, wolf, prior, self.profile, self.arbiter.executor.last_up,
                               WINDOWS[1][1], reactions=self.reactions)
        return e, plan, reason

    def step(self, rows, measure_age=None):
        """All rows have one t_perf. A live clock is sampled after planning, just before arbitration.
        The caller persists the returned age. Replay uses the recorded value verbatim.
        """
        if self.ended:
            raise RuntimeError("session ended")
        stamp = float(rows[0]["t_perf"])
        if not math.isfinite(stamp):
            raise ValueError("invalid sample clock")
        if self.origin is None:
            self.origin = stamp
        t = stamp - self.origin
        if self.previous is not None and t <= self.previous:
            raise ValueError("non-increasing sample time")
        fresh = self.previous is not None and t - self.previous <= shadow.MAX_INTERVAL_S
        self.previous = t
        frame = shadow.frame_of(self.samples, t, rows, self.stats)
        invalid_time = any(not math.isfinite(v) or v < 0
                           for row in frame.sample.rows if row.entity == ENTITY
                           for _, before, after in row.entries for v in (before, after))
        if invalid_time:
            # Keep the sample clock and raw log, but don't feed a corrupt ring
            # to A0 or let it create a proposal. Count once per sample.
            self.stats["invalid_boss_time"] += 1
            others = tuple(row for row in frame.sample.rows if row.entity != ENTITY)
            frame = replace(frame, sample=replace(frame.sample, rows=others))
        self.samples += 1
        wolf = self.wolf.step(rows)
        dist = distance(rows)
        events, advanced, bad = self._advance(frame.sample, wolf)
        offer, plan, reason = self._offer(advanced, wolf, dist)
        if measure_age is not None:
            frame = replace(frame, age_ms=round(measure_age(), 3))
        age = frame.age_ms
        valid_age = age is not None and math.isfinite(age) and age >= 0
        now = t + age / 1000 if valid_age else t
        ex = self.arbiter.executor
        actors = [r for r in rows if r.get("who") == "wolf" or r.get("entity") == str(ENTITY)]
        alive = all(r.get("hp", "").isdecimal() and int(r["hp"]) > 0 for r in actors)
        checks = {
            "invalid_boss_time": not invalid_time,
            "focus": frame.fg is True and all(r.get("fg") == "1" for r in actors),
            "locked": frame.locked.get(ENTITY) is True,
            "fresh": fresh and not bad and now >= self.now,
            "age": valid_age and age <= shadow.MAX_AGE_S * 1000 and
                   (measure_age is not None or len({r.get("age_ms") for r in actors}) == 1),
            "alive": alive,
            "wolf": not wolf.issue,
            "target": dist is not None and sum(bool(r.chr and r.entries) for r in frame.sample.rows
                                               if r.entity == ENTITY) == 1,
        }
        self.now = max(self.now, now)
        blocked = [name for name, ok in checks.items() if not ok]
        edges = ex.advance(self.now)
        stopping = self.armed and blocked and not self.arbiter.stopped
        if stopping:
            edges += self.arbiter.stop(self.now, blocked[0])
        if ex.held and (ex.held.key[:-1] not in self.progress or len(self.progress) != 1):
            edges += ex.advance(self.now, "play_ended")
        out = [record(e.threat, e.kind, elapsed=e.elapsed_s, window=e.window_s, note=e.note) for e in events]
        if invalid_time:
            out.append(record((), "invalid_boss_time", blocked=blocked))
        if stopping:
            # Includes a lost target even when no new boss sample generated an event.
            out.append(record((), "stop", reason=blocked[0], blocked=blocked))
        if offer:
            if plan:
                edge, reason = self.arbiter.consider(plan, self.now, blocked[0] if blocked else "")
                if edge:
                    edges.append(edge)
                if not blocked:
                    self.armed = True
            out.append(record(offer.threat, "decision", elapsed=offer.elapsed_s,
                              plan=asdict(plan) if plan else None, reason=reason, blocked=blocked))
        self.armed = self.armed and bool(self.progress or ex.held)
        out.extend(asdict(edge) for edge in edges)
        metadata = dict(sample=frame.sample.index, t=t, slot=frame.slot, checked_at=self.now,
                        age_ms=age if valid_age else None, distance=dist, wolf=wolf.state,
                        wolf_anim=wolf.anim, wolf_elapsed=wolf.elapsed, starts=wolf.starts,
                        stop=self.arbiter.stopped, sent=False)
        return [{**metadata, **r} for r in out], age

    def finish(self, reason="end_of_input"):
        """End-of-input records are separate from online decisions in prefix comparisons."""
        if self.ended:
            return []
        self.ended = True
        out = [asdict(edge) for edge in self.arbiter.stop(self.now, reason)]
        out += [record(e.threat, e.kind, note=e.note) for e in self.tracker.settle() if e.anim == ATTACK]
        return [dict(r, sample=self.samples - 1, t=self.now, final=True, sent=False) for r in out]
