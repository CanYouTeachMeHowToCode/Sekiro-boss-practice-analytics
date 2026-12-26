"""A2.1 on a virtual clock: reproductions of the review's two P0s and Codex's three additions, the protocol, and the
fault matrix. Each reproduction first runs the ordering the design rejects and shows the hazard on the simulated
device's own log, then runs the implementation. No device, no game, no private data."""
import inspect
import json
import os
from pathlib import Path

import pytest

import a2_1_world as W
from research.sekiro_agent import a2_1, executor as executor_module, guardian, protocol as P, supervisor
from research.sekiro_agent.executor import ExecutorCore
from research.sekiro_agent.simdevice import SimDevice
from research.sekiro_agent.supervisor import SupervisorCore

HOLD = 0.050
AT = W.T0 + 0.05
RUNS = int(os.environ.get("A2_1_MATRIX_RUNS", "10"))
# The owner's 2 slots by default; A2_1_HOLD_SILENT_SLOTS=3 reruns the same matrix as the 3-slot comparison.
HOLD_SILENT = int(os.environ.get("A2_1_HOLD_SILENT_SLOTS", "2")) * P.SLOT_S


def one_press(hold=HOLD, delay=0.003, bye=W.T0 + 0.35, **kw):
    w = W.World(**kw)
    w.driver.approve_at(AT, hold=hold, delay=delay)
    w.driver.bye_at = bye
    return w


def downs(w):
    return [r for r in w.device.log if r["op"] == "down" and r["role"] == "executor"]


def ups(w, role=None):
    return [r for r in w.device.log if r["op"] == "up" and (role is None or r["role"] == role)]


def codes(result):
    return {v["code"] for v in result["violations"]}


def after_down(w, offset, action):
    w.when(lambda: w.first_down() is not None and w.clock.t >= w.first_down()["t"] + offset, action)


# ------------------------------------------------------------------------------------------- reproductions
# Round one's reproductions. Since round two the device fences a terminated executor and refuses a late press, which
# on their own stop two of the orderings below; the naive variants switch both off (`gate=False`, no fence) to show
# that the order of the steps still matters.


class ReleaseThenTerminate(SupervisorCore):
    """The rejected order: release for a silent executor first, without a fence, and terminate it later."""
    world = None
    grace = 0.030

    def _begin_kill(self, reason, now):
        if self.state in ("killing", "ended") or self.cleaner.t0 is not None:
            return
        self.state = "killing"
        self.j.write("kill", reason=reason, last_seen=self.exec_seen)
        self.device.up(tag="cleanup")
        self.cleaner.t0, self.cleaner.done = now, True
        self.world.at(now + self.grace, self.executor.terminate)


def test_p0_1_release_then_terminate_lets_a_stalled_executor_press_after_the_cleanup():
    stall = dict(point="after_final_check", action="stall", ms=30)
    naive = one_press(executor_fault=stall, supervisor_cls=ReleaseThenTerminate, gate=False)
    # Negative control only: reproduce the old unfenced, expired caller.
    naive.executor._call_expired = lambda started: False
    ReleaseThenTerminate.world = naive
    result = a2_1.verify(naive.run())
    cleanup = ups(naive, "supervisor")[0]
    assert downs(naive) and downs(naive)[0]["delivered"] and downs(naive)[0]["t"] > cleanup["t"]
    assert "call_after_expiry" in codes(result)

    fixed = one_press(executor_fault=stall)
    result = a2_1.verify(fixed.run())
    assert result["verdict"] == "pass", result["violations"]
    assert downs(fixed) == [] and not fixed.device.key_down             # terminated inside the stall
    kinds = [r["kind"] for r in fixed.journals["supervisor"]]
    # Since round three: fence, terminate and release at once (the fence holds presses off), then the final release
    # after the confirmed death.
    assert kinds.index("fence") < kinds.index("terminate") < kinds.index("cleanup") < kinds.index("executor_dead")
    assert len(kinds) - 1 - kinds[::-1].index("cleanup") > kinds.index("executor_dead")


class ReleaseAtTerminate(P.Cleaner):
    """The rejected assumption: a terminated process is dead at once, so no fence and no wait."""

    def start(self, reason, now, terminate):
        if self.t0 is None:
            self.reason, self.t0 = reason, now
            self.j.write("terminate", reason=reason, error=terminate())

    def progress(self, now, dead):
        if not self.done:
            self._release(final=True)
            self.done = True
        return "done"


class ReleasesAtTerminate(SupervisorCore):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        c = self.cleaner
        self.cleaner = ReleaseAtTerminate(c.who, c.auth, c.device, c.j, c.clock, c.store, c.read_records)


def test_codex_1_a_press_can_finish_while_termination_is_pending():
    slow = dict(syscall=dict(ms=35), term_delay=0.020, gate=False)
    naive = one_press(supervisor_cls=ReleasesAtTerminate, **slow)
    result = a2_1.verify(naive.run())
    assert ups(naive, "supervisor")[0]["t"] < downs(naive)[0]["t"]      # released before the press completed
    assert naive.device.key_down and "stuck_without_alarm" in codes(result)

    fixed = one_press(**slow)                    # the fence alone stops it, even without the deadline gate
    result = a2_1.verify(fixed.run())
    assert result["verdict"] == "pass", result["violations"]
    assert [r["reason"] for r in downs(fixed)] == ["fenced"] and not fixed.device.key_down
    assert "refused_fenced" in [a["code"] for a in result["anomalies"]]


def test_codex_2_the_job_ends_the_executor_and_only_the_guardian_is_left_to_release():
    naive = one_press(guardian=False)
    after_down(naive, 0.020, lambda: naive.kill("supervisor"))
    result = a2_1.verify(naive.run())
    assert naive.procs["executor"].state == "dead" and naive.device.key_down
    assert "stuck_without_alarm" in codes(result)

    fixed = one_press()
    after_down(fixed, 0.020, lambda: fixed.kill("supervisor"))
    result = a2_1.verify(fixed.run())
    assert result["verdict"] == "pass", result["violations"]
    assert ups(fixed, "guardian") and not fixed.device.key_down
    assert [r["reason"] for r in fixed.store.lockouts] == ["supervisor_died"]
    assert result["bounds"][0]["release_ms"] <= P.STOP_BOUND_S * 1000


def trusting_zero(device, mode, role, tag, attempt, result):
    query = device.query()
    ok = result == 1 and not query & P.QUERY_DOWN
    return dict(ok=ok, verdict="up" if ok else "still_down", query=query, fg=None, receiver=None, result=result)


def test_codex_3_a_zero_key_state_reading_alone_is_not_a_release(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(executor_module, "witness", trusting_zero)
        naive = one_press()
        after_down(naive, 0.020, lambda: naive.set_fg("elevated"))
        result = a2_1.verify(naive.run())
    assert naive.device.key_down and [r["result"] for r in naive.device.log if r["op"] == "query"] == [0]
    assert "stuck_without_alarm" in codes(result)

    fixed = one_press()
    after_down(fixed, 0.020, lambda: fixed.set_fg("elevated"))
    result = a2_1.verify(fixed.run())
    assert result["verdict"] == "pass", result["violations"]
    release = next(r for r in fixed.journals["executor"] if r["kind"] == "release")
    assert release["status"] == "unconfirmed" and release["verdict"] == "not_received" and release["query"] is None
    assert fixed.device.key_down and "release_unconfirmed" in [r["reason"] for r in fixed.store.lockouts]


def race_on_first_up(w):
    """The foreground goes to an elevated window between the executor's check and its release call, and back."""
    def before():
        if not w.raced:
            w.device.call("harness", "set_foreground", state="elevated")

    def after():
        if not w.raced:
            w.raced = True
            w.device.call("harness", "set_foreground", state="target")
    w.raced, w.before_up, w.after_up = False, before, after


@pytest.mark.parametrize("witness", ["query", "both", "manual"])
def test_a_release_lost_in_a_foreground_race_is_seen_by_the_target_and_repeated(witness):
    """Round one: manual mode could not see this race. With the target's own receipt required, every mode sees that
    the release never arrived and sends one more."""
    w = one_press(witness=witness)
    race_on_first_up(w)
    result = a2_1.verify(w.run())
    assert result["verdict"] == "pass", result["violations"]
    ups_ = [r for r in w.journals["executor"] if r["kind"] == "up"]
    assert [u["why"] for u in ups_] == ["timer", "retry"] and not w.device.key_down and not w.device.game_down


def test_p0_2_with_supervisor_and_guardian_both_gone_the_next_session_is_refused():
    w = one_press()
    after_down(w, 0.020, lambda: (w.kill("guardian"), w.kill("supervisor")))
    w.run()
    assert w.device.key_down and w.procs["executor"].state == "dead"
    assert supervisor.start_problem(w.auth, w.store, "no-stop-file", W.T0) in ("locked", "blocked:unfinished_session")


def test_recovery_needs_the_owner_and_clears_the_markers(tmp_path):
    store = P.StateStore(tmp_path)
    auth = W.World().auth
    assert store.acquire(auth) == ""
    store.lockout(auth.session, "guardian", "supervisor_died")
    store.release(auth.session, clean=False)
    again = P.Authorization.from_dict(dict(auth.to_dict(), nonce_sha256="2" * 64))
    assert supervisor.start_problem(again, store, tmp_path / "STOP", W.T0) == "blocked:lockout,unfinished_session"
    device = SimDevice(lambda: 0.0)
    device.call("executor", "down", deadline=1.0)
    device.call("owner", "down")
    device.call("owner", "up")
    assert not device.key_down
    assert store.recover("tapped the key with the target in front") == [P.StateStore.ACTIVE, P.StateStore.LOCKOUT]
    assert store.blocked() == [] and len(list((tmp_path / "recovered").iterdir())) == 1
    assert supervisor.start_problem(auth, store, tmp_path / "STOP", W.T0) == "authorization_reused"
    assert supervisor.start_problem(again, store, tmp_path / "STOP", W.T0) == ""


# ------------------------------------------------------------------------------------------------ protocol


def test_one_press_is_released_on_its_timer_and_ends_clean():
    w = one_press()
    w.driver.bye_at = W.T0 + 0.3
    result = a2_1.verify(w.run())
    assert result["verdict"] == "pass" and result["anomalies"] == []
    assert result["counts"]["presses"] == 1 and result["counts"]["releases"] == {"executor:confirmed": 1}
    (down,), (up,) = downs(w), ups(w)
    assert up["t"] - down["t"] == pytest.approx(HOLD, abs=w.dt + 1e-9)
    assert w.store.blocked() == [] and w.supervisor.end_reason == "session_end"


def test_heartbeats_renew_on_reads_and_only_approvals_need_an_advancing_play():
    w = one_press()
    w.driver.advanced = False
    w.run(0.2)
    assert downs(w) == [] and w.executor.lease_until > W.T0 + 0.19
    assert [r["reason"] for r in w.journals["supervisor"] if r["kind"] == "refuse"] == ["not_advanced"]


def test_a_lapse_while_idle_is_not_a_fault_but_no_approval_passes_until_renewed():
    w = W.World()
    w.driver.silent_at, gap_end = W.T0 + 0.03, W.T0 + 0.09
    w.at(gap_end, lambda: setattr(w.driver, "silent_at", None))
    w.driver.approve_at(gap_end + 0.02)
    w.at(W.T0 + 0.25, lambda: setattr(w.driver, "bye_at", w.clock.t))
    result = a2_1.verify(w.run(0.4))
    assert result["verdict"] == "pass" and w.supervisor.end_reason == "session_end" and len(downs(w)) == 1


def test_a_lapse_while_holding_releases_within_the_silent_bound():
    w = one_press()
    after_down(w, 0.010, lambda: (setattr(w.driver, "silent_at", w.clock.t), w.note("agent_silent")))
    result = a2_1.verify(w.run())
    assert result["verdict"] == "pass", result["violations"]
    assert next(r for r in w.journals["executor"] if r["kind"] == "up")["why"] == "lease"
    assert w.supervisor.end_reason == "lease_expired" and result["bounds"][0]["fault"] == "agent_silent"


def test_one_approval_per_hit_within_the_budget():
    w = W.World(budget=2, hits=(1, 2), branches=("standing", "protected"))
    w.driver.approve_at(AT, approval="first")
    w.driver.approve_at(AT + 0.1, approval="same-hit")                  # hit 1 again
    w.driver.approve_at(AT + 0.2, approval="first")                     # a replayed id
    w.driver.approve_at(AT + 0.3, hit=2, branch="protected", approval="second")
    w.driver.approve_at(AT + 0.4, hit=2, branch="protected", play=8, approval="third")
    w.driver.bye_at = W.T0 + 0.55
    result = a2_1.verify(w.run(0.7))
    assert result["verdict"] == "pass", result["violations"]
    assert [r["tag"] for r in downs(w)] == ["first", "second"]
    assert [r["reason"] for r in w.journals["supervisor"] if r["kind"] == "refuse"] == ["hit_used", "duplicate",
                                                                                           "budget"]


@pytest.mark.parametrize("change, reason", [
    (dict(sample_offset=-1), "not_latest_sample"),
    (dict(expires_slack=0.01), "expiry_too_late"),
    (dict(delay=0.009), "window"),
    (dict(hold=0.150), "hold"),
    (dict(hit=2), "not_authorized"),
    (dict(branch="protected"), "not_authorized"),
])
def test_an_approval_outside_its_sample_window_or_authorization_is_refused(change, reason):
    w = W.World()
    w.driver.approve_at(AT, **change)
    w.run(0.2)
    assert downs(w) == [] and [r["reason"] for r in w.journals["supervisor"] if r["kind"] == "refuse"] == [reason]


def core(clock, device=None, **kw):
    auth = W.World().auth
    device = device or SimDevice(clock)
    j = P.MemoryJournal("executor", clock)
    ex = ExecutorCore(auth, device.port("executor"), j, clock, stop_requested=lambda: False,
                      supervisor_alive=lambda: True, **kw)
    return ex, device, auth


def lease(auth, sample, until, gen=0):
    return P.message("lease", session=auth.session, gen=gen, sample=sample, until=until)


def approve(auth, sample, t, gen=0, approval="x", hold=HOLD):
    return P.message("approve", session=auth.session, gen=gen, approval=approval, key=[1, 1120830, 7, 3004, 1],
                     hit=1, branch="standing", sample=sample, t_down=t, expires=t + 0.002, hold_s=hold)


def test_a_revocation_in_the_same_batch_beats_the_approval():
    clock = W.Clock()
    ex, device, auth = core(clock)
    ex.tick([lease(auth, 1, clock.t + 0.025), approve(auth, 1, clock.t),
             P.message("revoke", session=auth.session, gen=1, scope="all", reason="cancel")])
    clock.t += 0.002
    ex.tick()
    assert device.log == [] or all(r["op"] != "down" for r in device.log)
    assert [r["reason"] for r in ex.j.records if r["kind"] == "drop"] == ["revoked"]


def test_the_release_is_fixed_when_the_key_goes_down_and_nothing_extends_it():
    clock = W.Clock()
    ex, device, auth = core(clock)
    ex.tick([lease(auth, 1, clock.t + 0.025), approve(auth, 1, clock.t)])
    pressed = next(r for r in ex.j.records if r["kind"] == "down")
    assert pressed["release_due"] == pytest.approx(pressed["t_call"] + HOLD)
    for i in range(2, 70):                       # fresh leases and time: the due time never moves
        clock.t += 0.001
        ex.tick([lease(auth, i, clock.t + 0.025)])
    assert ex.hold is None and next(r for r in ex.j.records if r["kind"] == "up")["why"] == "timer"
    assert device.key_down is False


def test_an_approval_that_overtakes_its_own_lease_is_refused():
    """Pipes keep order, but if an approval ever arrived before the lease of its sample, it would not be pressed."""
    clock = W.Clock()
    ex, device, auth = core(clock)
    ex.tick([lease(auth, 1, clock.t + 0.025), approve(auth, 2, clock.t, approval="early")])
    assert [r["reason"] for r in ex.j.records if r["kind"] == "refuse"] == ["sample"]
    assert all(r["op"] != "down" for r in device.log)


def test_in_the_world_every_undisturbed_approval_is_pressed():
    """The fault matrix only means something if its presses happen: with no fault, all of them must."""
    for i in range(30):
        w = one_press(seed=i)
        w.driver.bye_at = W.T0 + 0.35
        result = a2_1.verify(w.run(0.5))
        assert result["verdict"] == "pass" and result["counts"]["presses"] == 1, (i, result["counts"])


def test_a_new_lease_supersedes_an_approval_that_was_not_yet_due():
    clock = W.Clock()
    ex, device, auth = core(clock)
    ex.tick([lease(auth, 1, clock.t + 0.025), approve(auth, 1, clock.t + 0.004)])
    clock.t += 0.001
    ex.tick([lease(auth, 2, clock.t + 0.025)])
    assert [r["reason"] for r in ex.j.records if r["kind"] == "drop"] == ["superseded"]


def test_a_backlogged_or_far_future_approval_and_a_skewed_lease_are_bounded_by_the_executors_clock():
    clock = W.Clock()
    ex, device, auth = core(clock)
    ex.tick([lease(auth, 1, clock.t + 60.0)])                     # a lease from a clock a minute ahead
    assert ex.lease_until <= clock.t + P.LEASE_S + P.SKEW_S
    late = approve(auth, 1, clock.t - 0.02, approval="late")      # delivered after its window
    far = dict(approve(auth, 1, clock.t, approval="far"), expires=clock.t + 5.0)
    ex.tick([late, far])
    assert [r["reason"] for r in ex.j.records if r["kind"] == "refuse"] == ["expired", "expiry_too_late"]
    assert all(r["op"] != "down" for r in device.log)


def test_a_second_press_inside_the_release_gap_is_dropped_at_its_final_check():
    clock = W.Clock()
    auth = P.Authorization.from_dict(dict(W.World().auth.to_dict(), budget=2, hits=[1, 2],
                                          branches=["standing", "protected"]))
    device = SimDevice(clock)
    ex = ExecutorCore(auth, device.port("executor"), P.MemoryJournal("executor", clock), clock,
                      stop_requested=lambda: False, supervisor_alive=lambda: True)
    ex.tick([lease(auth, 1, clock.t + 0.025), approve(auth, 1, clock.t, hold=0.010)])
    for i in range(2, 13):
        clock.t += 0.001
        ex.tick([lease(auth, i, clock.t + 0.025)])
    released = ex.last_up
    second = dict(approve(auth, 12, clock.t, approval="second"), hit=2, branch="protected", key=[1, 1120830, 7, 3004, 2])
    ex.tick([second])
    assert clock.t < released + auth.release_gap_s
    assert [r["reason"] for r in ex.j.records if r["kind"] == "drop"] == ["final_check:release_gap"]
    assert [r["op"] for r in device.log if r["op"] in ("down", "up")] == ["down", "up"]


def test_an_authorization_that_runs_out_ends_the_session():
    """No press starts without room to finish before the authorization ends (see test_a2_1_review); when it ends,
    the session ends."""
    w = W.World(valid_s=0.2)
    w.driver.approve_at(AT, hold=HOLD)
    result = a2_1.verify(w.run(0.4))
    assert result["verdict"] == "pass", result["violations"]
    assert next(r for r in w.journals["executor"] if r["kind"] == "up")["why"] == "timer"
    assert w.supervisor.end_reason in ("authorization_expired", "executor_stopped:authorization_expired")


@pytest.mark.parametrize("hb, received, why", [
    (dict(seq=1, sample=1, t_read_start=1.0, t_read_end=1.001, t_decide=1.002, ok=True, advanced=True), 1.003, ""),
    (dict(seq=1, sample=1, t_read_start=1.0, t_read_end=1.001, t_decide=1.002, ok=True, advanced=True), 1.06, "stale"),
    (dict(seq=1, sample=1, t_read_start=1.0, t_read_end=0.999, t_decide=1.002, ok=True, advanced=True), 1.003,
     "clock"),
    (dict(seq=1, sample=1, t_read_start=1.0, t_read_end=1.001, t_decide=1.01, ok=True, advanced=True), 1.003,
     "clock"),
    (dict(seq=0, sample=1, t_read_start=1.0, t_read_end=1.001, t_decide=1.002, ok=True, advanced=True), 1.003,
     "old_seq"),
    (dict(seq=1, sample=0, t_read_start=1.0, t_read_end=1.001, t_decide=1.002, ok=True, advanced=True), 1.003,
     "old_sample"),
    (dict(seq=1, sample=1, t_read_start=float("nan"), t_read_end=1.001, t_decide=1.002, ok=True, advanced=True),
     1.003, "malformed"),
])
def test_heartbeat_validity_including_clock_order_and_age(hb, received, why):
    last = dict(seq=0, sample=0, t_read_start=0.5, t_decide=0.5)
    assert P.heartbeat_problem(hb, received, last) == why


def test_a_backlog_of_old_heartbeats_renews_nothing():
    w = W.World()
    w.run(0.05)
    before = w.supervisor.lease_until
    for seq in range(1, 4):                                            # replayed and late
        w.supervisor.on_message("agent", P.message("heartbeat", session=w.auth.session, seq=seq, sample=seq,
                                                   slot=seq, t_read_start=W.T0, t_read_end=W.T0, t_decide=W.T0,
                                                   ok=True, advanced=True))
    assert w.supervisor.lease_until == before


@pytest.mark.parametrize("field, value", [("stage", "game"), ("backend", "keyboard"), ("budget", 3),
                                          ("hold_cap_s", 0.2), ("witness", "none"), ("hits", (3,)),
                                          ("branches", ("hold",))])
def test_authorization_is_simulation_only_and_bounded(field, value):
    good = W.World().auth.to_dict()
    with pytest.raises(ValueError):
        P.Authorization.from_dict(dict(good, **{field: value}))


def test_a_cut_last_line_counts_as_a_held_key(tmp_path):
    path = tmp_path / "executor.jsonl"
    path.write_text(json.dumps({"kind": "release", "status": "confirmed", "t": 1, "who": "executor", "seq": 0})
                    + "\n" + '{"kind": "inte', encoding="utf-8")
    records, torn = P.read_journal(path)
    assert torn and P.hold_state(records, torn)["needs_release"]


def test_supervisor_and_guardian_cannot_press():
    for module in (supervisor, guardian, P):
        assert ".down(" not in inspect.getsource(module)
    device = SimDevice(lambda: 0.0)
    for role in ("supervisor", "guardian"):
        with pytest.raises(PermissionError):
            device.call(role, "down")


def test_a2_1_has_no_real_input_option(tmp_path):
    with pytest.raises(SystemExit):
        a2_1.main(["sim", "--out", str(tmp_path / "o"), "--state", str(tmp_path / "s"), "--send"])
    assert not (tmp_path / "o").exists()


def test_new_modules_are_inside_the_no_send_scan():
    scanned = {p.name for p in Path(a2_1.__file__).parent.glob("*.py")}
    assert {"protocol.py", "executor.py", "supervisor.py", "guardian.py", "simdevice.py", "winproc.py",
            "a2_1.py"} <= scanned


# --------------------------------------------------------------------------------------------- the check


def passing_bundle():
    w = one_press()
    w.driver.bye_at = W.T0 + 0.3
    return w.run()


@pytest.mark.parametrize("plant, code", [
    (lambda b: b["device"].append(dict(b["device"][-1], seq=999, role="supervisor", op="down", t=b["device"][-1]["t"]
                                       + 1, key_down=True)), "down_by_supervisor"),
    (lambda b: next(r for r in b["device"] if r["op"] == "down")["check"].update(failed=["foreground"]),
     "call_without_check"),
    (lambda b: b["supervisor"].append(dict(next(r for r in b["supervisor"] if r["kind"] == "forward"), approval="z",
                                           key=[1, 1, 1, 3004, 1], t=1e9, seq=10 ** 6)), "forward_after_stop"),
    (lambda b: [r.update(key_down=True) for r in b["device"] if r["op"] in ("up", "query", "fault")],
     "stuck_without_alarm"),
    (lambda b: b["device"][-1].update(key_down=True), "stuck_without_alarm"),
])
def test_the_check_finds_planted_violations(plant, code):
    bundle = passing_bundle()
    assert a2_1.verify(bundle)["verdict"] == "pass"
    plant(bundle)
    assert code in codes(a2_1.verify(bundle))


# ------------------------------------------------------------------------------------------- fault matrix


def schedule(w, kind, point, rng):
    """One fault at one moment of the only press. Moments are drawn inside each point's window."""
    def fire():
        if kind == "stop_file":
            w.stop_at = w.clock.t
            w.note("stop_file")
        elif kind == "agent_stop":
            w.driver.stop_at = w.clock.t
        elif kind == "agent_eof":
            w.driver.dead_at = w.clock.t
        elif kind == "agent_silent":
            w.driver.silent_at = w.clock.t
            w.note("agent_silent")
        elif kind == "agent_blocked":
            w.driver.blocked_at = w.clock.t
            w.note("agent_blocked")
        elif kind.startswith("kill_"):
            w.kill(kind[5:])
        elif kind.startswith("fg_"):
            w.set_fg(kind[3:])
        elif kind == "hang_executor":
            w.procs["executor"].state = "hung"
            w.note("executor_hang")
    if point == "pending":     # after the executor accepted the approval, before its press (planned 3 ms after)
        offset = rng.uniform(0, 0.0015)
        accepted = lambda: next((r for r in w.journals["executor"] if r["kind"] == "accept"), None)  # noqa: E731
        w.when(lambda: accepted() is not None and w.clock.t >= accepted()["t"] + offset, fire)
    else:
        lo, hi = dict(pressed=(0, 0.002), mid_hold=(0.005, HOLD - 0.005),
                      release_edge=(HOLD - 0.002, HOLD - 0.00025))[point]     # just before the timed release
        after_down(w, rng.uniform(lo, hi), fire)


EXTERNAL = ("stop_file", "agent_stop", "agent_eof", "agent_silent", "agent_blocked", "kill_executor",
            "kill_supervisor", "kill_guardian", "hang_executor", "fg_other", "fg_elevated", "fg_secure", "fg_none")
INTERNAL = [(p, a) for p in ("before_final_check", "after_final_check", "after_down", "before_up", "after_up")
            for a in ("crash", "hang")]


def landed(w, kind, point):
    """Where an injected fault actually fell, by the same predicate the Windows soak uses (a2_1.landed): the accepted
    approval not yet pressed or dropped at the fault, or the press held at its cell's distance from the down."""
    return a2_1.landed(w.bundle(), kind, point) if w.approvals_sent else "miss"


@pytest.mark.parametrize("point", a2_1.POINTS)
@pytest.mark.parametrize("kind", EXTERNAL)
def test_fault_matrix_external(kind, point):
    import random
    rng = random.Random(f"{kind}-{point}")
    where = []
    for i in range(RUNS):
        w = one_press(seed=i, witness=rng.choice(P.WITNESS_MODES), hold_silent_s=HOLD_SILENT)
        schedule(w, kind, point, rng)
        w.driver.bye_at = W.T0 + 0.35
        result = a2_1.verify(w.run(0.5))
        assert result["verdict"] == "pass", (i, result["violations"], result["gaps"], result["counts"])
        assert result["counts"]["presses"] <= 1
        where.append(landed(w, kind, point))
    assert where.count("hit") == RUNS, where      # every fault fell where the cell says


@pytest.mark.parametrize("spot, action", INTERNAL + [("after_final_check", "stall"), ("before_up", "stall")])
def test_fault_matrix_executor_steps(spot, action):
    import random
    rng = random.Random(f"{spot}-{action}")
    for i in range(RUNS):
        fault = dict(point=spot, action=action, ms=rng.uniform(1, 60))
        w = one_press(seed=i, executor_fault=fault, term_delay=rng.choice([0.0005, 0.004, 0.015]),
                      hold_silent_s=HOLD_SILENT)
        w.driver.bye_at = W.T0 + 0.35
        result = a2_1.verify(w.run(0.5))
        assert result["verdict"] == "pass", (i, fault, result["violations"], result["gaps"], result["counts"])
        assert any(f["kind"] == "executor_" + action for f in w.faults), (i, "step never reached")


def test_fault_matrix_slow_termination_during_a_press():
    import random
    rng = random.Random("syscall")
    for i in range(RUNS):
        w = one_press(seed=i, syscall=dict(ms=rng.uniform(5, 60)), term_delay=rng.uniform(0.0005, 0.04),
                      hold_silent_s=HOLD_SILENT)
        w.driver.bye_at = W.T0 + 0.35
        result = a2_1.verify(w.run(0.6))
        assert result["verdict"] == "pass", (i, result["violations"], result["gaps"])
        assert any(f["kind"] == "executor_syscall" for f in w.faults)
        assert not w.device.key_down or result["counts"]["markers"]
