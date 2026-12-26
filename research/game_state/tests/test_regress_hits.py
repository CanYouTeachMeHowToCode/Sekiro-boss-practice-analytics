"""The everyday regression (regress_hits.py): what it lists between two snapshots, how it groups the same cause, the
budget, the random stretches, and a snapshot of the repository's own excerpts.
Run: python -m pytest research/game_state/tests"""
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "research/game_state"))
import regress_hits as rh  # noqa: E402


def hit(t, anim, response="deflect", failure=None, number=1, outcomes=("contact",), **more):
    """A snapshot's hit row, in the order of rh.HIT; `more` sets any other field by its name."""
    values = {"time_s": t, "animation": anim, "number": number, "kind": "attack", "response": response, "flags": [],
              "outcomes": list(outcomes), "contact_s": t, "press_s": None, "repress": None, "failure": failure,
              "move": "slash", "tool": None, "press": None, "press_window": None, "phase": 1, "end_s": t + 0.2, **more}
    return [values[k] for k in rh.HIT]


def snap(*fights):
    return {"logs": sorted({f["log"] for f in fights}), "fights": list(fights)}


def fight(hits, failures=(), log="a.csv#1", n=0, boss="genichiro-ashina", duration=60.0, own=()):
    return {"log": log, "boss": boss, "fight": n, "duration_s": duration, "failures": [list(x) for x in failures],
            "own_costs": [list(c) for c in own], "hits": hits}


def test_the_same_snapshot_has_no_change():
    s = snap(fight([hit(1.0, 3000), hit(2.0, 3001)], [("damage", 2.0, "slash", [1])]))
    assert rh.changes(s, s) == []
    assert "changes 0 in 0 incidents, 0 groups" in rh.report(s, s, n_segments=0)


def test_changes_of_one_cause_are_one_group_shown_by_the_earliest():
    old = snap(fight([hit(15.0, 3000), hit(1.0, 3000), hit(8.0, 3001)]))
    new = snap(fight([hit(15.0, 3000, "guard"), hit(1.0, 3000, "guard"), hit(8.0, 3001)]))
    (g,) = rh.groups(rh.changes(old, new))
    assert g[0] == "response changed" and g[1] == ("genichiro-ashina", 3000, "deflect", "guard")
    assert [place[3] for place, _ in g[2]] == [1.0, 15.0]


def test_a_change_of_the_failures_comes_before_the_responses():
    old = snap(fight([hit(1.0, 3000), hit(20.0, 3001), hit(40.0, 3002)], [("damage", 60.0, "slash", [0])]))
    new = snap(fight([hit(1.0, 3000), hit(20.0, 3001, "guard"), hit(40.0, 3002, failure=0)],
                     [("damage", 60.0, "thrust", [2])]))
    kinds = [g[0] for g in rh.groups(rh.changes(old, new))]
    assert set(kinds[:2]) == {"failure move changed", "failure link changed"} and kinds[2:] == ["response changed"]


def test_a_failure_added_earlier_does_not_move_the_later_links():
    old = snap(fight([hit(8.5, 3000, failure=0)], [("damage", 8.5, "slash", [0])]))
    new = snap(fight([hit(2.0, 3001, failure=0), hit(8.5, 3000, failure=1)],
                     [("damage", 2.0, "thrust", [0]), ("damage", 8.5, "slash", [1])]))
    assert sorted(k for k, _, _ in rh.changes(old, new)) == ["failure added", "hit added"]


def test_a_blow_let_through_by_an_item_cost_is_one_incident_led_by_the_cost():
    """The 12-18 case: the sugar's cost no longer swallows a blow, so the hit meets Wolf, links to a failure, and the
    failure is added. One incident, named by the item cost."""
    old = snap(fight([hit(94.716, 3000, outcomes=("no_contact",))], own=[(94.716, 250900)]))
    new = snap(fight([hit(94.716, 3000, failure=0, outcomes=("damage",))], [("damage", 94.81, "slash-combo", [0])]))
    ((lead, cs),) = rh.incidents(rh.changes(old, new))
    assert lead[0] == "item cost removed" and len(cs) == 4


def test_hits_missing_added_and_duplicated():
    old = snap(fight([hit(1.0, 3000), hit(2.0, 3001)]))
    new = snap(fight([hit(2.0, 3001), hit(2.0, 3001), hit(4.0, 3002)]))
    assert sorted(k for k, _, _ in rh.changes(old, new)) == ["hit added", "hit duplicated", "hit missing"]


def test_a_key_with_fewer_hits_is_reported_too_and_every_hit_under_it_is_compared():
    two = snap(fight([hit(2.0, 3001), hit(2.0, 3001)]))
    assert [c[0] for c in rh.changes(two, snap(fight([hit(2.0, 3001)])))] == ["duplicate removed"]
    second = snap(fight([hit(2.0, 3001), hit(2.0, 3001, "guard")]))
    assert [c[0] for c in rh.changes(two, second)] == ["response changed"]


def test_the_budget_leaves_the_rest_open():
    old = snap(fight([hit(1.0, 3000), hit(10.0, 3001), hit(20.0, 3002)]))
    new = snap(fight([hit(1.0, 3000, "guard"), hit(10.0, 3001, "mikiri"), hit(20.0, 3002, "jump")]))
    text = rh.report(old, new, budget=1, n_segments=0)
    assert text.count("[LOOK]") == 1 and text.count("[open]") == 2
    assert "2 groups left open after the budget of 1: not looked at, not right" in text


def test_the_stretches_are_drawn_the_same_way_from_long_enough_fights():
    s = snap(fight([hit(25.0, 3000)], n=0, duration=60.0), fight([hit(1.0, 3000)], n=1, duration=10.0))
    a, b = rh.segments(s, 3, 7), rh.segments(s, 3, 7)
    assert a == b and len(a) == 1 and a[0][2] == 0 and a[0][4] - a[0][3] == rh.SEGMENT_S


def test_a_snapshot_of_the_repositorys_excerpts_compares_equal_to_itself():
    s = rh.snapshot(rh.log_paths())
    assert len(s["logs"]) == len(list((REPO / "backend/tests/data").glob("*.csv.gz")))
    assert s["fights"] and all(f["hits"] for f in s["fights"])
    assert all(len(h) == len(rh.HIT) and h[rh.HIT.index("move")] for f in s["fights"] for h in f["hits"])
    assert rh.changes(s, s) == []


# --- every field of a hit (Codex's review of 2026-12-22; owner, 2026-12-25) -----------------------------------------

@pytest.mark.parametrize("field,value", [
    ("repress", "unsettled"),        # a verdict becomes unverified: what a tester sees and M7 counts
    ("kind", "bullet"),              # Strike n becomes Shot n
    ("contact_s", 1.4),              # M7's first cause, and the time the failure's "From" line shows
    ("press_s", 0.2),
    ("move", "other-move"),          # the hit moved to another move's occurrence: the per-move tables
    ("tool", 704),
    ("press", 50203005),
    ("press_window", False),
    ("phase", 2),                    # M7's option E is keyed by the phase
    ("end_s", 1.5),                  # M7's account of what came before a failure uses a missed window's end
])
def test_a_change_of_any_one_field_of_a_hit_is_reported(field, value):
    base = {"press_s": 0.1, "press": 50203000, "press_window": True}
    old = snap(fight([hit(1.0, 3000, **base)]))
    new = snap(fight([hit(1.0, 3000, **{**base, field: value})]))
    assert [c[0] for c in rh.changes(old, new)] == [f"{field} changed"]


def test_a_time_within_a_frame_is_no_change():
    old = snap(fight([hit(1.0, 3000, press_s=0.1)]))
    new = snap(fight([hit(1.0, 3000, contact_s=1.01, press_s=0.11)]))
    assert rh.changes(old, new) == []


def test_an_old_snapshot_without_the_new_fields_is_compared_on_what_it_keeps():
    row = hit(1.0, 3000, tool=704, press=50203000, press_window=True)
    old = snap(fight([row[:11]]))        # taken before move, tool, press and press_window were kept
    new = snap(fight([row]))
    assert rh.changes(old, new) == []
    assert "the old snapshot keeps no move, tool, press, press_window, phase, end_s per hit: not compared" in \
        rh.report(old, new, n_segments=0)


def test_a_snapshot_of_2026_12_25_is_compared_without_phase_and_end():
    row = hit(1.0, 3000)
    old = snap(fight([row[:15]]))        # taken before phase and end_s were kept
    new = snap(fight([hit(1.0, 3000, phase=2, end_s=1.9)]))
    assert rh.changes(old, new) == []
    assert "the old snapshot keeps no phase, end_s per hit: not compared" in rh.report(old, new, n_segments=0)


def test_what_changes_the_evidence_comes_before_the_press_timing():
    old = snap(fight([hit(1.0, 3000), hit(10.0, 3001, press_s=0.1)]))
    new = snap(fight([hit(1.0, 3000, repress="unsettled"), hit(10.0, 3001, press_s=0.3)]))
    assert [g[0] for g in rh.groups(rh.changes(old, new))] == ["repress changed", "press_s changed"]
