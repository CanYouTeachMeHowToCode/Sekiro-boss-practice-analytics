"""A0 on synthetic animation records: restarts, a warning then a cancel, a skipped lead zone, one past with two
futures. The records are written the way the game writes them (fights.entries reads them back): one ring entry per
playing animation per game frame, float32 times."""
import struct
from collections import Counter

from research.sekiro_agent import replay

F = 1 / 60
TOMOE = 1120830
LEAD_MS = 100.0


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def raw(ring):
    """The 288-byte animation record with `ring` (newest first) as its ten entries."""
    b = bytearray(288)
    for slot in range(10):
        struct.pack_into("<i", b, 0x20 + 0x14 * slot, -1)
    for i, (a, tb, ta) in enumerate(ring[:10]):
        struct.pack_into("<iff", b, 0x20 + 0x14 * (9 - i), a, tb, ta)     # write position 0: the newest is slot 9
    struct.pack_into("<i", b, 0xE8, 0)
    return b.hex()


class Log:
    """Companion rows of one Tomoe instance, one sample after every game frame unless `sample=False`."""

    def __init__(self, t0=1000.0, chr_="0xA", entity=TOMOE, ring=None):
        self.t, self.chr, self.entity = t0, chr_, entity
        self.ring = list(ring or [])
        self.at = {}                # animation -> its time after the last frame
        self.rows = []

    def frame(self, *anims, restart=(), sample=True):
        """One game frame in which each of `anims` advances by F; a new one (or one in `restart`) starts at 0."""
        now = {}
        for a in anims:
            tb = 0.0 if a in restart or a not in self.at else self.at[a]
            now[a] = tb + F
            self.ring.insert(0, (a, f32(tb), f32(now[a])))
        del self.ring[10:]
        self.at = now
        if sample:
            self.sample()
        return self

    def frames(self, n, *anims, every=1):
        for i in range(n):
            self.frame(*anims, sample=(i + 1) % every == 0)
        return self

    def until(self, anim, t, *others):
        """Frames until `anim` is at time t (to the frame)."""
        while self.at.get(anim, 0.0) < t - 1e-6:
            self.frame(anim, *others)
        return self

    def sample(self, dt=F):
        self.t += dt
        self.rows.append({"t_perf": f"{self.t:.4f}", "who": "boss", "entity": str(self.entity), "chr": self.chr,
                          "raw": raw(self.ring)})


def run(rows, lead_ms=LEAD_MS):
    stats = Counter()
    samples = list(replay.to_samples(rows, stats))
    tracker = replay.make_tracker(lead_ms)
    events, settlement = replay.replay(samples, tracker)
    stats.update(tracker.stats)
    return events, settlement, stats


def by_threat(events, settlement):
    return replay.threats(events, settlement)


def test_a_restart_from_zero_is_a_new_playback():
    log = Log().frames(30, 405010).until(3004, 0.3)
    log.frame(3004, restart={3004})                    # the same animation again, from 0
    log.until(3004, 1.4).frames(20, 405010)
    events, settlement, _ = run(log.rows)
    th = by_threat(events, settlement)
    plays = sorted({k[2] for k in th if k[3] == 3004})
    assert len(plays) == 2
    first = {k[4]: e for k, e in th.items() if k[2] == plays[0]}
    second = {k[4]: e for k, e in th.items() if k[2] == plays[1]}
    assert {h: (e["cancelled"].note, "warning" in e) for h, e in first.items()} == {1: ("", False), 2: ("", False)}
    assert all("warning" in e and "reached" in e for e in second.values())


def test_time_going_back_inside_one_entry_is_a_restart():
    log = Log().frames(10, 405010).until(3004, 0.4)
    log.ring.insert(0, (3004, f32(log.at[3004]), f32(F)))  # one entry whose time goes from 0.4 back to F
    log.at = {3004: F}
    log.sample()
    log.until(3004, 1.4).frames(20, 405010)
    events, settlement, _ = run(log.rows)
    th = by_threat(events, settlement)
    plays = sorted({k[2] for k in th if k[3] == 3004})
    assert len(plays) == 2
    assert [e["cancelled"].note for k, e in th.items() if k[2] == plays[0]] == ["restarted", "restarted"]
    assert all("reached" in e for k, e in th.items() if k[2] == plays[1])


def test_a_warning_then_a_cancel_keeps_the_warning():
    log = Log().frames(10, 405010).until(3004, 0.75).frames(30, 3101)
    events, settlement, _ = run(log.rows)
    th = by_threat(events, settlement)
    hit1, hit2 = (e for k, e in th.items() if k[3] == 3004)
    assert hit1["warning"].sample < hit1["cancelled"].sample
    assert hit1["cancelled"].note == "after_warning" and "reached" not in hit1
    assert "warning" not in hit2 and hit2["cancelled"].note == ""
    c = replay.counts(events, settlement)
    assert (c["warnings"], c["cancelled"], c["cancelled_after_warning"]) == (1, 2, 1)


def test_one_frame_without_an_entry_is_not_a_stop():
    log = Log().frames(10, 405010).until(3004, 0.3, 9600)
    t3004 = log.at[3004]
    log.frame(9600)                                     # a read between the two writes of one frame: 9600 only
    log.ring.insert(0, (3004, f32(t3004), f32(t3004 + F)))   # the frame's other write
    log.at[3004] = t3004 + F
    log.sample()
    log.until(3004, 1.4, 9600)
    events, settlement, _ = run(log.rows)
    assert not [e for e in events if e.kind == "cancelled"]
    assert [e.kind for e in events if e.threat[3] == 3004 and e.kind != "candidate"] == \
        ["warning", "reached", "warning", "reached"]


def test_a_skipped_lead_zone_is_late():
    log = Log().frames(10, 405010)
    log.frames(90, 3004, every=4)                       # samples 4 frames (67 ms) apart, lead 30 ms
    events, settlement, _ = run(log.rows, lead_ms=30)
    late = [e for e in events if e.kind == "late"]
    assert [(e.threat[4], e.note) for e in late] == [(1, "lead_skipped"), (2, "lead_skipped")]
    assert not [e for e in events if e.kind == "warning"]


def test_same_past_different_futures():
    past = Log().frames(10, 405010).until(3068, 1.0)
    fork = len(past.rows)
    a = Log(t0=past.t, ring=past.ring)                   # the combo goes on
    a.at = dict(past.at)
    a.until(3068, 1.5)
    b = Log(t0=past.t, ring=past.ring)                   # the boss is parried instead
    b.at = dict(past.at)
    b.frames(30, 3101)
    ev_a, _, _ = run(past.rows + a.rows)
    ev_b, _, _ = run(past.rows + b.rows)
    assert [e for e in ev_a if e.sample < fork] == [e for e in ev_b if e.sample < fork]
    assert [e.kind for e in ev_a if e.sample >= fork] == ["warning", "reached"]
    assert [(e.kind, e.threat[4], e.note) for e in ev_b if e.sample >= fork] == [("cancelled", 2, "")]


def test_a_new_instance_is_a_new_fight():
    one = Log().frames(10, 405010).until(3004, 0.5)
    two = Log(t0=one.t, chr_="0xB").frames(10, 405010).until(3004, 1.4)
    events, settlement, _ = run(one.rows + two.rows)
    th = by_threat(events, settlement)
    assert {k[0] for k in th} == {1, 2}
    assert [e["unresolved"].note for k, e in th.items() if k[0] == 1] == ["fight_ended", "fight_ended"]
    assert all("reached" in e for k, e in th.items() if k[0] == 2)
