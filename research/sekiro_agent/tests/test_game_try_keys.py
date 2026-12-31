"""The test of the step key and the jump key against the simulated Wolf of test_game_press_once. No game, no window, no real key."""
import json

import pytest

import test_synthetic as syn
from research.sekiro_agent.game_key import press_once as po
from research.sekiro_agent.game_key import tomoe_defend
from research.sekiro_agent.game_key import try_keys as game
from test_game_press_once import Sim

MEASURE = game.measure
DOES = {"step": [(0, 213300), (0.7, po.IDLE)], "jump": [(0, 201001), (0.17, 201011), (0.98, 201050), (1.3, po.IDLE)]}


class Keys(Sim):
    """Wolf steps and jumps; deaf: the keys the game was not told about; late: s added to the usual two frames."""

    def __init__(self, deaf=(), late=0.0):
        super().__init__()
        self.deaf, self.late = deaf, late

    def send(self, up, key="guard"):
        self.sent.append((key, "up" if up else "down"))
        if not up and key not in self.deaf:
            self.plan += [(self.t + 2 * syn.F + self.late + after, a) for after, a in DOES[key]]
        return 1


def run(sim):
    pauses = iter([0.400, 0.407, 0.413, 0.419] * 5)
    return MEASURE(sim, sim, sim, sim.clock, sim.sleep, lambda a, b: next(pauses))


def test_both_keys_pass_when_wolf_steps_and_jumps_at_once():
    sim = Keys()
    rows, end = run(sim)
    assert end == "done" and game.passed(rows) and sim.sent == [(k, x) for k in ("step", "jump") * 5 for x in ("down", "up")]
    assert all(33 <= r["ms"] <= 52 for r in rows) and game.QUICK_MS[1] / 1000 < tomoe_defend.MOVE_S[1]
    text = game.tell(rows, end)
    assert "垫步（L）：按了 5 次，狼做了 5 次" in text and "跳跃（J）：按了 5 次，狼做了 5 次" in text and "两个键都通过了" in text


def test_a_key_that_is_not_bound_is_named_and_the_test_ends():
    rows, end = run(sim := Keys(deaf=("jump",)))
    assert end == "not taken" and not game.passed(rows) and [k for k, x in sim.sent if x == "down"] == ["step", "jump", "step", "jump"]
    text = game.tell(rows, end)
    assert "请到游戏的键盘设置里把跳跃改成 J" in text and "垫步（L）：按了 2 次，狼做了 2 次" in text and "通过" not in text


@pytest.mark.parametrize("late, passed", [(0.045, True), (0.08, False)])
def test_keys_a_little_slower_than_the_guard_still_pass(late, passed):
    rows, end = run(Keys(late=late))                # the first as if the game waited for the release
    assert end == "done" and game.passed(rows) is passed and min(r["ms"] for r in rows) > 70
    assert ("先别去打" in game.tell(rows, end)) is not passed


def test_leaving_the_window_stops_it():
    sim = Keys()
    sim.front = lambda t: t < 4.0
    rows, end = run(sim)
    assert end == "stopped" and 1 <= len(rows) < 10 and not game.passed(rows) and "中途停了" in game.tell(rows, end)
    assert len(sim.sent) == 2 * len(rows)


@pytest.mark.parametrize("deaf, passed", [((), True), (("step",), False)])
def test_the_run_leaves_a_record_the_fight_program_reads(tmp_path, monkeypatch, capsys, deaf, passed):
    sim = Keys(deaf=deaf)
    sim.verdict = lambda: "released in time"
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(game.po, "open_game", lambda only_look=False: sim)
    monkeypatch.setattr(game.po, "Guard", lambda folder: sim)
    monkeypatch.setattr(game.po, "Keyboard", lambda: sim)
    monkeypatch.setattr(game.po, "wait_still", lambda eye, *a: True)
    monkeypatch.setattr(game, "measure", lambda eye, key, guard: run(sim))
    monkeypatch.setattr("winsound.Beep", lambda *_: None)
    monkeypatch.setattr("builtins.input", lambda *_: "")
    assert game.main([]) == int(not passed)
    record, = (tmp_path / "A2-game").glob("*-keys/record.json")
    text = capsys.readouterr().out
    assert json.loads(record.read_text())["passed"] is passed and ("两个键都通过了" in text) is passed
    assert ("把垫步改成 L，再双击重来。如果已经是 L，就换个能出刀的地方。" in text) is not passed
