"""The fight program from the first sample to the summary, against the simulated fight; the hits are read back by the product's
own analysis. No game, no window and no real key."""
import csv
import json
import sys
from types import SimpleNamespace

from arena import Arena
import pytest
from research.sekiro_agent import defend, wolf_state
from research.sekiro_agent.foes import CASTLE, CASTLE_3, ISSHIN, OWL, SETS, TOMOE
from research.sekiro_agent.game_key import boss_fight as game
from research.sekiro_agent.game_key.tomoe_3004 import Finger
from sekiro_analysis.gamelog import responses

SWING = 50300000


def play(tmp_path, arena, dances=False):
    log = tmp_path / "session.csv"
    with open(log, "x", encoding="utf-8", newline="") as f:
        blows = game.fight(arena, arena, f, lambda: False, lambda: arena.t + 0.001, lambda: dances)
    return game.results(log, arena.done, blows)


def test_a_fight_is_deflected_recorded_and_told(tmp_path):
    a = Arena([(1.0, 3000), (3.0, 3068), (4.75, 3092), (11.0, 3015), (13.0, 3009), (16.0, 3004)], seed=3)
    rows = play(tmp_path, a)
    assert len(rows) == 14 and {r["by"] for r in rows} == {"program"} and [(r["anim"], r["blow"]) for r in rows if not r["pressed"]] == [(3092, 4)]
    assert [(r["anim"], r["blow"]) for r in rows if r["what"] == "back"] == [(3092, 3), (3092, 4), (3009, 1)]
    assert {r["what"] for r in rows} == {"deflect", "back"} and set(a.results.values()) == {"deflect", "away", "dodged"}
    text = game.tell(rows)
    assert "有 11 下碰到了狼，程序完美弹开 11 下（100%）" in text and "飞渡浮舟 7/7" in text and "\n  0:" not in text
    assert "飞渡浮舟的第三、四下，程序垫步退开了 2 下。" in text and "他的投技来了 1 次，程序躲开 1 次。" in text


def test_the_programs_own_blows_are_counted_with_what_came_of_them(tmp_path):
    """He guards or deflects nine of them and strikes back at once; in between he takes no notice of six. None of them costs an answer."""
    a = Arena([(1.0, 405010, 30.0)], seed=1, parries=[(8400, 3068), (8500, 3050), (8401, 3030), (8501, 3063)] * 5)
    frames = a.frames
    a.frames = lambda: frames(20.0)
    rows = play(tmp_path, a)
    fight, = game.fought(tmp_path / "session.csv", a.done)
    presses = sum("down" in p and p["key"] == "attack" for p in a.done)
    assert len(rows) >= 12 and {(r["what"], r["by"]) for r in rows} == {("deflect", "program")}
    assert fight["clash"] >= 8 and presses - 1 <= fight["clash"] + fight["missed"] <= presses and "hurt" not in fight
    assert (fight["won"], fight["broken"], fight["drops"], fight["kicks"], fight["seconds"]) == (False, 0, 0, 0, pytest.approx(20, abs=.1))
    assert f"程序出刀 {fight['clash'] + fight['missed']} 次：砍中 0，被他挡开 {fight['clash']}，落空 {fight['missed']}。" in game.tell_fights([fight])


def test_a_won_fight_is_told_so_and_a_blow_that_cost_him_hp_counts_as_one():
    fight = {"fight": 1, "boss": "巴流弦一郎", "seconds": 125.2, "won": True, "broken": 1, "hurt": 7, "clash": 9, "drops": 0, "kicks": 3, "landed": 2}
    assert game.tell_fights([fight]) == \
        "第 1 局，巴流弦一郎：2 分 5 秒，赢了，一次都没掉血。程序出刀 16 次：砍中 7，被他挡开 9，落空 0。踩头 3 次，踩中 2 次。打破架势 1 次。"
    assert "2 分 0 秒，赢了，掉血 3 次。" in game.tell_fights([fight | {"drops": 3, "seconds": 119.7}])


def test_kicks_and_what_came_of_them_are_counted_and_the_jump_stays_the_programs(tmp_path):
    a = Arena([(1.0, 3007), (5.0, 3067), (9.0, 3007), (13.0, 3000)], seed=2, reels=[8050, 8300], dist=lambda t: 1.9 if t < 10.8 else 4.4)
    rows = play(tmp_path, a)
    fight, = game.fought(tmp_path / "session.csv", a.done)
    assert (fight["kicks"], fight["landed"], fight["broken"]) == (3, 2, 1) and len(a.kicks) == 2
    assert [(r["anim"], r["what"], r["by"]) for r in rows][:3] == [(3007, "jump", "program"), (3067, "jump", "program"), (3007, "jump", "program")]
    assert "他的下段来了 3 次，程序跳过 3 次。" in game.tell(rows) and "踩头 3 次，踩中 2 次。" in game.tell_fights([fight])


@pytest.mark.parametrize("works", [True, False])
def test_the_owner_is_told_when_the_lock_on_key_did_nothing(tmp_path, works):
    a = Arena([(1.0, 3000), (5.0, 3000)], locked=[False] if works else lambda t: t > 4.0)       # the owner did it in the end
    rows = play(tmp_path, a)
    log = tmp_path / "session.csv"
    assert game.lock_key_dead(log, a.done) is not works and not game.lock_key_dead(log, [])
    assert [(r["what"], r["why"]) for r in rows] == [("deflect", "" if works else "unlocked"), ("deflect", "")]


def test_arrows_are_deflected_counted_apart_and_told(tmp_path):
    a = Arena([(1.0, 3018), (4.0, 3000), (6.0, 3036), (9.0, 3014)], wolf=[(8.9, SWING)], seed=1, dist=lambda t: 2.0 if 3.5 < t < 5 else 6.0)
    rows = play(tmp_path, a)
    assert [(r["anim"], r["blow"], r["what"], r["by"]) for r in rows] == [
        (3018, 1, "deflect", "program"), (3018, 2, "deflect", "program"), (3000, 1, "deflect", "program"),
        (3036, 1, "deflect", "program"), (3036, 2, "deflect", "program"), (3014, 1, "hit", None)]
    text = game.tell(rows)
    assert "他的普通攻击有 1 下碰到了狼，程序完美弹开 1 下（100%）" in text and "他的箭有 5 支碰到了狼，程序完美弹开 4 支（80%）" in text
    assert "普通射箭攻击第 1 箭，挨打（狼在出刀）" in text


def both(first, then, start):
    """The two bodies of the castle as one fight: the second appears at `start`, and the first stands on where it was, its HP full."""
    left = []
    for rows, timing in first.frames(start):
        left = rows[1:]
        yield rows, timing
    for rows, timing in then.frames():
        at = {"t_perf": f"{float(rows[0]['t_perf']) + start:.4f}", "slot": str(int(rows[0]["slot"]) + 10_000)}
        yield [dict(r, **at) for r in (*rows, dict(left[0], x="14", locked="0"))], SimpleNamespace(start=timing.start + start)


@pytest.mark.parametrize("dances, caught, told", [(True, "dance", "程序用樱舞接住 3 次，垫步躲开 0 次。"), (False, "slip", "程序用樱舞接住 0 次，垫步躲开 3 次。")])
def test_a_castle_fight_is_answered_in_both_bodies_recorded_and_told(tmp_path, dances, caught, told):
    first = Arena([(1.0, 3000), (3.0, 3044), (6.5, 3037), (8.32, 3020), (11.0, 3023), (15.0, 3007), (19.0, 3025), (23.0, 3009)], seed=3, foe=CASTLE,
                  dist=lambda t: 5.0 if t > 22 else 2.0)
    then = Arena([(1.0, 3042), (5.0, 3039), (9.0, 3043), (13.0, 3009), (17.0, 3092)], seed=4, foe=CASTLE_3)
    now = lambda: first if first.t < 25 else then                   # noqa: E731
    hands = SimpleNamespace(press=lambda *a: now().press(*a), walk=lambda on: None, gone=False, frames=lambda: both(first, then, 25.0))
    log = tmp_path / "session.csv"
    with open(log, "x", encoding="utf-8", newline="") as f:
        blows = game.fight(hands, hands, f, lambda: False, lambda: now().t + 0.001 + 25 * (now() is then), lambda: dances)
    presses = first.done + [dict(p, down=[p["down"][0] + 25, *p["down"][1:]]) for p in then.done]
    rows = game.results(log, presses, blows)
    assert {r["by"] for r in rows} == {"program"}, [r for r in rows if r["by"] != "program"]
    what = {(r["entity"], r["anim"], r["blow"]): r["what"] for r in rows}
    assert what[str(CASTLE.entity), 3009, 1] == "deflect" and what[str(CASTLE_3.entity), 3009, 1] == "back"            # an arrow there, a grab here
    assert [what[str(CASTLE.entity), 3044, n] for n in (1, 2, 3, 4)] == ["deflect", "deflect", "deflect", "through"]
    assert [what[str(CASTLE_3.entity), a, 1] for a in (3039, 3042, 3043)] == [caught] * 3
    text = game.tell(rows)
    for words in ("鹰射的第四箭，程序垫步躲开了 1 支。", "他的雷来了 3 次，" + told, "他的投技来了 1 次，程序躲开 1 次。", "危·投技 2/2", "他的箭有 5 支碰到了狼，程序完美弹开 5 支（100%）",
                  "他的突刺来了 1 次，程序识破 1 次。", "他的下段来了 1 次，程序跳过 1 次。", "飞渡浮舟的第三、四下，程序垫步退开了 2 下。"):
        assert words in text, text
    fight, = game.fought(log, presses)
    assert fight["boss"] == "苇名城弦一郎" and "第 1 局，苇名城弦一郎：" in game.tell_fights([fight])


def test_isshins_attacks_are_read_back_and_told(tmp_path):
    spear = SETS[1] + 3000
    a = Arena([(1.0, 3013), (1.98, 3003), (5.5, 3011), (7.42, 3012), (9.5, 3045), (13.0, 3072, 1.7), (14.7, 3077), (18.5, 3015), (23.5, spear + 18),
               (27.5, spear + 21), (32.5, spear + 90), (36.5, spear + 6), (40.5, spear + 56), (45.5, spear + 22)], seed=3, foe=ISSHIN)
    rows = play(tmp_path, a, dances=True)
    met = [r for r in rows if r["what"] != "missed him"]        # 3045 and 3090: his sword and the wave are one contact, so the analysis has one too many
    assert {r["by"] for r in met} == {"program"} and len(met) + 1 == len(a.met) == 22 and {r["anim"] for r in rows if r not in met} == {3045, spear + 90}
    assert [m[1:4] for m in a.met if m[1] == 3045] == [(3045, 1, "deflect"), (3045, 3, "dodged")]           # and it does not know of his second strike
    text = game.tell(rows)
    for words in ("他的普通攻击有 6 下碰到了狼，程序完美弹开 6 下（100%）", "他的枪弹和剑气有 6 发碰到了狼，程序完美弹开 6 发（100%）。",
                  "四连火铳射击的第四发，程序垫步躲开了 1 发。", "他的突刺来了 2 次，程序识破 2 次。", "他的下段来了 2 次，程序跳过 2 次。",
                  "他的一文字二连来了 1 次，程序躲开 1 次。", "他的取枪回旋斩来了 1 次，程序躲开 1 次。", "他的雷来了 1 次，程序用樱舞接住 1 次，垫步躲开 0 次。", "他的后撤横扫来了 1 次，程序躲开 1 次。"):
        assert words in text, text
    assert "第 1 局，剑圣苇名一心：" in game.tell_fights(game.fought(tmp_path / "session.csv", a.done))


def test_owls_attacks_and_his_birds_are_read_back_and_told(tmp_path):
    a = Arena([(1.0, 3018), (5.0, 3010), (9.0, 3042, 3.0), (12.03, 3033), (17.0, 3024), (21.0, 3026), (25.0, 3036), (29.0, 3000)], seed=3, foe=OWL,
              beside=[(9.45, 3032), (10.45, 3004)])
    rows = play(tmp_path, a)
    assert {r["by"] for r in rows if r["what"] != "missed him"} == {"program"} and len(rows) == len(a.met) == 9
    assert [(r["entity"], r["what"]) for r in rows if r["anim"] == 3004] == [(str(OWL.helpers[0].entity), "jump")]
    text = game.tell(rows)
    for words in ("他的普通攻击有 1 下碰到了狼，程序完美弹开 1 下（100%）", "他的手里剑有 1 发碰到了狼，程序完美弹开 1 发（100%）", "他的手里剑 + 派生追斩来了 1 次，程序躲开 1 次。",
                  "他的爆竹来了 1 次，程序躲开 1 次。", "他的火枭来了 1 次，程序跳过 1 次。", "他的突刺来了 1 次，程序识破 1 次。", "他的下段来了 1 次，程序跳过 1 次。",
                  "他的大幅度下劈来了 1 次，程序躲开 1 次。", "他的枭之瞬移/落枭斩来了 1 次，程序躲开 1 次。"):
        assert words in text, text
    assert "第 1 局，义父：" in game.tell_fights(game.fought(tmp_path / "session.csv", a.done))


def test_every_loss_of_hp_is_told_also_one_the_products_tables_do_not_know(tmp_path):
    a = Arena([(1.0, 3000), (3.0, 3045), (9.0, 3013)], wolf=[(6.3, 250000)], seed=1, foe=ISSHIN)             # he drinks, and the second strike meets him
    frames = a.frames

    def struck():
        for (wolf, boss), timing in frames():
            yield [dict(wolf, hp="474" if a.t > 6.6 else "800"), boss], timing
    a.frames = struck
    rows = play(tmp_path, a)
    assert {(r["what"], r["by"]) for r in rows if r["what"] != "missed him"} == {("deflect", "program")} and a.results[max(a.results)] == "deflect"
    fight, = game.fought(tmp_path / "session.csv", a.done)
    assert fight["drops"] == 1 and fight["lost"] == [[pytest.approx(6.6, abs=.1), 326, "秘传·龙闪"]]
    assert "掉血 1 次" in game.tell_fights([fight]) and game.tell_fights([fight]).endswith("\n  掉血：0:06.6 326（秘传·龙闪）")


def test_a_lightning_sent_back_is_counted_and_one_he_failed_to_catch_is_told(tmp_path):
    a = Arena([(1.0, 3042), (6.0, 3039), (11.0, 3043)], wolf=[(12.5, 250000)], seed=1, foe=CASTLE_3)       # he drinks at 12.5
    frames = a.frames

    def struck():
        for (wolf, boss), timing in frames():           # the first costs him 130 of his 800 a second later
            yield [wolf, dict(boss, hp="670" if a.t > 3.7 else "800")], timing
    a.frames = struck
    rows = play(tmp_path, a, dances=True)
    assert [(r["anim"], r["what"], r["by"]) for r in rows] == [(3042, "dance", "program"), (3039, "dance", "program"), (3043, "hit", None)]
    fight, = game.fought(tmp_path / "session.csv", a.done)
    assert fight["sent"] == 1 and game.tell_fights([fight]).endswith("把雷打回去 1 次。")
    assert "他的雷来了 3 次，程序用樱舞接住 2 次，垫步躲开 0 次。" in game.tell(rows) and "巴之雷·砸击，挨打（狼在用道具）" in game.tell(rows)


@pytest.mark.parametrize("effects, has", [([(8600, -1.0), (141000, -1.0)], True), ([(140000, -1.0)], False), (None, False)])
def test_the_dance_is_known_by_the_effect_it_keeps_on_wolf(monkeypatch, effects, has):
    monkeypatch.setitem(sys.modules, "game_status", SimpleNamespace(read_effects=lambda g, wolf: (effects, None) if wolf == 0xB else 1 / 0))
    eye = SimpleNamespace(g=SimpleNamespace(chain=lambda path: path), ss=SimpleNamespace(PLAYER_CHR=0xB))
    assert game.has_dance(eye) is has
    eye.ss.PLAYER_CHR = None                            # no Wolf there: in the menu, or while the game loads
    assert game.has_dance(eye) is False


def test_thrusts_and_sweeps_are_answered_counted_apart_and_told(tmp_path):
    a = Arena([(1.0, 3080), (4.0, 3007), (7.5, 3000), (9.0, 3025), (12.0, 3067)], wolf=[(9.5, 250000)], seed=1)     # he drinks at 9.5
    rows = play(tmp_path, a)
    assert [(r["anim"], r["what"], r["by"]) for r in rows] == [
        (3080, "mikiri", "program"), (3007, "jump", "program"), (3000, "deflect", "program"), (3025, "hit", None), (3067, "jump", "program")]
    text = game.tell(rows)
    assert "他的突刺来了 2 次，程序识破 1 次。" in text and "他的下段来了 2 次，程序跳过 2 次。" in text
    assert "危·突刺，挨打（狼在用道具）" in text and "他的普通攻击有 1 下碰到了狼，程序完美弹开 1 下（100%）" in text


def test_mortal_blades_are_dodged_counted_apart_and_told(tmp_path):
    a = Arena([(1.0, 3085), (3.2, 3086), (7.0, 3087), (10.5, 3000)], wolf=[(8.9, 250000)], seed=1, stick=213304)       # he drinks at 8.9
    rows = play(tmp_path, a)
    assert [(r["anim"], r["what"], r["by"], r["with"]) for r in rows] == [
        (3085, "dodge", "program", 213304), (3086, "dodge", "program", 213304), (3087, "hit", None, None), (3000, "deflect", "program", rows[3]["with"])]
    text = game.tell(rows)
    assert "他的不死斩来了 3 次，程序躲开 2 次。" in text and "不死斩，挨打（狼在用道具）" in text and "突刺" not in text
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
    a = Arena([(1.0, 3080), (4.0, 3007), (8.0, 3085)], front=lambda t: False)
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
    monkeypatch.setattr(game, "has_dance", lambda eye: True)
    monkeypatch.setattr("builtins.input", lambda *_: 1 / 0)
    assert not game.keys_tried() and game.main([]) == 1 and "请先双击桌面上的“试按键”" in capsys.readouterr().out
    old, new = ("step", "jump"), game.ORDER                 # the test of 2026-12-31 knew two keys: not enough any more
    for name, passed, keys, enough in (("1-keys", False, new, False), ("2-keys", True, old, False), ("3-keys", True, new, True)):
        folder = tmp_path / "A2-game" / name
        folder.mkdir(parents=True)
        (folder / "record.json").write_text(json.dumps({"passed": passed, "rows": [{"key": k} for k in keys]}))
        assert game.keys_tried() is enough
    try:
        game.main([])
    except ZeroDivisionError:               # it went on to the owner's Enter
        return
    raise AssertionError


def test_a_blow_he_could_not_guard_is_told_with_the_reason(tmp_path):
    rows = play(tmp_path, Arena([(1.0, 3000), (3.0, 3000)], wolf=[(2.95, SWING)]))
    assert [(r["what"], r["by"]) for r in rows] == [("deflect", "program"), ("hit", None)]
    assert "程序完美弹开 1 下（50%）" in game.tell(rows) and "挨打（狼在出刀）" in game.tell(rows)


@pytest.mark.parametrize("came, lost, why", [((3, 3, 5, 4, 3, 4, 6), 6, "来不及"), ((1, 1, 2, 1, 0, 1, 3), 5, "没赶上")])
def test_a_blow_too_close_behind_the_last_is_told_as_such(tmp_path, monkeypatch, came, lost, why):
    """Two recorded passages of his seven blows in which the sixth came 19 frames after the fifth, if Wolf does not step back before it."""
    monkeypatch.setattr(defend, "BACK_M", 0.0)
    a = Arena([(1.0, 3092)], seed=1)
    a.lag = a.passage(came)
    rows = play(tmp_path, a)
    assert [(r["blow"], r["what"]) for r in rows if r["what"] != "deflect"] == [(lost, "guard")]
    assert f"第 {lost} 下，只是格挡（离上一下太近，{why}）" in game.tell(rows)


def test_a_step_that_a_drink_held_up_is_told_as_such(tmp_path):
    """The one thrust that hit in the first fight with steps: he had begun to drink a frame before it."""
    row, = play(tmp_path, Arena([(1.0, 3008)], wolf=[(0.983, 250000)], lag=lambda anim, blow: 0.0))
    assert (row["what"], row["pressed"], row["late"]) == ("hit", True, "item") and "挨打（狼在用道具，按晚了）" in game.tell([row])


def test_the_owners_own_deflect_is_not_the_programs(tmp_path):
    a = Arena([(1.0, 3000)], front=lambda t: False)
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
    ({TOMOE: ["31991"] * 5 + ["22141"] * 50}, "巴流弦一郎，双难（"), ({TOMOE: ["14378"] * 9}, "巴流弦一郎，普通（"),
    ({TOMOE: ["9000"] * 9}, "巴流弦一郎，难度没认出来（满血量 9000）"), ({}, "没有遇到会打的 Boss"),
    ({CASTLE: ["13183"] * 9, CASTLE_3: ["23371"] * 3 + ["21087"] * 2}, "苇名城弦一郎，双难（护符交还，钟鬼敲响）"),
    ({CASTLE: ["8389"] * 9, TOMOE: ["22141"] * 3}, "苇名城弦一郎，普通（护符在身，没有敲钟）；巴流弦一郎，双难（"),
    ({ISSHIN: ["28036"] * 3 + ["18480"] * 9 + ["23469"] * 40}, "剑圣苇名一心，双难（"),
    ({OWL: ["21054"] * 9, OWL.helpers[0]: ["112326"] * 9}, "义父，双难（")])
def test_who_he_was_and_how_hard_is_told_by_his_full_hp(tmp_path, full, words):
    with open(tmp_path / "s.csv", "x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["entity", "hpmax"])
        w.writeheader()
        w.writerows([{"entity": "", "hpmax": "1120"}] * 200 + [{"entity": str(f.entity), "hpmax": hp} for f, hps in full.items() for hp in hps])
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
    assert Finger(None, None, None).budget == 40 and Finger(None, None, None, budget=game.BUDGET).budget == game.BUDGET


@pytest.mark.parametrize("late, words", [("", "按了，但没成"), ("ready", "按晚了"), ("own_attack", "狼在出刀，按晚了"), ("deflect", "离上一下太近，没赶上")])
def test_a_press_that_failed_is_told_with_what_held_it_up(late, words):
    assert game.reason({"entity": str(TOMOE.entity), "anim": 3000, "blow": 1, "pressed": True, "with": None, "way": "raise", "why": "", "late": late}) == words


def test_every_reason_has_words():
    states = {wolf_state.classify(a) for a in responses.wolf_classes()} - {"protected"}
    assert not (states | {"", "far", "unlocked", "focus", "gap", "late", "dead"}) - set(game.WHY)
