"""A2 reporting and live entry with synthetic observations and clocks only."""
import json
import sys
from types import SimpleNamespace

import pytest
import test_synthetic as syn
from test_a2 import FakeReader, of, run, sequence

from research.sekiro_agent import a2, deflect, evaluation, shadow
from research.sekiro_agent.deflect import Profile


def test_count_complete_pairs_separately_from_interruptions_and_each_other():
    records = []
    # Within one fight key only the playback number changes. A sim before a cut
    # must not count as partial handling of a complete pair.
    for play, groups in enumerate((sequence(cut=55), sequence(frames=30), sequence(initial=203),
                                   sequence(after=(54, (50203002,))), sequence()), 1):
        if play == 3:
            for rows in groups:
                for r in rows:
                    r["fg"] = r["age_ms"] = ""
        for r in run(groups):
            key = list(r["key"])
            key[2] = play
            records.append(dict(r, key=key))
    report = evaluation.summarize(records, [])
    assert report["coverage_by_play"] == {
        "not_reached_or_interrupted": 2, "reached_without_simulation": 1, "partial": 1, "both_simulated": 1,
    }
    assert report["coverage"] == "mixed"
    assert report["counts"]["unresolved"] == 2 and report["counts"]["cancelled"] == 1
    assert sum(evaluation.summarize([], [])["coverage_by_play"].values()) == 0
    assert "player" in report["interpretation"]["second_hit"]
    assert report["agent_deflect_rate"] is None and report["sent"] == 0


def test_contact_explanation_separates_settlement_window_and_first_matched_event():
    trace = run(sequence(50120101))
    report = evaluation.summarize(trace, [dict(hit=1, window=0.8, contact=0.833, player_response="guard")])
    lead = report["interpretation"]["sim_lead_to_human_contact_s"]
    assert all(s in lead for s in ("M8", "earliest matched event", "settlement", "-0.4 to 34.2 ms",
                                   "10 were about 33 ms", "3 about 17 ms", "96/2", "126/1", "126/2",
                                   "42/1 about 0 ms", "HP", "A0", "33–67 ms"))
    assert "2 frames after" not in lead
    hit = report["hits"][0]
    assert hit["sim_lead_to_human_contact_s"] == pytest.approx(0.833 - hit["sim_down"])


def test_first_guard_is_a_player_failure_even_with_a_second_proposal():
    trace = run(sequence(50120101))
    report = evaluation.summarize(trace, [dict(hit=1, window=0.8, contact=0.833, player_response="guard")])
    first, second = report["hits"]
    assert first["player_deflect_success"] is False
    assert second["first_plan"]["branch"] == "guard_reverse"
    assert report["agent_deflect_rate"] is None


def test_one_reached_then_cancelled_is_interrupted_even_after_a_virtual_press():
    report = evaluation.summarize(run(sequence(cut=55)), [])
    assert report["counts"]["reached"] == 1 and report["simulated_then_reached"] == 1
    assert report["coverage"] == "not_reached_or_interrupted"
    assert report["coverage_by_play"]["not_reached_or_interrupted"] == 1
    assert report["coverage_by_play"]["partial"] == 0


@pytest.mark.parametrize("n,expected", [(25, 2), (48, 1), (56, 1)])
def test_stop_sample_reason_and_strictly_later_reached_hits(n, expected):
    groups = sequence()
    groups[n][1]["locked"] = "0"
    records = run(groups)
    stop, = of(records, "stop")
    assert not [r for r in of(records, "sim_down") if r["sample"] >= n]
    latch = evaluation.summarize(records, [])["lockout"]
    assert latch["sample"] == stop["sample"] == n
    assert latch["reason"] == "locked" and latch["blocked"] == ["locked"]
    assert latch["reached_after_stop"] == expected
    assert evaluation.summarize(run(sequence()), [])["lockout"] is None


def test_stop_counts_later_attacks_but_excludes_cancelled_windows():
    groups = sequence(restart=39, frames=125)
    groups[25][0]["fg"] = "0"
    trace = run(groups)
    report = evaluation.summarize(trace, [])
    assert report["counts"]["cancelled"] == 2
    assert report["lockout"]["reached_after_stop"] == 2
    assert not of(trace, "sim_down")


def test_stop_separates_future_windows_from_those_already_simulated():
    groups = sequence()
    groups[41][0]["fg"] = "0"
    report = evaluation.summarize(run(groups), [])
    assert report["lockout"]["reached_after_stop"] == 2
    assert report["lockout"]["unsimulated_reached_after_stop"] == 1


@pytest.mark.parametrize("before,after", [(float("nan"), 0.1), (0.1, float("inf")), (-0.1, 0.0), (0.0, -1.0)])
def test_invalid_boss_time_before_arming_blocks_only_the_bad_sample(before, after):
    groups = sequence()
    groups[1][1]["raw"] = syn.raw([(3004, before, after)])
    trace = run(groups)
    bad, = of(trace, "invalid_boss_time")
    assert bad["sample"] == 1 and "invalid_boss_time" in bad["blocked"]
    assert not [r for r in of(trace, "decision") if r["sample"] == 1]
    assert not of(trace, "stop")
    assert len(of(trace, "reached")) == 2 and len(of(trace, "sim_down")) == 2
    assert evaluation.summarize(trace, [])["counts"]["invalid_boss_time"] == 1
    json.dumps(trace, allow_nan=False)


class TimedReader(FakeReader):
    def frames(self):
        for n, (rows, rt) in enumerate(super().frames()):
            slot = n if n < 10 else n + 3
            for r in rows:
                r["slot"] = str(slot)
            if n == 84:
                self.clock += 0.009
            yield rows, shadow.ReadTiming(slot, rt.start, rt.start, rt.end, 3 if n == 10 else 0)

    def snapshot(self):
        self.clock += 0.0025
        return {"settled": False, "charmless_active": None}


def test_corrupt_time_while_held_keeps_raw_capture_and_checks(tmp_path):
    raw = syn.raw([(3004, 0.6, float("nan")), (3004, -1.0, 0.6)])

    class BrokenRing(FakeReader):
        def frames(self):
            for i, (rows, rt) in enumerate(super().frames()):
                if i in (41, 42):
                    rows[1]["raw"] = raw
                yield rows, rt

    fake = BrokenRing()
    report = a2.capture(fake, tmp_path, Profile(), 60, clock=lambda: fake.clock)
    assert report["samples"] == 85 and report["end"] == "end_of_input"
    assert report["lockout"]["reason"] == "invalid_boss_time"
    assert report["lockout"]["sample"] == 41 and report["lockout"]["reached_after_stop"] == 2
    assert report["counts"]["invalid_boss_time"] == 2
    assert report["m8_masked_boss_samples"] == [41, 42]
    assert report["counts"]["sim_down"] == report["counts"]["sim_up"] == 1
    assert report["hits"][0]["sim_up"] < report["hits"][0]["scheduled_up"]
    assert (tmp_path / "session.csv").read_text().count(raw) == 2
    assert a2.check(tmp_path)["replay_identical"]
    again = a2.offline(tmp_path / "session.csv", tmp_path / "replay", Profile())
    assert again["counts"] == report["counts"] and again["m8_masked_boss_samples"] == [41, 42]


def test_sampling_report_is_derived_from_timing_and_checked(tmp_path):
    fake = TimedReader()
    result = a2.capture(fake, tmp_path, Profile(), 120, status=fake, clock=lambda: fake.clock)
    stats = result["sampling"]
    assert stats["actual_hz"] == 60 and stats["skipped_slots"] == 3
    assert stats["read_to_decision_ms"] == {"p50": 0.4, "p99": 9.4, "max": 9.4, "n": 85}
    assert stats["snapshot_ms"] == {"p50": 2.5, "p99": 2.5, "max": 2.5, "n": 2}
    assert stats["boss_present"]["actual_hz"] == stats["actual_hz"]
    assert stats["boss_present"]["read_to_decision_ms"] == stats["read_to_decision_ms"]
    assert stats["boss_present"]["skipped_slots"] == 3
    assert stats["boss_present"]["skipped_slots_after_snapshot"] == 0
    assert [s["snapshot_ms"] for s in result["settings"]] == [2.5, 2.5]
    assert a2.check(tmp_path)["replay_identical"]
    result["sampling"]["skipped_slots"] = 0
    (tmp_path / "report.json").write_text(json.dumps(result))
    with pytest.raises(ValueError, match="sampling"):
        a2.check(tmp_path)


def test_short_capture_skips_initial_slots_and_does_not_invent_a_rate(tmp_path):
    class OneRead(FakeReader):
        def frames(self):
            rows, rt = next(super().frames())
            yield [dict(r, slot="2") for r in rows], shadow.ReadTiming(2, rt.start, rt.start, rt.end, 2)

    fake = OneRead()
    result = a2.capture(fake, tmp_path, Profile(), 60, clock=lambda: fake.clock)
    assert result["sampling"]["actual_hz"] is None
    assert result["sampling"]["skipped_slots"] == 2
    assert result["sampling"]["snapshot_ms"] == {} and not result["settings"]
    boss = result["sampling"]["boss_present"]
    assert boss["start_s"] == boss["end_s"] == 0
    assert boss["actual_hz"] is None and boss["skipped_slots"] == 0
    assert boss["read_to_decision_ms"]["n"] == 1
    assert a2.check(tmp_path)["replay_identical"]


class TwoVisits(FakeReader):
    """A non-target boss between two Tomoe intervals. Slots run at 100 Hz in this fixture."""

    def frames(self):
        slots = (0, 1, 100, 102, 106, 107, 201, 310, 313, 314, 400)
        for n, rows in enumerate(sequence(frames=len(slots), cut=1)):
            slot = slots[n]
            start = 1000 + slot / 100
            for row in rows:
                row.update(slot=str(slot), t_perf=f"{start:.4f}")
            if n in (0, 1, 10):
                rows.pop()
            elif n == 6:
                rows[1]["entity"] = "1110801"  # same model, wrong encounter
            elif n == 3:
                rows[1]["raw"] = ""  # placement is present even if its animation read failed
            latency = (34, 20, 1, 2, 3, 4, 33, 5, 6, 7, 32)[n]
            self.clock = start + latency / 1000
            yield rows, shadow.ReadTiming(slot, start, start, start + 0.0002)

    def snapshot(self):
        return {}  # zero measured duration still identifies a snapshot


def test_boss_sampling_excludes_startup_and_absence_and_counts_slots_not_gaps(tmp_path):
    fake = TwoVisits()
    result = a2.capture(fake, tmp_path, Profile(), 120, status=fake, clock=lambda: fake.clock)
    assert result["format"] == "tomoe-3004-dry-v3"
    stats = result["sampling"]
    assert stats["actual_hz"] == 2.5 and stats["skipped_slots"] == 390
    assert stats["read_to_decision_ms"]["max"] == 34
    boss = stats["boss_present"]
    assert (boss["start_s"], boss["end_s"]) == (1.0, 3.14)
    assert boss["actual_hz"] == round(5 / (0.07 + 0.04), 2)
    assert boss["skipped_slots"] == 6 and boss["skip_gaps"] == 3
    assert boss["skipped_slots_after_snapshot"] == 3  # 100→102 and 310→313
    assert boss["read_to_decision_ms"] == {"n": 7, "p50": 4, "p99": 7, "max": 7}
    assert a2.check(tmp_path)["sampling"] == stats
    boss["skipped_slots_after_snapshot"] = 0
    (tmp_path / "report.json").write_text(json.dumps(result))
    with pytest.raises(ValueError, match="sampling"):
        a2.check(tmp_path)
    del stats["boss_present"]
    (tmp_path / "report.json").write_text(json.dumps(result))
    with pytest.raises(ValueError, match="sampling"):
        a2.check(tmp_path)


def test_no_target_does_not_report_an_invented_interval(tmp_path):
    class Other(FakeReader):
        def frames(self):
            for rows, rt in super().frames():
                rows[1]["entity"] = "1110801"
                yield rows, rt

    fake = Other()
    result = a2.capture(fake, tmp_path, Profile(), 60, clock=lambda: fake.clock)
    boss = result["sampling"]["boss_present"]
    assert boss["start_s"] is boss["end_s"] is boss["actual_hz"] is None
    assert boss["skipped_slots"] == boss["skipped_slots_after_snapshot"] == 0
    assert boss["read_to_decision_ms"] == {"n": 0, "p50": None, "p99": None, "max": None}
    assert a2.check(tmp_path)["sampling"] == result["sampling"]


def test_check_v2_uses_original_rules_and_returns_new_stats_without_rewriting(tmp_path, monkeypatch):
    class Previous(FakeReader):
        def frames(self):
            for i, rows in enumerate(sequence(50120105)):
                start = float(rows[0]["t_perf"])
                self.clock = start + 0.0004
                yield rows, shadow.ReadTiming(i, start, start, start + 0.0002)

    fake = Previous()
    with monkeypatch.context() as patch:
        # Simulate an old capture where 50120105 was still unverified.
        patch.delitem(deflect.GUARD_END, 50120105, raising=False)
        a2.capture(fake, tmp_path, Profile(), 60, clock=lambda: fake.clock)
    path = tmp_path / "report.json"
    report = json.loads(path.read_text())
    assert report["counts"]["sim_down"] == 1
    report["format"] = "tomoe-3004-dry-v2"
    report["sampling"].pop("boss_present", None)
    # Historical, incorrect label from the immutable v2 file.
    report["interpretation"]["sim_lead_to_human_contact_s"] = (
        "M8 contact (Wolf reaction start) minus virtual down. Reaction began about 2 frames after "
        "settlement (33–50 ms in the 14 reviewed hits).")
    path.write_text(json.dumps(report))
    original = {p: p.read_bytes() for p in tmp_path.iterdir()}
    checked = a2.check(tmp_path)
    assert checked["replay_identical"] and checked["counts"]["sim_down"] == 1
    assert checked["sampling"]["boss_present"]["read_to_decision_ms"]["n"] == 85
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == original
    assert a2.offline(tmp_path / "session.csv", tmp_path / "new", Profile())["counts"]["sim_down"] == 2
    old = report["interpretation"]["sim_lead_to_human_contact_s"]
    report["interpretation"]["sim_lead_to_human_contact_s"] = "edited"
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="description"):
        a2.check(tmp_path)
    report["interpretation"]["sim_lead_to_human_contact_s"] = old
    report["sampling"]["skipped_slots"] += 1
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="sampling"):
        a2.check(tmp_path)
    report["sampling"]["skipped_slots"] -= 1
    report["counts"]["sim_down"] = 2
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="report"):
        a2.check(tmp_path)


def test_check_rejects_changed_snapshot_duration(tmp_path):
    fake = TimedReader()
    a2.capture(fake, tmp_path, Profile(), 120, status=fake, clock=lambda: fake.clock)
    path = tmp_path / "timing.csv"
    lines = path.read_text().splitlines()
    assert lines[0].endswith(",snapshot_ms")
    lines[1] = lines[1].rsplit(",", 1)[0] + ",9.5"
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError, match="timing|sampling"):
        a2.check(tmp_path)


def test_live_waits_only_for_a_missing_game(monkeypatch, tmp_path):
    attempts, sleeps = [], []
    game = SimpleNamespace(version_ok=lambda: True)

    def connect():
        attempts.append(1)
        if len(attempts) == 1:
            raise SystemExit("sekiro.exe is not running")
        return game

    reader = SimpleNamespace(Game=connect)
    monkeypatch.setattr(a2, "sys", SimpleNamespace(platform="win32", path=[]))
    monkeypatch.setitem(sys.modules, "sekiro_state", reader)
    monkeypatch.setitem(sys.modules, "game_status", SimpleNamespace(StatusReader=lambda g: None))
    monkeypatch.setattr(a2.time, "sleep", sleeps.append)
    monkeypatch.setattr(shadow, "GameReader", lambda g, ss, hz: (g, hz))
    monkeypatch.setattr(a2, "capture", lambda source, *args, **kwargs: source)
    assert a2.live(tmp_path, Profile(), 120) == (game, 120)
    assert sleeps == [3] and len(attempts) == 2
    game.version_ok = lambda: False
    with pytest.raises(ValueError, match="1.06"):
        a2.live(tmp_path, Profile(), 60)

    def denied():
        raise SystemExit("could not open sekiro.exe for reading (error 5)")

    reader.Game = denied
    with pytest.raises(SystemExit, match="could not open"):
        a2.live(tmp_path, Profile(), 60)
    assert sleeps == [3]
