"""A2 uses only synthetic observations or the tracked A0 fixture. No private combat data."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_synthetic as syn

from research.sekiro_agent import a2, evaluation, replay, shadow
from research.sekiro_agent.deflect import FirstHit, Profile, propose
from research.sekiro_agent.dry_run import DryRun
from research.sekiro_agent.threats import Event
from research.sekiro_agent.wolf_state import Wolf, WolfTracker
from sekiro_analysis.gamelog import responses

READY, DEFLECT, GUARD = 300, 50130102, 50120100
FIXTURE = Path(__file__).resolve().parents[3] / "backend/tests/data/tomoe_mortal_blade.csv.gz"


def sequence(reaction=DEFLECT, frames=85, cut=None, after=None, restart=None, initial=None):
    """Wolf and boss write ring entries at 60 Hz, starting with a neutral game frame."""
    wolf, boss = syn.Log(), syn.Log()
    groups = []
    for n in range(frames):
        atk = 3004 if n and (cut is None or n < cut) else 3101
        first = READY if initial is None else initial
        w = [first if n < 49 or (restart and n < restart + 48) else reaction]
        if after and n >= after[0]:
            w = list(after[1])
        wolf.frame(*w, 790040)
        boss.frame(atk, restart=(3004,) if restart == n else ())
        common = dict.fromkeys(shadow.FIELDS, "")
        common.update(t_perf=wolf.rows[-1]["t_perf"], locked="1", hp="800", hpmax="800",
                      post="200", postmax="200", x="0", y="0", z="0", fg="1", age_ms="0.4", slot=str(n))
        groups.append([dict(common, who="wolf", chr="0xB", raw=wolf.rows[-1]["raw"]),
                       dict(common, **boss.rows[-1])])
        groups[-1][1]["x"] = "2"
    return groups


def run(groups, profile=Profile(), end=True):
    game, records = DryRun(profile), []
    for batch in groups:
        current, _ = game.step(batch)
        records += current
    if end:
        records += game.finish()
    return records


def of(records, kind):
    return [r for r in records if r["kind"] == kind]


def test_first_and_protected_second_are_planned_before_the_a1_warnings():
    trace = run(sequence())
    downs, ups = of(trace, "sim_down"), of(trace, "sim_up")
    assert [e["reason"] for e in downs] == ["standing", "protected"]
    assert [e["key"][-1] for e in downs] == [1, 2]
    assert all(d["at"] < w["t"] for d, w in zip(downs, of(trace, "warning")))
    assert [e["at"] for e in ups] == [e["release_at"] for e in downs]
    assert all(not e["sent"] for e in trace)
    assert all(e["plan"]["earliest"] <= e["checked_at"] <= e["plan"]["latest"]
               for e in of(trace, "decision") if e["reason"] == "simulated")


def test_all_prefixes_and_two_possible_futures():
    groups = sequence()
    trace = run(groups, end=False)
    for k in range(len(groups) + 1):
        assert run(groups[:k], end=False) == [r for r in trace if r["sample"] < k]
    alternate = run(sequence(cut=43))
    assert [r for r in alternate if r["sample"] < 43] == [r for r in trace if r["sample"] < 43]


def test_face_layer_does_not_resurrect_a_start_or_hide_protection():
    wolf = WolfTracker()
    states = [wolf.step(g) for g in sequence(after=(54, (DEFLECT, 299060)))]
    assert sum(s.starts.count(DEFLECT) for s in states) == 1
    assert sum(s.starts.count(299060) for s in states) == 1
    assert states[55].state == "deflect" and states[55].anim == DEFLECT


@pytest.mark.parametrize("reaction,after", [
    (DEFLECT, (54, (DEFLECT, 299060))), (GUARD, (61, (50203002,))),
    (GUARD, (55, (GUARD, 299060))), (DEFLECT, (53, (50203002,))),
    (50120105, (61, (50203002,))), (50130201, (53, (50130201, 299060))),
    (50130202, (53, (50203002,))),
])
def test_a_players_existing_repress_never_suggests_a_third(reaction, after):
    trace = run(sequence(reaction, after=after))
    assert len(of(trace, "sim_down")) == 1
    later = [d for d in of(trace, "decision") if d["sample"] >= after[0]]
    assert later and all(d["reason"] == "observed_repress" and d["plan"] is None for d in later)
    if reaction in (GUARD, 50120105) and after[1] == (50203002,):
        plans = [d for d in of(trace, "decision") if d["key"][-1] == 2 and d["plan"]]
        assert plans and all(d["wolf_anim"] == reaction and d["plan"]["branch"] == "guard_reverse"
                             and d["sample"] < after[0] for d in plans)


def test_guard_without_player_repress_releases_after_36_frames():
    groups = sequence(GUARD, frames=90, after=(49 + 36, (50203010,)))
    wolf = WolfTracker()
    states = [wolf.step(g) for g in groups]
    assert states[84].elapsed == pytest.approx(0.6) and states[85].anim == 50203010
    assert not any(a in responses.PRESSES for w in states[49:] for a in w.starts)
    trace = run(groups)
    assert [e["reason"] for e in of(trace, "sim_down")] == ["standing", "guard_reverse"]
    assert of(trace, "sim_down")[1]["sample"] < of(trace, "reached")[1]["sample"] < 85


def test_standing_whitelist_and_all_sprint_names():
    allowed = {0, 10, 11, 50203010, 50203011, 50203012}
    allowed.update(base + d for base in range(100, 601, 100) for d in range(4))
    for anim in sorted(allowed):
        down, = of(run(sequence(initial=anim, frames=48)), "sim_down")
        assert down["key"][-1] == 1 and down["reason"] == "standing", anim
    sprints = {a for a, (name, _, _) in responses.wolf_classes().items() if "Sprint" in name}
    assert {160, 1200, 50203001} <= sprints
    for anim in sprints | {12, 104, 204, 604, 201001, 50203015, 50308000, 9999999}:
        trace = run(sequence(initial=anim, frames=48))
        assert not any(d["plan"] for d in of(trace, "decision")), anim


@pytest.mark.parametrize("anim,reason", [
    (250000, "item"), (50300110, "own_attack"), (50313100, "own_attack"),
    (50150000, "own_attack_deflected"), (50304012, "own_attack_deflected"),
    (70410000, "prosthetic"), (213302, "step"),
])
def test_excluded_actions_keep_their_reason(anim, reason):
    decisions = of(run(sequence(initial=anim, frames=48)), "decision")
    assert decisions and all(d["reason"] == reason and d["plan"] is None for d in decisions)


@pytest.mark.parametrize("anim", [50120100, 50120101, 50120102, 50120104, 50120105, 50120201, 50120202])
def test_guard_reverse_covers_contact_once_from_game_read(anim):
    trace = run(sequence(anim))
    first, second = of(trace, "sim_down")
    assert first["reason"] == "standing" and second["reason"] == "guard_reverse"
    assert second["wolf_anim"] == anim and second["wolf"] == "guard"
    assert len(of(trace, "sim_up")) == 2
    plans = [d for d in of(trace, "decision") if d["key"][-1] == 2 and d["plan"]]
    p = Profile()
    assert p.guard_reverse_min == 0.100
    for d in plans:
        plan = d["plan"]
        assert plan["branch"] == "guard_reverse"
        start = d["t"] - d["wolf_elapsed"]
        early, late = plan["earliest"] + p.delay_min, plan["latest"] + p.delay_max
        assert early >= start + p.guard_reverse_min - 1e-9
        assert early + 0.2 >= plan["contact_max"] + p.margin - 1e-9
        assert late <= plan["contact_min"] - p.margin + 1e-9
        if d["reason"] == "simulated":
            assert early <= second["at"] + p.delay_min <= second["at"] + p.delay_max <= late


@pytest.mark.parametrize("anim", [50120103, 50120200, 50120205, 50120301, 50120000, 50129910])
def test_unverified_guards_do_not_plan(anim):
    trace = run(sequence(anim))
    assert not any(d["plan"] for d in of(trace, "decision") if d["key"][-1] == 2)


def reaction_plan(kind, anim, elapsed, remaining, profile=Profile(), prior_anim=None):
    event = Event(1, 2.0, "progress", 1, syn.TOMOE, 2, 3004, 2, 1.2, 1.2 - remaining)
    return propose(event, Wolf(kind, anim, elapsed), FirstHit(kind, prior_anim or anim),
                   profile, None, 0.9333)[0]


@pytest.mark.parametrize("kind,anim,end", [
    ("guard", 50120100, 0.9333), ("guard", 50120101, 0.9333),
    ("guard", 50120102, 0.9333), ("guard", 50120104, 0.9333), ("guard", 50120105, 0.9333),
    ("guard", 50120201, 1.7667), ("guard", 50120202, 1.7667),
    ("deflect", 50130100, 0.7), ("deflect", 50130101, 0.8), ("deflect", 50130102, 0.7),
    ("deflect", 50130200, 1.3), ("deflect", 50130201, 1.3), ("deflect", 50130202, 1.3),
])
def test_reference_227_caps_latest_read_including_worst_delay(kind, anim, end):
    # Synthetic longer gap. At the maximum delay only 33 ms of the press interval remain.
    plan = reaction_plan(kind, anim, end - 0.1, 0.18)
    assert plan and plan.branch == ("guard_reverse" if kind == "guard" else "direct_repress")
    assert plan.latest + Profile().delay_max == pytest.approx(2.1)
    assert plan.down <= plan.latest
    assert reaction_plan(kind, anim, end - 0.05, 0.18) is None
    assert reaction_plan(kind, anim, end, 0.18) is None


def test_guard_minimum_is_a_read_bound_and_not_a_press_delay():
    p = Profile(guard_reverse_min=0.15)
    plan = reaction_plan("guard", GUARD, 0.05, 0.2, p)
    assert plan.earliest + p.delay_min == pytest.approx(2.1)
    assert reaction_plan("guard", GUARD, 0.05, 0.12, p) is None
    assert reaction_plan("guard", GUARD, 0.05, 0.2, p, prior_anim=50120101) is None
    with pytest.raises(ValueError):
        Profile(guard_reverse_min=-0.01)


@pytest.mark.parametrize("anim", [50120102, 50120104, 50120105])
def test_guard_limits_keep_conservative_floor_and_allow_late_reads(anim):
    # Contact at +0.12 would require a game read earlier than +0.100.
    assert reaction_plan("guard", anim, 0.05, 0.07) is None
    near = reaction_plan("guard", anim, 0.05, 0.2)
    assert near.earliest + Profile().delay_min - 1.95 == pytest.approx(0.100)
    late = reaction_plan("guard", anim, 0.05, 0.75)
    assert late.branch == "guard_reverse"
    assert 0.6 < late.earliest + Profile().delay_min - 1.95
    assert late.latest + Profile().delay_max - 1.95 <= 0.9333


@pytest.mark.parametrize("anim", [50130100, 50130200, 50130201, 50130202])
def test_deflect_switches_to_direct_at_protection_boundary(anim):
    protected = reaction_plan("deflect", anim, 0.05, 0.35)
    assert protected and protected.branch == "protected"
    assert protected.latest + Profile().delay_max < 1.95 + 0.3
    # Too late to use protection, too early for direct re-raise.
    assert reaction_plan("deflect", anim, 0.299, 0.10) is None
    for elapsed in (0.3, 0.31):
        direct = reaction_plan("deflect", anim, elapsed, 0.2)
        assert direct and direct.branch == "direct_repress"
        assert direct.earliest + Profile().delay_min >= 2.0 - elapsed + 0.3
        assert direct.latest + Profile().delay_max <= 2.0 - elapsed + (0.7 if anim == 50130100 else 1.3)
        event = Event(1, 2.0, "progress", 1, syn.TOMOE, 2, 3004, 2, 1.2, 1.0)
        prior = FirstHit("deflect", anim, second_raise=True)
        assert propose(event, Wolf("deflect", anim, elapsed), prior, Profile(), None, 0.9333) == (
            None, "observed_repress")


def test_original_parameter_defaults_are_unchanged():
    p = Profile()
    assert (p.delay_min, p.delay_max, p.contact_min, p.contact_max, p.margin,
            p.hold, p.release_gap, p.max_distance) == (2/60, 4/60, 0, 2/60, 1/60, 3/60, 2/60, 3)
    assert responses.PRESSES[50203002] == (0.0, 0.2)


@pytest.mark.parametrize("anim", [50130200, 50130201, 50130202])
def test_medium_deflect_protects_once_and_needs_automatic_coverage(anim):
    trace = run(sequence(anim))
    assert [d["reason"] for d in of(trace, "sim_down")] == ["standing", "protected"]
    assert reaction_plan("deflect", anim, 0.05, 0.50) is None
    assert reaction_plan("deflect", anim, 0.05, 0.20) is None


@pytest.mark.parametrize("anim", [50130000, 50130300, 50130301])
def test_deflect_outside_verified_families_is_still_excluded(anim):
    assert reaction_plan("deflect", anim, 0.05, 0.35) is None
    assert reaction_plan("deflect", anim, 0.31, 0.2) is None


def test_guard_prefixes_match_when_the_player_represses_or_waits():
    waited = run(sequence(GUARD, frames=90, after=(85, (50203010,))), end=False)
    pressed = run(sequence(GUARD, after=(61, (50203002,))), end=False)
    assert [r for r in waited if r["sample"] < 61] == [r for r in pressed if r["sample"] < 61]
    assert [d["key"][-1] for d in of(waited, "sim_down")] == [1, 2]
    assert [d["key"][-1] for d in of(pressed, "sim_down")] == [1]


@pytest.mark.parametrize("state", [50203000, 50203005, 50203006, 50203007, 100100, 9999999, 50130000])
def test_no_blind_repeat_after_raise_penalty_damage_unknown_or_arrow(state):
    assert len(of(run(sequence(state)), "sim_down")) == 1


def test_no_reaction_waits_for_release_and_ready():
    assert len(of(run(sequence(READY)), "sim_down")) == 1
    trace = run(sequence(50203010, after=(56, (READY,))))
    assert [e["reason"] for e in of(trace, "sim_down")] == ["standing", "released_no_reaction"]


def test_hit_interrupts_then_recovers():
    down = of(run(sequence(100100, after=(57, (READY,)))), "sim_down")
    assert down[-1]["reason"] == "recovered"


def test_pre_warning_cancel_and_post_warning_cancel_preserve_history():
    assert not of(run(sequence(cut=30)), "sim_down")
    trace = run(sequence(cut=44))
    assert len(of(trace, "warning")) == 1
    assert len(of(trace, "sim_down")) == len(of(trace, "sim_up")) == 1
    assert len(of(trace, "cancelled")) == 2
    assert not of(trace, "reached")


def test_no_pending_action_survives_a_restart():
    trace = run(sequence(restart=39, frames=125))
    candidates = of(trace, "candidate")
    assert len(candidates) == 4
    assert [e["key"] for e in of(trace, "cancelled")] == [e["key"] for e in candidates[:2]]
    assert [tuple(e["key"]) for e in of(trace, "sim_down")] == [tuple(e["key"]) for e in candidates[2:]]


def test_wrong_boss_never_eligible():
    groups = sequence()
    for rows in groups:
        rows[1]["entity"] = "1110801"
    assert run(groups) == []


@pytest.mark.parametrize("field,value", [("fg", ""), ("fg", "0"), ("locked", "0"),
                                         ("age_ms", ""), ("age_ms", "60"), ("age_ms", "-1"),
                                         ("age_ms", "nan"), ("x", "4"), ("x", ""), ("x", "nan")])
def test_unknown_or_unsafe_never_approved(field, value):
    groups = sequence()
    for rows in groups:
        for r in rows if field == "fg" or field == "age_ms" else rows[1:]:
            r[field] = value
    assert not of(run(groups), "sim_down")


def test_focus_loss_while_held_releases_and_latches():
    groups = sequence()
    n = of(run(groups), "sim_down")[0]["sample"] + 1
    for row in groups[n]:
        row["fg"] = "0"
    trace = run(groups)
    assert len(of(trace, "sim_down")) == 1
    release, = of(trace, "sim_up")
    assert release["sample"] == n and release["reason"] == "focus"


def test_higher_polling_frequency_does_not_change_actions():
    groups = sequence()
    twice = []
    for g in groups:
        twice.append(g)
        twice.append([dict(r, t_perf=str(float(r["t_perf"]) + 1/120)) for r in g])
    for kind in ("sim_down", "sim_up"):
        assert [e["at"] for e in of(run(twice), kind)] == [e["at"] for e in of(run(groups), kind)]


def test_frozen_ring_and_slow_reads_cannot_trigger_by_time_alone():
    groups = sequence()
    for g in groups[38:]:
        g[1]["raw"] = groups[37][1]["raw"]
    assert not of(run(groups), "sim_down")
    assert not of(run(sequence()[:38] + sequence()[45:]), "sim_down")


def test_torn_input_early_end_and_stop_while_held():
    groups = sequence()
    down = of(run(groups), "sim_down")[0]
    game = DryRun()
    for rows in groups[:down["sample"] + 1]:
        game.step(rows)
    final = game.finish("user_stop")
    assert len(of(final, "unresolved")) == 2
    assert of(final, "sim_up")[0]["reason"] == "user_stop"
    assert game.arbiter.executor.held is None
    assert not game.finish()
    with pytest.raises(RuntimeError):
        game.step(groups[-1])


@pytest.mark.parametrize("kwargs", [dict(hold=0), dict(hold=0.3), dict(delay_min=1),
                                    dict(margin=-1), dict(hold=float("inf"))])
def test_invalid_profile(kwargs):
    with pytest.raises(ValueError):
        Profile(**kwargs)


def test_impossible_latency_is_explicit():
    trace = run(sequence(), Profile(delay_max=0.5))
    assert not of(trace, "sim_down")
    assert any(d["reason"] == "no_full_coverage" for d in of(trace, "decision"))


def test_private_data_not_needed_for_a_real_cancelled_play(tmp_path):
    result = a2.offline(FIXTURE, tmp_path, Profile())
    assert result["samples"] == 1200
    assert result["counts"]["candidate"] == result["counts"]["cancelled"] == 2
    assert result["sent"] == 0 and result["agent_deflect_rate"] is None
    assert result["counts"].get("sim_down", 0) == 0


class FakeReader:
    def __init__(self):
        self.clock = 0.0

    def frames(self):
        for i, rows in enumerate(sequence()):
            t = float(rows[0]["t_perf"])
            self.clock = t + 0.0004
            yield rows, shadow.ReadTiming(i, t, t, t + 0.0002)


def test_live_capture_replay_and_tamper_detection(tmp_path):
    fake = FakeReader()
    status = SimpleNamespace(snapshot=lambda: {"settled": True, "charmless_active": True, "demon_bell_active": False})
    result = a2.capture(fake, tmp_path, Profile(), 60, status, clock=lambda: fake.clock)
    assert result["settings"][0]["demon_bell_active"] is False
    assert result["coverage"] == "both_simulated"
    assert result["counts"]["sim_down"] == 2
    assert [r["alignment"] for r in result["hits"]] == ["matched", "matched"]
    assert result["hits"][0]["human"]["player_response"] == "deflect"
    assert result["hits"][1]["human"]["contact"] is None
    assert a2.check(tmp_path)["replay_identical"]
    with pytest.raises(ValueError, match="empty"):
        a2.offline(FIXTURE, tmp_path, Profile())
    path = tmp_path / "trace.jsonl"
    lines = path.read_text().splitlines()
    lines[1] = lines[0]
    path.write_text("\n".join(lines))
    with pytest.raises(ValueError, match="first differing"):
        a2.check(tmp_path)


def test_distinct_m8_join_never_credits_the_agent():
    trace = run(sequence())
    observed = [dict(hit=e["key"][-1], window=e["t"], contact=None, player_response="guard")
                for e in of(trace, "reached")]
    report = evaluation.summarize(trace, observed)
    assert report["hits"][0]["human"]["contact"] is None
    assert report["hits"][1]["human"]["player_response"] == "guard"
    assert report["agent_deflect_rate"] is None
    ambiguous = evaluation.summarize(trace, observed + observed[:1])
    assert ambiguous["hits"][0]["alignment"] == "ambiguous"
    assert len(ambiguous["m8_unmatched"]) == 2


def test_a_stale_wolf_ring_prevents_firing_even_when_the_boss_moves():
    groups = sequence()
    for rows in groups[33:]:
        rows[0]["raw"] = groups[32][0]["raw"]
    trace = run(groups)
    assert any(r.get("stop") == "wolf" for r in trace)
    assert not of(trace, "sim_down")


def test_a_reaction_observed_between_boss_updates_is_retained():
    groups = sequence()
    # Wolf's response starts while the boss ring still repeats the previous update.
    groups[49][1]["raw"] = groups[48][1]["raw"]
    assert [d["reason"] for d in of(run(groups), "sim_down")] == ["standing", "protected"]


def test_cancellation_after_warning_before_down_invalidates_the_proposal():
    # Deliberately shift this synthetic proposal later than the A1 warning.
    profile = Profile(delay_min=0, delay_max=0, contact_min=0.04, contact_max=0.05)
    trace = run(sequence(cut=44), profile)
    assert of(trace, "warning") and len(of(trace, "cancelled")) == 2
    assert not of(trace, "sim_down")


def test_lost_lock_and_missing_boss_block_a_later_apparently_valid_sample():
    for loss in ("lock", "target"):
        groups = sequence()
        if loss == "lock":
            groups[35][1]["locked"] = "0"
        else:
            groups[35].pop()
        assert not of(run(groups), "sim_down")


def test_stopping_and_an_exception_during_capture_release_the_virtual_button(tmp_path):
    class Broken(FakeReader):
        def frames(self):
            for i, sample in enumerate(super().frames()):
                if i == 41:
                    raise OSError("reader unavailable")
                yield sample

    stopped = FakeReader()
    out = tmp_path / "paused"
    result = a2.capture(stopped, out, Profile(), 60, clock=lambda: stopped.clock,
                        should_stop=lambda: stopped.clock > 1000.71)
    assert result["stop"] == "user_stop" and result["counts"]["sim_up"] == 1
    assert a2.check(out)["coverage"] == "no_reached_3004"
    broken = Broken()
    out = tmp_path / "broken"
    with pytest.raises(OSError, match="reader unavailable"):
        a2.capture(broken, out, Profile(), 60, clock=lambda: broken.clock)
    trace = [json.loads(s) for s in (out / "trace.jsonl").read_text().splitlines()]
    release, = of(trace, "sim_up")
    assert release["final"] and release["reason"] == "reader_error"
    assert len(of(trace, "unresolved")) == 2
    assert not (out / "report.json").exists()


def test_cut_gzip_never_produces_a_valid_summary(tmp_path):
    cut = tmp_path / "bad.csv.gz"
    cut.write_bytes(FIXTURE.read_bytes()[:-8])
    with pytest.raises(ValueError, match="truncated"):
        a2.offline(cut, tmp_path / "out", Profile())


def test_late_read_cannot_cross_deadline_and_still_get_approval():
    groups = sequence()
    for row in groups[40]:
        row["age_ms"] = "50"
    trace = run(groups)
    assert any(r.get("reason") == "expired" for r in trace)
    assert not of(trace, "sim_down")


def test_an_expired_gap_cannot_be_overridden_by_the_plan():
    downs = of(run(sequence(), Profile(release_gap=0.5)), "sim_down")
    assert len(downs) == 1 and downs[0]["key"][-1] == 1


def test_check_rejects_corrupt_timing_even_when_decisions_match(tmp_path):
    fake = FakeReader()
    a2.capture(fake, tmp_path, Profile(), 60, clock=lambda: fake.clock)
    ticks = tmp_path / "timing.csv"
    rows = ticks.read_text().splitlines()
    rows[2] = rows[1]
    ticks.write_text("\n".join(rows))
    with pytest.raises(ValueError, match="bad timing at sample 1"):
        a2.check(tmp_path)


def test_terminal_hits_stay_separate_from_unknown_or_human_results():
    trace = run(sequence(frames=44))
    summary = evaluation.summarize(trace, [])
    assert summary["simulated_then_reached"] == 0
    assert all(h["result"] == "unresolved" for h in summary["hits"])


def test_non_increasing_time_and_nonfinite_clocks_are_rejected():
    groups = sequence()
    with pytest.raises(ValueError, match="non-increasing"):
        run([groups[2], groups[1]])
    groups[0][0]["t_perf"] = "nan"
    with pytest.raises(ValueError, match="clock"):
        run(groups)


def test_legacy_log_keeps_advisory_windows_without_approving():
    groups = sequence()
    for rows in groups:
        for row in rows:
            for name in ("age_ms", "slot", "fg"):
                del row[name]
    report = evaluation.summarize(run(groups), [])
    assert report["coverage"] == "reached_without_simulation"
    assert all(h["first_plan"] and h["blocked"]["focus"] and h["blocked"]["age"] for h in report["hits"])
    assert not report["simulated_then_reached"]


def test_record_a_loss_between_observations_even_without_a_new_attack():
    groups = sequence()
    groups[24].pop()
    records = run(groups)
    stop, = of(records, "stop")
    assert stop["sample"] == 24 and "target" in stop["blocked"]
    assert evaluation.summarize(records, [])["counts"]["stop"] == 1


def test_timing_recheck_uses_post_planning_age():
    game = DryRun()
    result = []
    for i, rows in enumerate(sequence()):
        events, _ = game.step(rows, lambda: 70 if i == 40 else 1)
        result += events
    assert of(result, "stop")[0]["reason"] == "age"
    assert not of(result, "sim_down")


def test_simulated_contact_lead_uses_an_observation_only():
    trace = run(sequence())
    observed = [dict(hit=1, window=0.8, contact=0.823), dict(hit=2, window=1.2, contact=None)]
    first, second = evaluation.summarize(trace, observed)["hits"]
    assert first["sim_lead_to_human_contact_s"] == pytest.approx(0.823 - first["sim_down"])
    assert "sim_lead_to_human_contact_s" not in second


def test_live_option_surface_has_no_input_mode(tmp_path):
    with pytest.raises(SystemExit):
        a2.main(["live", "--out", str(tmp_path), "--send"])
    assert not list(tmp_path.iterdir())


def test_wolf_ring_backwards_and_bad_data():
    rows = sequence()
    wolf = WolfTracker()
    wolf.step(rows[10])
    assert wolf.step(rows[9]).issue == "wolf_stale"
    rows[10][0]["raw"] = "ab"
    assert wolf.step(rows[10]).issue == "wolf_invalid"
    assert WolfTracker().step(rows[11][1:]).issue == "wolf_missing"
