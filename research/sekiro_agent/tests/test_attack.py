"""When Wolf strikes, walks up and gives the deathblow (attack.py), and the table of openings behind it. In the simulated fight he stands
and guards, strikes back as soon as he ever did in a recorded one, or attacks by himself; no swing may cost an answer. No game, no key."""
from collections import Counter
import csv
import math

from arena import Arena, F, PARRIES
import pytest
from research.sekiro_agent import attack, defend, opening_table

STANDS = 405010
LOST = {"hit", "guard"}
# what he began within .2 s of a guard (8400, 8401) and .35 s of a deflect (8500, 8501) in the recorded fights
REPLIES = [(8400, 3068), (8401, 3030), (8400, 3076), (8500, 3050), (8501, 3063), (8500, 3030), (8501, 3018)]


def swings(a):
    return [p for p in a.done if p["key"] == "attack"]


def spans():
    return [(anim, lo, hi) for anim, his in attack.OPENINGS.items() for lo, hi in his]


# ---- the table

def test_no_opening_lies_before_a_blow_of_the_same_animation():
    """A swing there would still go on when the answer to that blow has to begin."""
    assert len(spans()) > 100 and all(lo < hi for _, lo, hi in spans()) and not {3009, 4110} & set(attack.OPENINGS)
    for anim, lo, hi in spans():
        for due in opening_table.openings(anim):
            assert hi <= due - opening_table.NEED_S or lo > due, (anim, lo, hi, due)


def test_the_table_is_made_from_the_soonest_that_ever_came():
    need, late = opening_table.NEED_S, opening_table.LATER * F
    his = [(7000, 3.0, []), (7000, 2.0, [2.5]), (7000, 2.0, [1.0, 3.5])]        # (animation, how long, the openings to come)
    (_, a, b, n), (_, c, d, m), (_, e, f, k) = opening_table.table(his)
    assert (float(a), n) == (0, 3) and 1.0 - need - 3 * F < float(b) <= 1.0 - need              # before the third play's at 1.0 s
    assert float(c) == pytest.approx(1.0 + late, abs=2 * F) and m == 3 and 2.5 - need - 3 * F < float(d) <= 2.5 - need
    assert float(e) == pytest.approx(2.0 + late, abs=2 * F) and k == 1 and float(f) == pytest.approx(3.0, abs=3 * F)    # only the first went on
    assert opening_table.table([(3009, 3.0, [])]) == []                         # the grab: none, however quiet it looks
    assert opening_table.table([(7001, 9.0, [])]) == [(7001, "0.000", "", 1)]   # as long as it goes on


def test_an_attack_that_was_broken_off_counts_as_if_it_had_not_been(tmp_path):
    """3055 strikes .37 s after it began. In every recorded play Wolf's sword broke it off before that, and the table took it for harmless."""
    a = Arena([(1.0, 8501, 0.25), (1.25, 3055, 0.3), (1.55, 8010, 1.0), (2.55, STANDS, 2.0)])
    rows = [r for both, _ in a.frames(end=5.0) for r in both]
    with open(tmp_path / "log.csv", "x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    his = {anim: opens for anim, _, opens in opening_table.plays(tmp_path / "log.csv")}
    assert his[8501] == pytest.approx([0.25 + 0.367], abs=.03) and his[3055] == pytest.approx([0.367], abs=.02) and his[8010] == []


def test_an_opening_leaves_time_for_the_slowest_key_and_the_longest_wait():
    begun = 0.717                               # a swing gives the guard back 13 frames and half a second after its beginning
    assert begun == pytest.approx(13 * F + defend.GUARDS[50300100][0][1][0], abs=.001) == pytest.approx(13 * F + defend.MOVES[50300100][1][0], abs=.001)
    assert opening_table.NEED_S >= opening_table.KEY_S + begun + 2 * F and opening_table.KEY_S > 0.0353


# ---- when he does nothing, stands far off, or guards

def test_he_strikes_as_often_as_the_game_lets_him_while_nothing_threatens():
    a = Arena([(1.0, STANDS, 20.0)])
    a.run(attacks=True, end=11.0)
    assert len(a.strikes) >= 12 and len(swings(a)) <= len(a.strikes) + 2 and a.walks == []      # a press that is not taken is rare


@pytest.mark.parametrize("parry", PARRIES)
def test_he_strikes_on_after_every_parry(parry):
    a = Arena([(1.0, STANDS, 60.0)], parries=[(parry, STANDS)] * 40)
    a.run(attacks=True, end=11.0)
    assert len(a.strikes) >= 8


def test_he_walks_up_and_strikes_only_within_reach():
    a = Arena([(1.0, STANDS, 20.0)], dist=lambda t: max(2.0, 9.0 - 2 * t))
    a.run(attacks=True, end=6.0)
    near = (9.0 - attack.SWING_M) / 2
    (_, on), (stopped, off), *_ = a.walks
    assert on and not off and near <= stopped < near + 0.05 and near <= swings(a)[0]["down"][0] < near + 0.1


def test_he_does_not_walk_while_a_blow_is_about_to_come():
    for seed in range(4):
        a = Arena([(1.0, 3080)], seed=seed, dist=lambda t: 6.0)
        d = a.run(attacks=True)
        thrust, = d.blows.values()
        assert Counter(m[3] for m in a.met) == {"mikiri": 1} and a.walks[0][1]
        still = thrust.lo - attack.STAND_S
        assert [on for t, on in a.walks if t <= still + .01][-1] is False and not any(on and still < t < thrust.opens for t, on in a.walks), a.walks


@pytest.mark.parametrize("why", ["unlocked", "focus"])
def test_nothing_goes_down_when_he_is_not_locked_or_the_game_not_in_front(why):
    no = lambda t: t > 4.0                      # noqa: E731
    a = Arena([(1.0, STANDS, 20.0)], dist=lambda t: 2.0 if t > 2 else 6.0, **({"locked": no} if why == "unlocked" else {"front": no}))
    a.run(attacks=True, end=6.0)
    assert min(p["down"][0] for p in a.done) > 4.0 and a.walks == []


# ---- when he attacks

def test_no_swing_costs_an_answer_while_he_attacks_by_himself():
    script = [(1.0, 3000), (4.0, 3068), (7.5, 3092), (15.0, 3085), (20.0, 3007), (25.0, 3080), (29.0, 3018), (32.0, 3009)]
    for seed in range(6):
        a = Arena(script, seed=seed)
        a.run(attacks=True)
        assert not LOST & {m[3] for m in a.met} and len(a.strikes) >= 15, (seed, a.met)


@pytest.mark.parametrize("reply", REPLIES)
def test_no_swing_costs_an_answer_when_he_strikes_back_at_once(reply):
    for seed in range(4):
        a = Arena([(1.0, STANDS, 60.0)], seed=seed, parries=[reply] * 40)
        a.run(attacks=True, end=16.0)
        assert not LOST & {m[3] for m in a.met} and len(a.met) >= 4 and len(a.strikes) >= 5, (seed, a.met, a.strikes)
        downs = sorted((p["down"][0], p["up"][0]) for p in a.done)          # and never two keys at once
        assert len(downs) == len(a.done) and all(up < down for (_, up), (down, _) in zip(downs, downs[1:]))


def test_a_swing_is_not_begun_out_of_his_known_openings():
    a = Arena([(1.0, 3000), (4.0, 3092), (12.0, 3063)], seed=2)
    d, his = defend.Defender(), []
    striker = attack.Attacker(d)
    for rows, _ in a.frames():
        blow, _ = d.step(rows, lambda: 1.0)
        if blow:
            a.press(blow.key, blow.way, defend.button(blow.answer))
        elif striker.step()[0] == "attack":
            a.press((), "swing", "attack")
            his.append((d.his[0], a.t - d.his[1]))
    assert len(his) > 5 and all(any(lo <= age <= hi + .01 for lo, hi in attack.OPENINGS[anim]) for anim, age in his)


# ---- his posture is broken

@pytest.mark.parametrize("anim", attack.DOWN)
def test_the_deathblow_is_asked_for_in_time_and_again_until_it_comes(anim):
    a = Arena([(1.0, 3000), (2.6, anim)], seed=1, dist=lambda t: 1.6)
    a.run(attacks=True, end=4.5)
    asked = [(p["down"][0] - 2.6, p["branch"]) for p in swings(a) if p["down"][0] > 2.6]
    assert attack.DOWN[anim] - defend.LATENCY - F <= asked[0][0] < attack.DOWN[anim] and {why for _, why in asked} == {"deathblow"}
    assert len(asked) >= 5 and all(-1e-6 < b - a - attack.AGAIN_S < .02 for (a, _), (b, _) in zip(asked, asked[1:]))


def test_after_his_own_swing_broke_it_wolf_walks_up_to_him_first():
    a = Arena([(0.0, 3000), (1.0, 8300)], dist=lambda t: max(1.2, 3.0 - (t - 1.0) * 3.0))
    a.run(attacks=True)
    near = 1.0 + (3.0 - attack.KILL_M) / 3.0
    blow = next(p for p in swings(a) if p["down"][0] > 1.05)
    assert any(on and 1.0 <= t < 1.1 for t, on in a.walks) and near <= blow["down"][0] < near + .1 and blow["branch"] == "deathblow"


def test_what_wolf_is_doing_decides_whether_the_key_is_worth_pressing():
    assert attack.may_swing(0, 0.0, 5.0) and not attack.may_swing(50150000, 0.0, 0.2) and attack.may_swing(50150000, 0.0, 0.45)
    assert not attack.may_swing(50300000, 0.0, 0.1) and not attack.may_swing(228510100, 0.0, 0.5)
    in_the_air, landed = (201001, 201011, 201050), 201040
    assert not any(attack.may_swing(a, 0.0, 0.5) for a in in_the_air) and attack.may_swing(landed, 0.0, 0.2)
    assert not attack.opening(3009, 1.0) and attack.opening(STANDS, 3.0) and not math.isinf(attack.SWING_M)
