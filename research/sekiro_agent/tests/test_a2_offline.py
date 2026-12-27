"""No-device regression of the candidate calibration and one-play rehearsal."""
from dataclasses import replace

import pytest

from research.sekiro_agent import a2, a2_calibration as calibration
from research.sekiro_agent.a2_combo import Rehearsal, Hit, account
from research.sekiro_agent.deflect import Profile
from test_a2 import DEFLECT, GUARD, FIXTURE, sequence


def observation(session="alpha", number=1, t=0.):
    return calibration.Trial(session, number, "setupA", "synthetic", 120, 0,
                             t, t+.001, t+.050, t+.051, (t+.033, t+.041),
                             t+.048, (50203000,), True, True)


def test_calibration_counts_all_attempts_and_never_rewrites_holdout():
    one = observation()
    two = replace(observation("beta"), onset=(.032, .044))
    report = calibration.measure([one], clock_error_s=.0005, holdout=[two])
    assert report["exploration"]["envelope_s"] == pytest.approx((.031, .042))
    assert report["exploration"]["min_held_lower_s"] == pytest.approx(.048)
    assert report["exploration"]["max_held_upper_s"] == pytest.approx(.052)
    assert report["exploration"]["call_to_visible_s"]["p99"] == pytest.approx(.048)
    assert report["holdout"]["issues"] == {"outside_frozen_bounds": 1}
    assert not report["calibrated"] and not report["envelope_consistent"]
    same = calibration.measure([one], clock_error_s=0, holdout=[observation("beta")])
    assert same["envelope_consistent"] and not same["calibrated"]


@pytest.mark.parametrize("change", [
    dict(released=None), dict(released=.080), dict(onset=(.0001,.034)), dict(onset=None),
    dict(clean=None), dict(ready=False), dict(visible=.030), dict(up=.0005),
    dict(feedback=(50203005,)), dict(feedback=(299060,)), dict(feedback=()),
    dict(feedback=(50203000, 50203000)), dict(down=float("nan"))])
def test_calibration_does_not_drop_missing_or_bad_data(change):
    obs = replace(observation(), **change)
    result = calibration.measure([obs], clock_error_s=.001)
    group = result["exploration"]
    assert group["attempts"] == 1 and group["usable"] == 0 and group["issues"]
    assert group["envelope_s"] is None and group["min_gap_lower_s"] is None
    assert result["holdout"] is None and not result["calibrated"]


def test_gap_uses_witnessed_release_and_never_joins_unrelated_attempts():
    first = replace(observation(), pair="pair1")
    second = replace(observation(number=2, t=.9), pair="pair1", part=2)
    result = calibration.measure([first, second], clock_error_s=.001)["exploration"]
    assert result["min_gap_lower_s"] == pytest.approx(.847)
    assert result["valid_pairs"] == 1
    for wrong in (replace(second, session="other"), replace(second, number=3),
                  replace(second, ready=False), replace(second, part=1),
                  replace(observation(number=2, t=.050), pair="pair1", part=2)):
        group = calibration.measure([first, wrong], clock_error_s=.001)["exploration"]
        assert group["valid_pairs"] == 0 and group["issues"]


@pytest.mark.parametrize("change", [dict(setup="new"), dict(origin="archived_game"),
                                     dict(hz=60), dict(hz=120.), dict(phase=10)])
def test_mixed_calibration_rejected(change):
    first, second = observation(), replace(observation("beta"), **change)
    for train, test in [([first, second], []), ([first], [first]), ([first, first], [])]:
        with pytest.raises(ValueError):
            calibration.measure(train, clock_error_s=0., holdout=test)


def exercise(groups, *, interfere=-1, absent=-1, p=Profile()):
    trace = Rehearsal(p)
    steps = []
    for index, group in enumerate(groups):
        steps.append(trace.step(group, exclusive=index != interfere, receipt=index != absent))
    return steps, trace.finish()


def double_sample(groups):
    # Two samples see the same game frame. This is not a native 120 Hz measurement.
    t0 = float(groups[0][0]["t_perf"])
    for i, group in enumerate(groups):
        for half in range(2):
            yield [dict(row, t_perf=str(t0 + (2*i+half)/120), slot=str(2*i+half)) for row in group]


@pytest.mark.parametrize("doubled", [True, False])
def test_two_short_presses_same_play_no_lookahead(doubled):
    groups = sequence(initial=0)
    if doubled:
        groups = list(double_sample(groups))
    steps, final = exercise(groups)
    seen = [s for step in steps for s in step]
    assert [s["branch"] for s in seen] == ["standing", "protected"]
    assert [s["key"][-1] for s in seen] == [1, 2]
    assert seen[0]["key"][:-1] == seen[1]["key"][:-1] == final["play"]
    assert seen[0]["release_at"] + Profile().release_gap <= seen[1]["simulated_at"]
    assert all(not s["sent"] and s["release_at"]-s["simulated_at"] == pytest.approx(Profile().hold)
               for s in seen)
    assert final["rehearsal_complete"] and final["released"] == [1, 2]
    assert final["sent"] == 0 and final["agent_deflect_rate"] is None
    for end in range(len(groups) + 1):
        assert exercise(groups[:end])[0] == steps[:end]


@pytest.mark.parametrize("kw", [dict(reaction=GUARD), dict(reaction=0), dict(cut=51),
                                dict(restart=50), dict(after=(52,(DEFLECT,299060))),
                                dict(initial=50203001), dict(frames=43)])
def test_no_followup_after_missing_proof_or_different_play(kw):
    _, result = exercise(sequence(**kw))
    assert 2 not in result["simulated"] and not result["rehearsal_complete"]


def test_unknown_owner_missing_receipt_and_gap():
    g = sequence()
    _, intervention = exercise(g, interfere=48)
    _, receipt = exercise(g, absent=44)
    _, long_gap = exercise(g, p=Profile(release_gap=.4))
    assert intervention["stop"] == "intervention" and receipt["stop"] == "release_unconfirmed"
    for trial in [intervention, receipt, long_gap]:
        assert trial["simulated"] == [1] and trial["agent_deflect_rate"] is None
    dry = Rehearsal()
    assert not any(dry.step(x) for x in g)
    assert dry.finish()["stop"] == "handover_unknown"
    g[50][0]["fg"] = "0"
    assert exercise(g)[1]["simulated"] == [1]


def test_original_fixture_never_pretends_to_have_received_a_combo():
    steps, final = exercise(a2.batches(FIXTURE))
    assert not any(steps) and not final["rehearsal_complete"] and final["sent"] == 0


def make_hit(i):
    return Hit((1,1120830,4,3004,i), "deflect", "agent", str(i), float(i),
               i+.05, True, True, True)


def tally(plays, origin="observed"):
    return account(plays, origin=origin, difficulty="double_hard",
                   profile_id="unittest", release_gap_s=Profile().release_gap)


def test_synthetic_data_is_never_agent_credit():
    pair = ("s", make_hit(1), make_hit(2))
    for report in [tally([pair], "synthetic"), tally([])]:
        assert report["counts"]["P"] == report["counts"]["B"] == 0
        assert report["agent_deflect_rate"] is report["combo_rate"] is None


def test_post_session_denominators_on_artificial_rows():
    # Exercise the accounting rules only. No real game evidence.
    a, b = make_hit(1), make_hit(2)
    result = tally([
        ("a", a, b), ("b", a, replace(b, outcome="guard")),
        ("c", replace(a, outcome="damage", source="none"), replace(b, outcome="cancelled")),
        ("d", replace(a, source="player"), replace(b, outcome="miss")),
        ("e", replace(a, unique_feedback=False), replace(b, source="simulation"))])
    assert result["counts"] == dict(N=10, C=5, P=3, G=1, D=1, O=0, X=1, W0=1, I=1, U=2, B=1, T=2)
    assert result["combo_rate"] == .5 and result["agent_deflect_rate"] == .6
    assert result["conservative"] == 3/8 and result["all_plays_rate"] == .2


@pytest.mark.parametrize("change", [dict(press_id="1"), dict(independent_receipts=False),
                                     dict(unique_feedback=False), dict(source="conflict"),
                                     dict(matched=False), dict(down=1.0501), dict(released=None)])
def test_no_unearned_combo(change):
    first, second = make_hit(1), replace(make_hit(2), **change)
    assert not tally([("s",first,second)])["counts"]["B"]


def test_do_not_stitch_plays_or_reuse_a_session():
    first, second = make_hit(1), make_hit(2)
    with pytest.raises(ValueError):
        tally([("s",first,replace(second,key=(1,1120830,5,3004,2)))])
    with pytest.raises(ValueError):
        tally([("s",first,second)]*2)
