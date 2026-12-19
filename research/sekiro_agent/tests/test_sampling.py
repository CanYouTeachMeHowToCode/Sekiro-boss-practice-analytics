"""A1 at 60 and 120 Hz (sampling.py; shadow.py's Schedule and timing): the same recording split into its even and odd
slots on its own clock, the rows of one read kept together, pairing that does not trust playback numbers, slots
skipped instead of caught up, and nothing sent."""
import csv
import json
from collections import Counter
from pathlib import Path

import pytest
import test_synthetic as syn     # pytest puts this folder on the path (no __init__.py)

from research.sekiro_agent import replay, sampling, shadow

F120 = 1 / 120
CASTLE_PHASE_3 = 1110801
FIXTURE = Path(__file__).resolve().parents[3] / "backend/tests/data/tomoe_mortal_blade.csv.gz"


class Rec:
    """A session recording of one Tomoe instance: rows of Wolf and the boss per read, with the read's planned slot
    (slot k at k / hz seconds). Game frames and reads are written separately, so a game can run at 60 or 120 frames a
    second under either read rate. `extra` adds castle Genichiro's c7110 placement to every read."""

    def __init__(self, hz=120, t0=1000.0, extra=False):
        self.period, self.t0, self.extra = 1 / hz, t0, extra
        self.ring, self.at, self.rows = [], {}, []

    def frame(self, *anims, dt=F120, restart=()):
        now = {}
        for a in anims:
            tb = 0.0 if a in restart or a not in self.at else self.at[a]
            now[a] = tb + dt
            self.ring.insert(0, (a, syn.f32(tb), syn.f32(now[a])))
        del self.ring[10:]
        self.at = now
        return self

    def read(self, slot):
        base = {"t_perf": f"{self.t0 + slot * self.period:.4f}", "slot": str(slot), "locked": "1", "fg": "1"}
        self.rows.append({**base, "who": "wolf", "entity": "", "chr": "0x1", "raw": ""})
        self.rows.append({**base, "who": "boss", "entity": str(syn.TOMOE), "chr": "0xA", "raw": syn.raw(self.ring)})
        if self.extra:
            self.rows.append({**base, "who": "boss", "entity": str(CASTLE_PHASE_3), "chr": "0xB",
                              "raw": syn.raw([(405010, 0.0, 1 / 60)])})
        return self


def ideal_120(until=1.4, cut_at=None, extra=False):
    """The ideal 120 Hz input: one game frame per read, 3004 at animation time 0.6 + k / 120 on slot k. Hit 1's
    window (0.8 s) is 100 ms away on slot 12, i.e. 100.00 ms after the first read. `cut_at`: 3004 gives way to 405010
    at that animation time; `until`: the recording ends at that animation time (None: 3004 runs to 1.4 s, then 16
    frames of 405010)."""
    r = Rec(extra=extra)
    while r.at.get(3004, 0.0) < 0.6 - 1e-6:
        r.frame(3004)
    slot = 0
    r.read(slot)
    stop = cut_at if cut_at is not None else until
    while r.at[3004] < stop - 1e-6:
        slot += 1
        r.frame(3004).read(slot)
    if cut_at is not None or until == 1.4:
        for _ in range(16):
            slot += 1
            r.frame(405010).read(slot)
    return r


def game_60_read_twice(new_on="even"):
    """A 60 Hz game read at 120 Hz: every state is read twice; a new one first shows on even or odd slots."""
    r = Rec()
    while r.at.get(3004, 0.0) < 0.6 - 1e-6:
        r.frame(3004, dt=1 / 60)
    slot = 0 if new_on == "even" else 1
    if new_on == "odd":
        r.read(0)
    while r.at[3004] < 1.4 - 1e-6:
        r.frame(3004, dt=1 / 60).read(slot).read(slot + 1)
        slot += 2
    return r


def compared(rows):
    return sampling.compare_rows(rows)


def warning_s(r, stream, hit=1, anim=3004):
    h = next(h for h in r["found"][stream] if (h.anim, h.hit) == (anim, hit))
    return h.first["warning"].t


# ----------------------------------------------------------------------------------------- reads and the clock


def test_the_rows_of_one_read_stay_together():
    rec = ideal_120(extra=True)
    rs, slotted = sampling.reads(rec.rows, Counter())
    assert slotted and [r.slot for r in rs] == list(range(len(rs)))
    assert all(len(r.rows) == 3 and len({(x["slot"], x["t_perf"]) for x in r.rows}) == 1 for r in rs)
    samples = sampling.decode(rs, Counter())
    assert all(len(s.rows) == 2 for s in samples)                  # both boss rows of a read decoded together
    by_row = rec.rows[0::2]                                         # what splitting CSV rows would do: reads torn
    assert {r["slot"] for r in by_row} == {r["slot"] for r in rec.rows[1::2]}


def test_the_odd_phase_warns_8_33_ms_later_on_the_recordings_clock():
    r = compared(ideal_120().rows)
    assert warning_s(r, "full") == pytest.approx(0.1, abs=1e-4)      # slot 12
    assert warning_s(r, "even") == pytest.approx(0.1, abs=1e-4)      # slot 12
    assert warning_s(r, "odd") == pytest.approx(13 / 120, abs=1e-4)  # slot 13
    odd = {h["hit"]: h for h in r["hits"]["odd"]}
    assert odd[1]["diff_ms"] == pytest.approx(8.33, abs=0.1)
    assert r["against_full"]["even"]["median_diff_ms"] == 0
    # The trap: the odd slots replayed on their own, restarting the clock at their first read, warn "at 100 ms" too.
    alone = list(replay.to_samples([x for x in ideal_120().rows if int(x["slot"]) % 2 == 1], Counter()))
    events, _ = replay.replay(alone, replay.make_tracker(100.0))
    first = next(e for e in events if e.kind == "warning")
    assert first.t == pytest.approx(0.1, abs=1e-4)                  # 8.33 ms lost: a 0 ms difference


@pytest.mark.parametrize("new_on, later", [("even", "odd"), ("odd", "even")])
def test_a_60_hz_game_read_twice_repeats_states_but_warns_once(new_on, later):
    r = compared(game_60_read_twice(new_on).rows)
    assert r["streams"]["full"]["repeated"] >= r["streams"]["full"]["reads"] // 2 - 1
    for name in ("full", "even", "odd"):
        c = r["streams"][name]
        assert (c["warning"], c["reached"], c["duplicate_warnings"]) == (2, 2, 0), name
    assert r["against_full"][new_on]["median_diff_ms"] == 0
    assert r["against_full"][later]["median_diff_ms"] == pytest.approx(8.33, abs=0.1)


# --------------------------------------------------------------------------------------- interruptions and gaps


def test_a_play_cut_after_its_warning_is_cancelled_in_every_stream():
    r = compared(ideal_120(cut_at=0.75).rows)
    for name in ("full", "even", "odd"):
        by = {(h.anim, h.hit): h for h in r["found"][name]}
        assert by[(3004, 1)].first["cancelled"].note == "after_warning", name
        assert "warning" not in by[(3004, 2)].first and by[(3004, 2)].outcome == "cancelled", name
    assert r["against_full"]["odd"]["outcome_differs"] == r["against_full"]["even"]["outcome_differs"] == 0


def test_a_recording_cut_mid_play_leaves_its_hits_unresolved_in_every_stream():
    r = compared(ideal_120(until=0.75).rows)
    for name in ("full", "even", "odd"):
        assert sorted((h.hit, h.outcome, h.first["unresolved"].note) for h in r["found"][name]) == \
            [(1, "unresolved", "end_of_input,after_warning"), (2, "unresolved", "end_of_input")], name


def test_skipped_slots_stay_gaps_on_the_recordings_clock():
    rows = [x for x in ideal_120().rows if not 40 <= int(x["slot"]) <= 45]
    rs, _ = sampling.reads(rows, Counter())
    after = next(r for r in rs if r.slot == 46)
    assert after.t == pytest.approx(46 / 120, abs=1e-4)
    r = compared(rows)
    s = r["streams"]
    assert r["skipped_slots"] == 6 and s["full"]["reads"] == len(rs) == s["even"]["reads"] + s["odd"]["reads"]
    for name in ("full", "even", "odd"):
        assert {(h.hit, h.outcome) for h in r["found"][name]} == {(1, "reached"), (2, "reached")}, name


# ---------------------------------------------------------------------------------------------------- pairing


def test_the_same_animation_twice_pairs_each_play_with_its_own():
    rec = ideal_120()
    slot = int(rec.rows[-1]["slot"])
    rec.frame(3004, restart=(3004,))
    while rec.at[3004] < 1.4 - 1e-6:
        slot += 1
        rec.read(slot).frame(3004)
    for _ in range(16):
        slot += 1
        rec.frame(405010).read(slot)
    r = compared(rec.rows)
    for name in ("even", "odd"):
        a = r["against_full"][name]
        assert (a["matched"], a["unmatched_full"], a["unmatched_this"]) == (4, 0, 0), name
        starts = sorted({h["play_start_s"] for h in r["hits"][name]})
        assert len(starts) == 2 and starts[1] - starts[0] > 1.0, name


def hit(playback, start, anim=3004, number=1):
    return sampling.Hit((1, syn.TOMOE, playback, anim, number), syn.TOMOE, anim, number, start)


def test_pairing_goes_by_the_play_not_its_number():
    full = [hit(5, 10.0), hit(6, 11.0), hit(7, 12.0)]
    other = [hit(4, 10.01), hit(5, 12.005)]                         # missed the play at 11.0: numbers shifted
    pairs, lost, extra = sampling.pair(full, other)
    assert [(f.start, o.start) for f, o in pairs] == [(10.0, 10.01), (12.0, 12.005)]
    assert [f.start for f in lost] == [11.0] and extra == []
    assert sum(f.key != o.key for f, o in pairs) == 2
    assert sampling.pair([hit(1, 10.0)], [hit(1, 10.1)])[0] == []   # 100 ms apart: not the same play


# ----------------------------------------------------------------------------------------------- prefixes


def test_every_prefix_of_each_stream_gives_that_streams_events():
    rows = ideal_120(cut_at=0.75).rows
    samples = sampling.decode(sampling.reads(rows, Counter())[0], Counter())
    for name, keep in sampling.STREAMS:
        mine = [s for s in samples if keep(s.index)]
        full, _ = replay.replay(mine, replay.make_tracker(100.0))
        for k in range(1, len(mine) + 1):
            got, _ = replay.replay(mine[:k], replay.make_tracker(100.0))
            assert got == [e for e in full if e.sample <= mine[k - 1].index], (name, k)


def test_the_fixture_split_matches_a0s_sparse_check():
    r = sampling.paired(FIXTURE)
    assert r["slots_from"].startswith("t_perf runs") and r["skipped_slots"] is None
    for name in ("full", "even", "odd"):
        c = r["streams"][name]
        assert (c["candidates"], c["warning"], c["reached"], c["cancelled"], c.get("late", 0)) == (13, 11, 11, 2, 0)
    assert (r["against_full"]["even"]["shortest_lead_ms"], r["against_full"]["odd"]["shortest_lead_ms"]) == (83.0, 82.1)


# --------------------------------------------------------------------------------------------- live schedule


def test_the_schedule_skips_overdue_slots_instead_of_bursting():
    s = shadow.Schedule(120, 0.0)
    p = s.period
    assert s.next_after(0, 0.001) == (1, 0)
    assert s.next_after(1, 2.3 * p) == (2, 0)                       # 0.3 period late: read it now
    assert s.next_after(1, 4.7 * p) == (5, 3)                       # 2, 3 and 4 skipped, 5 is ahead
    assert s.planned(5) > 4.7 * p
    with pytest.raises(ValueError):
        shadow.Schedule(240, 0.0)


class Reader120:
    """A recording as the live loop gets it: its reads with slot times on the planned grid (1 ms to read), and the
    slots the recording lacks reported as skipped before the next."""

    def __init__(self, rows):
        self.reads, _ = sampling.reads(rows, Counter())
        self.now = 0.0

    def frames(self):
        prev = None
        for r in self.reads:
            plan = 100.0 + r.slot / 120
            self.now = plan + 0.0012
            yield [dict(x) for x in r.rows], shadow.ReadTiming(r.slot, plan, plan + 0.0002, plan + 0.0012,
                                                                0 if prev is None else r.slot - prev - 1)
            prev = r.slot


def test_a_120_hz_session_times_every_read_and_replays_to_its_records(tmp_path):
    rows = [x for x in ideal_120().rows if not 40 <= int(x["slot"]) <= 45]
    reader = Reader120(rows)
    cpu = iter(i * 1e-4 for i in range(10 ** 6))
    summary = shadow.run_live(reader, tmp_path, attack=3004, say=lambda s: None, clock=lambda: reader.now + 0.0003,
                              hz=120, cpu_clock=lambda: next(cpu))
    assert summary["sample_hz"] == 120 and summary["skipped_slots"] == 6 and summary["sent"] == 0
    assert 110 < summary["actual_hz"]["overall"] < 121
    assert summary["read_to_decision_ms"]["max"] == pytest.approx(1.3, abs=0.01)
    assert summary["game_frame_time"] == "not_measured"
    with open(tmp_path / summary["files"]["timing"], encoding="utf-8") as fh:
        timing = list(csv.DictReader(fh))
    assert list(timing[0]) == shadow.TIMING_FIELDS and len(timing) == len(reader.reads)
    assert [int(t["skipped"]) for t in timing if int(t["skipped"])] == [6]
    live = [json.loads(x) for x in (tmp_path / summary["files"]["decisions"]).read_text(encoding="utf-8").splitlines()]
    records, settled, _, _ = shadow.offline(tmp_path / summary["files"]["session"], 3004)
    assert shadow.first_difference(live, [*records, *settled]) is None
    assert [r["kind"] for r in live if r["kind"] == "would_press"] == ["would_press"] * 2
    assert all(r["sent"] is False for r in live)
    again = sampling.paired(tmp_path / summary["files"]["session"])
    assert again["slots_from"] == "slot column" and again["skipped_slots"] == 6


def test_the_runs_table_lists_each_session(tmp_path):
    reader = Reader120(ideal_120().rows)
    summary = shadow.run_live(reader, tmp_path, attack=3004, say=lambda s: None, clock=lambda: reader.now, hz=120)
    table = sampling.runs_table([summary])
    assert summary["id"] in table and "| 120 / " in table and "not_measured" in table
