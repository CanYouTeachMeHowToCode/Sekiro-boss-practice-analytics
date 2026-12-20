"""What the log says of a hit (m8_settlement.py): made-up moments for what could fool it, and the excerpts of
backend/tests/data. Run: python -m pytest research/game_state/tests"""
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "research/game_state"))
import m8_settlement as st  # noqa: E402

DATA = REPO / "backend/tests/data"
ISSHIN = st.bosses.ISSHIN


def hit(t, contact=None, response="deflect", anim=3000, number=1, kind="attack", **more):
    """A hit of Isshin's. 3000 is worth AtkStam 9, the quad shot 100003018 AtkStam 3."""
    return SimpleNamespace(**{**dict(
        time_s=t, end_s=t + 0.1, contact_s=contact, response=response, animation=anim, number=number, kind=kind, occurrence=1,
        phase=2 if anim > 100_000 else 1, flags=(), outcomes=("contact",) if contact else ("no_contact",), events=(), wolf=(),
        repress=None, press_s=None), **more})


def fight(*hits, **more):
    return SimpleNamespace(**{**dict(start_s=0.0, duration_s=100.0, hits=hits, failures=(), unmatched_responses=(), hp_drops=()), **more})


class Log(st.Log):
    """The records themselves, with no file: each a list as st.Log keeps it."""

    def __init__(self, metres=5.0, height=0.0, **records):
        self.boss, self.metres, self.height = ISSHIN, metres, height
        self.boss_drops, self.wolf_drops, self.reactions, self.strikes, self.boss_hp, self.timeline = [], [], [], [], [], []
        self.t = [9.95 + k / 60 for k in range(9)]
        self.__dict__.update(records)
        self.times = [t for t, _ in self.timeline]

    def can_lose(self, t, entities=None):
        return True

    def distance(self, t):
        return self.metres

    def path(self, a, b):
        return [(0.0, 0.0, 0.0), (0.0, self.height, 0.0)]


DEFLECT = dict(boss_drops=[(9.97, 159, 3000)], reactions=[(10.02, "deflect", 9600)], wolf_drops=[(9.98, 36, 0, 200)])
GUARD = dict(reactions=[(10.02, "guard", 9700)], wolf_drops=[(9.98, 72, 100, 200)])
MIKIRI = dict(boss_drops=[(9.97, 700, 3000)], reactions=[(10.02, "mikiri", 13800)])


def graded(log, response, **more):
    return st.evidence(log, fight(hit(9.95, 10.0, response, **more)), 4.0)[0]


@pytest.mark.parametrize("records, true", [(DEFLECT, "deflect"), (GUARD, "guard"), (MIKIRI, "mikiri")])
def test_a_wrong_name_is_told_from_the_right_one(records, true):
    """The review of 2026-12-14: a Mikiri named a deflect was still confirmed, since both cost the boss posture. His own
    animation tells them apart, and Wolf's posture."""
    for name in ("deflect", "guard", "mikiri"):
        assert graded(Log(**records), name)["grade"] == ("strong" if name == true else "conflict"), name


def test_what_a_channel_says_does_not_depend_on_the_recognition():
    said = [graded(Log(**DEFLECT), name)["says"] for name in ("deflect", "guard", "mikiri")]
    assert said[0] == said[1] == said[2] == {"boss_posture": ["deflect", "mikiri"], "reaction": ["deflect"], "wolf_posture": ["deflect"]}


def test_one_record_or_one_that_fits_two_names_is_weak_and_none_is_none():
    assert graded(Log(boss_drops=[(9.97, 159, 3000)]), "deflect")["grade"] == "weak"         # a deflect's, or a Mikiri's
    assert graded(Log(), "deflect", anim=100003018, kind="bullet")["grade"] == "none"
    quiet = graded(Log(), "guard")                                      # the boss's posture standing still speaks for a guard
    assert quiet["says"] == {"boss_posture": ["guard"]} and quiet["grade"] == "weak"
    both = Log(reactions=[(10.02, "deflect", 9600), (10.05, "guard", 9700)])
    assert graded(both, "deflect")["grade"] == graded(both, "guard")["grade"] == "conflict"


def test_wolfs_posture_does_not_back_a_press_in_the_hits_frame_it_decided():
    """Plan item 30 (2026-12-19): for a deflect pressed in the frame of its hit the analysis settled it by Wolf's posture
    (or HP), so that posture is kept as used, not counted again; only the boss's records back it. A shot has none of them:
    nothing backs it, and it is a check card."""
    melee = graded(Log(**GUARD), "guard", repress="posture", press_s=0.0)
    assert melee["says"] == {"boss_posture": ["guard"], "reaction": ["guard"]} and melee["grade"] == "strong"
    assert melee["used"]["wolf_posture"] == {"says": ["guard"], "ratio": 2.0}
    assert melee["used"]["wolf_posture_raw"]["lost"] == 72 and melee["repress"]["basis"] == "posture"
    assert melee["repress"]["press_s"] == 0.0 and melee["repress"]["frame_gap_s"] == pytest.approx(1 / 60, abs=1e-3)
    shot = graded(Log(wolf_drops=[(9.98, 22, 0, 200)]), "guard", anim=100003018, kind="bullet", repress="posture", press_s=0.0)
    assert shot["says"] == {} and shot["grade"] == "none" and shot["used"]["wolf_posture"]["says"] == ["guard"]
    kept = graded(Log(wolf_drops=[(9.98, 36, 0, 200)]), "deflect", repress="unsettled", press_s=0.0)
    assert kept["says"].get("wolf_posture") is None and kept["repress"]["basis"] == "unsettled"
    plain = graded(Log(**GUARD), "guard")                       # pressed earlier: Wolf's posture is a record of its own
    assert plain["says"]["wolf_posture"] == ["guard"] and "repress" not in plain


def test_the_scale_is_calibrated_in_each_fight_alone():
    """calibrate() (plan item 30): the fight's own melee hits the boss's reaction calls deflected, at least five; a fight
    with fewer has none, whatever other fights hold."""
    def deflects(n, at=10.0):
        hits = [hit(at + 2 * k - 0.05, at + 2 * k) for k in range(n)]
        return hits, dict(reactions=[(at + 2 * k + 0.02, "deflect", 9600) for k in range(n)],
                          wolf_drops=[(at + 2 * k - 0.02, 36, 0, 200) for k in range(n)])
    five, records = deflects(5)
    assert st.calibrate(Log(**records), fight(*five)) == 4.0                  # 36 / AtkStam 9
    four, records = deflects(4)
    assert st.calibrate(Log(**records), fight(*four)) is None
    log = Log(**deflects(9)[1])                                                 # the log holds nine, the fight four of them
    assert st.calibrate(log, fight(*deflects(9)[0][:4])) is None


def test_one_record_counts_for_one_hit():
    """The boss's reaction at 10.14 lies in the windows of the contacts at 10.00 and 10.18: it is the nearer one's."""
    log = Log(reactions=[(10.14, "deflect", 9600)], boss_drops=[(9.97, 159, 3000), (10.15, 159, 2800)])
    e = st.evidence(log, fight(hit(9.95, 10.0), hit(10.13, 10.18, number=1, anim=3001)), 4.0)
    assert e[0]["says"] == {"boss_posture": ["deflect", "mikiri"]} and "reaction" in e[1]["says"]
    assert [e[i]["grade"] for i in (0, 1)] == ["weak", "strong"]


def test_a_shot_takes_nothing_from_the_bosss_posture():
    log = Log(boss_drops=[(9.97, 159, 3000)], wolf_drops=[(9.98, 11, 0, 200)])
    e = graded(log, "deflect", anim=100003018, kind="bullet")
    assert e["says"] == {"wolf_posture": ["deflect"]} and e["grade"] == "weak"


def test_a_lightning_is_backed_by_the_blow_it_sends_back_and_by_the_air():
    strike = [(10.97, 4011)]
    grade = lambda log, **more: graded(log, "lightning", anim=100003055, **more)["grade"]
    assert grade(Log(strikes=strike, height=0.9)) == "strong" and grade(Log(height=0.9)) == grade(Log(strikes=strike)) == "weak"
    assert grade(Log()) == "none"
    assert grade(Log(strikes=strike, height=0.9), flags=("art",)) == "weak"          # told by the blow itself: not a second record


def test_a_volley_is_paired_by_distance_and_speed():
    """The review's four shots at 10.00, 10.23, 10.43 and 10.70 s. Paired with the first three, the contacts at 10.30, 10.53
    and 10.73 s would each have flown 0.30 s: 18 m and more. Nearer, they were the last three."""
    shots = (10.0, 10.23, 10.43, 10.7)

    def open_items(contacts, metres):
        hits = [hit(t, c, "deflect" if c else "dodge", 100003018, n, "bullet") for n, (t, c) in enumerate(zip(shots, contacts), 1)]
        f, log = fight(*hits), Log(metres=metres)
        return [(a["code"], a["what"]) for a in st.scan(log, f, {}) if a["code"] in ("volley", "flight")]
    assert open_items((10.3, 10.53, 10.73, None), 5.0) == [("volley", "按距离和速度，碰到的是第 2、3、4 发；程序说是第 1、2、3 发")]
    assert open_items((None, 10.3, 10.53, 10.73), 5.0) == []            # the pairing that fits, and the only one
    assert open_items((10.1, 10.33, 10.53, None), 5.0) == []
    (code, what), = open_items((None, 10.64, None, None), 20.0)         # only from far off do two fit: a person's to see
    assert (code, what) == ("volley", "按距离和速度，碰到的是第 2 发，或者第 3 发；程序说是第 2 发")


def test_a_shot_that_flew_too_long_is_open_when_another_fits():
    """Castle Genichiro's 3034 and 3036 (2026-11-30 test, fight 2 at 70.93 s): hit 0.02 s after the second arrow, the damage
    was given to the first, 1.02 s before."""
    first, second = (hit(t, c, "attack", 3034, 1, "bullet", occurrence=o) for t, c, o in ((9.0, 10.02, 1), (10.0, None, 2)))
    second.animation = 3036
    log = Log(metres=2.0)
    log.boss = st.bosses.GENICHIRO
    f = fight(first, second)
    (item,) = [a for a in st.scan(log, f, {}) if a["code"] == "flight"]
    assert item["hits"] == [0, 1] and "飞了 1.02 秒" in item["what"]
    second.time_s = 12.0                                                # no other: a slow arrow, and nothing to choose between
    assert not [a for a in st.scan(log, f, {}) if a["code"] == "flight"]


def test_events_no_hit_explains_are_open_first():
    failure = SimpleNamespace(unmatched=(("damage", 20.0, "时间对不上"),))
    f = fight(hit(9.95, 10.0), failures=(failure,), unmatched_responses=((30.0, 50130000, "deflect"),), hp_drops=((40.0, 500, 400),))
    log = Log(**{**DEFLECT, "wolf_drops": [*DEFLECT["wolf_drops"], (40.0, 0, 100, 200)], "reactions": [*DEFLECT["reactions"], (50.0, "guard", 9700)]})
    left = st.scan(log, f, st.evidence(log, f, 4.0))
    assert [(a["code"], a["t"]) for a in left] == [("event", 20.0), ("stray", 30.0), ("hp", 40.0), ("trace", 50.0)]


def test_the_facts_tell_the_last_of_several_slashes():
    """The rehearsal's S003: three slashes up to the blow that killed him, told as one 0.98 s before it."""
    slashes = [(9.02, 50300001), (9.32, 50300101), (9.85, 50300010), (10.07, 50300110)]
    told = st.facts(Log(timeline=slashes), fight(), hit(10.0))
    assert told == "-0.98 到 +0.07 一直 出刀"


def test_how_long_ago_an_action_was_is_the_logs_to_tell():
    step, run = 213302, 403                                             # GroundStep_B, StandRunStart_R
    inferred = lambda: hit(10.0, None, "none")
    last = lambda *starts: st.last_actions(Log(timeline=list(starts)), fight(inferred()))[0][:2]
    assert last((9.5669, step)) == ("dodge", pytest.approx(0.4331))     # past the 0.4 s: none, but he did step
    assert last((9.5669, step), (9.8, run)) == (None, None)             # he was running by then
    near = [a["code"] for a in st.scan(Log(timeline=[(9.58, step)]), fight(inferred()), {})]
    assert near == ["limit"]                                            # 0.42 s: two frames past it, listed and never asked
    assert st.KINDS["limit"][2] == ""


@pytest.mark.parametrize("log, slug, grades, left", [
    ("companion_phase3_lightning", "genichiro-ashina", {"strong": 8, "weak": 1, "none": 2}, 0),
    ("isshin_phases_lightning", "isshin-sword-saint", {"strong": 30, "weak": 10}, 0),
    ("tomoe_mortal_blade", "genichiro-way-of-tomoe", {"strong": 7}, 0), ("owl_father_phase_change", "owl-father", {"strong": 10}, 0)])
def test_the_excerpts_agree_with_the_recognition(log, slug, grades, left):
    result, _, _ = st.read(DATA / f"{log}.csv.gz", st.bosses.get(slug))
    assert dict(Counter(x["grade"] for _, e, _ in result for x in e.values())) == grades
    assert sum(st.KINDS[a["code"]][0] <= 4 for _, _, open_ in result for a in open_) == left


def test_a_mikiri_named_a_deflect_in_the_excerpts_is_found():
    """Every name of the excerpts' deflects, guards and Mikiris changed to another: none but a shot's stays supported."""
    out = Counter()
    for log, slug in (("isshin_phases_lightning", "isshin-sword-saint"), ("tomoe_mortal_blade", "genichiro-way-of-tomoe"),
                      ("owl_father_phase_change", "owl-father"), ("companion_phase3_lightning", "genichiro-ashina")):
        for f, e, _ in st.read(DATA / f"{log}.csv.gz", st.bosses.get(slug))[0]:
            for i, x in e.items():
                true = f.hits[i].response
                for name in {"deflect", "guard", "mikiri"} - {true} if true != "lightning" else ():
                    out[true, name, st.grade(name, {k: set(v) for k, v in x["says"].items()})] += 1
    assert {grade for _, _, grade in out} <= {"conflict", "none"} and out["mikiri", "deflect", "conflict"] == 7


def test_every_unknown_animation_in_a_fight_is_open_not_only_one_before_a_hit():
    """Owner, 2026-12-17: the Homeward Idol was used with no attack near, and its animation was not in the table."""
    from types import SimpleNamespace as NS
    flagged = NS(time_s=5.0, flags=("unknown",), wolf=((999001, -0.2),))
    fight = NS(start_s=100.0, duration_s=20.0, hits=[flagged])
    timeline = [(99.0, 999002), (104.8, 999001), (110.0, 300), (112.5, 999003), (121.0, 999004)]
    log = NS(timeline=timeline, times=[t for t, _ in timeline])
    assert st.unknown_elsewhere(log, fight) == [(12.5, 999003)]          # in the fight, not flagged on a hit, not known


def test_a_hit_with_verdicts_of_two_kinds_is_open_once_whatever_else_is_in_the_fight():
    """d3640e1 had the check of Hit.response "unclear" inside the loop over the unknown animations elsewhere (owner,
    2026-12-17): it was not reported with none of those, reported for the last hit once per unknown animation, and failed
    with no hit. A deflect at 0.70 s and a guard at 0.75 s fell to the second hit here."""
    from types import SimpleNamespace as NS
    from sekiro_analysis.gamelog import fights, responses
    assert responses.wolf_class(50130102) == "deflect" and responses.wolf_class(50120100) == "guard"

    def hit(t, response, wolf):
        return fights.Hit(time_s=t, end_s=t + 0.2, phase=1, occurrence=0, animation=3000, kind="attack", number=1,
                          response=response, tool=None, outcomes=("contact",), contact_s=t + 0.1, wolf=wolf, events=(),
                          failure=None)
    hits = [hit(5.0, "deflect", ((50130102, 0.7),)), hit(10.0, "unclear", ((50130102, 0.7), (50120100, 0.75))),
            hit(20.0, "guard", ((50120100, 0.1),))]

    def scan(hits, unknown_at=()):
        timeline = [(100.0 + t, 999000 + n) for n, t in enumerate(unknown_at)]
        log = NS(timeline=timeline, times=[t for t, _ in timeline], reactions=[], boss_drops=[], wolf_drops=[])
        fight = NS(start_s=100.0, duration_s=60.0, hits=hits, failures=[], unmatched_responses=[], hp_drops=())
        return st.scan(log, fight, {})
    for unknown_at in ((), (30.0, 40.0)):
        found = scan(hits, unknown_at)
        assert [(a["t"], a["hits"]) for a in found if a["code"] == "unclear"] == [(10.0, [1])]
        assert "50130102（deflect）、50120100（guard）" in next(a["what"] for a in found if a["code"] == "unclear")
        assert sum(a["code"] == "unknown" for a in found) == len(unknown_at)
    assert [a["code"] for a in scan([], (30.0,))] == ["unknown"]                  # no hit at all


def test_only_the_instance_being_hit_tells_whether_it_had_posture_left():
    """Round 3 (2026-12-19), A1 and A4: castle Genichiro's phase 3 deflected with his posture already empty (then a
    deathblow), the phase 1-2 instance still loaded and full. No posture left to lose is no record of a guard; with
    posture left, losing none still is."""
    class Castle(Log):
        can_lose = st.Log.can_lose

    log = Castle(reactions=[(10.02, "deflect", 12100)], wolf_drops=[(9.98, 36, 0, 384)])
    log.boss = st.bosses.GENICHIRO
    phase_3 = hit(9.95, 10.0, "deflect", anim=3076, phase=3)
    log.chars = [{("1110800", "0xA"): (13183, 5445), ("1110801", "0xB"): (6415, 0)} for _ in log.t]
    ev = st.evidence(log, fight(phase_3), 4.0)[0]
    assert "boss_posture" not in ev["says"] and ev["grade"] != "conflict"
    log.chars = [{("1110800", "0xA"): (13183, 5445), ("1110801", "0xB"): (6415, 300)} for _ in log.t]
    assert st.evidence(log, fight(phase_3), 4.0)[0]["says"]["boss_posture"] == ["guard"]
    phase_1 = hit(9.95, 10.0, "deflect", anim=3076, phase=1)
    log.chars = [{("1110800", "0xA"): (13183, 0), ("1110801", "0xB"): (21087, 7425)} for _ in log.t]
    assert "boss_posture" not in st.evidence(log, fight(phase_1), 4.0)[0]["says"]


def test_the_recount_times_a_shot_that_met_nobody_by_its_flight():
    """80366ec timed a shot that met nobody by its flight in the analysis and left the recount at 0.3 s: on round 3's
    S020 they then disagreed. An attack 0.48 s before the shot, the guard raised 0.234 s after it, the shooter 2.2 m
    away: the shot was past him long before the guard went up."""
    attack, press = 50300000, 50203002          # GroundAttackCombo1, StandToDeflectGuard1Reverse
    log = Log(metres=2.2, timeline=[(9.47, attack), (10.184, press)])
    shot = hit(9.95, None, "attack", anim=100003018, kind="bullet")
    what, _, anim = st.last_actions(log, fight(shot))[0]
    assert (what, anim) == ("attack", attack)


def test_the_recount_takes_a_cut_out_of_a_step_for_the_step():
    """Owner, 2026-12-19: the recount follows the analysis's rule for a cut out of a step (GroundStepAttack), so the
    two agree on round 3's S030."""
    step, cut = 213301, 50313001
    log = Log(timeline=[(9.785, step), (10.0, cut)])
    what, age, anim = st.last_actions(log, fight(hit(9.95, None, "dodge")))[0]
    assert (what, anim) == ("dodge", step) and age == pytest.approx(0.165)
    log = Log(timeline=[(9.35, step), (10.0, cut)])
    assert st.last_actions(log, fight(hit(9.95, None, "attack")))[0][::2] == ("attack", cut)
