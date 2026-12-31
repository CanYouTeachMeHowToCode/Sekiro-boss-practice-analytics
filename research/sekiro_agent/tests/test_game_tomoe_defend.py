"""The fight program from the first sample to the summary, against the simulated fight; the hits are read back by the product's
own analysis. No game, no window and no real key."""
import csv
import json

from arena import Arena
import pytest
from research.sekiro_agent import wolf_state
from research.sekiro_agent.game_key import tomoe_defend as game
from research.sekiro_agent.game_key.tomoe_3004 import Finger
from sekiro_analysis.gamelog import responses

SWING = 50300000


def play(tmp_path, arena):
    log = tmp_path / "session.csv"
    with open(log, "x", encoding="utf-8", newline="") as f:
        blows = game.fight(arena, arena, f, lambda: False, lambda: arena.t + 0.001)
    return game.results(log, arena.done, blows)


def test_a_fight_is_deflected_recorded_and_told(tmp_path):
    a = Arena([(1.0, 3000), (3.0, 3068), (4.75, 3092), (11.0, 3015), (13.0, 3009), (16.0, 3004)], seed=3)
    rows = play(tmp_path, a)
    met = [r for r in rows if r["what"] != "missed him"]
    assert len(met) == len(a.results) == 12 and {r["by"] for r in met} == {"program"} and all(r["pressed"] for r in met)
    assert [(r["anim"], r["blow"], r["why"]) for r in rows if r not in met] == [(3092, 4, "far")]
    text = game.tell(rows)
    assert "有 12 下碰到了狼，程序完美弹开 12 下（100%）" in text and "飞渡浮舟 8/8" in text and "\n  0:" not in text


def test_arrows_are_deflected_counted_apart_and_told(tmp_path):
    a = Arena([(1.0, 3018), (4.0, 3000), (6.0, 3036), (9.0, 3014)], wolf=[(8.9, SWING)], seed=1, dist=lambda t: 2.0 if 3.5 < t < 5 else 6.0)
    rows = play(tmp_path, a)
    assert [(r["anim"], r["blow"], r["what"], r["by"]) for r in rows] == [
        (3018, 1, "deflect", "program"), (3018, 2, "deflect", "program"), (3000, 1, "deflect", "program"),
        (3036, 1, "deflect", "program"), (3036, 2, "deflect", "program"), (3014, 1, "hit", None)]
    text = game.tell(rows)
    assert "他的普通攻击有 1 下碰到了狼，程序完美弹开 1 下（100%）" in text and "他的箭有 5 支碰到了狼，程序完美弹开 4 支（80%）" in text
    assert "普通射箭攻击第 1 箭，挨打（你在出刀）" in text


def test_thrusts_and_sweeps_are_answered_counted_apart_and_told(tmp_path):
    a = Arena([(1.0, 3080), (4.0, 3007), (7.5, 3000), (9.0, 3025), (12.0, 3067)], wolf=[(9.5, 250000)], seed=1)     # he drinks at 9.5
    rows = play(tmp_path, a)
    assert [(r["anim"], r["what"], r["by"]) for r in rows] == [
        (3080, "mikiri", "program"), (3007, "jump", "program"), (3000, "deflect", "program"), (3025, "hit", None), (3067, "jump", "program")]
    text = game.tell(rows)
    assert "他的突刺来了 2 次，程序识破 1 次。" in text and "他的下段来了 2 次，程序跳过 2 次。" in text
    assert "危·突刺，挨打（你在用道具）" in text and "他的普通攻击有 1 下碰到了狼，程序完美弹开 1 下（100%）" in text


def test_mortal_blades_are_dodged_counted_apart_and_told(tmp_path):
    a = Arena([(1.0, 3085), (3.2, 3086), (7.0, 3087), (10.5, 3000)], wolf=[(8.9, 250000)], seed=1, stick=213304)       # he drinks at 8.9
    rows = play(tmp_path, a)
    assert [(r["anim"], r["what"], r["by"], r["with"]) for r in rows] == [
        (3085, "dodge", "program", 213304), (3086, "dodge", "program", 213304), (3087, "hit", None, None), (3000, "deflect", "program", 50203000)]
    text = game.tell(rows)
    assert "他的不死斩来了 3 次，程序躲开 2 次。" in text and "不死斩，挨打（你在用道具）" in text and "突刺" not in text
    assert "他的普通攻击有 1 下碰到了狼，程序完美弹开 1 下（100%）" in text


def test_a_step_up_from_the_ground_is_the_programs_too(tmp_path):
    """In the first fight with dodges he lay on the ground when the Mortal Blade came, and the key made him get up with a step."""
    row, = play(tmp_path, Arena([(1.0, 3087)], wolf=[(1.2, 100300)], stick=206110))
    assert (row["what"], row["by"], row["with"]) == ("dodge", "program", 206110)


def test_a_step_to_the_side_is_told_as_the_sticks_fault(tmp_path):
    a = Arena([(1.0, 3080)], stick=213304, lag=lambda anim, blow: None)      # it steps out of the thrust's way instead of into it
    row, = play(tmp_path, a)
    assert (row["what"], row["pressed"], row["by"], row["with"]) == ("missed him", True, None, 213304)
    assert "他的突刺来了 1 次，程序识破 0 次。" in game.tell([row]) and "没识破，也没碰到狼（左摇杆没松开，垫步垫歪了）" in game.tell([row])


def test_the_owners_own_step_and_jump_are_his(tmp_path):
    a = Arena([(1.0, 3080), (4.0, 3007), (8.0, 3085)], locked=lambda t: False)
    frames, his = a.frames, {1.8: "step", 5.3: "jump", 9.75: "step"}

    def with_his_moves():
        for rows, timing in frames():
            for t in [t for t in his if a.t >= t]:
                a.push(a.t, his.pop(t))
            yield rows, timing
    a.frames = with_his_moves
    rows = play(tmp_path, a)
    assert a.done == [] and [(r["what"], r["by"]) for r in rows] == [("mikiri", "owner"), ("jump", "owner"), ("dodge", "owner")]
    text = game.tell(rows)
    assert all(f"是你自己{x}的" in text and f"程序{x} 0 次" in text for x in ("识破", "跳过", "躲开"))


def test_the_fight_starts_only_once_the_keys_have_passed(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(game.po, "open_game", lambda only_look=False: object())
    monkeypatch.setattr("builtins.input", lambda *_: 1 / 0)
    assert not game.keys_tried() and game.main([]) == 1 and "请先双击桌面上的“试垫步和跳跃”" in capsys.readouterr().out
    for name, passed in (("1-keys", False), ("2-keys", True)):
        folder = tmp_path / "A2-game" / name
        folder.mkdir(parents=True)
        (folder / "record.json").write_text(json.dumps({"passed": passed}))
        assert game.keys_tried() is passed
    try:
        game.main([])
    except ZeroDivisionError:               # it went on to the owner's Enter
        return
    raise AssertionError


def test_a_blow_he_could_not_guard_is_told_with_the_reason(tmp_path):
    rows = play(tmp_path, Arena([(1.0, 3000), (3.0, 3000)], wolf=[(2.95, SWING)]))
    assert [(r["what"], r["by"]) for r in rows] == [("deflect", "program"), ("hit", None)]
    assert "程序完美弹开 1 下（50%）" in game.tell(rows) and "挨打（你在出刀）" in game.tell(rows)


@pytest.mark.parametrize("came, lost, why", [((3, 3, 5, 4, 3, 4, 6), 6, "来不及"), ((1, 1, 2, 1, 0, 1, 3), 5, "没赶上")])
def test_a_blow_too_close_behind_the_last_is_told_as_such(tmp_path, came, lost, why):
    """Two recorded passages of his seven blows in which the sixth came 19 frames after the fifth."""
    a = Arena([(1.0, 3092)], seed=1)
    a.lag = a.passage(came)
    rows = play(tmp_path, a)
    assert [(r["blow"], r["what"]) for r in rows if r["what"] != "deflect"] == [(lost, "guard")]
    assert f"第 {lost} 下，只是格挡（离上一下太近，{why}）" in game.tell(rows)


def test_a_step_that_a_drink_held_up_is_told_as_such(tmp_path):
    """The one thrust that hit in the first fight with steps: he had begun to drink a frame before it."""
    row, = play(tmp_path, Arena([(1.0, 3008)], wolf=[(0.983, 250000)], lag=lambda anim, blow: 0.0))
    assert (row["what"], row["pressed"], row["late"]) == ("hit", True, "item") and "挨打（你在用道具，按晚了）" in game.tell([row])


def test_the_owners_own_deflect_is_not_the_programs(tmp_path):
    a = Arena([(1.0, 3000)], locked=lambda t: False)
    frames = a.frames

    def with_his_guard():
        for rows, timing in frames():
            if abs(a.t - 1.65) < 1e-6:
                a.push(a.t)
            yield rows, timing
    a.frames = with_his_guard
    row, = play(tmp_path, a)
    assert a.done == [] and (row["what"], row["by"], row["pressed"]) == ("deflect", "owner", False)
    assert "是你自己弹开的" in game.tell([row]) and "程序完美弹开 0 下" in game.tell([row])


@pytest.mark.parametrize("full, words", [
    (["31991"] * 5 + ["22141"] * 50, "双难"), (["14378"] * 9, "普通"), (["9000"] * 9, "没认出来（巴流满血量 9000）"), ([], "没有遇到巴流")])
def test_the_difficulty_is_told_by_his_full_hp(tmp_path, full, words):
    with open(tmp_path / "s.csv", "x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["entity", "hpmax"])
        w.writeheader()
        w.writerows([{"entity": "", "hpmax": "1120"}] * 200 + [{"entity": "1120830", "hpmax": hp} for hp in full])
    assert game.difficulty(tmp_path / "s.csv").startswith(words)


def test_a_blow_out_of_reach_is_not_counted(tmp_path):
    rows = play(tmp_path, Arena([(1.0, 3000), (3.0, 3000)], lag=lambda a, b: None if a else 0, seed=2))
    assert {r["what"] for r in rows} <= {"missed him"} and "没有可以统计的" in game.tell(rows)


def test_the_run_stops_when_told_or_when_the_second_process_is_gone(tmp_path):
    a = Arena([(1.0, 3000)])
    with open(tmp_path / "a.csv", "x") as f:
        assert game.fight(a, a, f, lambda: a.t > 0.5) == [] and a.t < 0.6
    b = Arena([(1.0, 3000)])
    b.gone = True
    with open(tmp_path / "b.csv", "x") as f:
        assert game.fight(b, b, f, lambda: False) == [] and b.t < 0.1


def test_the_budget_of_a_run_is_its_own():
    assert Finger(None, None, None).budget == 40 and Finger(None, None, None, budget=game.BUDGET).budget == 3000


@pytest.mark.parametrize("late, words", [("", "按了，但没成"), ("ready", "按晚了"), ("own_attack", "你在出刀，按晚了"), ("deflect", "离上一下太近，没赶上")])
def test_a_press_that_failed_is_told_with_what_held_it_up(late, words):
    assert game.reason({"anim": 3000, "pressed": True, "with": None, "way": "raise", "why": "", "late": late}) == words


def test_every_reason_has_words():
    states = {wolf_state.classify(a) for a in responses.wolf_classes()} - {"protected"}
    assert not (states | {"", "far", "unlocked", "focus", "gap", "late", "dead"}) - set(game.WHY)
