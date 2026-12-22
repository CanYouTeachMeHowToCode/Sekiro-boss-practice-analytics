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
