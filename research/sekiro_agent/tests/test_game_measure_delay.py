"""Thirty presses against the simulated Wolf of test_game_press_once. No game, no window and no real key."""
import pytest

import test_synthetic as syn
from research.sekiro_agent.game_key import measure_delay as md
from research.sekiro_agent.game_key import press_once as po
from test_game_press_once import Sim


def run(sim, presses=4, pause=lambda a, b: a + 0.0037 * len(b"x")):
    md.PRESSES, before = presses, md.PRESSES
    try:
        return md.measure(sim, sim, sim, sim.clock, sim.sleep, pause)
    finally:
        md.PRESSES = before


def test_every_press_is_separate_and_measured_from_its_own_call():
    sim, pauses = Sim(), iter([0.400, 0.407, 0.413, 0.419])
    rows, end = run(sim, pause=lambda a, b: next(pauses))
    s = md.summary(rows)
    assert end == "done" and sim.sent == ["down", "up"] * 4 and s["presses"] == s["accepted"] == 4
    assert 33 <= s["raise_min"] <= s["raise_median"] <= s["raise_max"] <= 52 and s["frame_ms"] == pytest.approx(1000 * syn.F, abs=0.5)
    assert set(s["raise_frames"]) <= {"2", "3"} and all(b["down"][0] - a["down"][0] > 0.55 + 0.4 for a, b in zip(rows, rows[1:]))
    assert [w for w, _ in sim.said] == [b"D", b"U"] * 4


def test_leaving_the_window_stops_it():
    sim = Sim()
    sim.front = lambda t: t < 2.0
    rows, end = run(sim, presses=30)
    assert end == "stopped" and 1 <= len(rows) <= 2 and sim.sent == ["down", "up"] * len(rows)


def test_three_presses_without_a_guard_end_it():
    sim = Sim(act=None)
    rows, end = run(sim, presses=30)
    assert end == "three presses in a row without a guard" and len(rows) == 3
    assert md.summary(rows) == {"presses": 3, "accepted": 0, "other": ["no reaction"] * 3}


def test_a_second_process_that_had_to_step_in_ends_it():
    sim = Sim()
    tell = sim.tell

    def gone(word):
        if len(sim.sent) == 4 and word == b"D":
            raise BrokenPipeError
        tell(word)
    sim.tell = gone
    rows, end = run(sim, presses=30)
    assert end == "the second process had to step in" and len(rows) == 2 and sim.sent == ["down", "up"] * 2


def test_two_writes_of_one_frame_count_once():
    looks = [(0.000, 1, "a", True), (0.010, 1, "b", True), (0.0101, 1, "c", True), (0.027, 1, "d", True), (0.028, 1, "d", True)]
    assert md.frames_after(0.001, looks) == [9.0, 26.0]
    assert po.WATCH_S >= 1.0
