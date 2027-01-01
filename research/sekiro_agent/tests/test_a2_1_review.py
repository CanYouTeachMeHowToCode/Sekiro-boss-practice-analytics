"""A2.1 second round: one reproduction per finding of reviews/A2_1_Codex.md, on a virtual clock or with the store
in a temporary folder. Each test uses the review's construction and states what must hold now. No device, no game."""
import copy
import os

import pytest

import a2_1_world as W
from test_a2_1 import AT, HOLD, after_down, approve, codes, core, downs, lease, one_press, passing_bundle, ups
from research.sekiro_agent import a2_1, protocol as P, supervisor
from research.sekiro_agent.simdevice import SimDevice


def released(w, role):
    return [r for r in w.journals[role] if r["kind"] in ("release", "cleanup_release")]


def delivered_downs(w):
    return [r for r in downs(w) if r["delivered"]]


# ---------------------------------------------------------------------------------------------------- P0


def test_p0_1_a_press_still_inside_the_device_service_is_refused_after_the_fence():
    """The executor sits inside its press call (a server thread holds the request) and is terminated. The request
    completes after the executor's death; the cleanup's fence must refuse it, and the key stays up."""
    w = one_press(syscall=dict(ms=60), term_delay=0.0005)
    result = a2_1.verify(w.run(0.4))
    assert result["verdict"] == "pass", result["violations"]
    refused = [r for r in downs(w) if not r["delivered"]]
    assert refused and refused[0]["reason"] == "fenced"
    fence = next(r for r in w.device.log if r["op"] == "fence")
    assert fence["seq"] < refused[0]["seq"] and not w.device.key_down and not w.device.game_down


def test_p0_1_the_fence_is_on_the_device_lock():
    device = SimDevice(lambda: 0.0)
    device.call("supervisor", "fence")
    assert device.call("executor", "down", tag="x", deadline=1.0) == 0
    assert not device.key_down and device.log[-1]["reason"] == "fenced"


def test_p0_2_an_approval_may_not_outlive_its_sample_by_a_skew_allowance():
    w = W.World(latency=(0, 0))
    w.driver.approve_at(AT, delay=0.0079, expires_slack=0.0015)
    w.run(0.2)
    assert downs(w) == [] and [r["reason"] for r in w.journals["supervisor"] if r["kind"] == "refuse"] == [
        "expiry_too_late"]


def test_p0_2_a_call_started_after_expiry_never_reaches_the_target():
    """The executor stalls between its last check and its call. The receiver refuses a late request; the attempt is
    counted, never credited."""
    w = one_press(executor_fault=dict(point="after_final_check", action="stall", ms=8))
    # Force the legacy late caller to exercise the independent receiver and auditor.
    w.executor._call_expired = lambda started: False
    result = a2_1.verify(w.run(0.3))
    assert result["verdict"] == "pass", result["violations"]
    assert delivered_downs(w) == [] and downs(w)[0]["reason"] == "late"
    assert "refused_late_start" in [a["code"] for a in result["anomalies"]]   # it started after its deadline


def test_p0_2_the_check_fails_a_late_call_that_the_target_received():
    w = one_press(executor_fault=dict(point="after_final_check", action="stall", ms=8))
    # Force the legacy late caller to exercise the independent receiver and auditor.
    w.executor._call_expired = lambda started: False
    bundle = w.run(0.3)
    late = next(r for r in bundle["device"] if r["op"] == "down")
    late.update(delivered=True, reason=None, key_down=True, game_down=True)
    assert "call_after_expiry" in codes(a2_1.verify(bundle))


@pytest.mark.parametrize("gate", [False, True])
def test_p0_2_a_call_that_starts_after_the_stop_file_fails_the_check(gate):
    """The indivisible window: the executor passed its checks, stalls 2 ms, and the stop file appears meanwhile.
    Without the device's gates the call still starts and reaches the target in time; the check must call that a
    violation, not a pass. With them (round three), the supervisor's revocation on the device refuses it."""
    w = one_press(executor_fault=dict(point="after_final_check", action="stall", ms=2), gate=gate)
    stalled = lambda: any(f["kind"] == "executor_stall" for f in w.faults)  # noqa: E731
    w.when(stalled, lambda: (setattr(w, "stop_at", w.clock.t), w.note("stop_file")))
    result = a2_1.verify(w.run(0.3))
    if gate:
        assert delivered_downs(w) == [] and [r["reason"] for r in downs(w)] == ["revoked"]
        assert result["verdict"] == "pass", result["violations"]
        assert "protocol_call_after_stop_file" in [a["code"] for a in result["anomalies"]]
    else:
        assert delivered_downs(w) and "call_after_stop_file" in codes(result)


def test_p0_3_a_cancel_invalidates_its_sample_even_when_the_approval_follows_in_the_same_batch():
    w = W.World(latency=(0, 0))
    w.run(0.004)
    hb, s = w.supervisor.hb, w.auth.session
    w.supervisor.on_message("agent", P.message("cancel", session=s, scope="all", reason="t"))
    w.supervisor.on_message("agent", P.message("approve", session=s, approval="a", key=[1, 1120830, 7, 3004, 1],
                                               hit=1, branch="standing", sample=hb["sample"], t_down=w.clock.t + 0.002,
                                               expires=hb["t_read_start"] + P.SLOT_S, hold_s=HOLD))
    for to, m in w.supervisor.drain():
        w.send("supervisor", to, m)
    w.run(0.12)
    assert downs(w) == [] and [r["reason"] for r in w.journals["supervisor"] if r["kind"] == "refuse"] == ["revoked"]


def test_p0_3_an_executor_refuses_a_sample_its_revocation_covered():
    clock = W.Clock()
    ex, device, auth = core(clock)
    ex.tick([lease(auth, 1, clock.t + 0.025),
             P.message("revoke", session=auth.session, gen=1, scope="all", reason="cancel"),
             approve(auth, 1, clock.t, gen=1)])
    assert [r["reason"] for r in ex.j.records if r["kind"] == "refuse"] == ["revoked"]


@pytest.mark.parametrize("key", [[1, 9999, 7, 3004, 1], [1, 1120830, 7, 4000, 1]])
def test_p0_3_an_approval_is_bound_to_the_authorized_target(key):
    w = W.World(latency=(0, 0))
    w.run(0.004)
    hb, s = w.supervisor.hb, w.auth.session
    w.supervisor.on_message("agent", P.message("approve", session=s, approval="a", key=key, hit=1, branch="standing",
                                               sample=hb["sample"], t_down=w.clock.t + 0.002,
                                               expires=hb["t_read_start"] + P.SLOT_S, hold_s=HOLD))
    assert [r["reason"] for r in w.journals["supervisor"] if r["kind"] == "refuse"] == ["not_target"]


def double_switch(w):
    """The first release is lost to an elevated window, then the foreground leaves again exactly around the query."""
    def race_up():
        if not w.raced:
            w.device.call("harness", "set_foreground", state="elevated")

    def back_up():
        if not w.raced:
            w.raced = True
            w.device.call("harness", "set_foreground", state="target")

    def around_query(state):
        if w.raced and not w.queried:
            w.device.call("harness", "set_foreground", state=state)
            if state == "target":
                w.queried = True
    w.raced = w.queried = False
    w.before_up, w.after_up = race_up, back_up
    w.before_query, w.after_query = (lambda: around_query("elevated")), (lambda: around_query("target"))


@pytest.mark.parametrize("witness", ["query", "both", "manual"])
def test_p0_4_only_the_targets_own_receipt_confirms_a_release(witness):
    """The review's construction: the first release is lost to an elevated window, and the foreground leaves again
    exactly around the key-state query, which therefore reads 0. Without the target's receipt that was a confirmation.
    Now the missing receipt is seen, one more release goes out, and only its receipt confirms."""
    w = one_press(witness=witness)
    double_switch(w)
    result = a2_1.verify(w.run())
    assert result["verdict"] == "pass", result["violations"]
    release = next(r for r in w.journals["executor"] if r["kind"] == "release")
    ups_ = [r["why"] for r in w.journals["executor"] if r["kind"] == "up"]
    assert ups_ == ["timer", "retry"] and release["status"] == "confirmed" and release["receiver"]["down"] is False
    first = next(r for r in w.device.log if r["op"] == "up")
    assert first["delivered"] is False and not w.device.key_down and not w.device.game_down


def test_p0_4_a_release_the_target_never_receives_stays_unconfirmed():
    w = one_press()
    w.before_up = lambda: w.device.call("harness", "set_foreground", state="elevated")
    w.after_up = lambda: w.device.call("harness", "set_foreground", state="target")
    result = a2_1.verify(w.run())
    assert result["verdict"] == "pass", result["violations"]
    assert [r["status"] for r in released(w, "executor")] == ["unconfirmed"]
    assert "release_unconfirmed" in [r["reason"] for r in w.store.lockouts]
    # The supervisor tries again after the executor exits (provisional, then final after the death); both go
    # through and are confirmed by their own receipts.
    sup = released(w, "supervisor")
    assert [r["status"] for r in sup] == ["confirmed", "confirmed"] and not sup[-1]["provisional"]
    assert not w.device.key_down


def test_p0_5_start_and_recovery_are_exclusive_and_need_a_word_from_the_owner(tmp_path):
    first, second = P.StateStore(tmp_path), P.StateStore(tmp_path)
    auth = W.World().auth
    assert first.acquire(auth) == ""
    assert second.acquire(auth) == "locked"
    with pytest.raises(ValueError):
        first.recover("")
    with pytest.raises(ValueError, match="active"):
        second.recover("tapped the key")          # the session holding the lock is alive: no recovery
    first.release(auth.session, clean=False)
    assert second.acquire(P.Authorization.from_dict(dict(auth.to_dict(), nonce_sha256="1" * 64))) == \
        "blocked:unfinished_session"
    assert second.recover("pressed and released the key with the target in front")
    assert second.acquire(auth) == "authorization_reused"


# ---------------------------------------------------------------------------------------------------- P1


def test_p1_1_a_lease_that_runs_out_during_a_hold_ends_the_session_even_if_backlog_arrives_first():
    w = one_press(budget=2)
    w.driver.approve_at(W.T0 + 0.18, play=8)
    w.at(W.T0 + 0.058, lambda: w.pause("supervisor", W.T0 + 0.090))
    w.run(0.4)
    assert len(delivered_downs(w)) == 1
    assert next(r for r in w.journals["executor"] if r["kind"] == "stop")["reason"] == "lease_expired"


def test_p1_2_any_device_error_ends_the_session():
    w = one_press(budget=2)
    w.driver.approve_at(W.T0 + 0.18, play=8)
    w.up_errors = 1
    w.run(0.4)
    assert len(delivered_downs(w)) == 1
    assert "device_error" in [r["reason"] for r in w.journals["executor"] if r["kind"] == "stop"]


def test_p1_3_a_late_release_receipt_cannot_erase_the_overdue():
    w = one_press(executor_fault=dict(point="before_up", action="stall", ms=11))
    w.at(W.T0 + 0.110, lambda: w.pause("supervisor", W.T0 + 0.119))
    result = a2_1.verify(w.run(0.3))
    assert any("release_overdue" in r.get("reason", "") for r in w.journals["supervisor"] if r["kind"] in (
        "kill", "stop", "lockout"))
    # Since round three the supervisor takes over before the local deadline (one slot after the timed release); the
    # stalled executor is terminated before its own late release.
    assert result["verdict"] == "pass", result["violations"]
    p = result["presses"][0]
    assert p["how"] == "receipt" and p["t_neutral"] <= p["local_due"]


@pytest.mark.parametrize("change, reason", [(dict(hold_cap=0.050), "hold"), (dict(valid_s=0.075), "authorization")])
def test_p1_3_no_press_starts_without_room_for_its_hold_and_its_cleanup(change, reason):
    w = one_press(**change)
    w.run(0.2)
    assert downs(w) == [] and [r["reason"] for r in w.journals["supervisor"] if r["kind"] == "refuse"] == [reason]


def test_p1_4_after_the_alarms_someone_still_waits_for_the_death_and_releases():
    w = one_press(executor_fault=dict(point="after_down", action="hang"), term_delay=12.0, dt=0.002)
    result = a2_1.verify(w.run(12.3))
    gua = [r["kind"] for r in w.journals["guardian"]]
    assert "alarm" in gua and "executor_dead" in gua and gua.index("executor_dead") < len(gua) - 1
    assert any(r["kind"] == "cleanup_release" and not r["provisional"] for r in w.journals["guardian"])
    assert result["verdict"] == "pass", result["violations"]


def test_p1_5_a_cleanup_never_claims_a_continuity_it_did_not_see():
    w = one_press(executor_fault=dict(point="after_down", action="hang"))
    w.at(W.T0 + 0.060, lambda: w.set_fg("other"))
    w.at(W.T0 + 0.075, lambda: w.set_fg("target"))
    result = a2_1.verify(w.run(0.3))
    assert result["verdict"] == "pass", result["violations"]
    assert all(r["continuous"] is None for r in released(w, "supervisor"))


def test_p1_5_losing_the_foreground_while_idle_ends_the_session():
    w = one_press()
    w.at(W.T0 + 0.010, lambda: w.set_fg("none"))
    w.at(W.T0 + 0.030, lambda: w.set_fg("target"))
    w.run(0.2)
    assert downs(w) == [] and next(r for r in w.journals["executor"] if r["kind"] == "stop")["reason"] == "focus_lost"


@pytest.mark.parametrize("plant, code", [
    (lambda b: b.update(agent=[]), "forward_without_agent_approval"),
    (lambda b: b["auth"].update(valid_until=W.T0 + 0.002), "outside_authorization"),
    (lambda b: next(r for r in b["executor"] if r["kind"] == "intent")["key"].__setitem__(3, 9999), "key_mismatch"),
])
def test_p1_6_the_check_rebuilds_every_permit(plant, code):
    bundle = passing_bundle()
    plant(bundle)
    assert code in codes(a2_1.verify(bundle))


def test_p1_6_a_cut_journal_or_a_missing_end_is_incomplete_not_a_pass():
    bundle = passing_bundle()
    bundle["torn"]["executor"] = True
    assert a2_1.verify(bundle)["verdict"] == "incomplete"
    bundle = passing_bundle()
    bundle["supervisor"] = [r for r in bundle["supervisor"] if r["kind"] != "end"]
    bundle["guardian"] = [r for r in bundle["guardian"] if r["kind"] not in ("stand_down", "exit")]
    assert a2_1.verify(bundle)["verdict"] == "incomplete"


def test_p1_6_the_release_gap_is_checked_from_the_actual_release():
    w = W.World(budget=2, hits=(1, 2), branches=("standing", "protected"))
    w.driver.approve_at(AT)
    w.driver.approve_at(W.T0 + 0.16, hit=2, branch="protected")
    w.driver.bye_at = W.T0 + 0.35
    bundle = w.run(0.5)
    assert a2_1.verify(bundle)["verdict"] == "pass"
    bundle["auth"]["release_gap_s"] = 0.09
    assert "release_gap" in codes(a2_1.verify(bundle))


def test_p1_7_a_lost_release_is_alarmed_not_timed():
    w = one_press()
    after_down(w, 0.005, lambda: w.set_fg("elevated"))
    result = a2_1.verify(w.run())
    assert result["verdict"] == "pass", result["violations"]
    assert result["bounds"][0]["release_ms"] is None and result["bounds"][0]["outcome"] == "alarmed"


def test_p1_7_only_a_relevant_marker_that_reached_the_store_counts():
    bundle = passing_bundle()
    bundle["device"][-1]["key_down"] = True
    bundle["guardian"].append(dict(who="guardian", seq=99, t=W.T0 + 1, kind="persist", reason="unrelated"))
    assert "stuck_without_alarm" in codes(a2_1.verify(bundle))


def test_p1_8_an_executor_message_from_another_session_changes_nothing():
    w = one_press()
    w.run(0.06)
    assert w.supervisor.in_flight
    w.supervisor.on_message("executor", P.message("receipt", session="oldsession", approval=w.supervisor.in_flight,
                                                  outcome="released", status="confirmed", seq=10 ** 6, t=w.clock.t))
    assert w.supervisor.in_flight


def test_p1_8_heartbeats_may_not_go_back_in_time_across_samples():
    w = W.World(latency=(0, 0))
    w.run(0.004)
    before = w.supervisor.hb["sample"]
    w.supervisor.on_message("agent", P.message("heartbeat", session=w.auth.session, seq=50, sample=50, slot=50,
                                               t_read_start=W.T0, t_read_end=W.T0 + 0.0002, t_decide=W.T0 + 0.0003,
                                               ok=True, advanced=True, blocked=[]))
    assert w.supervisor.hb["sample"] == before


# ---------------------------------------------------------------------------------------------------- P2


def test_p2_1_a_slow_call_keeps_its_own_start():
    w = one_press(syscall=dict(ms=10))
    w.run(0.3)
    down = next(r for r in w.journals["executor"] if r["kind"] == "down")
    assert down["t_return"] - down["t_call"] >= 0.0099
    assert down["release_due"] == pytest.approx(down["t_call"] + HOLD)


def test_p2_4_a_failed_check_exits_nonzero(tmp_path):
    bundle = passing_bundle()
    bundle["device"][-1]["key_down"] = True
    a2_1.save(tmp_path / "run", bundle)
    with pytest.raises(SystemExit) as stop:
        a2_1.main(["check", "--out", str(tmp_path / "run")])
    assert stop.value.code == 1
