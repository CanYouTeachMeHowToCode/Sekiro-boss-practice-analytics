"""When Wolf strikes, walks up, kicks, gives the deathblow and locks on (attack.py), and the table of openings behind it. In the simulated
fight he stands and guards, strikes back as soon as he ever did in a recorded one, or attacks by himself; no swing and no kick may cost an
answer. No game, no key."""
from collections import Counter
import csv
import math

from arena import AIRBORNE, ALIGHTS, BOUNCE, DANCE, IDLE, KICK, SWINGS, Arena, F, PARRIES
import pytest
from research.sekiro_agent import attack, defend, opening_table, shadow
from research.sekiro_agent.foes import CASTLE, CASTLE_3, FOES, ISSHIN, OWL, SETS, TOMOE

STANDS, SPEAR, SPEAR_STANDS = 405010, SETS[1] + 3000, SETS[1] + 405010
LOST = {"hit", "guard"}
# what he began within .2 s of a guard (8400, 8401) and .35 s of a deflect (8500, 8501) in the recorded fights
REPLIES = [(TOMOE, *x) for x in ((8400, 3068), (8401, 3030), (8400, 3076), (8500, 3050), (8501, 3063), (8500, 3030), (8501, 3018))] + \
    [(CASTLE, *x) for x in ((8400, 3065), (8401, 3071), (8400, 3030), (8500, 3076), (8501, 3003), (8500, 3050))] + \
    [(ISSHIN, *x) for x in ((8400, 3071), (8401, 3072), (8500, 3075), (8501, 3070), (8501, 3011))] + \
    [(ISSHIN, SETS[1] + x, SPEAR + y) for x, y in ((8400, 2), (8400, 31), (8401, 1), (8401, 55), (8500, 13), (8500, 22), (8501, 11))] + \
    [(OWL, *x) for x in ((8400, 3066), (8400, 3068), (8400, 3005), (8401, 3061), (8401, 3063), (8500, 3065), (8501, 3061))]


def swings(a):
    return pressed(a, "attack")


def pressed(a, *keys):
    return [p for p in a.done if p["key"] in keys]


def begun(a, *anims):
    """When Wolf began one of these, from the log itself."""
    return [round(t, 3) for t, anim in a.acts if anim in anims]


def spans():
    return [(f, anim, lo, hi) for f in FOES for anim, his in attack.OPENINGS[f.entity].items() for lo, hi in his]


# ---- the table

def test_no_opening_lies_before_a_blow_of_the_same_animation():
    """A swing there would still go on when the answer to that blow has to begin."""
    assert len(spans()) > 300 and all(lo < hi for *_, lo, hi in spans())
    assert not {3009, 4110} & set(attack.OPENINGS[TOMOE.entity]) and not {3009, 4110} & set(attack.OPENINGS[CASTLE_3.entity])
    assert not {3042, 3043} & set(attack.OPENINGS[OWL.entity])          # nor while Owl calls his bird
    for foe, anim, lo, hi in spans():
        for due in opening_table.openings(anim, foe):
            assert hi <= due - opening_table.NEED_S or lo > due, (foe.entity, anim, lo, hi, due)


def test_his_standing_loop_is_no_play_of_his_own(tmp_path):
    """What he does above it goes on: its plays are as long, and its blows as near, as without it."""
    found = []
    for stance in ([], [(0.5, 7.0)]):
        log = tmp_path / f"{len(stance)}.csv"
        with open(log, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, shadow.FIELDS, extrasaction="ignore")
            w.writeheader()
            for rows, _ in Arena([(1.0, 3068), (4.0, 3030)], foe=CASTLE, stance=stance).frames():
                w.writerows(rows)
        found.append([(a, round(s, 2), [round(x, 2) for x in due]) for a, s, due in opening_table.plays(log, CASTLE)])
    assert found[0] == found[1] and [a for a, *_ in found[0]] == [3068, 405010, 3030]


def test_the_table_is_made_from_the_soonest_that_ever_came():
    need, late = opening_table.NEED_S, opening_table.LATER * F
    his = [(7000, 3.0, []), (7000, 2.0, [2.5]), (7000, 2.0, [1.0, 3.5])]        # (animation, how long, the openings to come)
    (*_, a, b, n), (*_, c, d, m), (*_, e, f, k) = opening_table.table(his, TOMOE)
    assert (float(a), n) == (0, 3) and 1.0 - need - 3 * F < float(b) <= 1.0 - need              # before the third play's at 1.0 s
    assert float(c) == pytest.approx(1.0 + late, abs=2 * F) and m == 3 and 2.5 - need - 3 * F < float(d) <= 2.5 - need
    assert float(e) == pytest.approx(2.0 + late, abs=2 * F) and k == 1 and float(f) == pytest.approx(3.0, abs=3 * F)    # only the first went on
    assert opening_table.table([(3009, 3.0, []), (4110, 3.0, [])], TOMOE) == []         # the grab: none, however quiet it looks
    assert opening_table.table([(3022, 3.0, []), (4100, 3.0, [])], CASTLE) == []        # nor while he jumps on Wolf where he lies
    assert opening_table.table([(7001, 9.0, [])], CASTLE) == [(CASTLE.entity, 7001, "0.000", "", 1)]    # as long as it goes on


def test_what_his_ai_can_do_counts_as_if_it_had_been_recorded():
    """3001 can come 1.12 s after the beginning of 3000, and its blow half a second later."""
    need = opening_table.NEED_S
    (*_, a, b, _), (*_, c, d, _) = opening_table.table([(3000, 3.0, opening_table.openings(3000, ISSHIN))], ISSHIN)
    assert float(a) > 0.667 and 1.62 - need - 3 * F < float(b) <= 1.62 - need and 1.12 < float(c) < 1.12 + 5 * F and float(d) > 2.9
    assert all(a in ISSHIN.blows and b in ISSHIN.blows for a, (b, *_) in opening_table.POSSIBLE[ISSHIN].items())
    assert all(a in {*OWL.blows, 13800} and b in OWL.blows for a, (b, *_) in opening_table.POSSIBLE[OWL].items())


def test_an_attack_that_was_broken_off_counts_as_if_it_had_not_been(tmp_path):
    """3055 strikes .37 s after it began. In every recorded play Wolf's sword broke it off before that, and the table took it for harmless."""
    a = Arena([(1.0, 8501, 0.25), (1.25, 3055, 0.3), (1.55, 8010, 1.0), (2.55, STANDS, 2.0)])
    rows = [r for both, _ in a.frames(end=5.0) for r in both]
    with open(tmp_path / "log.csv", "x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    his = {anim: opens for anim, _, opens in opening_table.plays(tmp_path / "log.csv", TOMOE)}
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
def test_nothing_goes_down_when_the_game_is_not_in_front_and_only_the_lock_on_when_he_is_not_locked(why):
    no = lambda t: t > 4.0                      # noqa: E731
    a = Arena([(1.0, STANDS, 20.0)], dist=lambda t: 2.0 if t > 2 else 6.0, **({"locked": no} if why == "unlocked" else {"front": no}))
    a.run(attacks=True, end=6.0)
    assert min(p["down"][0] for p in swings(a)) > 4.0 and a.walks == []
    before = [p["key"] for p in a.done if p["down"][0] < 4.0]
    assert before == [] if why == "focus" else set(before) == {"lock"} and len(before) >= 10


# ---- nobody is locked on

def comes_up(a, start=25.0):
    """He walks up from 25 m as he did in the recordings, and each step of Wolf's makes it 3 m less."""
    return lambda t: max(2.0, start - 5.0 * max(0.0, t - 1.0) - 3.0 * len([p for p in pressed(a, "step forward") if p["down"][0] < t]))


@pytest.mark.parametrize("entity, name", [("1110890", "Genichiro in the Reflection of Strength"), ("1110891", "his phase 3"), ("1110850", "the Great Shinobi Owl")])
@pytest.mark.parametrize("locked", [True, False])
def test_nothing_at_all_goes_down_at_a_boss_it_does_not_know(entity, name, locked):
    a = Arena([(1.0, 3000), (3.0, 3044), (7.0, 3025), (10.0, 3007)], foe=CASTLE, locked=lambda t: locked)
    d = defend.Defender()
    at = attack.Attacker(d)
    for rows, _ in a.frames(13.0):
        blow, _ = d.step([dict(r, entity=entity) if r["who"] == "boss" else r for r in rows], lambda: 1.0)
        assert blow is None and at.step()[0] == ""


@pytest.mark.parametrize("reach, keys", [(30.0, ["lock"]), (21.4, ["lock", "step forward", "lock"]), (16.0, ["lock", "step forward"] * 2 + ["lock"])])
def test_he_locks_on_by_himself_and_steps_forward_where_that_is_too_far(reach, keys):
    a = Arena([(0.0, STANDS, 60.0)], wolf=[(0.0, 700010), (1.0, IDLE)], locked=[False], lock_m=reach)
    a.dist = comes_up(a)
    a.run(attacks=True, end=9.0)
    mine = pressed(a, "lock", "step forward")
    free = begun(a, IDLE)[0]
    assert [p["key"] for p in mine] == keys and a.lock == [True] and free <= mine[0]["down"][0] < free + .05
    for p, q in zip(mine, mine[1:]):
        wait = attack.LOCK_S + defend.LEAD_S if p["key"] == "lock" else attack.STEP_WAIT_S - defend.LEAD_S
        assert q["down"][0] - p["down"][0] == pytest.approx(wait, abs=.02)
    assert all(p["down"][0] > mine[-1]["down"][0] for p in swings(a)) and len(a.strikes) >= 5


def test_with_a_dead_key_he_goes_on_as_soon_as_the_owner_locks_on():
    a = Arena([(0.0, STANDS, 60.0)], locked=lambda t: t > 6.0)
    a.dist = comes_up(a)
    a.run(attacks=True, end=9.0)
    keys = [p["key"] for p in a.done if p["down"][0] < 6.0]
    far = [p["down"][0] for p in pressed(a, "step forward")]
    assert set(keys) == {"lock", "step forward"} and keys.count("lock") >= 8 and 1 <= len(far) <= 3 and min(map(a.dist, far)) > attack.LOCK_M - 3.1
    assert all(p["down"][0] < 6.1 for p in pressed(a, "lock", "step forward")) and swings(a)[0]["down"][0] < 6.1 + attack.AGAIN_S


def test_a_lost_lock_comes_back_at_once_and_is_not_taken_off_again():
    a = Arena([(0.0, STANDS, 60.0)], locked=[True])
    frames, cut = a.frames, [3.0, 5.0]

    def losing(end=None):
        for rows, timing in frames(end):
            if cut and a.t >= cut[0]:
                cut.pop(0)
                a.lock[0] = False
            yield rows, timing
    a.frames = losing
    a.run(attacks=True, end=8.0)
    assert [p["down"][0] for p in pressed(a, "lock")] == pytest.approx([3.0 + attack.LOST_S, 5.0 + attack.LOST_S], abs=.03) and a.lock == [True]


def test_a_reading_of_the_lock_that_slips_presses_nothing():
    a = Arena([(0.0, STANDS, 60.0)], locked=lambda t: not 3.0 <= t < 3.0 + attack.LOST_S - .01)
    a.run(attacks=True, end=5.0)
    assert not pressed(a, "lock", "step forward") and len(swings(a)) >= 4


@pytest.mark.parametrize("scene", [700010, 110030, 228511700])
def test_no_lock_on_in_a_scene_or_while_he_gets_up_from_the_dead(scene):
    a = Arena([(0.0, STANDS, 60.0)], wolf=[(0.5, scene)], locked=lambda t: t < 0.5)
    a.run(attacks=True, end=0.5 + min(1.0, defend.GUARDS[scene][0][-1][1]))
    assert not pressed(a, "lock", "step forward")


def test_when_owl_has_vanished_he_is_waited_for_answered_and_locked_on_to_again():
    """Nothing can lock on to him meanwhile. He comes back with a strike, and the key goes down as he does, well before it."""
    for seed in range(4):
        a = Arena([(1.0, 3010, 2.0), (3.0, 400000, 1.5), (4.5, 40000, 1.5), (6.0, 20001, .5), (6.5, 3036, 2.2), (8.7, STANDS, 20.0)], seed=seed, foe=OWL,
                  locked=[True], dist=lambda t: 3.0)
        a.run(attacks=True, end=12.0)
        met, keys = {m[1]: m[3] for m in a.met}, pressed(a, "lock", "step forward")
        assert met == {3010: "dodged", 3036: "dodged"} and [p["key"] for p in keys] == ["lock"] and a.lock == [True], (seed, a.met, keys)
        assert 6.5 < keys[0]["down"][0] < 6.6 and not [p for p in a.done if 3.0 < p["down"][0] < 6.5] and a.strikes[-1] > 9.0


# ---- when he attacks

@pytest.mark.parametrize("foe, script", [
    (TOMOE, [(1.0, 3000), (4.0, 3068), (7.5, 3092), (15.0, 3085), (20.0, 3007), (25.0, 3080), (29.0, 3018), (32.0, 3009)]),
    (CASTLE, [(1.0, 3000), (4.0, 3044), (7.5, 3092), (15.0, 3037), (16.82, 3020), (20.0, 3007), (25.0, 3025), (29.0, 3018), (32.0, 3022)]),
    (CASTLE_3, [(1.0, 3000), (4.0, 3042), (7.5, 3092), (15.0, 3043), (20.0, 3007), (25.0, 3080), (29.0, 3039), (33.0, 3009)]),
    (ISSHIN, [(1.0, 3000), (2.12, 3001), (5.0, 3011), (6.92, 3012), (9.0, 3045), (13.36, 8400, 0.4), (13.76, 3003), (17.0, 3005), (22.0, 3072, 1.7),
              (23.7, 3077), (28.0, 3018, 0.82), (28.82, 3026), (32.0, 3072)]),
    (ISSHIN, [(1.0, SPEAR), (1.95, SPEAR + 27), (3.67, SPEAR + 28), (5.5, SPEAR_STANDS), (7.5, SPEAR + 55), (9.92, SPEAR + 18),
              (13.5, SPEAR_STANDS), (15.5, SPEAR + 20, 2.92), (18.42, SPEAR + 21), (23.0, SPEAR_STANDS), (25.0, SPEAR + 19), (26.58, SPEAR + 6),
              (30.0, SPEAR_STANDS), (32.0, SPEAR + 11), (34.35, SPEAR + 90), (38.0, SPEAR + 24), (40.1, SPEAR + 16)])])
def test_no_swing_costs_an_answer_while_he_attacks_by_himself(foe, script):
    """Isshin's attacks each come as soon after the one before as they ever did. The lightning Wolf sends back (3055) fells him before he fires (3018)."""
    for seed in range(6):
        a = Arena(script, seed=seed, foe=foe, thunder=foe is ISSHIN)
        a.run(attacks=True)
        assert not LOST & {m[3] for m in a.met} and len(a.strikes) >= 15, (seed, a.met)


def test_he_strikes_on_while_his_guard_is_thrown_open():
    """A blow of Wolf's broke off the attack before his grab, and he reels for 2.3 s. In the first two castle fights that were won Wolf just stood there."""
    assert opening_table.table([(8503, 2.4, []), (8503, 0.7, [0.8])], CASTLE) == [(CASTLE.entity, 8503, "0.000", "1.670", 2)]
    for seed in range(4):
        a = Arena([(1.0, 3037, 1.48), (2.48, 3102, 0.13), (2.61, 8503, 2.33), (4.94, 3003)], seed=seed, foe=CASTLE)
        a.run(attacks=True)
        assert len([t for t in a.strikes if 2.61 < t < 4.94]) >= 3 and not LOST & {m[3] for m in a.met}, (seed, a.strikes, a.met)


def test_no_swing_out_of_the_dance_before_wolf_is_down_again():
    for seed in range(4):
        a = Arena([(1.0, 3042), (3.5, STANDS, 9.0)], seed=seed, foe=CASTLE_3)
        a.run(attacks=True, end=7.0)
        danced, down = begun(a, DANCE, ALIGHTS)
        assert min(t for t in begun(a, *SWINGS) if t > danced) == pytest.approx(down + defend.SWINGS[ALIGHTS][0][0], abs=3 * F)


@pytest.mark.parametrize("foe, parry, reply", REPLIES)
def test_no_swing_costs_an_answer_when_he_strikes_back_at_once(foe, parry, reply):
    for seed in range(4):
        a = Arena([(1.0, STANDS, 60.0)], seed=seed, parries=[(parry, reply)] * 40, foe=foe)
        a.run(attacks=True, end=20.0)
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
    assert len(his) > 5 and all(any(lo <= age <= hi + .01 for lo, hi in attack.OPENINGS[TOMOE.entity][anim]) for anim, age in his)


# ---- he sweeps, and Wolf has jumped

@pytest.mark.parametrize("sweep", [3007, 3067])
@pytest.mark.parametrize("reels", [8050, 8051, None])
def test_a_jump_over_a_sweep_goes_on_to_a_kick_and_a_blow_in_the_air(sweep, reels):
    for seed in range(4):
        a = Arena([(1.0, sweep), (1.0 + TOMOE.blows[sweep][0][1] + 2.2, 3004)], seed=seed, reels=[reels], dist=lambda t: 1.5)
        a.run(attacks=True)
        jump, kick = pressed(a, "jump")
        off, = begun(a, AIRBORNE)
        assert not LOST & {m[3] for m in a.met} and (a.met[0][3], len(a.met)) == ("jumped", 3), a.met
        assert kick["branch"] == "kick" and begun(a, KICK) == [pytest.approx(off + attack.KICK_S[0], abs=1.5 * F)]
        assert len(a.kicks) == 1 and begun(a, 50308000) == [pytest.approx(begun(a, BOUNCE)[0] + .7, abs=2 * F)] or reels is None


def test_a_kick_that_misses_costs_no_answer_and_none_is_tried_from_too_far():
    for seed in range(6):                       # his next blow comes as soon as one ever did
        script = [(1.0, 3067), (1.0 + 1.067 + 1.25 - TOMOE.blows[3000][0][1], 3000)]
        a = Arena(script, seed=seed, dist=lambda t: 1.5 if t < 2.3 else 4.0)
        a.run(attacks=True)
        assert len(begun(a, KICK)) == 1 and not a.kicks and [m[3] for m in a.met] == ["jumped", "deflect"], a.met
        a = Arena(script, seed=seed, dist=lambda t: 4.0 if t < 3 else 2.0)
        a.run(attacks=True)
        assert len(pressed(a, "jump")) == 1 and [m[3] for m in a.met] == ["jumped", "deflect"]


@pytest.mark.parametrize("script, then", [([(1.0, 3005)], 3000), ([(1.0, 3072, 1.7), (2.7, 3077)], 3071), ([(1.0, SPEAR + 6)], SPEAR + 1),
                                          ([(1.0, SPEAR + 14)], SPEAR + 2)])
def test_a_blow_from_the_air_ends_whatever_isshin_has_begun(script, then):
    """Kicked off a sweep he begins the next attack half a second later, and there is no opening in it. All 32 recorded blows from the air made him
    parry instead of going on."""
    for seed in range(4):
        reels = then - then % 100_000_000 + 8050
        first = Arena(script, seed=seed, reels=[reels], dist=lambda t: 1.5, foe=ISSHIN)
        first.run(attacks=True)
        a = Arena([*script, (first.kicks[0] + .5, then)], seed=seed, reels=[reels], dist=lambda t: 1.5, foe=ISSHIN)
        a.run(attacks=True)
        assert begun(a, 50308000) == [pytest.approx(begun(a, BOUNCE)[0] + .7, abs=2 * F)] and not LOST & {m[3] for m in a.met}, a.met
        assert then not in {m[1] for m in a.met} and not attack.opening(ISSHIN, then, .2)


def test_nobody_kicks_off_owls_head():
    a = Arena([(1.0, 3024), (5.0, 3090)], foe=OWL)
    a.run(attacks=True)
    assert {m[3] for m in a.met} == {"jumped"} and not begun(a, KICK)


def test_while_owls_bird_breathes_fire_he_is_left_alone():
    """He would parry a blow of Wolf's and strike back just as the fire arrives. He calls it at 1.0, and it passes Wolf before 4.5."""
    a = Arena([(1.0, 3042, 2.5), (3.5, 405001, 20.0)], beside=[(1.45, 3032), (2.45, 3004)], foe=OWL)
    a.run(attacks=True, end=7.0)
    assert [m[1:4] for m in a.met] == [(3004, 1, "jumped")] and not [p for p in swings(a) if 1.0 < p["down"][0] < 4.0] and len(a.strikes) >= 2


def test_the_fire_of_owls_bird_counts_in_whatever_he_does_meanwhile(tmp_path):
    a = Arena([(1.0, 3042, 2.0), (3.0, STANDS, 3.0), (6.0, 405001)], beside=[(1.45, 3032), (2.45, 3004)], foe=OWL)
    with open(tmp_path / "log.csv", "x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, shadow.FIELDS, extrasaction="ignore")
        w.writeheader()
        for rows, _ in a.frames():
            w.writerows(rows)
    due = 2.45 + 1.5 - defend.WINDOW["jump"][0]         # its window opens then, less the jump's lead
    assert {anim: opens for anim, _, opens in opening_table.plays(tmp_path / "log.csv", OWL)} == \
        {3042: [pytest.approx(due - 1.0, abs=.02)], STANDS: [pytest.approx(due - 3.0, abs=.02)], 405001: []}


def test_a_jump_over_nothing_is_no_reason_to_kick():
    a = Arena([(1.0, STANDS, 20.0)], wolf=[(2.0, 201001)])
    a.run(attacks=True, end=4.0)
    assert not pressed(a, "jump") and not [p for p in swings(a) if 2.0 < p["down"][0] < 2.9]


# ---- his posture is broken

@pytest.mark.parametrize("anim", attack.DOWN)
def test_the_deathblow_is_asked_for_in_time_and_again_until_it_comes(anim):
    a, again = Arena([(1.0, 3000), (2.6, anim, 30.0)], seed=1, dist=lambda t: 1.6), attack.PATIENT_S if anim in attack.KNEELS else attack.AGAIN_S
    a.run(attacks=True, end=2.6 + attack.DOWN[anim] + 5 * again)
    asked = [(p["down"][0] - 2.6, p["branch"]) for p in swings(a) if p["down"][0] > 2.6]
    assert attack.DOWN[anim] - defend.LATENCY - F <= asked[0][0] < attack.DOWN[anim] and {why for _, why in asked} == {"deathblow"}
    assert len(asked) >= 5 and all(-1e-6 < b - a - again < .02 for (a, _), (b, _) in zip(asked, asked[1:]))


def test_the_last_blow_needs_no_lock_on():
    a = Arena([(1.0, 20200)], locked=lambda t: t < 1.2, dist=lambda t: 1.8)
    a.run(attacks=True, end=3.0)
    assert {(p["key"], p["branch"]) for p in a.done if p["down"][0] > 1.0} == {("attack", "deathblow")}
    assert attack.DOWN[20200] - defend.LATENCY - F <= min(p["down"][0] for p in a.done if p["down"][0] > 1.0) - 1.0 < attack.DOWN[20200]


@pytest.mark.parametrize("kneels", attack.KNEELS)
@pytest.mark.parametrize("far", [1.5, 3.0])
def test_isshin_kneels_and_gets_the_last_blow_from_wherever_wolf_stands(kneels, far):
    """Nobody is locked on any more. One try of the key, then Wolf walks up to him, and the key goes down once he has waited for 2 s: after 1 s it
    was only a swing (2026-12-31)."""
    a = Arena([(1.0, kneels, 30.0)], foe=ISSHIN, locked=lambda t: t < 1.0)
    a.dist = lambda t: max(1.5, far - 3.0 * sum(min(t, off) - on for (on, _), (off, _) in zip(a.walks[::2], [*a.walks[1::2], (t, 0)])))
    a.run(attacks=True, end=3.9)
    late = [p for p in a.done if p["down"][0] >= 1.0]
    assert [p["key"] for p in late].count("lock") == (far > attack.KILL_M) and {p["key"] for p in late} <= {"lock", "attack"}
    assert bool(a.walks) == (far > attack.KILL_M) and {p["branch"] for p in late if p["key"] == "attack"} == {"deathblow"}
    blow, = [p["down"][0] for p in late if p["key"] == "attack"]
    assert 1.95 <= blow - 1.0 < 2.05


@pytest.mark.parametrize("down", sorted(defend.DOWNED))
def test_wolf_steps_up_from_the_ground_as_soon_as_the_game_lets_him(down):
    a = Arena([(1.0, STANDS, 20.0)], wolf=[(2.0, down)])
    a.run(attacks=True, end=4.0)
    step = next(p for p in a.done if p["down"][0] > 2.0)
    assert (step["key"], step["branch"]) == ("step", "get up") and step["down"][0] - 2.0 == pytest.approx(defend.MOVES[down][0][0] - .01, abs=.03)
    assert len(pressed(a, "step")) == 1 and len(swings(a)) > 2


def test_thrown_down_by_the_second_strike_he_is_up_again_before_the_next_blow():
    """The first live fight with Isshin: he lay there for 4.7 s, and a blow met him as he got up. A guard that is already planned goes before it."""
    for seed in range(4):
        a = Arena([(1.0, 3045), (5.3, 3013)], seed=seed, foe=ISSHIN, slow=.0, wolf=[(4.3, 250000)])        # he drinks, and the second strike meets him
        a.run(attacks=True)
        assert [m[3] for m in a.met] == ["deflect", "hit", "deflect"] and [p["branch"] for p in pressed(a, "step")] == ["get up"], (seed, a.met)
        a = Arena([(2.0, 3000)], seed=seed, wolf=[(2.0 + TOMOE.blows[3000][0][1] - .75, 100300)])
        a.run(attacks=True)
        assert [m[3] for m in a.met] == ["deflect"] and not pressed(a, "step"), (seed, a.met)


def test_nobody_walks_up_to_isshin_while_he_draws_his_spear():
    a = Arena([(2.0, 3015)], foe=ISSHIN, dist=lambda t: 6.0)
    a.run(attacks=True)
    assert [on for _, on in a.walks[:3]] == [True, False, True] and a.walks[1][0] == pytest.approx(2.0, abs=.05) and 5.8 < a.walks[2][0] < 6.0
    assert {m[3] for m in a.met} == {"dodged"}


@pytest.mark.parametrize("slow", [-.02, 0, .02])
@pytest.mark.parametrize("after", [.1, .283, .433])
def test_thrown_back_by_the_spear_draw_wolf_lies_until_it_comes_round_and_gets_up_through_it(slow, after):
    """The second live fight: up again at once, towards him, his guard raised too early and a swing begun before it was over: 652 HP."""
    for seed in range(4):
        a = Arena([(1.0, 3015)], seed=seed, slow=slow, foe=ISSHIN, wolf=[(2.1, 100400)], lag=lambda *_: after)
        a.dist = lambda t: 2.0 if t < 2.1 else max(2.2, 6.0 - 5.0 * sum(max(0.0, t - u) for u, x in a.acts if x == 206110))
        a.run(attacks=True, end=7.1)
        up, = [u for u, x in a.acts if x == 206110]
        late = [x for x in a.strikes if x > 2.1]
        assert {m[3] for m in a.met} == {"dodged"} and 4.3 < up < 4.5 and late[0] > 4.8 and len(late) >= 3, (seed, a.met, a.strikes)


def test_not_thrown_back_by_it_he_steps_out_of_the_end_of_it():
    for seed in range(8):
        a = Arena([(1.0, 3015)], seed=seed, foe=ISSHIN)
        a.run(attacks=True, end=7.1)
        assert {m[3] for m in a.met} == {"dodged"} and not [p for p in swings(a) if 4.36 < p["down"][0] < 4.8], (seed, a.met)


def test_a_kick_that_breaks_his_posture_is_followed_by_the_deathblow_from_the_air():
    a = Arena([(1.0, 3007)], reels=[8300], dist=lambda t: 1.9)      # Wolf is above him: nearer than 1.7 m he never is
    a.run(attacks=True, end=5.0)
    landed, = a.kicks
    after = [p for p in a.done if landed < p["down"][0] < landed + .7]          # the recorded ones were taken .5 to .6 s after it
    assert {(p["key"], p["branch"]) for p in after} == {("attack", "deathblow")} and not [on for t, on in a.walks if on and landed < t < landed + .7]
    assert len(after) == 3 and after[0]["down"][0] < landed + attack.DOWN[8300]


def test_after_his_own_swing_broke_it_wolf_walks_up_to_him_first():
    a = Arena([(0.0, 3000), (1.0, 8300)], dist=lambda t: max(1.2, 3.0 - (t - 1.0) * 3.0))
    a.run(attacks=True)
    near = 1.0 + (3.0 - attack.KILL_M) / 3.0
    blow = next(p for p in swings(a) if p["down"][0] > 1.05)
    assert any(on and 1.0 <= t < 1.1 for t, on in a.walks) and near <= blow["down"][0] < near + .1 and blow["branch"] == "deathblow"


def test_what_wolf_is_doing_decides_whether_the_key_is_worth_pressing():
    assert attack.may_swing(0, 0.0, 5.0) and not attack.may_swing(50150000, 0.0, 0.2) and attack.may_swing(50150000, 0.0, 0.45)
    assert not attack.may_swing(50300000, 0.0, 0.1) and not attack.may_swing(228510100, 0.0, 0.5)
    in_the_air, landed = (201001, 201011, 201050, KICK), 201040
    assert not any(attack.may_swing(a, 0.0, 0.7) for a in in_the_air) and attack.may_swing(landed, 0.0, 0.2)
    assert not attack.may_swing(BOUNCE, 0.0, 0.6) and attack.may_swing(BOUNCE, 0.0, 0.7)
    assert not attack.opening(TOMOE, 3009, 1.0) and attack.opening(TOMOE, STANDS, 3.0) and not math.isinf(attack.SWING_M)
