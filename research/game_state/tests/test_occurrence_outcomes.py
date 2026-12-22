"""How each move occurrence went, from its strikes (occurrence_outcomes.py, the handover to M7): which strike caused a
failure and which was only taken while a posture break staggered Wolf, the order of the outcomes, and the strikes'
names. Run: python -m pytest research/game_state/tests"""
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "research/game_state"))
sys.path.insert(0, str(REPO / "analysis"))
import occurrence_outcomes as oo  # noqa: E402
from sekiro_analysis.gamelog.attribution import BREAK_WITH  # noqa: E402
from sekiro_analysis.gamelog.fights import Failure, Hit  # noqa: E402


def hit(t, response="deflect", outcomes=("contact",), failure=None, kind="attack", repress=None, flags=()):
    contact = None if "no_contact" in outcomes else t + 0.05
    return Hit(time_s=t, end_s=t + 0.2, phase=1, occurrence=0, animation=3000, kind=kind, number=1, response=response,
               tool=None, outcomes=tuple(outcomes), contact_s=contact, wolf=(), events=(), failure=failure,
               repress=repress, flags=tuple(flags))


def failure(t, events, hits, kind="damage"):
    return Failure(time_s=t, type=kind, phase=1, sure=True, move="slash", candidates=(("slash", 1.0),),
                   events=tuple(events), hits=tuple(hits))


def test_a_strike_taken_while_a_break_staggers_wolf_is_no_cause():
    hits = (hit(10.0, "none", ("damage",), failure=0),                       # a plain hit
            hit(19.9, "guard", ("posture_break",), failure=1),               # breaks the posture at 19.95
            hit(20.1, "none", ("damage",), failure=1),                       # met at 20.15, within BREAK_WITH
            hit(21.0, "none", ("damage",), failure=1))                       # in the stagger: punish
    fight = SimpleNamespace(hits=hits, failures=(
        failure(10.05, [("damage", 10.05)], [0]),
        failure(19.95, [("posture_break", 19.95), ("damage", 20.15), ("damage", 21.05)], [1, 2, 3], "posture_break")))
    assert oo.roles(fight, BREAK_WITH) == {0: "cause", 1: "cause", 2: "cause", 3: "punish"}


def test_the_outcome_of_an_occurrence_follows_its_strikes_in_order():
    def of(*hits, role=None):
        return oo.outcome(list(enumerate(hits)), role or {})

    # a cause makes it failed whatever the other strikes were; only punish strikes: punished
    assert of(hit(1, "deflect"), hit(2, "none", ("damage",)), role={1: "cause"}) == "failed"
    assert of(hit(1, "none", ("damage",)), role={0: "punish"}) == "punished"
    # a re-press nothing settled leaves it open, even after deflects
    assert of(hit(1, "deflect"), hit(2, "deflect", repress="unsettled")) == "unverified"
    assert of(hit(1, "unclear", ("no_contact",))) == "unverified"
    # every strike that met Wolf settled by the game: handled; a strike that did not meet him does not matter
    assert of(hit(1, "deflect"), hit(2, "mikiri"), hit(3, "dodge", ("no_contact",))) == "handled_perfect"
    assert of(hit(1, "lightning", ("damage",))) == "handled_perfect"      # a reversal's own HP is no failure
    assert of(hit(1, "deflect"), hit(2, "guard")) == "handled_guarded"
    # met at no cost without a verdict of the game
    assert of(hit(1, "deflect"), hit(2, "none")) == "met"
    # nothing met Wolf: avoided when he had stepped or jumped, else not reached
    assert of(hit(1, "none", ("no_contact",)), hit(2, "jump", ("no_contact",))) == "avoided"
    assert of(hit(1, "attack", ("no_contact",)), hit(2, "guard_up", ("no_contact",))) == "not_reached"


def test_strikes_and_shots_are_named_apart_as_on_the_page():
    hits = list(enumerate([hit(1, kind="attack"), hit(2, kind="bullet"), hit(3, kind="attack"), hit(4, kind="bullet")]))
    assert [oo.label(hits, k) for k in range(4)] == [("下", 1), ("发", 1), ("下", 2), ("发", 2)]


def test_each_guard_raise_animation_has_its_own_class():
    # the class follows the raise animation only (owner, 2026-12-22): no intent is read into it
    assert oo.press_kind(None) == "none"
    assert oo.press_kind(50203000) == "first"
    assert oo.press_kind(50203002) == "reraise"           # same 0.2 s window, another context
    assert [oo.press_kind(a) for a in (50203005, 50203006, 50203007)] == ["repeated"] * 3   # the only penalized ones
    assert oo.press_kind(299060) == "followup"            # protected follow-up press: never counted as repeated
    assert [oo.press_kind(a) for a in (50206200, 50206201, 50206202, 50206203)] == ["after_hit"] * 4
    assert [oo.press_kind(a) for a in (50203001, 50203100, 50203300, 50203400)] == ["moving"] * 4
    assert [oo.press_kind(a) for a in (76405010, 76405011, 76405012, 76405060, 76421000, 76421040)] == ["umbrella"] * 6
    assert oo.press_kind(12345) == "unknown"


def test_every_raise_of_the_press_table_has_a_named_class():
    from sekiro_analysis.gamelog import responses
    assert {a: oo.press_kind(a) for a in responses.PRESSES if oo.press_kind(a) == "unknown"} == {}


def test_press_counts_are_exclusive_add_up_and_keep_the_animations():
    def rec(press, window=True, repress=None, press_s=0.1):
        return {"response": "deflect", "press": press, "press_s": press_s, "window": window, "repress": repress}

    records = [rec(50203000), rec(50203000, window=False), rec(50203002, window=False), rec(50203006), rec(None),
               rec(299060), rec(299060), rec(50206200, repress="posture"), rec(12345)]
    c = oo.press_counts(records)
    assert c["kinds"] == {"first": 2, "reraise": 1, "repeated": 1, "followup": 2, "after_hit": 1, "moving": 0,
                          "umbrella": 0, "none": 1, "unknown": 1}
    assert sum(c["kinds"].values()) == c["total"] == len(records)
    assert c["ids"]["after_hit"] == {50206200: 1} and c["ids"]["followup"] == {299060: 2}
    assert c["unknown_ids"] == {12345: 1}
    # timing over the full 0.2 s window: the first raise and the re-raise together, still counted apart
    assert c["closed"] == {"first": 1, "reraise": 1}
    assert len(c["full_window_s"]) == 3
    assert c["repress"] == 1                      # a cross-count over every class, not a class of its own


def test_only_deflects_and_guards_the_game_settled_count_for_presses():
    hits = [hit(1, "deflect"), hit(2, "guard"), hit(3, "deflect", repress="unsettled"), hit(4, "unclear"),
            hit(5, "deflect", flags=("unknown",)), hit(6, "dodge", ("no_contact",)), hit(7, "mikiri")]
    assert [r["response"] for r in oo.presses(hits)] == ["deflect", "guard"]
