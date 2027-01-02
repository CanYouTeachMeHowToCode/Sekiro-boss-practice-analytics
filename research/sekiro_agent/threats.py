"""A0's online melee-threat tracker (HISTORY.md; ARCHITECTURE.md section 3, 时间语义).

Input: the boss's animation record as the companion app logs it (analysis/sekiro_analysis/gamelog/fights.py). The record
is a ring of the ten newest animation updates, each (animation, time into it before the update, time after). The game
writes one entry per playing animation per game frame, so:
  - a sample whose ring did not move is a repeated sample or a pause: nothing happens, whatever the clock says;
  - the entries a sample adds are the ring's newest ones down to where it lines up with the previous ring (an ordered
    multiset comparison: identical old entries never count twice); a ring that lines up with an OLDER position of the
    previous one is a stale read and is skipped; a ring with no overlap at all may have lost entries (a gap);
  - a play of an animation starts with an entry whose time before is 0, or with time going back inside one entry (a
    restart), and goes on while each entry's time before equals the play's last time after;
  - a play has stopped once another play has had STOP_AFTER (3) entries since its own last one: a play gets one entry
    per game frame and at most one of those can share a frame with that last entry (written after it), so the play
    missed at least two game frames. One missed frame alone could be a read that came between two writes of one
    frame.

ThreatTracker.step(sample) sees that sample and the earlier ones, plus the static window table, and returns the events
of that sample. It never looks ahead: whatever a later sample shows (a play stopping, a window reached) is an event of
that later sample. settle() reports what is still open when the input ends, apart from the online events.

Events (one threat = fight, entity, playback, animation, hit number):
  candidate  a melee hit (table kind `attack`; the earliest window of each hit number) of a play just seen
  warning    the first sample with 0 < window start - elapsed <= lead
  reached    elapsed >= window start; `late` comes first when no warning was issued (note: lead_skipped, gap,
             before_first_observation)
  cancelled  the play stopped (or restarted) before the window; a warning already issued stays, note after_warning
  unresolved the play may have stopped during a gap, or its fight or character instance ended; settle() adds
             end_of_input
  unlisted   a play of an animation with melee windows that the boss's approved action table does not list
Comparisons allow TIME_EPS: the table's start_s has 4 decimals and the game's times are float32 (1.9 is stored as
1.8999999761...), while one game frame is 16.7 ms.
"""
from collections import Counter
from dataclasses import dataclass

TIME_EPS = 0.001            # seconds; see the module docstring
CONTINUITY_EPS = 1e-4       # an entry continues a play when its time before equals the play's last time after
STOP_AFTER = 3              # entries of another play since a play's last one before it counts as stopped


@dataclass(frozen=True)
class BossRow:
    entity: int
    chr: str                # the character instance (ChrIns address); a new one is a new instance
    entries: tuple          # fights.entries(): ((animation, time before, time after), ...), newest first


@dataclass(frozen=True)
class Sample:
    index: int              # position in the log, from 0
    t: float                # log time (t_perf) in seconds since the first sample; for ordering and log leads only
    rows: tuple             # BossRow of every boss row of the sample


@dataclass(frozen=True)
class Event:
    sample: int
    t: float
    kind: str
    fight: int
    entity: int
    playback: int
    anim: int
    hit: int | None = None
    window_s: float | None = None       # start of the hit's earliest window, in animation time
    elapsed_s: float | None = None      # the play's animation time when the event was issued
    note: str = ""

    @property
    def threat(self):
        return (self.fight, self.entity, self.playback, self.anim, self.hit)


class _Candidate:
    __slots__ = ("hit", "window_s", "warned", "sample")

    def __init__(self, hit, window_s, sample):
        self.hit, self.window_s, self.warned, self.sample = hit, window_s, False, sample


class _Play:
    __slots__ = ("number", "anim", "first", "elapsed", "pending", "others", "gap_pending", "bridged_at")

    def __init__(self, number, anim, first, elapsed):
        self.number, self.anim, self.first, self.elapsed = number, anim, first, elapsed
        self.pending = []           # candidates not reached, cancelled or unresolved yet
        self.others = {}            # play number -> its entries since this play's last one
        self.gap_pending = False    # a gap came and this play has not been seen since
        self.bridged_at = None      # sample at which this play was continued across a gap


def _is_older(cur, prev):
    """Whether `cur` is the ring as it was before `prev`: its newest entry sits further back in `prev`."""
    return any(cur[0] == prev[i] and cur[:len(prev) - i] == prev[i:] for i in range(1, len(prev)))


def _new_writes(cur, prev):
    """(entries added since `prev`, whether entries may have been lost): `cur` is n new entries followed by the newest
    entries of `prev`."""
    if not prev:
        return len(cur), False
    for n in range(1, len(cur)):
        if cur[n:] == prev[:len(cur) - n]:
            return n, False
    return len(cur), True


class _Entity:
    """One character instance of the boss: its ring and its open plays."""

    def __init__(self, tracker, fight, entity, char, chr_):
        self.tr, self.fight, self.entity, self.char, self.chr = tracker, fight, entity, char, chr_
        self.prev = None
        self.open = []
        self.count = 0

    def event(self, sample, kind, play, cand=None, elapsed=None, note=""):
        return Event(sample.index, sample.t, kind, self.fight, self.entity, play.number, play.anim,
                     cand.hit if cand else None, cand.window_s if cand else None,
                     play.elapsed if elapsed is None else elapsed, note)

    def observe(self, sample, entries):
        cur, stats = list(entries), self.tr.stats
        if not cur:
            stats["empty_records"] += 1
            return []
        if cur == self.prev:
            stats["repeated"] += 1
            return []
        if self.prev and _is_older(cur, self.prev):
            stats["stale"] += 1
            return []
        n, gap = _new_writes(cur, self.prev)
        first, self.prev = self.prev is None, cur
        if gap:
            stats["gaps"] += 1
            for p in self.open:
                p.gap_pending = True
        out, touched = [], []
        for a, tb, ta in reversed(cur[:n]):
            touched.append(self.advance(sample, a, tb, ta, first, gap, out))
        for p in dict.fromkeys(touched):
            if p in self.open:
                out += self.evaluate(sample, p)
        return out

    def advance(self, sample, a, tb, ta, first, gap, out):
        """Apply one ring entry; returns the play it belongs to."""
        p = next((p for p in self.open if p.anim == a and abs(p.elapsed - tb) <= CONTINUITY_EPS), None)
        if p is not None:
            p.gap_pending = False
            if ta < tb - CONTINUITY_EPS:                # time went back inside one entry: the animation restarted
                out += self.close(sample, p, "cancelled", "restarted")
                p = self.start(sample, a, 0.0, ta, out)
            else:
                p.elapsed = ta
        elif tb <= CONTINUITY_EPS:
            p = self.start(sample, a, tb, ta, out)
        else:
            p = next((q for q in self.open if gap and q.anim == a and q.elapsed <= tb + CONTINUITY_EPS), None)
            if p is not None:                           # the same animation went on through the gap
                p.gap_pending, p.bridged_at, p.elapsed = False, sample.index, ta
            else:
                if not first and not gap:
                    self.tr.stats["discontinuous"] += 1
                p = self.start(sample, a, tb, ta, out)
        p.others = {}
        for q in list(self.open):
            if q is not p:
                q.others[p.number] = q.others.get(p.number, 0) + 1
                if q.others[p.number] >= STOP_AFTER:
                    out += self.close(sample, q, "unresolved", "gap") if q.gap_pending else \
                        self.close(sample, q, "cancelled", "")
        return p

    def start(self, sample, a, tb, ta, out):
        self.count += 1
        p = _Play(self.count, a, tb, ta)
        self.open.append(p)
        hits = self.tr.melee.get((self.char, a))
        if hits:
            for hit, window in hits:
                c = _Candidate(hit, window, sample.index)
                p.pending.append(c)
                out.append(self.event(sample, "candidate", p, c, elapsed=tb))
        elif (self.char, a) in self.tr.unlisted:
            out.append(self.event(sample, "unlisted", p, elapsed=tb))
        return p

    def close(self, sample, p, kind, reason):
        self.open.remove(p)
        out = []
        for c in p.pending:
            note = ",".join(x for x in (reason, "after_warning" if c.warned else "") if x)
            out.append(self.event(sample, kind, p, c, note=note))
        p.pending = []
        return out

    def close_all(self, sample, reason):
        out = []
        for p in list(self.open):
            out += self.close(sample, p, "unresolved", reason)
        return out

    def evaluate(self, sample, p):
        out, lead, eps = [], self.tr.lead_s, self.tr.eps
        for c in list(p.pending):
            remaining = c.window_s - p.elapsed
            if remaining <= eps:
                if not c.warned:
                    why = "gap" if p.bridged_at == sample.index else \
                        "before_first_observation" if c.sample == sample.index and p.first > CONTINUITY_EPS else \
                        "lead_skipped"
                    out.append(self.event(sample, "late", p, c, note=why))
                out.append(self.event(sample, "reached", p, c))
                p.pending.remove(c)
            elif remaining <= lead + eps and not c.warned:
                c.warned = True
                out.append(self.event(sample, "warning", p, c))
        return out


class ThreatTracker:
    """Online melee-threat events of one boss, sample by sample (see the module docstring).

    characters  entity ID -> character (bosses.Boss.characters): rows of other entities are ignored
    attempt     the character whose new instance starts a new fight (bosses.Boss.attempt)
    melee       (character, animation) -> ((hit, window start), ...) of the approved animations
    unlisted    (character, animation) with melee windows that the approved table leaves out
    lead_s      warning lead, in animation time
    gone_s      the boss not seen for longer than this: the next sighting is a new fight (fights.GONE)
    """

    def __init__(self, characters, attempt, melee, unlisted, lead_s, gone_s, eps=TIME_EPS):
        self.characters, self.attempt = dict(characters), attempt
        self.melee, self.unlisted = melee, frozenset(unlisted)
        self.lead_s, self.gone_s, self.eps = lead_s, gone_s, eps
        self.stats = Counter()
        self.fight = 0
        self._entities = {}
        self._t = None
        self._seen = None
        self._last = None

    def step(self, sample):
        """The online events of one sample."""
        if self._t is not None and sample.t < self._t:
            self.stats["out_of_order"] += 1
            return []
        self._t, self._last = sample.t, sample
        self.stats["samples"] += 1
        out = []
        for row in sample.rows:
            char = self.characters.get(row.entity)
            if char is None:
                self.stats["other_entity_rows"] += 1
                continue
            self.stats["boss_rows"] += 1
            out += self._row(sample, row, char)
        return out

    def _row(self, sample, row, char):
        out, st = [], self._entities.get(row.entity)
        gone = self._seen is not None and sample.t - self._seen > self.gone_s
        renewed = st is not None and st.chr != row.chr
        if self.fight == 0 or gone or (renewed and char == self.attempt):
            for e in self._entities.values():
                out += e.close_all(sample, "fight_ended")
            self._entities, st = {}, None
            self.fight += 1
        elif renewed:
            out += st.close_all(sample, "new_instance")
            st = None
        if st is None:
            st = self._entities[row.entity] = _Entity(self, self.fight, row.entity, char, row.chr)
        self._seen = sample.t
        return out + st.observe(sample, row.entries)

    def pending(self):
        """Immutable view after step(), separate from the A0 event stream.

        A play can remain open while we wait for evidence it stopped. A snapshot alone does not
        establish progress: consumers must also compare elapsed_s with the preceding sample.
        """
        return tuple(e.event(self._last, "progress", p, c, note="gap" if p.gap_pending else "")
                     for e in self._entities.values() for p in e.open for c in p.pending)

    def plays(self):
        """Every open play as (fight, entity, number, animation, elapsed), oldest first; one not seen since a gap is left out.
        Unlike pending() it keeps a play whose blows have all begun."""
        return tuple((e.fight, e.entity, p.number, p.anim, p.elapsed)
                     for e in self._entities.values() for p in e.open if not p.gap_pending)

    def settle(self):
        """What is still open when the input ends: `unresolved` (end_of_input), not online events."""
        if self._last is None:
            return []
        out = []
        for e in self._entities.values():
            out += e.close_all(self._last, "end_of_input")
        return out
