"""The test of the fight program's keys against the simulated Wolf of test_game_press_once. No game, no window, no real key."""
import json

import pytest

import test_synthetic as syn
from research.sekiro_agent import defend, opening_table
from research.sekiro_agent.game_key import press_once as po
from research.sekiro_agent.game_key import boss_fight
from research.sekiro_agent.game_key import try_keys as game
from test_game_press_once import LOWER, RAISE, Sim

MEASURE = game.measure
DOES = {"guard": [(0, RAISE), (0.25, LOWER), (0.55, po.IDLE)], "jump": [(0, 201001), (0.17, 201011), (0.98, 201050), (1.3, po.IDLE)],
        "back": [(0, 101)], "forward": [(0, 400)], "attack": [(0, 50300000), (0.22, 50300100), (1.9, po.IDLE)]}
DANCE = [(0, 110316700), (0.42, 110316710), (2.12, 110316730), (2.27, 110316740), (2.9, po.IDLE)]


class Keys(Sim):
    """Wolf does what the key says; deaf: the keys the game was not told about; late: s added to the usual two frames; art: what K with U gives;
    slurs: the game takes U right after K for both at once."""

    def __init__(self, deaf=(), late=0.0, art=DANCE, slurs=False):
        super().__init__()
        self.deaf, self.late, self.art, self.slurs, self.held, self.downs = deaf, late, art, slurs, set(), []

    def send(self, up, key="guard"):
        self.sent.append((key, "up" if up else "down"))
        self.downs += [] if up else [(key, self.t)]
        does = DOES.get(key, [(0, 213301 if "back" in self.held else 213300), (0.7, po.IDLE)])
        if key == "attack" and ("guard" in self.held or self.slurs and self.downs[-2][0] == "guard"):
            does = self.art
        if key not in self.deaf and (not up or key == "forward"):
            self.plan += [(self.t + 2 * syn.F + self.late + after, a) for after, a in ([(0, po.IDLE)] if up else does)]
            self.held.add(key)
        self.held -= {key} if up else set()
        return 1


def run(sim):
    pauses = iter([0.400, 0.407, 0.413, 0.419] * 6)
    return MEASURE(sim, sim, sim, sim.clock, sim.sleep, lambda a, b: next(pauses))


def test_every_key_passes_when_wolf_does_as_he_is_told_at_once():
    sim = Keys()
    rows, end = run(sim)
    one = [("back", "down"), ("step", "down"), ("step", "up"), ("back", "up")] + [(k, x) for k in ("forward", "attack", "jump", "guard") for x in ("down", "up")] + \
        [("guard", "down"), ("attack", "down"), ("attack", "up"), ("guard", "up")] + [(k, x) for k in ("guard", "attack") for x in ("down", "up")]
    assert end == "done" and game.passed(rows) and sim.sent == one * 3
    assert all(33 <= r["ms"] <= 52 for r in rows) and max(game.SLOWEST_MS[k] for k in ("step back", "jump", "dance")) / 1000 < boss_fight.MOVE_S[1]
    after = [t - before for (k, before), (then, t) in zip(sim.downs, sim.downs[1:]) if (k, then) == ("guard", "attack")]
    assert after == [pytest.approx(x, abs=.004) for x in (po.LEAD_S, defend.FREE_S)] * 3        # with K, and as soon after K as in a fight
    text = game.tell(rows, end)
    assert all(f"{x}：按了 3 次，狼做了 3 次" in text for x in ("往后垫步（S 加 L）", "往前走（W）", "出刀（U）", "跳跃（J）", "防御（K）", "放樱舞（K 加 U）",
                                                     "出普通的一刀（松开 K 马上按 U）")) and "所有按键都通过了" in text


def test_w_is_held_long_enough_to_see_him_go_and_the_second_process_hears_of_it():
    sim, told = Keys(), []
    sim.tell = lambda word: told.append((word, sim.t))
    rows, _ = run(sim)
    walks = [r for r in rows if r["key"] == "forward"]
    assert all(r["up"][0] - r["down"][0] == pytest.approx(game.HOLD_S["forward"], abs=.001) for r in walks)
    for r in walks:
        heard = [t for w, t in told if w == b"D" and t <= r["up"][0]]
        assert all(b - a < po.CAP_S for a, b in zip(heard, heard[1:] + [r["up"][0]]) if a >= r["down"][0] - .001)


def test_the_swing_may_not_be_slower_than_the_table_of_openings_allows_for():
    assert game.SLOWEST_MS["attack"] / 1000 <= opening_table.KEY_S + opening_table.FRAME
    rows, end = run(Keys(late=0.045))
    assert end == "done" and not game.passed(rows) and min(r["ms"] for r in rows) > 70 and "先别去打" in game.tell(rows, end)


@pytest.mark.parametrize("deaf, presses, words", [
    ("jump", 11, "跳跃（J）：按了 2 次，狼都没有跳跃。请到游戏的键盘设置里确认跳跃是 J，再双击重来。"),
    ("back", 8, "请到游戏的键盘设置里确认后退是 S、垫步是 L，再双击重来。如果已经是了，就换个能出刀的地方。"),
    ("attack", 10, "请到游戏的键盘设置里确认攻击是 U，再双击重来。如果已经是了，就换个能出刀的地方。")])
def test_a_key_that_is_not_bound_is_named_and_the_test_ends(deaf, presses, words):
    rows, end = run(Keys(deaf=(deaf,)))
    assert end == "not taken" and not game.passed(rows) and len(rows) == presses
    text = game.tell(rows, end)
    assert words in text and ("樱舞" in text) is (deaf != "attack") and "往前走（W）：按了 2 次，狼做了 2 次" in text.replace("按了 1 次，狼做了 1 次", "按了 2 次，狼做了 2 次") and "通过" not in text


@pytest.mark.parametrize("other, presses, words", [
    ({"art": [(0, 110300000), (1.0, po.IDLE)]}, 13, "放樱舞（K 加 U）：按了 2 次，狼都没有放樱舞。请先把战技换成樱舞，再双击重来。"),
    ({"slurs": True}, 14, "出普通的一刀（松开 K 马上按 U）：按了 2 次，狼都没有出普通的一刀。请先别去打，回到 Claude 那边说一声“试过了”。")])
def test_another_art_and_one_that_comes_where_a_blow_should_are_told(other, presses, words):
    rows, end = run(Keys(**other))
    assert end == "not taken" and not game.passed(rows) and len(rows) == presses and words in game.tell(rows, end)


def test_leaving_the_window_stops_it():
    sim = Keys()
    sim.front = lambda t: t < 6.0
    rows, end = run(sim)
    assert end == "stopped" and 1 <= len(rows) < 10 and not game.passed(rows) and "中途停了" in game.tell(rows, end)
    assert sim.held == set() and sum(x == "down" for _, x in sim.sent) == sum(x == "up" for _, x in sim.sent)


@pytest.mark.parametrize("deaf, passed", [((), True), (("attack",), False)])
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
    assert json.loads(record.read_text())["passed"] is passed and ("所有按键都通过了" in text) is passed and boss_fight.keys_tried() is passed
