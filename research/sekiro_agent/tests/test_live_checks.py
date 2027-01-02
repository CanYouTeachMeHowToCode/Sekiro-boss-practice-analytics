"""A1 before its first live run (review of 2026-12-19): the live reader on a fake game and a fake clock (a boss position
that cannot be read, a late wake-up), an observation too old when checked, the attack hit by hit, and `check` on a
whole session. Nothing here touches a game, a key or a private log."""
import csv
import json
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import test_synthetic as syn            # pytest puts this folder on the path (no __init__.py)
from test_sampling import Reader120, ideal_120

from research.sekiro_agent import shadow

RAW = bytes.fromhex(syn.raw([(3004, syn.f32(0.6), syn.f32(0.6 + 1 / 120))]))


def fake_loop(n=4, positions=None, characters=None, locks=None, late_ms=(), read_ms=(0.4,), looks=None, **settings):
    """n iterations of GameReader.frames on a fake game. `positions`, `characters` and `locks` give the boss position,
    the character record (None: unreadable) and the lock-on point per read; `late_ms[i]` is how much later than asked
    the i-th sleep returns; `read_ms[i]` how long the i-th read takes (the last value repeats). `looks` gets the time of
    every look for new placements."""
    now, sleeps, reads = [1.0], iter(late_ms), [0]
    positions = iter(positions or [(1.0, 1.0, 1.0)] * n)
    characters = iter(characters or [True] * n)
    locks = iter(locks or [(1.0, 1.0, 1.0)] * n)
    live = iter([True] * n + [False])

    def sleep(seconds):
        now[0] += seconds + next(sleeps, 0.0) / 1000

    def player():
        now[0] += read_ms[min(reads[0], len(read_ms) - 1)] / 1000
        reads[0] += 1
        return {}

    def character(_):
        return dict(pos=next(positions), hp=10, hpmax=10, post=3, postmax=10) if next(characters) else None

    ss = SimpleNamespace(placement_ids=lambda: {syn.TOMOE: ["entity Tomoe"]},
                         module_regions=lambda g, c: [(2, 0x1000)] if c else [], RAW_SLOT=2, RAW_LEN=288, ENTITY=1,
                         NPC_PARAM=2, THINK_PARAM=3, dist=lambda a, b: 0.0 if a and b else float("inf"))
    game = SimpleNamespace(running=lambda: next(live, False), enemies=lambda: (looks is not None and looks.append(now[0])) or [{"chr": 10}], pid=42,
                           i32=lambda a: syn.TOMOE, player=player, lock_point=lambda: next(locks),
                           character=character, read=lambda addr, size: RAW)
    reader = shadow.GameReader(game, ss, 120, clock=lambda: now[0], sleep=sleep, **settings)
    with patch.object(shadow.ctypes, "WinDLL", create=True), patch.object(shadow, "foreground_pid", return_value=42):
        return list(reader.frames()), reader


def boss(rows):
    return [r for r in rows if r["who"] == "boss"]


# ---------------------------------------------------------------------------------------------- what cannot be read


def test_a_boss_position_that_cannot_be_read_keeps_the_read_and_blocks_the_lock():
    frames, reader = fake_loop(positions=[None, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)])
    assert [rt.slot for _, rt in frames] == [0, 1, 2, 3]
    first = boss(frames[0][0])[0]
    assert first["locked"] == "" and (first["x"], first["y"], first["z"]) == ("", "", "")
    assert first["raw"] == RAW.hex() and first["slot"] == "0"      # its animation still counts
    assert boss(frames[1][0])[0]["locked"] == "1"                   # the next read recovers
    assert reader.diag == {"boss_position_missing": 1}
    f = shadow.frame_of(0, 0.0, frames[0][0], Counter())
    assert f.locked == {syn.TOMOE: None} and len(f.sample.rows) == 1


def test_a_boss_record_or_lock_point_that_cannot_be_read_does_not_stop_the_reading():
    frames, reader = fake_loop(characters=[False, True, True, True], locks=[(1.0, 1.0, 1.0), None, None, None])
    assert [rt.slot for _, rt in frames] == [0, 1, 2, 3]
    assert boss(frames[0][0]) == [] and [r["who"] for r in frames[0][0]] == ["wolf"]
    assert boss(frames[1][0])[0]["locked"] == "0"                   # no lock-on point: not locked, which blocks too
    assert reader.diag == {"boss_record_missing": 1}


@pytest.mark.parametrize("settings, locked, often", [({}, False, 2), ({"look_s": .25}, False, 8), ({"look_s": .25}, True, 2)])
def test_a_new_body_is_looked_for_more_often_while_nobody_is_locked_on(settings, locked, often):
    looks = []
    fake_loop(n=240, locks=[(1.0, 1.0, 1.0) if locked else None] * 240, looks=looks, **settings)        # two seconds
    assert len(looks) in (often, often + 1), looks


# ----------------------------------------------------------------------------------------------------- the schedule


def test_waking_9_ms_late_skips_the_overslept_slot_instead_of_reading_twice():
    frames, _ = fake_loop(late_ms=[9.0])
    t = [rt for _, rt in frames]
    assert [(x.slot, x.skipped) for x in t] == [(0, 0), (2, 1), (3, 0), (4, 0)]
    assert all(abs(x.plan - (1.0 + x.slot / 120)) < 1e-9 for x in t)
    assert all(b.start - a.start > 0.004 for a, b in zip(t, t[1:]))     # no back-to-back reads


def test_a_slow_read_then_a_late_wake_up_count_each_skipped_slot_once():
    frames, _ = fake_loop(n=5, read_ms=(20.0, 0.4), late_ms=[9.0])
    t = [rt for _, rt in frames]
    assert [(x.slot, x.skipped) for x in t] == [(0, 0), (2, 1), (4, 1), (5, 0), (6, 0)]
    assert sum(x.skipped for x in t) == t[-1].slot - (len(t) - 1)
    assert all(x.start - x.plan <= 1 / 240 + 1e-9 for x in t)           # never more than half a period late


# ---------------------------------------------------------------------------------------- an observation too old


class Timed(Reader120):
    """Reader120 with a chosen read time and a chosen pause before the check, per slot (ms)."""

    def __init__(self, rows, read_ms=None, pause_ms=None):
        super().__init__(rows)
        self.read_ms, self.pause_ms, self.check_at = read_ms or {}, pause_ms or {}, 0.0

    def frames(self):
        prev = None
        for r in self.reads:
            plan = 100.0 + r.slot / 120
            end = plan + self.read_ms.get(r.slot, 1.0) / 1000
            self.now = end
            self.check_at = end + self.pause_ms.get(r.slot, 0.0) / 1000
            yield [dict(x) for x in r.rows], shadow.ReadTiming(r.slot, plan, plan, end,
                                                                0 if prev is None else r.slot - prev - 1)
            prev = r.slot


def live_records(tmp_path, reader, attack=3004):
    summary = shadow.run_live(reader, tmp_path, attack=attack, say=lambda s: None, hz=120,
                              clock=lambda: reader.check_at)
    lines = (tmp_path / summary["files"]["decisions"]).read_text(encoding="utf-8").splitlines()
    return summary, [json.loads(x) for x in lines]


def first_warning(records):
    return next(r for r in records if r["kind"] == "would_press")


def test_a_120_ms_read_blocks_the_press_although_the_interval_was_normal(tmp_path):
    rows = [x for x in ideal_120().rows if int(x["slot"]) <= 12]
    summary, records = live_records(tmp_path, Timed(rows, read_ms={12: 120.0}))
    w = first_warning(records)
    assert (w["slot"], w["to_go_ms"], w["interval_ms"]) == (12, 100.0, 8.3)
    assert w["age_ms"] == 120.0 and w["press"] is False and w["blocked"] == ["age"]
    assert w["checks"] == {"locked": True, "fresh": True, "age": False, "focus": True}
    assert summary["sent"] == 0 and all(r["sent"] is False for r in records)


def test_a_fast_read_with_a_stall_before_the_check_blocks_the_press(tmp_path):
    rows = [x for x in ideal_120().rows if int(x["slot"]) <= 12]
    _, records = live_records(tmp_path, Timed(rows, pause_ms={12: 60.0}))
    w = first_warning(records)
    assert w["age_ms"] == 61.0 and w["blocked"] == ["age"]


@pytest.mark.parametrize("pause, allowed", [(49.0, True), (49.001, False)])
def test_the_age_limit_is_50_ms_inclusive_and_the_replay_checks_the_recorded_age(tmp_path, pause, allowed):
    rows = [x for x in ideal_120().rows if int(x["slot"]) <= 12]
    summary, records = live_records(tmp_path, Timed(rows, pause_ms={12: pause}))
    w = first_warning(records)
    assert w["age_ms"] == round(1.0 + pause, 3) and w["press"] is allowed
    replayed, settled, _, _ = shadow.offline(tmp_path / summary["files"]["session"], 3004)
    assert shadow.first_difference(records, [*replayed, *settled]) is None


def test_the_replay_decides_from_the_recorded_age_not_from_the_live_answer(tmp_path):
    rows = [x for x in ideal_120().rows if int(x["slot"]) <= 12]
    summary, records = live_records(tmp_path, Timed(rows))
    assert first_warning(records)["press"] is True
    session = tmp_path / summary["files"]["session"]
    text = session.read_text(encoding="utf-8").splitlines()
    head = text[0].split(",")
    col, slot = head.index("age_ms"), head.index("slot")
    changed = [",".join(c if i != col or line.split(",")[slot] != "12" else "75.000" for i, c in
                        enumerate(line.split(","))) for line in text[1:]]
    session.write_text("\n".join([text[0], *changed]) + "\n", encoding="utf-8")
    replayed, _, _, _ = shadow.offline(session, 3004)
    assert first_warning(replayed)["press"] is False and first_warning(replayed)["blocked"] == ["age"]


# --------------------------------------------------------------------------------------------- the attack per hit


def test_warnings_and_allowed_presses_are_counted_apart():
    pairs = []
    for fg in ("1", "0"):
        rows = [dict(r, fg=fg, age_ms="1.000") for r in ideal_120().rows]
        records, settled = shadow.run_frames(shadow.frames(rows, Counter()), shadow.make_shadow())
        table = shadow.hit_table(shadow.attack_hits([*records, *settled], 3004))["all"]
        pairs.append((table["would_press"], table["allowed"], table["reached_after_allowed"],
                      table["reached_after_blocked"]))
        assert all(r["sent"] is False for r in records)
    assert pairs == [(2, 2, 2, 0), (2, 0, 0, 2)]


def test_reached_says_how_long_after_the_warning_and_whether_it_was_allowed():
    rows = [dict(r, age_ms="1.000") for r in ideal_120().rows]
    records, _ = shadow.run_frames(shadow.frames(rows, Counter()), shadow.make_shadow())
    reached = [r for r in records if r["kind"] == "reached"]
    assert [(r["hit"], r["after_warning_ms"], r["warning_press"]) for r in reached] == [(1, 100.0, True), (2, 100.0, True)]
    assert "after_press_ms" not in reached[0]
    old = [dict(r, after_press_ms=r.pop("after_warning_ms")) for r in [dict(x) for x in reached]]  # an older file
    assert [h["after_warning_ms"] for h in shadow.attack_hits(old, 3004).values()] == [100.0, 100.0]


def test_samples_and_slots_stay_mapped_after_skipped_slots(tmp_path):
    rows = [x for x in ideal_120().rows if not 5 <= int(x["slot"]) <= 9]
    reader = Timed(rows)
    summary, records = live_records(tmp_path, reader)
    with open(tmp_path / summary["files"]["timing"], encoding="utf-8") as fh:
        timing = {int(t["sample"]): int(t["slot"]) for t in csv.DictReader(fh)}
    assert timing[5] == 10                                          # sample 5 is slot 10 after slots 5-9
    assert all(r["slot"] == timing[r["sample"]] for r in records if not r.get("settlement"))


# -------------------------------------------------------------------------------------------------------- check


def test_check_passes_a_session_with_an_allowed_hit_that_was_reached(tmp_path):
    reader = Timed(ideal_120().rows)
    live_records(tmp_path, reader)
    r = shadow.check(tmp_path, say=lambda s: None)
    assert r["verdict"] == shadow.PASS and len(r["allowed_then_reached"]) == 2
    assert r["per_hit"]["all"]["allowed"] == 2 and (tmp_path / f"check_{r['session']}.json").is_file()
    assert (tmp_path / f"paired_{r['session']}" / "paired_report.md").is_file()


def test_check_says_the_attack_was_not_covered_when_it_was_cut(tmp_path):
    live_records(tmp_path, Timed(ideal_120(cut_at=0.75).rows))
    r = shadow.check(tmp_path, say=lambda s: None)
    assert r["verdict"] == shadow.NOT_COVERED and "withdrawn 1" in r["reasons"][0]


def test_check_reports_a_replay_difference_and_a_missing_file(tmp_path):
    summary, records = live_records(tmp_path, Timed(ideal_120().rows))
    decisions = tmp_path / summary["files"]["decisions"]
    first_warning(records)["press"] = False
    decisions.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    r = shadow.check(tmp_path, say=lambda s: None)
    assert r["verdict"] == shadow.PROBLEM and r["reasons"][0].startswith("the replay differs at record")
    (tmp_path / summary["files"]["timing"]).unlink()
    r = shadow.check(tmp_path, say=lambda s: None)
    assert r["verdict"] == shadow.PROBLEM and r["reasons"] == ["missing files: ['timing']"]
