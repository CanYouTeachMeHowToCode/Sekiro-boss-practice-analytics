"""How each move occurrence went, from its strikes (occurrence_outcomes.py, the handover to M7): which strike caused a
failure and which was only taken while a posture break staggered Wolf, the order of the outcomes, and the strikes'
names. Run: python -m pytest research/game_state/tests"""
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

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
    # a deflect or guard Wolf's death hid comes from a rule, not the game's animation (owner, 2026-12-25)
    assert of(hit(1, "deflect"), hit(2, "guard", flags=("died",))) == "unverified"
    assert oo.unverified(hit(1, "deflect", flags=("died",)))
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


def test_press_classes_partition_the_press_table_and_report_unknown_ids():
    from sekiro_analysis.gamelog import responses
    flat = [anim for values in oo.PRESS_CLASSES.values() for anim in values]
    assert len(flat) == len(set(flat)) and set(flat) == set(responses.PRESSES)
    guards = oo.presses([replace(hit(0), press=299060, repress="posture"), replace(hit(1), press=76499999)])
    report = oo.report("test", 0, [], [], [], guards, 0)
    assert "追按（受保护） 1" in report and "表里没有 1（76499999 ×1）" in report
    assert "deflect 2 下" in report and "同帧补按 1" in report and "guard 0 下" in report


def sample(hits, failures=(), slug="isshin-sword-saint", move="slash"):
    occurrence = SimpleNamespace(moves=(move,) if move else (), start_s=0.0, hit=False)
    fight = SimpleNamespace(hits=hits, failures=failures, occurrences=[occurrence])
    return oo.study([("sample", slug, 0, fight)], BREAK_WITH, {})


def contact(anim, phase=1, number=1, **kw):
    return replace(hit(1, "none"), animation=anim, phase=phase, number=number, **kw)


@pytest.mark.parametrize("boss,move,phase,anim,stam,result", [
    ("isshin-sword-saint", "spear-retrieval-spin", 2, 3015, 0, "neutral"),
    ("isshin-sword-saint", "perilous-thrust", 1, 3003, 15, "unhandled"),
    ("owl-father", "backflip", 1, 3005, 15, "unhandled"),
    ("owl-father", "backflip", 2, 3005, 15, "unhandled"),
    ("genichiro-ashina", "perilous-grab-phase-3", 3, 3009, 6, "unhandled"),
    # the Way of Tomoe's catch: the same animation, judge and design as castle phase 3 (owner, 2026-12-22)
    ("genichiro-way-of-tomoe", "perilous-grab", 1, 3009, 6, "unhandled"),
])
def test_option_e_preserves_the_contact_and_uses_the_design_of_that_hit(boss, move, phase, anim, stam, result):
    rows, failed, _, _ = sample([contact(anim, phase)], slug=boss, move=move)
    assert rows[0]["outcome"] == "met" and rows[0]["m7"] == result
    assert rows[0]["met_hits"][0]["atk_stam"] == stam
    assert not failed and not rows[0]["m6_hit"]


def test_no_extrapolation_from_animation_alone():
    for h in (contact(3003, number=2), contact(3003, phase=2), contact(3003, kind="bullet"),
              contact(3005), contact(3003, contact_s=None)):
        assert sample([h], move="perilous-thrust")[0][0]["m7"] == "met_unknown"
    grab = contact(3009, 3)
    assert sample([grab], slug="genichiro-ashina", move="perilous-grab-phase-3")[0][0]["m7"] == "unhandled"
    assert sample([replace(grab, phase=1)], slug="genichiro-ashina")[0][0]["m7"] == "met_unknown"
    # the Way of Tomoe: only the catch, never its second hit or the throw
    for h in (contact(3009, number=2), contact(4110)):
        assert sample([h], slug="genichiro-way-of-tomoe", move="perilous-grab")[0][0]["m7"] == "met_unknown"


def test_option_e_never_overrides_a_verdict_failure_or_uncertainty():
    h = contact(3003)
    for first, expected in [(replace(h, response="guard"), "handled_guarded"),
                            (replace(h, flags=("unknown",)), "unverified"),
                            (replace(h, response="jump", outcomes=("no_contact",), contact_s=None), "avoided")]:
        assert sample([first], move="perilous-thrust")[0][0]["m7"] == expected
    hurt = hit(2, "none", ("damage",), failure=0)
    assert sample([h, hurt], [failure(2.05, [("damage", 2.05)], [1])], move="perilous-thrust")[0][0]["m7"] == "failed"
    neutral = contact(3015, 2)
    assert sample([neutral, hit(2)], move="spear-retrieval-spin")[0][0]["m7"] == "handled_perfect"
    assert sample([neutral, hit(2, "jump", ("no_contact",))], move="spear-retrieval-spin")[0][0]["m7"] == "neutral"


def test_posture_boundary_and_missing_contact():
    hits = [replace(hit(1), contact_s=t) for t in (1, 1.300, 1.301, None)]
    f = failure(1, [("posture_break", 1)], range(4), "posture_break")
    role = oo.roles(SimpleNamespace(hits=hits, failures=[f]), BREAK_WITH)
    assert role == {0: "cause", 1: "cause", 2: "punish", 3: "unknown"}
    assert oo.outcome([(3, hits[3])], role) == "unverified"
    assert oo.outcome(list(enumerate(hits)), role) == "failed"
    assert oo.outcome([(2, hits[2]), (3, hit(1, "unclear"))], role) == "punished"
    assert oo.outcome([(0, hit(1, "lightning", ("damage",)))], role) == "failed"


def test_first_contact_wins_without_renumbering_or_counting_a_late_shot_as_handled():
    shot = replace(hit(1, "guard", ("damage",), 0, "bullet"), contact_s=1.35)
    blade = hit(1.1, "attack", ("damage",), 0)
    rows, causes, _, _ = sample([shot, blade], [failure(1.15, [("damage", 1.15), ("damage", 1.35)], [0, 1])])
    assert len(rows) == len(causes) == 1
    first = causes[0]
    assert first["at"] == 2 and first["label"] == ("下", 1) and first["source"] == "inferred"
    assert [c["at"] for c in first["causes"]] == [2, 1]
    assert first["before"] == [] and not first["before_handled"]


def test_missing_time_does_not_make_a_shot_first_by_default():
    shot = replace(hit(1, "guard", ("damage",), 0, "bullet"), contact_s=None)
    blade = hit(1.1, "attack", ("damage",), 0)
    _, failed, _, _ = sample([shot, blade], [failure(1.15, [("damage", 1.15)], [0, 1])])
    assert len(failed) == 1 and failed[0]["label"] is None
    assert len(failed[0]["causes"]) == 2 and not failed[0]["before_handled"]


def test_unverified_and_punished_precursors_are_never_handled():
    hurt = hit(2, "none", ("damage",), 0)
    cause = failure(2.05, [("damage", 2.05)], [1])
    for earlier in (hit(1, repress="unsettled"), hit(1, flags=("unknown",)), hit(1, "unclear", ("no_contact",))):
        assert not sample([earlier, hurt], [cause])[1][0]["before_handled"]
    punished = hit(1, "guard", ("damage",), 1)
    broken = failure(0.5, [("posture_break", 0.5), ("damage", 1.05)], [0], "posture_break")
    assert not sample([punished, hurt], [cause, broken])[1][0]["before_handled"]
    assert sample([hit(1), hurt], [cause])[1][0]["before_handled"]
    assert sample([hit(1, "jump", ("no_contact",)), hurt], [cause])[1][0]["before_handled"]
    assert sample([])[0][0]["m7"] == "no_strike"


def test_e_rates_and_both_thresholds_are_separate():
    assert oo.rate_counts(Counter(handled_perfect=2163, handled_guarded=64, avoided=587,
                                  unhandled=12, neutral=17, failed=660, punished=6, unverified=4,
                                  not_reached=226)) == (2814, 3486)
    assert oo.rate_counts(Counter(handled_perfect=65, failed=1, unhandled=8, not_reached=1)) == (65, 74)
    assert oo.rate_counts(Counter(handled_perfect=69, handled_guarded=5, failed=1, unhandled=3)) == (74, 78)
    assert oo.rate_text(Counter(failed=4)) == "—"
    assert oo.rate_text(Counter(failed=5)) == "0.0%"
    assert oo.rate_text(Counter(avoided=5)) == "100.0%"
    a, b = ("下", 1), ("发", 1)
    assert oo.focus(Counter({a: 4}), 4) is None
    assert oo.focus(Counter({a: 3, b: 3}), 6) is None
    assert oo.focus(Counter({a: 3, b: 2}), 5) == a
    assert oo.focus(Counter({a: 3}), 6) is None  # unknown positions are still failures


def test_public_excerpts_keep_m8_facts_and_explain_the_m7_denominator():
    version, gap, names, logs, rows = oo.collect(oo.rh.log_paths())
    data = oo.study(rows, gap, names)
    occ, strikes, guards, dangling = data
    assert (logs, len(rows), len(occ), sum(o["strikes"] for o in occ), dangling) == (4, 4, 76, 113, 0)
    assert all(o["m6_hit"] == (o["outcome"] == "failed") for o in occ)
    assert Counter(o["outcome"] for o in occ)["met"] == 2
    counts = Counter(o["m7"] for o in occ)
    # m7-e-v2 (owner, 2026-12-26): Owl's two firecrackers that never reached Wolf count as handled, out_of_reach
    assert counts == Counter(failed=13, handled_perfect=36, neutral=1, unhandled=1, avoided=19, out_of_reach=2,
                             not_reached=4)
    assert oo.rate_counts(counts) == (57, 71)
    assert Counter(s["label"] for s in strikes) == {("下", 1): 9, ("发", 1): 2, ("发", 4): 2}
    assert sum(len(s["causes"]) > 1 for s in strikes) == 1
    assert Counter(g["response"] for g in guards) == {"deflect": 52, "guard": 4}
    report = oo.report(version, logs, rows, *data, top=100)
    assert "57/71" in report and "80.3%" in report and "（推断）" in report and "没碰到算化解 2" in report
    assert "多在第" not in report and "按早了" not in report
    assert "连按（有惩罚） 2" in report


def test_option_e_is_the_reviewed_table_in_the_analysis_package():
    from sekiro_analysis.gamelog import m7_rules
    assert oo.assess_met is m7_rules.assess_met and m7_rules.RULES == "m7-e-v2"
    assert m7_rules.MET_STAM == {    # the six reviewed contacts (owner, 2026-12-22); a change here is a new rules version
        ("isshin-sword-saint", "spear-retrieval-spin", 2, 3015, "attack", 1): 0,
        ("isshin-sword-saint", "perilous-thrust", 1, 3003, "attack", 1): 15,
        ("owl-father", "backflip", 1, 3005, "attack", 1): 15,
        ("owl-father", "backflip", 2, 3005, "attack", 1): 15,
        ("genichiro-ashina", "perilous-grab-phase-3", 3, 3009, "attack", 1): 6,
        ("genichiro-way-of-tomoe", "perilous-grab", 1, 3009, "attack", 1): 6,
    }


def test_option_e_parameters_agree_with_public_engine_tables():
    import csv
    from sekiro_analysis.gamelog import m7_rules, responses
    behaviors = {"c5400": "sword_saint_isshin", "c5060": "owl_father", "c7110": "genichiro_tomoe"}
    with m7_rules.MET_STAM_TABLE.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == len(m7_rules.MET_STAM)
    for r in rows:
        anim, n, stam = int(r["animation"]), int(r["number"]), int(r["atk_stam"])
        assert responses.stam_of(dict(boss=r["boss"], char=r["character"], anim=anim, number=n)) == {stam}
        path = REPO / "research/ground_truth/engine" / (behaviors[r["character"]] + "_behaviors.csv")
        with path.open(encoding="utf-8") as fp:
            matches = [(int(b["atk_phys"]), int(b["atk_stam"])) for b in csv.DictReader(fp)
                       if b["character"] == r["character"] and b["judge"] == r["judge"] and b["window"] == r["kind"]
                       and str(anim) in b["anims"].split()]
        assert matches == [(int(r["atk_phys"]), stam)]


def test_summary_counts_all_failures_of_the_move_and_never_mixes_slugs():
    occ, strikes = [], []

    def add(hits, indices, move="slash"):
        rows, failed, *_ = sample(hits, [failure(2, [("damage", 2)], indices)], move=move)
        rows[0]["name"] = "同名"
        occ.extend(rows)
        strikes.extend(failed)

    hurt = hit(2, "dodge", ("damage",), 0)
    for _ in range(3):
        add([hit(1), hurt], [1])
    for _ in range(2):
        add([hurt], [0])
    for _ in range(6):
        add([hurt], [0], move="other")
        add([hit(1), hurt], [1], move=None)
    by_move = {s["move"]: s for s in oo.summary(occ, strikes)["moves"]}
    assert by_move["slash"]["focus"] == ("下", 2) and by_move["slash"]["focus_count"] == 3
    assert by_move[None]["focus"] is None and by_move[None]["rate"] is None
    text = oo.report("test", 0, [], occ, strikes, [], 0)
    assert "多在第 2 下（3/5）" in text and "（推断）" in text
    add([replace(hurt, contact_s=None), hurt], [0, 1])
    text = oo.report("test", 0, [], occ, strikes, [], 0)
    assert "多在第 2 下" not in text and "位置待核" in text
    assert oo.rate_text(Counter(failed=4, unhandled=10)) == "—"


def test_ties_are_stable_and_evidence_is_separate_from_failure():
    first = hit(1, flags=("unknown",))
    second = replace(first, kind="bullet", flags=())
    _, ss, *_ = sample([first, second], [failure(1.05, [("damage", 1.05)], [0, 1])])
    assert len(ss) == 1 and ss[0]["label"] == ("下", 1)
    assert oo.response_text(ss[0]) == "待核"
    assert oo.response_text(ss[0]["causes"][1]).endswith("（判定）")


def test_missing_guard_audit_distinguishes_release_and_lookback_without_guessing():
    from sekiro_analysis.gamelog import responses as rs
    t = rs.PRESS_LOOKBACK
    assert oo.missing_guard([], t, rs) == "no_raise_observed"
    assert oo.missing_guard([(0, 50203000)], t, rs) == "outside_lookback"
    assert oo.missing_guard([(0, 50203000), (t-1, 50203010)], t, rs) == "release"
    assert oo.missing_guard([(t-1, 50203002)], t, rs) == "mismatch"
    assert oo.missing_guard([(t+rs.FRAME, 50203000)], t, rs) == "no_raise_observed"
    assert oo.missing_guard([(0, 50203000), (t-1, 50203012)], t, rs) == "release"


def test_press_audit_uses_the_unrounded_public_contact_and_leaves_m8_unchanged():
    records = []
    paths = [p for p in oo.rh.log_paths() if "companion_phase3_lightning" in str(p)]
    _, _, _, logs, rows = oo.collect(paths + paths, audit=records)
    assert logs == 1 and len(records) == 1
    record = records[0]
    assert record["kind"] == "first" and record["elapsed_ms"] == pytest.approx(216.8)
    assert record["over_ms"] == pytest.approx(0.133, abs=0.001)
    assert any(h.response == "deflect" and h.press_s == 0.217 and h.press_window is False
               for h in rows[0][3].hits)


def test_audit_reports_first_contact_changes_and_separates_old_before_format():
    shot = replace(hit(1, "guard", ("damage",), 0, "bullet"), contact_s=1.8)
    sword = hit(1.4, "none", ("damage",), 0)
    occ, ss, *_ = sample([shot, hit(1.1), sword], [failure(1.45, [("damage", 1.45)], [0, 2])])
    assert ss[0]["before"] == ["deflect"] and ss[0]["before_hits"][0]["source"] == "verdict"
    assert ss[0]["before_handled"]
    assert ss[0]["causes"][0]["time_s"] == 1.4 and ss[0]["at"] == 3
    assert oo.summary(occ, ss)["first_changed"] == 1
    assert oo.response_text(ss[0]) == "未观察到应对（推断）"


def test_uncertain_time_before_a_failure_does_not_prove_a_clean_sequence():
    hurt = hit(2, "attack", ("damage",), 0)
    _, failed, *_ = sample([hit(1), replace(hit(1.2, "unclear"), contact_s=None), hurt],
                            [failure(2.05, [("damage", 2.05)], [2])])
    assert not failed[0]["before_handled"]


def test_mixed_contact_does_not_allow_a_neutral_or_unknown_strike_to_invent_success():
    neutral = contact(3015, 2)
    other = contact(3015, 2, number=2)
    assert sample([neutral, other, hit(2)], move="spear-retrieval-spin")[0][0]["m7"] == "met_unknown"
    cost = contact(3003)
    assert sample([cost, hit(2, "guard")], move="perilous-thrust")[0][0]["m7"] == "unhandled"
    assert sample([cost, cost], move="perilous-thrust")[0][0]["m7"] == "unhandled"
    assert sample([neutral, hit(2, "guard")], move="spear-retrieval-spin")[0][0]["m7"] == "handled_guarded"


def test_guard_audit_preserves_the_protected_press_and_the_lookup_boundary():
    from sekiro_analysis.gamelog import responses as rs
    def lookup(*timeline):
        return rs.press_before(timeline, [t for t, _ in timeline], rs.PRESS_LOOKBACK)[0]
    assert lookup((0, 50203000)) is None
    assert lookup((0.001, 50203000))[0] == 50203000
    assert lookup((8, 50203000), (9, 50203010)) is None
    assert lookup((9.7, 299060), (9.9, 50203002)) == (299060, 9.7, True)
    assert lookup((9.7, 299060), (9.8, 50203012), (9.9, 50203002)) == (50203002, 9.9, True)
