"""The decisions of A3 and A4 against a simulated Wolf who follows the game's own tables (arena.py). No game, no window, no key."""
import json
import math

import pytest

import test_synthetic as syn
from arena import SEVEN, Arena
from research.sekiro_agent import defend, foes, guard_table
from research.sekiro_agent.defend import ways
from research.sekiro_agent.foes import CASTLE, CASTLE_3, FOES, ISSHIN, OWL, TOMOE
from research.sekiro_agent.wolf_state import WolfTracker
from sekiro_analysis.gamelog import attribution, responses

COMBO = [(1.0, 3068), (2.75, 3092)]         # nine blows, as he chains them
SWING, RAISE = 50300000, 50203000
MORTAL = (3085, 3086, 3087)
SPEAR = foes.SETS[1] + 3000                 # Isshin's second set
THIRD = {(ISSHIN, SPEAR + 18), (ISSHIN, SPEAR + 23), (CASTLE, 3044)}     # the protection against his second shot, or what follows it, serves the third
CAME = {"guard": "deflect", "held": "deflect", "step": "mikiri", "jump": "jumped", "dodge": "dodged", "slip": "dodged", "through": "dodged",
        "dance": "caught"}                  # what each answer gives
TIGHT = {(ISSHIN, SPEAR + 22), (OWL, 3010), (OWL, 3064)}            # they can meet him for nearly as long as a step is invincible


def each(group):
    """(body, animation) for every attack of this kind."""
    return [pytest.param(f, a, id=f"{f.entity}-{a}") for f in FOES for a in sorted(getattr(f, group))]


def outcomes(arena):
    return set(arena.results.values())


def wanted(foe, anim):
    return {CAME[foe.answers(anim, n)] for n, _ in foe.blows[anim]} | ({"away"} if (anim, 3) in foe.back else set())


@pytest.fixture
def no_step_back(monkeypatch):
    """The third and the fourth of the seven are deflected too, as from farther off, or where the step back comes too late."""
    monkeypatch.setattr(defend, "BACK_M", 0.0)


def test_only_his_ordinary_physical_melee_attacks_are_answered_with_a_guard():
    assert len(TOMOE.ordinary) == 24 and {3000, 3004, 3092} <= set(TOMOE.ordinary)
    assert not {3007, 3067, 3080, 3009, 3085, 3086, 3087, 3012} & set(TOMOE.ordinary)       # sweeps, thrust, grab, magic, arrow
    assert len(CASTLE.ordinary) == 27 and 3020 in CASTLE.ordinary and len(CASTLE_3.ordinary) == 23
    assert 3009 in CASTLE.arrows and 3009 in CASTLE_3.perilous


@pytest.mark.parametrize("foe", FOES, ids=lambda f: str(f.entity))
def test_no_shot_takes_over_the_arrival_of_another_bodys_attack(foe):
    """One number can be two attacks: 3009 is an arrow in phases 1-2 of the castle and a grab after that."""
    assert foe.speed and all((a, n) not in foe.met or foe.met[a, n][0] < 0 for a, n in foe.speed)
    assert CASTLE.contact(3009, 1, 6.0) == pytest.approx((.075, .150)) and CASTLE_3.contact(3009, 1) == TOMOE.contact(3009, 1) == (.0, .150)


@pytest.mark.parametrize("foe, anim", each("ordinary"))
def test_every_ordinary_attack_is_deflected_with_one_press_a_blow(foe, anim):
    for seed in range(5):
        a = Arena([(1.0, anim)], seed=seed, foe=foe)
        a.run()
        assert outcomes(a) == wanted(foe, anim), (seed, a.results)
        assert len(a.done) == len({tuple(p["threat"]) for p in a.done}) and len(a.results) >= len(foe.ordinary[anim]) - 1


@pytest.mark.parametrize("far", [1.0, 4.0, 8.0, 15.0])
@pytest.mark.parametrize("foe, anim", each("arrows"))
def test_every_arrow_is_deflected_from_near_and_far(foe, anim, far):
    for seed in range(4):
        a = Arena([(1.0, anim)], seed=seed, dist=lambda t: far, foe=foe)
        a.run()
        assert outcomes(a) == wanted(foe, anim), (seed, a.results)
        assert len(a.results) == len(foe.arrows[anim]) and len(a.done) >= len(a.results) - ((foe, anim) in THIRD) and len(a.done) <= len(a.results)


def test_what_a_guard_does_not_answer_has_its_own_answer():
    assert TOMOE.answer == {3008: "step", 3025: "step", 3062: "step", 3080: "step", 3007: "jump", 3067: "jump",
                             3085: "dodge", 3086: "dodge", 3087: "dodge", 3009: "back"}
    assert all(len(hits) == (2 if a == 3009 else 1) for a, hits in TOMOE.perilous.items()) and 4110 not in TOMOE.blows


@pytest.mark.parametrize("slow", [-.03, 0, .03])
def test_two_steps_back_from_the_grab_when_the_recorded_ones_that_got_away_were(slow):
    for seed in range(6):
        a = Arena([(1.0, 3009)], seed=seed, slow=slow)
        a.run()
        begun = [p["down"][0] + defend.LATENCY + slow - 1.0 for p in a.done]
        assert [p["key"] for p in a.done] == ["step back"] * 2 and .77 <= begun[0] <= .90 and 1.60 <= begun[1] <= 1.75, (seed, begun)


@pytest.mark.parametrize("foe, anim, slow", [(f, a, s) for f in FOES for a in sorted(set(f.perilous) - {3009, 3022})
                                             for s in ((-.01, 0, .01) if (f, a) in TIGHT else (-.03, 0, .05 if f.answer[a] in ("step", "jump") else .03))])
def test_every_perilous_attack_is_answered_in_its_own_way(foe, anim, slow):
    good, key = CAME[foe.answer[anim]], defend.button(foe.answer[anim])
    for seed in range(6):
        a = Arena([(1.0, anim)], seed=seed, slow=slow, foe=foe)
        d = a.run()
        assert outcomes(a) == {good} and [p["key"] for p in a.done] == [key], (seed, a.met)
        assert [b.met for b in d.blows.values()] == ["mikiri" if good == "mikiri" else None]


@pytest.mark.parametrize("stick", [213301, 213302, 213303, 213304])
def test_the_mortal_blade_is_dodged_wherever_the_left_stick_points(stick):
    for anim in MORTAL:
        for seed in range(4):
            a = Arena([(1.0, anim)], seed=seed, stick=stick)
            a.run()
            assert outcomes(a) == {"dodged"} and len(a.done) == 1, (anim, seed, a.met)


def test_a_dodge_too_early_or_too_late_does_not_save_him():
    for slow, stick in ((.12, 213300), (-.12, 213304)):             # with the stick to the side it is over sooner
        for anim in MORTAL:
            a = Arena([(1.0, anim)], slow=slow, stick=stick, lag=lambda anim, blow: 0.0 if slow > 0 else .067)
            a.run()
            assert outcomes(a) == {"hit"} and len(a.done) == 1, (anim, slow)


def test_mortal_blades_one_after_another_and_behind_other_attacks():
    """As he chained them: after two arrows, after the last three of the seven, after an ordinary blow, and one after another."""
    for script, keys in (([(1.0, 3018), (4.3, 3087), (6.77, 3086)], ["guard", "guard", "step", "step"]),
                         ([(1.0, 3041), (3.2, 3086)], ["guard"] * 3 + ["step"]),
                         ([(1.0, 3045), (2.6, 3085), (4.8, 3086), (8.0, 3000)], ["guard", "step", "step", "guard"])):
        for seed in range(4):
            a = Arena(script, seed=seed)
            a.run()
            assert outcomes(a) == {"deflect", "dodged"} and [p["key"] for p in a.done] == keys, (script, seed, a.met)


def test_a_thrust_and_a_sweep_right_behind_ordinary_blows():
    for seed in range(8):
        a = Arena([(1.0, 3010), (2.1, 3025), (5.0, 3068), (6.3, 3067), (9.0, 3000)], seed=seed)
        a.run()
        assert [m[3] for m in a.met] == ["deflect", "deflect", "mikiri", "deflect", "deflect", "jumped", "deflect"], (seed, a.met)
        assert [p["key"] for p in a.done] == ["guard", "guard", "step", "guard", "guard", "jump", "guard"]


@pytest.mark.parametrize("foe, anim, near, far", [(TOMOE, 3008, 8.0, 11.0), (TOMOE, 3067, 5.0, 7.0), (TOMOE, 3087, 8.0, 11.0),
                                                  (ISSHIN, 3009, 9.5, 10.5), (ISSHIN, SPEAR + 6, 9.5, 10.5)])
def test_he_rushes_in_from_farther_than_a_blow_reaches(foe, anim, near, far):
    a = Arena([(1.0, anim)], dist=lambda t: near, foe=foe)
    a.run()
    b = Arena([(1.0, anim)], dist=lambda t: far, foe=foe)
    d = b.run()
    assert len(a.done) == 1 and b.done == [] and [x.why for x in d.blows.values()] == ["far"]


def test_nothing_is_pressed_in_the_air_where_a_second_jump_is_a_kick():
    a = Arena([(1.0, 3067)], wolf=[(1.8, 201001)])                  # the player has jumped already
    d = a.run()
    assert outcomes(a) == {"jumped"} and a.done == [] and [b.why for b in d.blows.values()] == ["busy"]


@pytest.mark.parametrize("anim, begun, key", [(3080, .45, "step"), (3080, .65, "step"), (3007, .45, "jump"), (3007, .75, "jump"),
                                              (3085, .30, "step"), (3086, .50, "step"), (3000, .30, "guard"), (3000, .50, "guard")])
def test_a_swing_is_broken_off_before_the_moment_it_no_longer_can_be(anim, begun, key):
    """A swing can be cancelled from 0.1 to 0.5 s after it began. The press goes early if need be, and not at the last sample."""
    opens = 1.0 + TOMOE.blows[anim][0][1]
    for seed in range(8):
        a = Arena([(1.0, anim)], wolf=[(opens - begun, SWING)], seed=seed)
        a.run()
        assert outcomes(a) <= {"mikiri", "jumped", "dodged", "deflect"} and [p["key"] for p in a.done] == [key], (seed, a.met)


def test_a_thrust_that_comes_while_a_swing_goes_on_gets_no_step():
    a = Arena([(1.0, 3080)], wolf=[(1.07, SWING)])
    d = a.run()
    assert outcomes(a) == {"hit"} and a.done == [] and [b.why for b in d.blows.values()] == ["own_attack"]


def test_his_longest_run_of_arrows_and_the_slash_after_it():
    """3031, 3036, 3014 and 3015 one after another, as he shoots them: four arrows and a slash."""
    for seed in range(8):
        a = Arena([(1.0, 3031), (2.18, 3036), (4.46, 3014), (5.39, 3015)], seed=seed, dist=lambda t: 5.0 if t < 6 else 2.0)
        a.run()
        assert outcomes(a) == {"deflect"} and len(a.results) == 5, (seed, a.results)


def test_the_second_arrow_is_deflected_when_the_first_flies_past():
    for seed in range(12):
        a = Arena([(1.0, 3018)], seed=seed, dist=lambda t: 5.0)
        a.lag = lambda anim, shot: None if shot == 1 else a.arrives(anim, shot)
        a.run()
        assert a.results == {(0, 3018, 2): "deflect"}, seed


@pytest.mark.parametrize("speed", [-6.0, 6.0])
def test_an_arrow_shot_while_the_distance_changes(speed):
    for seed in range(6):
        a = Arena([(1.0, 3036)], seed=seed, dist=lambda t: max(1.0, 7.0 + speed * (t - 1.6)))
        a.run()
        assert outcomes(a) == {"deflect"} and len(a.results) == 2, (seed, a.results)


def test_an_arrow_he_never_shoots_gets_no_press():
    a = Arena([(1.0, 3018, 0.6)], dist=lambda t: 5.0)
    d = a.run()
    assert a.done == [] and [b.off for b in d.blows.values()] == [True, True]


def test_his_longest_chain_is_deflected_whole():
    for seed in range(8):
        a = Arena(COMBO, seed=seed)                 # 3092's fourth blow falls short, as it mostly does
        a.run()
        assert outcomes(a) == {"deflect", "away"} and len(a.results) == 8 and {"raise", "protected"} <= {p["branch"] for p in a.done}


PARTS = [(1.0, 3040), (4.3011, 3041)], [(1.0, 3040), (4.3332, 3041)]       # the seven in two animations, as recorded twice


SOON, LATER = [x for x in SEVEN if x[5] <= x[4]], [x for x in SEVEN if x[5] > x[4]]      # the sixth 18 frames behind the fifth at most, or 19


@pytest.mark.parametrize("script, came", [([(1.0, 3092)], SEVEN), ([(1.0, 3028)], SEVEN), (PARTS[0], [(0, 2, 2, 3, 1, 3, 4)]),
                                          (PARTS[1], [(1, 3, 1, 3, 1, 3, 3)])])
@pytest.mark.parametrize("slow", [-.025, 0, .025])
def test_a_step_back_out_of_the_third_and_the_fourth_of_the_seven_leaves_none_to_lose(script, came, slow):
    """The owner's way: the first two deflected, a step back, and the last three deflected."""
    for seed in range(16):
        a, seven = Arena(script, seed=seed, slow=slow), came[seed % len(came)]
        a.lag = a.passage(seven)
        d = a.run()
        blows = sorted(d.blows.values(), key=lambda b: b.opens)
        assert [b.way == "back" for b in blows] == [n in (3, 4) for n in range(1, 8)], seed                 # one step for both
        assert [m[3] for m in a.met] == ["away" if n in (3, 4) else "deflect" for n, came_ in enumerate(seven, 1) if came_ is not None], (seed, a.met)
        assert [p["key"] for p in a.done] == ["guard", "guard", "step back", "guard", "guard", "guard"]


@pytest.mark.parametrize("foe", [TOMOE, CASTLE, CASTLE_3], ids=lambda f: str(f.entity))
def test_where_a_wall_stops_the_step_back_the_fourth_is_deflected(foe):
    """In the castle such a step took Wolf 2 m instead of 3, and the fourth met him (2026-12-31)."""
    for seed in range(16):
        a = Arena([(1.0, 3092)], seed=seed, foe=foe, wall=True)
        a.lag = a.passage(SEVEN[seed])
        a.dist = lambda t: 1.5
        a.run()
        came = {m[2]: m[3] for m in a.met}
        assert came.get(3, "away") == "away" and came[4] == "deflect" and [p["key"] for p in a.done][:4] == ["guard", "guard", "step back", "guard"], a.met
        assert list(came.values()).count("guard") <= 1 and "hit" not in came.values()       # the fifth or the sixth, as whenever the fourth has met him


def test_no_step_back_where_the_fourth_falls_short_by_itself_or_the_step_would_come_too_late():
    far = Arena([(1.0, 3092)], dist=lambda t: 3.2)
    far.run()
    late = Arena([(1.0, 3092)], front=lambda t: not 2.75 < t < 3.078)       # the game is in front again a moment before the third
    late.run()
    for a in (far, late):
        assert {p["key"] for p in a.done} == {"guard"} and outcomes(a) == {"deflect"} and len(a.results) == 6, a.met


@pytest.mark.parametrize("script, came, least", [([(1.0, 3092)], SOON, .7), ([(1.0, 3028)], SOON, .7), ([(1.0, 3092)], LATER, 0),
                                                 (PARTS[0], [(0, 2, 2, 3, 1, 3, 4)], .7), (PARTS[1], [(1, 3, 1, 3, 1, 3, 3)], 1.0)])
def test_the_seven_when_the_fourth_blow_meets_him_too(script, came, least, no_step_back):
    """The fifth and the sixth come too close behind the fourth to have a protection each. One that begins a frame before the fifth arrives
    serves for both, unless the sixth is 19 frames behind it. At most one of the two is lost."""
    whole = 0
    for seed in range(27):
        a, seven = Arena(script, seed=seed), came[seed % len(came)]
        a.lag = a.passage(seven)
        d = a.run()
        lost = [(m[1], m[2], m[3]) for m in a.met if m[3] != "deflect"]
        assert len(lost) <= 1 and set(lost) <= {(x, n, "guard") for x, n in ((3092, 5), (3092, 6), (3028, 5), (3028, 6), (3041, 2))}, (seed, a.met)
        whole += not lost
        if script not in PARTS:                     # the key goes down a frame before that, by how far off he stands
            fifth = next(b for b in d.blows.values() if b.key[4] == 5)
            assert abs((fifth.pressed - fifth.opens) / defend.FRAME - (1 if seven[4] == 3 else -1)) <= .3, (seed, fifth)
    assert whole / 27 >= least


@pytest.mark.parametrize("far, pressed", [(2.6, True), (2.85, True), (3.05, False)])
def test_the_fourth_blow_is_pressed_for_only_from_where_it_can_reach_him(far, pressed, no_step_back):
    """In a live fight it met Wolf from 2.8 m away. In the recordings it falls short from 2.94 m on, 9 times in 10."""
    for seed in range(5):
        a = Arena([(1.0, 3092)], seed=seed, dist=lambda t: far)
        a.lag = lambda anim, blow: a.arrives(anim, blow) if pressed or blow != 4 else None
        d = a.run()
        fourth = next(b for b in d.blows.values() if b.key[3:] == (3092, 4))
        assert (fourth.pressed is not None) == pressed and (not pressed or fourth.met == "deflect")


def test_a_protection_that_still_plays_is_not_counted_on():
    deflect, start = 50130102, 10.0
    names = lambda shut: [(w.name, round(w.first, 3)) for w in ways(deflect, start, None, shut)]
    assert names(-math.inf)[:2] == [("protected", 10.017), ("raise", 10.317)]
    assert names(10.87)[0] == ("raise", 10.317)
    assert names(10.1)[:2] == [("protected", 10.117), ("raise", 10.317)]


@pytest.mark.parametrize("slow", [-0.03, 0.03])
def test_the_plan_leaves_room_for_a_latency_30_ms_off(slow):
    a = Arena(COMBO, seed=1, slow=slow)
    a.run()
    assert outcomes(a) == {"deflect", "away"}


def test_the_simulated_wolf_can_lose():
    idle = Arena(COMBO, front=lambda t: False)
    idle.run()
    assert outcomes(idle) == {"hit"} and idle.done == [] and len(idle.results) == 8
    late = Arena(COMBO, slow=0.15)
    late.run()
    assert "hit" in outcomes(late) and list(late.results.values()).count("deflect") < 5


@pytest.mark.parametrize("miss", [(4,), (3, 4), (3, 4, 6), (1, 2, 4)])
def test_blows_that_do_not_reach_him_do_not_spoil_the_others(miss, no_step_back):
    for seed in range(5):
        a = Arena([(1.0, 3092)], seed=seed)
        a.lag = lambda anim, blow: None if blow in miss else a.arrives(anim, blow)
        a.run()
        assert outcomes(a) == {"deflect"} and len(a.results) == 7 - len(miss)


def test_an_attack_broken_off_in_time_gets_no_press_and_the_next_one_does():
    a = Arena([(1.0, 3004, 0.4), (2.0, 3000)])
    d = a.run()
    assert [p["threat"][3] for p in a.done] == [3000] and outcomes(a) == {"deflect"}
    assert [b.off for b in d.blows.values()] == [True, True, False]


@pytest.mark.parametrize("name, value, why", [("front", lambda t: False, "focus"), ("dist", lambda t: 5.0, "far")])
def test_no_press_without_the_window_or_the_reach(name, value, why):
    a = Arena([(1.0, 3000)], **{name: value})
    d = a.run()
    assert a.done == [] and [b.why for b in d.blows.values()] == [why]


def test_without_a_lock_on_his_blows_are_answered_all_the_same():
    a = Arena([(1.0, 3000), (3.0, 3007), (6.0, 3025), (9.0, 3085)], locked=lambda t: False)
    d = a.run()
    assert list(a.results.values()) == ["deflect", "jumped", "mikiri", "dodged"] and {b.why for b in d.blows.values()} == {"unlocked"}


def test_his_own_swing_is_broken_off_for_the_guard_where_the_game_allows_it():
    early = Arena([(1.0, 3000)], wolf=[(1.45, SWING)])         # the press falls 0.1-0.5 s into it: the cut can still be cancelled
    early.run()
    assert outcomes(early) == {"deflect"}
    late = Arena([(1.0, 3000)], wolf=[(0.95, SWING)])          # it falls into 0.5-1.1 s: the cut is on its way
    d = late.run()
    assert outcomes(late) == {"hit"} and late.done == [] and [b.why for b in d.blows.values()] == ["own_attack"]


def test_a_guard_raised_while_reeling_is_pressed_half_a_second_early():
    for seed in range(5):
        a = Arena([(1.0, 3000)], wolf=[(0.8, 100300)], seed=seed)       # something else has just hit him hard
        a.run()
        assert outcomes(a) == {"deflect"} and [p["branch"] for p in a.done] == ["struck"]


def test_a_hit_does_not_cost_the_next_blow_he_can_reach():
    for seed in range(5):
        a = Arena([(1.0, 3000), (1.95, 3000)], front=lambda t: t > 1.9, seed=seed)       # nothing pressed for the first one
        a.run()
        assert list(a.results.values()) == ["hit", "deflect"]


def test_ways_to_raise_the_guard():
    names = lambda *a: [(w.name, round(w.first, 3), round(w.last, 3)) for w in ways(*a)]
    assert names(0, 9.0, None) == [("raise", -math.inf, math.inf)] == names(1200, 9.0, None)
    assert names(50130101, 10.0, None)[0] == ("protected", 10.017, 10.283)                  # a small deflect, at once
    assert names(50130301, 10.0, None)[0] == ("protected", 10.417, 10.683)                  # a large one, 0.4 s later
    assert names(50139910, 10.0, None)[0] == ("raise", 11.317, 12.6)                        # both recoil
    assert names(RAISE, 10.0, (10.0, 0)) == [("shortened", 10.217, 10.335), ("raise", 10.335, math.inf)]
    assert names(50203007, 10.0, (10.0, 3)) == [("raise", 10.335, math.inf)]
    assert names(100202, 10.0, None)[:2] == [("struck", 10.417, 10.783), ("raise", 10.817, 12.1)]
    assert names(201000, 10.0, None) == []                                                  # jumping


def test_the_choice_covers_the_whole_range_or_as_much_as_it_can():
    begins, way = defend.choose(ways(0, 0.0, None), 5.00, 5.08, 4.0)
    assert begins + 0.2 >= 5.08 + defend.FRAME and begins <= 5.00 - defend.FRAME
    begins, way = defend.choose(ways(100300, 4.0, None), 5.00, 5.08, 4.0)                   # reeling: the window opens 0.5 s late
    assert way.name == "struck" and begins + 0.5 < 5.00 and begins + 0.7 > 5.08
    begins, way = defend.choose(ways(RAISE, 4.75, (4.75, 0)), 5.00, 5.08, 4.8)              # only the short window is left
    assert way.name == "shortened" and begins < 5.00 and begins + 0.1 > 5.04
    assert defend.choose(ways(0, 0.0, None), 5.00, 5.08, 5.1) is None                       # too late


def test_attacks_never_met_borrow_the_timing_of_the_same_move():
    assert TOMOE.contact(3028, 7) == TOMOE.met[3092, 7] and TOMOE.contact(3041, 1) == TOMOE.met[3092, 5]
    assert TOMOE.contact(3006, 1) == foes.UNSEEN and CASTLE.contact(3040, 2) == CASTLE.met[3092, 2]


def test_an_arrow_deflected_over_the_raise_does_not_hide_it():
    log = syn.Log(t0=0.0).frames(3, 0)
    log.frame(RAISE)
    log.frame(RAISE, 50130000).frame(RAISE, 50130000)
    for overlays, seen in (((), 50130000), (defend.OVERLAYS, RAISE)):
        tracker = WolfTracker(overlays)
        for r in log.rows:
            wolf = tracker.step([dict(r, who="wolf")])
        assert wolf.anim == seen


def test_the_guard_table(tmp_path):
    table = defend.GUARDS
    assert table[SWING] == (((0.1, 0.5), (1.1, 2.267)), None, None) and table[50130101][1] == (0.0, 0.3)
    assert all(a < b for spans, *_ in table.values() for a, b in spans)
    assert defend.MOVES[SWING] == ((0.1, 0.5), (1.1, 2.267)) and defend.MOVES[50130101] == ((0.3, 1.167),)
    assert defend.MOVES[213300] == ((0.6, 1.433),) and not {201001, 201011, 201050, 213100} & set(defend.MOVES)
    jump = lambda i, s, e: {"name": "JumpTable", "start_s": s, "end_s": e, "params": {"JumpTableID": i}}
    own = {"id_int": 300000, "events": [jump(117, 0.1, 0.5), jump(117, 0.5, 0.7), jump(26, 0.0, 9.0), jump(117, 1.0, 2.0)]}
    (tmp_path / "a50.json").write_text(json.dumps({"animations": [own, {"id_int": 7, "imports_from": "a050_300000", "events": []}]}))
    known = guard_table.animations(tmp_path)
    assert known[50_000_007] == known[50_300_000] == own["events"]
    assert guard_table.spans(own["events"], lambda e: e["params"]["JumpTableID"] == 117) == "0.1-0.7 1-2"


# ---- castle Genichiro

def window(foe, anim):
    """How long his blow can meet Wolf, by the product's table."""
    (_, opens, closes), = responses.hit_windows(attribution.tables(foe.boss).windows[foe.character, anim])
    return closes - opens


@pytest.mark.parametrize("slow", [-.02, 0, .02])
@pytest.mark.parametrize("leaps, came, keys", [(0.8, "deflect deflect deflect dodged", ["guard", "guard", "step forward"]),
                                               (6.0, "deflect deflect dodged deflect", ["guard", "guard", "step", "guard"])])
def test_of_his_four_quick_arrows_three_are_deflected_or_the_third_is_stepped_out_of(slow, leaps, came, keys):
    """The guard the game raises by itself after the second stops the third, with no press. Where he leaps back so fast that the third would come too
    late for it, Wolf steps out of that one and deflects the fourth."""
    for seed in range(8):
        a = Arena([(1.0, 3044)], seed=seed, slow=slow, dist=lambda t: 2.5 + leaps * max(0.0, t - 1.6), foe=CASTLE)
        d = a.run()
        assert [m[3] for m in a.met] == came.split() and [p["key"] for p in a.done] == keys, (seed, a.met)
        assert [b.way for b in d.blows.values()][2] == ("held" if len(keys) == 3 else "slip") and a.met[1][4]


def test_a_third_arrow_from_far_off_is_not_left_to_the_end_of_that_guard():
    """The volley of 2027-01-01, shot from 4.2 to 5.5 m: the third came 8 frames after it was shot and 13 after the guard went up by itself, which no
    longer deflected it: 48 HP. Now Wolf steps out of it."""
    came = {1: 5, 2: 6, 3: 8, 4: 8}
    for seed in range(8):
        a = Arena([(1.0, 3044)], seed=seed, dist=lambda t: 4.22 + 2.6 * min(.5, max(0.0, t - 1.6)), lag=lambda _, n: (came[n] - .5) / 60, foe=CASTLE)
        d = a.run()
        assert [m[3] for m in a.met] == ["deflect", "deflect", "dodged", "deflect"] and [b.way for b in d.blows.values()][2] == "slip", (seed, a.met)


def test_after_the_four_arrows_wolf_strikes_out_of_the_step():
    for seed in range(4):
        a = Arena([(1.0, 3044, 2.4)], seed=seed, dist=lambda t: 4.0 if t < 2.6 else 2.0, foe=CASTLE)
        a.run(attacks=True, end=4.0)
        (step, _), (swing, _) = [x for x in a.acts if x[1] in (213301, 50313001)]
        assert outcomes(a) == {"deflect", "dodged"} and len(a.met) == 4 and swing - step < .33 + 5 / 60, (seed, a.acts)


def test_a_third_arrow_is_not_left_to_a_guard_that_will_not_be_there():
    """The first one flew past: no protection, and no guard after it by itself."""
    for seed in range(4):
        a = Arena([(1.0, 3044)], seed=seed, lag=lambda _, n: None if n == 1 else 0.05, foe=CASTLE)
        a.run()
        assert [m[2:4] for m in a.met] == [(2, "deflect"), (3, "dodged"), (4, "deflect")], (seed, a.met)


@pytest.mark.parametrize("anim", [3042, 3043])
@pytest.mark.parametrize("slow", [-.02, 0, .02])
@pytest.mark.parametrize("equipped, good, key", [(True, "caught", "dance"), (False, "dodged", "step")])
def test_his_lightning_is_caught_or_without_the_dance_stepped_out_of_for_as_long_as_it_strikes(anim, slow, equipped, good, key):
    for after in (0.0, window(CASTLE_3, anim)):
        for seed in range(4):
            a = Arena([(1.0, anim)], seed=seed, slow=slow, lag=lambda *_: after, foe=CASTLE_3)
            a.run(d=defend.Defender(lambda: equipped))
            assert outcomes(a) == {good} and [p["key"] for p in a.done] == [key], (after, seed, a.met)


@pytest.mark.parametrize("anim", [3039, 3042, 3043])
@pytest.mark.parametrize("before, good", [(.60, "caught"), (.45, "caught"), (.35, "dodged"), (.30, "dodged")])
def test_a_guard_just_raised_holds_up_the_dance_and_where_it_would_come_too_late_he_steps_out(anim, before, good):
    """No new raise for a third of a second after the last one, and the dance comes out of a new raise. A step is taken at once."""
    opens = 1.0 + CASTLE_3.blows[anim][0][1]
    for seed in range(4):
        a = Arena([(1.0, anim)], seed=seed, wolf=[(opens - before, RAISE)], foe=CASTLE_3)
        a.run()
        assert outcomes(a) == {good} and [p["key"] for p in a.done] == ["dance" if good == "caught" else "step"], (seed, a.met)


@pytest.mark.parametrize("anim", [3039, 3042, 3043])
@pytest.mark.parametrize("then, after, good", [(3034, 1.95, "deflect"), (3062, 2.77, "mikiri")])
def test_after_the_dance_there_is_time_for_the_soonest_blow_that_ever_followed_a_lightning(anim, then, after, good):
    opens = 1.0 + CASTLE_3.blows[anim][0][1]
    for seed in range(6):
        a = Arena([(1.0, anim), (opens + after - CASTLE_3.blows[then][0][1], then)], seed=seed, foe=CASTLE_3)
        a.run()
        assert [m[3] for m in a.met][:2] == ["caught", good], (seed, a.met)


@pytest.mark.parametrize("slow", [-.012, 0, .012])
def test_the_grab_of_phases_one_and_two_is_deflected_whenever_it_reaches_him(slow):
    for after in (0.0, .07, window(CASTLE, 3020)):
        for seed in range(4):
            a = Arena([(1.0, 3037), (2.82, 3020)], seed=seed, slow=slow, lag=lambda anim, _: after if anim == 3020 else .05, foe=CASTLE)
            a.run()
            assert outcomes(a) == {"deflect"} and len(a.done) == 2, (after, seed, a.met)


@pytest.mark.parametrize("slow", [-.03, 0, .03])
def test_a_step_back_before_he_stabs_at_a_fallen_wolf_when_the_recorded_ones_that_got_away_were(slow):
    for seed in range(4):
        a = Arena([(1.0, 3022)], seed=seed, slow=slow, foe=CASTLE)
        a.run()
        press, = a.done
        assert press["key"] == "step back" and .40 <= press["down"][0] + defend.LATENCY + slow - 1.0 <= .73


@pytest.mark.parametrize("swings", [False, True])
@pytest.mark.parametrize("into", [0.0, .27, .6, .85])
def test_his_standing_loop_beneath_an_attack_is_no_new_move_of_his(into, swings):
    """It begins again every two seconds: in the same frame as the attack, or on the way to its blow. That took all of Wolf's HP in the first live
    fight against him (2026-12-31)."""
    for seed in range(4):
        a = Arena([(3.0, 3068), (7.0, 3030)], seed=seed, foe=CASTLE, stance=[(1.0 + into, 4.9), (5.0 + into, 9.0)])
        d = a.run(attacks=swings)
        assert outcomes(a) == {"deflect"} and len(a.met) == 3, (seed, a.met)
        assert not any(b.off for b in d.blows.values())


def test_phase_three_is_another_body_and_the_first_one_that_still_stands_there_is_left_alone():
    first = Arena([(1.0, 3000), (3.0, 3009)], foe=CASTLE)
    d = first.run()
    assert d.foe is CASTLE and [p["key"] for p in first.done] == ["guard", "guard"] and outcomes(first) == {"deflect"}     # 3009: here an arrow
    left = {}

    def seen(rows):
        rows = [dict(r, t_perf=f"{float(r['t_perf']) + 20:.4f}") for r in rows]
        left.setdefault("raw", rows[1]["raw"])
        return [*rows, dict(rows[1], entity=str(CASTLE.entity), chr="0xC", x="14", locked="0", raw=left["raw"])]
    then = Arena([(2.0, 3008), (6.0, 3009), (10.0, 3042), (13.0, 3000)], foe=CASTLE_3)
    then.run(d=d, seen=seen)
    assert d.foe is CASTLE_3 and [p["key"] for p in then.done] == ["step", "step back", "step back", "dance", "guard"], then.done   # and here a grab
    assert [m[3] for m in then.met] == ["mikiri", "dodged", "dodged", "caught", "deflect"]


# ---- Sword Saint Isshin

@pytest.mark.parametrize("script, keys", [
    ([(1.0, 3003)], ["guard", "step"]), ([(1.0, 3077)], ["guard", "jump"]), ([(1.0, SPEAR + 21)], ["guard", "guard", "step"]),      # a run with its end
    ([(1.0, SPEAR + 18)], ["guard", "guard", "step"]),                                          # four shots, but for the third (THIRD)
    ([(1.0, 3011), (2.92, 3012)], ["step", "guard"]), ([(1.0, SPEAR + 27), (2.72, SPEAR + 28)], ["step", "guard"]),     # as soon as his AI lets him
    ([(1.0, 3045)], ["guard", "step forward"]), ([(1.0, SPEAR + 22), (2.58, SPEAR + 18)], ["step forward", "guard", "guard", "step"])])
@pytest.mark.parametrize("slow", [-.012, 0, .012])
def test_each_blow_of_isshins_has_the_answer_that_is_its_own(script, keys, slow):
    for seed in range(6):
        a = Arena(script, seed=seed, slow=slow, foe=ISSHIN)
        a.run()
        assert [m[3] for m in a.met] == [CAME[ISSHIN.answers(*m[1:3])] for m in a.met], (seed, a.met)
        assert [p["key"] for p in a.done if p["threat"][3:] != [SPEAR + 18, 3]] == keys


@pytest.mark.parametrize("far", [1.5, 3.5, 5.0, 6.5, 8.0])
def test_the_line_of_cuts_behind_the_dragon_flash_is_stepped_through_from_wherever_wolf_stands(far):
    """They go off at 2, 6, 10 ... m, .1 s apart, 1.2 m wide and for .2 s each. He goes forward 2.4 m in .3 s (103 recorded steps)."""
    for seed in range(6):
        a = Arena([(1.0, 3045)], seed=seed, foe=ISSHIN, dist=lambda t: far)
        a.run()
        began, = [t for t, anim in a.acts if anim == 213301]
        for i in range(60):
            t = 4.45 + i / 60
            at = far - 1.64 * max(0.0, t - began) / .2 if t < began + .4 else far - 3.0
            met = any(4.517 + .1 * k <= t <= 4.717 + .1 * k and abs(at - 4 * k - 2) <= 1.5 for k in range(4)) and at > .8
            assert not met or began + 1 / 60 <= t <= began + .31, (seed, i, at)


@pytest.mark.parametrize("anim", [SPEAR + 55, SPEAR + 56])
@pytest.mark.parametrize("slow", [-.016, 0, .012])
def test_isshins_lightning_is_sent_back_before_his_gun_fires_or_stepped_out_of(anim, slow):
    """He draws it .8 s after the sweep. With the dance that is the end of it, as long as its first turn finds him on the ground again; without, all
    four of his shots come."""
    for seed in range(6):
        a = Arena([(1.0, anim), (3.42, SPEAR + 18)], seed=seed, slow=slow, foe=ISSHIN, thunder=True)
        a.run()
        assert [m[3] for m in a.met] == ["caught"] and [p["key"] for p in a.done] == ["dance"], (seed, a.met)
        a = Arena([(1.0, anim), (3.42, SPEAR + 18)], seed=seed, foe=ISSHIN, lag=lambda a, n: seed * .2333 / 5 if a == SPEAR + 55 else .06)
        a.run(d=defend.Defender())
        assert [m[3] for m in a.met] == ["dodged", "deflect", "deflect", "deflect", "dodged"], (seed, a.met)


def test_his_second_set_has_the_same_layers_as_the_first():
    assert {9510, 9999, foes.SETS[1] + 9510, foes.SETS[1] + 9999} <= defend.LAYERS and not set(ISSHIN.blows) & defend.LAYERS
    assert {a < foes.SETS[1] for a in ISSHIN.blows} == {True, False} and ISSHIN.blows[3015] == ((2, 3.367),)     # the first one costs nothing


# ---- Owl

def test_a_guard_stops_owls_second_blow_where_a_step_would_come_too_late():
    """He throws a shuriken and follows it. Wolf can step .6 s after his last step, and raise his guard after .4 s."""
    for stepped, key, what in (([(1.82, 213300)], "guard", "deflect"), ([], "step forward", "dodged")):
        for seed in range(6):
            a = Arena([(1.0, 3018)], wolf=stepped, seed=seed, foe=OWL, lag=lambda anim, blow: .05 if blow == 1 else .2)
            a.run()
            assert [m[1:4] for m in a.met] == [(3018, 1, "deflect"), (3018, 2, what)] and [p["key"] for p in a.done] == ["guard", key], (seed, a.met)


def test_what_he_has_thrown_goes_off_although_he_goes_on_to_something_else():
    for seed in range(6):
        a = Arena([(1.0, 3010, 1.95), (2.95, 3024), (6.0, 3064, 1.5), (7.5, 3000)], seed=seed, foe=OWL)
        a.run()
        assert [m[1:4] for m in a.met] == [(3010, 1, "dodged"), (3024, 1, "jumped"), (3064, 1, "dodged"), (3000, 1, "deflect")], (seed, a.met)


def test_the_fire_of_his_bird_is_jumped_and_his_own_thrust_behind_it_countered():
    """As recorded: the bird breathes fire 1.45 s after he has called it, and he begins his thrust as the fire starts."""
    for seed in range(6):
        a = Arena([(1.0, 3042, 3.0), (4.03, 3033)], beside=[(1.45, 3032), (2.45, 3004)], seed=seed, foe=OWL)
        d = a.run()
        assert [m[1:4] for m in a.met] == [(3004, 1, "jumped"), (3033, 1, "mikiri")] and [p["key"] for p in a.done] == ["jump", "step"], (seed, a.met)
        assert [b.key[1] for b in d.blows.values()] == [OWL.helpers[0].entity, OWL.entity]
