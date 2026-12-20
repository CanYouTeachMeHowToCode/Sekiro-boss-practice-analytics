"""A1 shadow mode (shadow.py) on the Tomoe fixture and on synthetic records: the same samples and tracker as A0, a
press only when every check passed, no future in the decision path, and nothing that can press."""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

import test_synthetic as syn     # pytest puts this folder on the path (no __init__.py)

from research.sekiro_agent import a2, replay, shadow

REPO = Path(__file__).resolve().parents[3]
FIXTURE = REPO / "backend/tests/data/tomoe_mortal_blade.csv.gz"
CASTLE_PHASE_3 = 1110801        # castle Genichiro's phase 3: the same c7110 model as Tomoe


def fixture_frames():
    return list(shadow.frames(replay.LogReader(FIXTURE), Counter()))


def run(fs, attack):
    return shadow.run_frames(fs, shadow.make_shadow(attack))


def of(records, kind):
    return [r for r in records if r["kind"] == kind]


def checked(rows, locked="1", fg="1", age_ms="1.000"):
    """Synthetic rows with the lock-on, foreground and observation age read, as a live session writes them."""
    return [dict(r, locked=locked, fg=fg, age_ms=age_ms) for r in rows]


def synthetic_frames(rows):
    return list(shadow.frames(rows, Counter()))


# ---------------------------------------------------------------------------------------------------- same as A0


def test_the_frames_hold_a0s_samples():
    assert [f.sample for f in fixture_frames()] == list(replay.to_samples(replay.LogReader(FIXTURE), Counter()))


def test_the_tracker_gives_a0s_events():
    r = replay.run(FIXTURE, 100.0)
    s = shadow.make_shadow(3092)
    shadow.run_frames(fixture_frames(), s)
    assert s.counts == Counter(e.kind for e in r.events)
    assert {k: v for k, v in s.tracker.stats.items()} == {k: v for k, v in r.stats.items() if k in s.tracker.stats}


# ---------------------------------------------------------------------------------------------------- the fixture


def test_3004_cut_short_is_seen_and_dropped_without_a_press():
    records, settled = run(fixture_frames(), 3004)
    mine = [(r["kind"], r["hit"], r["note"]) for r in records if r["anim"] == 3004]
    assert mine == [("seen", 1, ""), ("seen", 2, ""), ("dropped", 1, ""), ("dropped", 2, "")]
    assert of(records, "would_press") == [] and settled == []
    assert len(of(records, "not_supported")) == 11          # every warning of the fixture is of another attack


def test_3092_would_press_seven_times_but_age_and_focus_were_not_read():
    records, _ = run(fixture_frames(), 3092)
    pressed = of(records, "would_press")
    assert [r["hit"] for r in pressed] == list(range(1, 8))
    assert all(r["press"] is False and r["blocked"] == ["age", "focus"] for r in pressed)
    assert all(r["checks"] == {"locked": True, "fresh": True, "age": None, "focus": None} for r in pressed)
    assert all(0 < r["to_go_ms"] <= 100.0 + 1 for r in pressed)
    reached = of(records, "reached")
    assert [r["hit"] for r in reached] == list(range(1, 8))
    assert all(r["after_warning_ms"] > 0 and r["warning_press"] is False for r in reached)


def test_every_prefix_gives_the_full_runs_records():
    fs = fixture_frames()
    for attack in (3004, 3092):
        full, _ = run(fs, attack)
        for k in range(1, len(fs) + 1):
            got, _ = run(fs[:k], attack)
            assert got == [r for r in full if r["sample"] <= k - 1], (attack, k)


def test_repeated_samples_change_no_decision():
    groups = []
    for row in replay.LogReader(FIXTURE):
        if not groups or groups[-1][0]["t_perf"] != row["t_perf"]:
            groups.append([])
        groups[-1].append(row)
    rows = []
    for g in groups:            # each sample read twice, the second 1 ms later
        rows += [dict(r) for r in g] + [dict(r, t_perf=f"{float(r['t_perf']) + 0.001:.4f}") for r in g]
    once, _ = run(fixture_frames(), 3092)
    twice, _ = run(synthetic_frames(rows), 3092)
    strip = lambda rs: [{k: v for k, v in r.items() if k not in ("sample", "t", "after_warning_ms", "interval_ms")}  # noqa: E731
                        for r in rs]
    assert strip(twice) == strip(once)


# ----------------------------------------------------------------------------------------------- synthetic records


def press_then(stop):
    """3004 seen from its start, warned for hit 1 (window 0.8 s), then `stop` decides what follows."""
    log = syn.Log().frames(20, 405010).until(3004, 0.72)
    return stop(log)


def test_a_press_is_withdrawn_when_the_play_stops():
    log = press_then(lambda log: log.frames(8, 405010))
    records, _ = run(synthetic_frames(checked(log.rows)), 3004)
    assert [(r["kind"], r["hit"]) for r in records if r["kind"] != "seen"] == \
        [("would_press", 1), ("withdrawn", 1), ("dropped", 2)]
    assert of(records, "would_press")[0]["press"] is True
    assert of(records, "withdrawn")[0]["note"] == "after_warning"


def test_one_past_with_two_futures_decides_the_same_until_they_part():
    cut = press_then(lambda log: log.frames(8, 405010))
    went_on = press_then(lambda log: log.until(3004, 1.4).frames(8, 405010))
    a, _ = run(synthetic_frames(checked(cut.rows)), 3004)
    b, _ = run(synthetic_frames(checked(went_on.rows)), 3004)
    common = next(i for i, (x, y) in enumerate(zip(cut.rows, went_on.rows)) if x != y)
    last = len({r["t_perf"] for r in cut.rows[:common]}) - 1
    assert [r for r in a if r["sample"] <= last] == [r for r in b if r["sample"] <= last]
    assert [r["kind"] for r in a if r["sample"] <= last] == ["seen", "seen", "would_press"]
    assert ("reached", 1) in [(r["kind"], r["hit"]) for r in b] and ("withdrawn", 1) in [(r["kind"], r["hit"]) for r in a]


def test_a_late_sample_blocks_the_press():
    log = syn.Log().frames(20, 405010).until(3004, 0.6)
    while log.at[3004] < 0.7 - 1e-6:            # game frames without a read up to hit 1's lead zone (0.8 s - 100 ms),
        log.frame(3004, sample=False)           # then the read, 70 ms after the one before
    log.sample(dt=0.07)
    log.until(3004, 1.4).frames(8, 405010)
    records, _ = run(synthetic_frames(checked(log.rows)), 3004)
    first = of(records, "would_press")[0]
    assert first["hit"] == 1 and first["press"] is False and first["blocked"] == ["fresh"]
    assert of(records, "would_press")[1]["press"] is True          # hit 2 comes on a fresh sample


def test_a_boss_not_locked_on_blocks_the_press():
    log = syn.Log().frames(20, 405010).until(3004, 1.4).frames(8, 405010)
    records, _ = run(synthetic_frames(checked(log.rows, locked="0")), 3004)
    assert [r["blocked"] for r in of(records, "would_press")] == [["locked"], ["locked"]]


def test_castle_genichiros_c7110_is_not_tomoe():
    log = syn.Log(entity=CASTLE_PHASE_3).frames(20, 405010).until(3004, 1.4).frames(8, 405010)
    records, settled = run(synthetic_frames(checked(log.rows)), 3004)
    assert records == [] and settled == []


# -------------------------------------------------------------------------------------------------- nothing sent


SENDS = ("SendInput", "keybd_event", "mouse_event", "PostMessage", "SendMessage", "vgamepad", "ViGEm", "XInputSetState",
         "WriteProcessMemory", "PROCESS_VM_WRITE", "VirtualAllocEx", "CreateRemoteThread",
         "GetAsyncKeyState", "GetKeyState", "GetKeyboardState", "SetWindowsHookEx", "RegisterRawInputDevices",
         "pyautogui", "pynput")


def scan_live_sources():
    # Importing a2 loads the local gamelog dependencies. The two Windows-only
    # imports are intentionally scanned as text even on a non-Windows runner.
    sources = set(Path(a2.__file__).resolve().parent.glob("*.py"))
    sources.update(REPO / "research/game_state" / name for name in ("sekiro_state.py", "game_status.py"))
    sources.update(Path(module.__file__).resolve() for name, module in tuple(sys.modules.items())
                   if (name == "sekiro_analysis" or name.startswith("sekiro_analysis."))
                   and getattr(module, "__file__", None))
    user32 = set()
    for path in sorted(sources):
        text = path.read_text(encoding="utf-8")
        assert not [w for w in SENDS if w in text], path.name
        user32.update(re.findall(r"user32\.(\w+)", text))
    return user32


def test_nothing_in_the_agent_or_its_reader_can_press_or_write():
    assert scan_live_sources() == {"GetForegroundWindow", "GetWindowThreadProcessId"}


@pytest.mark.parametrize("source", [
    "research/game_state/game_status.py", "research/game_state/sekiro_state.py",
    "analysis/sekiro_analysis/gamelog/fights.py", "analysis/sekiro_analysis/gamelog/responses.py",
])
def test_scanner_detects_a_forbidden_symbol_in_live_dependencies(source, monkeypatch):
    original = Path.read_text

    def with_marker(path, *args, **kwargs):
        text = original(path, *args, **kwargs)
        return text + "\n# " + SENDS[0] if path == REPO / source else text

    monkeypatch.setattr(Path, "read_text", with_marker)
    with pytest.raises(AssertionError, match=Path(source).name):
        scan_live_sources()


def test_no_record_was_sent():
    for attack in (3004, 3092):
        records, settled = run(fixture_frames(), attack)
        assert records and all(r["sent"] is False and r["player_input"] == "not_observed" for r in [*records, *settled])


# --------------------------------------------------------------------------------------------- live against replay


class FakeReader:
    """The fixture as a live reader gives it: one frame of rows at a time, the foreground read, its slot, made-up read
    times."""

    def __init__(self):
        self.groups = []
        for row in replay.LogReader(FIXTURE):
            if not self.groups or self.groups[-1][0]["t_perf"] != row["t_perf"]:
                self.groups.append([])
            self.groups[-1].append({k: row.get(k, "") for k in shadow.FIELDS if k not in ("fg", "slot")} | {"fg": "1"})

    def frames(self):
        for i, g in enumerate(self.groups):
            t = 100.0 + i / 60
            yield [dict(r, slot=str(i)) for r in g], shadow.ReadTiming(i, t, t, t + 0.002)


def test_a_live_session_replays_to_the_same_records(tmp_path):
    ticks = iter(100.0 + i * 1e-4 for i in range(10 ** 6))
    summary = shadow.run_live(FakeReader(), tmp_path, attack=3092, say=lambda s: None, clock=lambda: next(ticks))
    live = [json.loads(x) for x in (tmp_path / summary["files"]["decisions"]).read_text(encoding="utf-8").splitlines()]
    records, settled, _, _ = shadow.offline(tmp_path / summary["files"]["session"], 3092)
    assert shadow.first_difference(live, [*records, *settled]) is None
    pressed = of(live, "would_press")
    assert len(pressed) == 7 and all(r["press"] is True and "latency_ms" in r for r in pressed)
    assert summary["sent"] == 0 and summary["would_press"] == {"total": 7, "press": 7, "blocked_by": {}}
    with open(tmp_path / summary["files"]["session"], encoding="utf-8") as fh:
        assert next(csv.reader(fh)) == shadow.FIELDS
