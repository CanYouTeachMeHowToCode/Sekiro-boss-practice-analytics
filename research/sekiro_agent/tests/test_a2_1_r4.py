"""R4 regressions from the independent d69d0d8 review. Only simulated devices and fresh state directories."""
import json
import os
import time

import pytest

import a2_1_world as W
from test_a2_1 import codes, downs, one_press, passing_bundle
from research.sekiro_agent import a2_1 as A, protocol as P
from research.sekiro_agent.guardian import GuardianCore
from research.sekiro_agent.simdevice import SimDevice


def records(bundle, role, kind):
    return [r for r in bundle[role] if r.get("kind") == kind]


def at(w, ms, action):
    w.at(W.T0 + ms / 1000, action)


def delivered(w):
    return [r for r in downs(w) if r["delivered"]]


def twice(**kw):
    w = one_press(budget=2, **kw)
    w.driver.approve_at(W.T0 + .180, play=8)
    return w


def hung(point="after_down", **kw):
    return one_press(executor_fault=dict(point=point, action="hang"), **kw)


def newer_sample(w, advance=False):
    t, d = w.clock.t, w.driver
    d.seq += 1
    d.sample += 1
    d.send("heartbeat", seq=d.seq, sample=d.sample, slot=d.sample, ok=True, advanced=advance, blocked=[],
           t_read_start=t - .0004, t_read_end=t - .0002, t_decide=t - .0001)


@pytest.mark.parametrize("state", ["other", "none", "elevated", "secure"])
def test_focus_lost_while_call_is_in_flight_refuses_delivery(state):
    w = one_press(syscall=dict(ms=4))
    at(w, 56, lambda: w.set_fg(state))
    result = A.verify(w.run(.4))
    assert downs(w) and not delivered(w)
    assert not w.device.key_down and not w.device.game_down
    assert result["verdict"] == "pass", result


def test_the_auditor_rejects_an_off_target_delivery_even_with_an_alarm():
    w = one_press(syscall=dict(ms=4), gate=False)
    at(w, 56, lambda: w.set_fg("other"))
    result = A.verify(w.run(.4))
    assert delivered(w)[0]["fg"] == "other"
    assert result["verdict"] == "fail"


def test_manual_witness_can_confirm_an_up_but_observed_focus_loss_revokes():
    w = twice(witness="manual")

    def leave():
        w.after_up = None
        w.set_fg("other")
    w.after_up = leave
    at(w, 105.25, lambda: w.set_fg("target"))
    b = w.run(.4)
    assert len(delivered(w)) == 1
    assert records(b, "executor", "stop")[0]["t"] < W.T0 + .106
    assert A.verify(b)["verdict"] == "pass"


@pytest.mark.parametrize("error", [True, False])
def test_even_a_single_final_stop_observation_latches(error):
    w = twice()

    def stop():
        if w.executor.step == "check" and w.clock.t < W.T0 + .06:
            if error:
                raise PermissionError("unreadable")
            return True
        return False
    w.executor.stop_requested = stop
    b = w.run(.4)
    assert not delivered(w)
    assert records(b, "executor", "stop")[0]["reason"] == "stop_file"


@pytest.mark.parametrize("error", [EOFError, OSError, ValueError])
def test_refresh_failure_is_a_stop_even_with_a_live_supervisor(error):
    w = twice()

    def interrupted():
        raise error("injected")
    w.executor.receive = interrupted
    w.run(.4)
    assert not delivered(w) and w.executor.stopped


@pytest.mark.parametrize("point", ["before_final_check", "after_final_check"])
@pytest.mark.parametrize("delay", [0, .004])
def test_a_fresh_sample_wins_over_the_prepared_press_even_with_a_delayed_lease(point, delay):
    w = one_press(executor_fault=dict(point=point, action="stall", ms=3))

    def update():
        w.extra["supervisor", "executor"] = delay
        newer_sample(w)
    at(w, 55.25, update)
    b = w.run(.4)
    assert any(x["sample"] == 8 and not x["why"] for x in records(b, "supervisor", "hb"))
    assert not delivered(w)
    assert A.verify(b)["verdict"] == "pass"


@pytest.mark.parametrize("signal", ["stop", "cancel", "eof"])
@pytest.mark.parametrize("gated", [True, False])
def test_origin_signal_precedes_the_supervisors_knowledge(signal, gated):
    w = one_press(gate=gated)
    w.extra["agent", "supervisor"] = 0

    def fire():
        w.extra["agent", "supervisor"] = .003
        if signal == "eof":
            w.kill("agent", note="agent_eof")
        else:
            w.driver.send(signal, scope="all", reason="test")
    at(w, 54.5, fire)
    b = w.run(.4)
    assert bool(delivered(w)) != gated
    assert A.verify(b)["verdict"] == ("pass" if gated else "fail")


class Dead:
    def alive(self):
        return False

    def terminate(self):
        pass


def test_guardian_releases_before_the_first_store_wait(tmp_path):
    # Test ordering as well as the real clock. Leave the mutex held throughout cleanup.
    clock = time.perf_counter
    dev = SimDevice(clock)
    dev.session = "sim01"   # also exercise the old implementation without a new constructor argument
    store = P.StateStore(tmp_path)
    first_write = []
    lockout = store.lockout

    def trace(*a, **kw):
        first_write.append(dev.key_down)
        return lockout(*a, **kw)
    store.lockout = trace
    log = P.MemoryJournal("guardian", clock)
    history = [dict(t=clock(), who="executor", seq=0, kind="intent", approval="a1")]
    g = GuardianCore(W.World().auth, dev.port("guardian"), log, clock, store, supervisor=Dead(),
                     executor=Dead(), read_records=lambda: (history, False))
    with P.StateStore(tmp_path)._mutex(.1):
        start = clock()
        dev.port("executor").down(tag="a1", deadline=start + .1, gen=0, t_call=start)
        assert dev.key_down
        t0 = clock()
        g.tick()
        u = next(r for r in dev.log if r["op"] == "up" and r["received"])
        assert u["t"] - t0 < P.STOP_BOUND_S
        assert not any(first_write)
    for _ in range(5):
        g.tick()
    assert any(x["reason"] == "supervisor_died" for x in store.entries())


@pytest.mark.parametrize("failure", ["missing_accept", "torn", "missing_seq", "foreign_seq", "read_error"])
def test_unknown_fence_or_deadline_cannot_finish_before_a_queued_press(failure):
    w = one_press(syscall=dict(ms=4))
    c = w.supervisor.cleaner
    read = c.read_records

    def faulty_read():
        if failure == "read_error":
            raise OSError("lost tail")
        return [r for r in read()[0] if r["kind"] != "accept"], failure == "torn"
    c.read_records = faulty_read
    c.device.fence = lambda: {"missing_seq": {"fenced": True}, "foreign_seq": {"fenced": True, "seq": 0}}.get(
        failure, False)
    at(w, 56, lambda: w.kill("executor"))
    b = w.run(.4)
    assert not w.device.key_down and not w.device.game_down
    assert "fence_failed" in [e["reason"] for e in b["lockout"]]
    assert not records(b, "supervisor", "end")[-1]["clean"]
    final = [r for r in records(b, "supervisor", "cleanup_release") if not r["provisional"]]
    assert final and final[-1]["t_call"] > W.T0 + .059933


def test_a_bare_revocation_number_is_not_an_acknowledgement():
    w = one_press(syscall=dict(ms=4))
    w.supervisor.device.revoke = lambda gen: dict(revoked=gen)
    at(w, 56, lambda: w.driver.send("stop", reason="test"))
    b = w.run(.4)
    assert not delivered(w)
    assert records(b, "supervisor", "kill")[0]["reason"] == "device_revoke_failed"


@pytest.mark.parametrize("stale", [None, {}, {"last": {}}, {"down": False, "last": {
    "op": "up", "role": "executor", "tag": "a1", "attempt": "old", "seq": 0}}])
def test_takeover_requires_a_receipt_for_this_press(stale):
    w = hung("before_up", term_delay=.015)
    real = w.supervisor.device.target
    w.supervisor.device.target = lambda: stale if not w.device.fenced else real()
    b = w.run(.4)
    assert not records(b, "supervisor", "release_seen")
    p = A.verify(b)["presses"][0]
    assert p["t_neutral"] <= p["local_due"]


@pytest.mark.parametrize("fake", [10, 59, 420])
def test_a_bad_pressed_time_cannot_move_the_takeover(fake):
    w = hung("before_up", syscall=dict(ms=4), term_delay=.015)
    w.run(.05925)
    ack, = [m for _, _, _, _, m in w.queue if m.get("outcome") == "pressed"]
    ack["t_call"] = W.T0 + fake / 1000
    b = w.run(.4)
    up = next(x for x in b["device"] if x["op"] == "up")
    assert W.T0 + .105 <= up["t"] <= W.T0 + .105 + P.SLOT_S


def test_late_recovery_before_kill_does_not_erase_the_silence():
    w = one_press()
    at(w, 56, lambda: w.pause("executor", W.T0 + .103))
    # Force a real overrun even with R5's second timer. Keep the original audit assertions.
    at(w, 60, lambda: w.pause("guardian", W.T0 + .105))
    at(w, 60, lambda: w.pause("supervisor", W.T0 + .104))
    result = A.verify(w.run(.4))
    assert "release_bound" in codes(result)
    assert any(b["release_ms"] == 48 for b in result["bounds"])


def inject(w, ms, seq, kind="status", session=None, **data):
    at(w, ms, lambda: w.send("executor", "supervisor", P.message(
        kind, session=session or w.auth.session, seq=seq, t=w.clock.t, **data)))


def test_triggering_message_is_not_its_own_liveness_baseline():
    w = hung()
    # Force a real overrun even with R5's second timer. Keep the original audit assertions.
    at(w, 60, lambda: w.pause("guardian", W.T0 + .105))
    at(w, 60, lambda: w.pause("supervisor", W.T0 + .104))
    inject(w, 100, 900, state="holding", gen=0)
    result = A.verify(w.run(.4))
    assert "release_bound" in codes(result)
    assert any(b["release_ms"] == 51 for b in result["bounds"])


@pytest.mark.parametrize("gen", [999, -1, 0])
def test_an_impossible_idle_cannot_renew_a_hung_executor(gen):
    w = hung()
    for j, ms in enumerate((65, 79, 93)):
        inject(w, ms, 900 + j, state="idle", gen=gen)
    b = w.run(.4)
    assert records(b, "supervisor", "kill")[0]["last_seen"] < W.T0 + .060
    assert A.verify(b)["verdict"] == "pass"


@pytest.mark.parametrize("bad", [dict(session="old", state="idle", gen=0), dict(state="idle"),
                                 dict(kind="receipt", approval="a1", outcome="pressed")])
def test_invalid_messages_are_ignored_without_a_false_audit_failure(bad):
    w = hung()
    inject(w, 65, 900, **bad)
    result = A.verify(w.run(.4))
    assert result["verdict"] == "pass", result
    assert result["bounds"][0]["release_ms"] == 16.75


@pytest.mark.parametrize("also_copy_receiver", [False, True])
def test_one_up_can_confirm_only_one_release(tmp_path, also_copy_receiver):
    b = twice().run(.4)
    first, second = records(b, "executor", "release")
    second["attempt"] = first["attempt"]
    if also_copy_receiver:
        second["receiver"] = first["receiver"]
    A.save(tmp_path / "run", b)
    result = A.verify(A.load(tmp_path / "run"))
    assert result["verdict"] == "fail" and result["presses"][1]["t_confirmed"] is None


def test_final_cannot_adopt_the_provisional_receipt():
    w = hung(term_delay=.025, witness="manual")
    at(w, 82, lambda: w.set_fg("elevated"))
    b = w.run(.4)
    first, second = records(b, "supervisor", "cleanup_release")
    assert first["status"] == "confirmed" and second["status"] == "unconfirmed"
    for field in ("status", "attempt", "receiver", "ok", "verdict"):
        second[field] = first[field]
    assert A.verify(b)["verdict"] == "fail"


@pytest.mark.parametrize("strip", ["start_only", "exit_and_down", "receiver", "miss", "xmsg"])
def test_minimum_evidence(strip):
    b = passing_bundle()
    if strip == "start_only":
        b.update(supervisor=records(b, "supervisor", "start"), executor=[], device=[], guardian=[], agent=[], faults=[])
    elif strip == "exit_and_down":
        b["executor"] = [r for r in b["executor"] if r["kind"] not in ("exit", "down")]
    elif strip == "receiver":
        del records(b, "executor", "release")[0]["receiver"]
    elif strip == "miss":
        b["meta"].update(landed="miss", missed=False)
    else:
        b["supervisor"] = [r for r in b["supervisor"] if r["kind"] != "xmsg"]
    assert A.verify(b)["verdict"] != "pass"


def test_unknown_store_cannot_count_as_a_confirmed_alarm():
    w = one_press()
    at(w, 60, lambda: w.set_fg("elevated"))
    b = w.run(.4)
    b["lockout"] = None
    result = A.verify(b)
    assert result["verdict"] == "incomplete"
    assert result["presses"][0]["alarm"] is None and "alarmed" not in result["counts"]["outcomes"]


def test_repeated_begin_cannot_erase_a_completed_stop():
    w = one_press()
    for t, kind in [(54, "stop_file_begin"), (56, "stop_file"), (108, "stop_file_begin")]:
        at(w, t, lambda kind=kind: w.device.call("harness", "fault", kind=kind, id="dup"))
    result = A.verify(w.run(.4))
    assert "release_bound" in codes(result)
    assert result["gaps"]


def test_a_start_alone_does_not_prove_a_completed_stop():
    w = one_press()
    at(w, 54, lambda: w.note("stop_file_begin"))
    result = A.verify(w.run(.4))
    assert result["verdict"] == "incomplete"
    assert "call_after_stop_file" not in codes(result)


@pytest.mark.parametrize("name,bad", [
    ("LOCK", {}), ("LOCK", dict(session="sim01", pid=None)), ("LOCK", dict(session="sim01", pid=0)),
    ("ACTIVE.json", []), ("ACTIVE.json", {"session": "x", "pid": os.getpid()}),
    ("ACTIVE.json", dict(session="sim01", procs={"guardian": {}})),
    ("ACTIVE.json", dict(session="sim01", procs={"guardian": {"pid": os.getpid(), "created": "bad"}})),
])
def test_bad_process_state_is_not_permission_to_recover(tmp_path, name, bad):
    store = P.StateStore(tmp_path)
    path = tmp_path / name
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        store.recover("simulation only")
    assert path.exists()


def test_clean_release_cannot_erase_a_live_registered_process(tmp_path):
    s, auth = P.StateStore(tmp_path), W.World().auth
    assert s.acquire(auth) == ""
    s.register(auth.session, "guardian", os.getpid())
    with pytest.raises(ValueError):
        s.release(auth.session, True)
    assert s.blocked()


@pytest.mark.parametrize("actual,wanted", [("after_down", "before_up"), ("before_up", "after_down")])
def test_wrong_internal_step_is_a_miss(actual, wanted):
    b = hung(actual).run(.4)
    assert A.landed(b, "executor_hang", actual) == "hit"
    assert A.landed(b, "executor_hang", wanted) == "miss"


def test_zero_distance_is_not_in_the_open_pressed_window():
    w = one_press()
    w.run(.05525)
    w.clock.t = delivered(w)[0]["t"]
    w.note("agent_silent")
    assert A.landed(w.bundle(), "agent_silent", "pressed") == "miss"


def test_wrong_foreground_is_a_miss():
    w = one_press()
    at(w, 56, lambda: w.set_fg("other"))
    b = w.run(.4)
    assert A.landed(b, "fg_other", "pressed") == "hit"
    assert A.landed(b, "fg_elevated", "pressed") == "miss"


def test_check_recomputes_requested_cell_instead_of_trusting_meta():
    w = one_press()
    at(w, 56, lambda: w.set_fg("other"))
    b = w.run(.4)
    b["meta"].update(expect=["fg_other", "mid_hold"], missed=False, landed="hit")
    assert A.verify(b)["verdict"] == "incomplete"


def test_partial_start_tracks_and_closes_the_first_handle(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from research.sekiro_agent import winproc
    import multiprocessing.connection as connection

    for method in ("new_address", "pid", "feed"):
        monkeypatch.setattr(winproc, method, Mock(return_value="sim"))
    monkeypatch.setattr(winproc, "timer_resolution", lambda: False)
    monkeypatch.setattr(winproc, "spawn", Mock(return_value=SimpleNamespace(poll=lambda: 0)))
    monkeypatch.setattr(winproc, "open_process", Mock(side_effect=[12345, OSError("second handle")]))
    closed = []
    monkeypatch.setattr(winproc, "close", closed.append)
    monkeypatch.setattr("research.sekiro_agent.simdevice.DeviceServer", Mock(return_value=Mock(address="sim")))
    monkeypatch.setattr(connection, "Client", Mock())
    monkeypatch.setattr(A.Rig, "_read", lambda self: None)
    monkeypatch.setattr(A.Rig, "got", lambda self, kind: dict(executor_pid=1, guardian_pid=2))
    with pytest.raises(OSError, match="second handle"):
        A.Rig(tmp_path / "test", tmp_path / "state")
    assert closed == [12345]


def test_service_close_spends_one_budget_across_threads(monkeypatch):
    from research.sekiro_agent import simdevice
    from unittest.mock import Mock
    server = object.__new__(simdevice.DeviceServer)
    server.acceptor = Mock()
    server.acceptor.is_alive.return_value = False
    server.listener = Mock()
    server.threads = [Mock() for _ in range(5)]
    now = [0.]

    def spend(timeout):
        now[0] += timeout
    for worker in server.threads:
        worker.join.side_effect = spend
        worker.is_alive.return_value = True
    monkeypatch.setattr(simdevice, "time", Mock(perf_counter=lambda: now[0]))
    assert server.close(.05) == 5
    assert now[0] <= .050001


def test_damaged_target_cannot_crash_a_release():
    w = one_press()
    at(w, 70, lambda: setattr(w.port, "target", lambda: {"last": []}))
    b = w.run(.4)
    assert records(b, "executor", "release")[0]["status"] == "unconfirmed"
    assert not w.device.key_down


def test_device_neutrality_and_later_cleanup_confirmation_have_distinct_sources():
    b = hung("after_up").run(.4)
    edge = next(r for r in b["device"] if r["op"] == "up" and r["received"])
    confirmation = records(b, "supervisor", "cleanup_release")[0]
    assert edge["role"] == "executor" and confirmation["attempt"] != edge["attempt"]
    assert confirmation["t"] > edge["t"]
    p = A.verify(b)["presses"][0]
    assert (p["t_neutral"], p["t_confirmed"]) == (edge["t"], confirmation["t"])


def test_missing_attempt_evidence_does_not_borrow_a_later_press():
    b = twice().run(.4)
    records(b, "executor", "release")[0]["status"] = "unconfirmed"
    assert A.verify(b)["presses"][0]["t_confirmed"] is None


def test_failing_to_observe_the_first_up_stops_before_retry():
    w = twice()
    observed = []

    def lose():
        if not observed:
            w.device.call("harness", "set_foreground", state="elevated")
        observed.append(w.executor.stopped)
    w.before_up = lose
    w.after_up = lambda: w.device.call("harness", "set_foreground", state="target")
    w.run(.4)
    assert len(observed) == 2 and observed[1]
    assert not w.device.key_down and len(delivered(w)) == 1


def test_only_a_latched_stop_may_survive_a_broken_message_batch():
    w = one_press()

    def stream():
        yield P.message("lease", session=w.auth.session, sample=8, gen=0, until=W.T0 + .07)
        raise EOFError()
    w.executor.receive = stream
    w.run(.4)
    assert w.executor.stopped and w.executor.stopped != "session_end" and not delivered(w)


@pytest.mark.parametrize("kind", ["status", "receipt"])
def test_plausible_but_unsent_progress_cannot_hide_a_hang(kind):
    w = hung("before_up") if kind == "receipt" else hung("after_down")
    if kind == "receipt":
        inject(w, 108, 999, "receipt", outcome="released", approval="a1", status="confirmed")
    else:
        for i, ms in enumerate((65, 79, 93)):
            inject(w, ms, 900 + i, state="pending", gen=0)
    b = w.run(.4)
    assert all(r["why"] for r in records(b, "supervisor", "xmsg") if (r["mseq"] or 0) >= 900)
    p = A.verify(b)["presses"][0]
    assert p["t_neutral"] <= p["local_due"]
    assert p["t_neutral"] - W.T0 <= (.110 if kind == "receipt" else .071)


@pytest.mark.parametrize("who", ["guardian", "supervisor"])
def test_cleanup_cannot_infer_idle_from_a_lost_intent(who):
    w = one_press()
    getattr(w, who).cleaner.read_records = lambda: ([], False)
    at(w, 60, lambda: w.kill("supervisor" if who == "guardian" else "executor"))
    w.run(.4)
    assert not w.device.key_down and not w.device.game_down


def test_journal_read_error_in_poll_forces_a_safe_stop():
    w = one_press()

    def broken():
        raise OSError("journal unavailable")
    at(w, 60, lambda: setattr(w.supervisor, "read_executor", broken))
    b = w.run(.4)
    assert not w.device.key_down and not w.device.game_down
    assert records(b, "supervisor", "kill") and b["lockout"]


@pytest.mark.parametrize("event", ["device_revoke", "fence"])
def test_auditor_requires_real_device_operations_for_successful_gates(event):
    b = hung().run(.4) if event == "fence" else passing_bundle()
    r, = records(b, "supervisor", event)
    assert r.get("ok", r.get("fenced"))
    r["device_seq"] = 0
    assert A.verify(b)["verdict"] == "fail"


def test_bound_failure_is_never_a_verified_safe_release():
    w = one_press()
    at(w, 56, lambda: w.pause("executor", W.T0 + .103))
    # Force a real overrun even with R5's second timer. Keep the original audit assertions.
    at(w, 60, lambda: w.pause("guardian", W.T0 + .105))
    at(w, 60, lambda: w.pause("supervisor", W.T0 + .104))
    result = A.verify(w.run(.4))
    assert "release_bound" in codes(result)
    assert result["counts"]["release_verified"] == 0


def test_a_lost_receiver_confirmation_is_incomplete_even_after_reindexing():
    b = passing_bundle()
    b["executor"] = [r for r in b["executor"] if r["kind"] != "release"]
    for i, r in enumerate(b["executor"]):
        r["seq"] = i
    assert A.verify(b)["verdict"] != "pass"


def test_a_sealed_normal_cell_without_a_press_is_incomplete():
    w = W.World()
    w.driver.bye_at = W.T0 + .3
    b = w.run(.4)
    assert A.verify(b)["verdict"] == "pass"
    b["meta"].update(expect=["normal", None], landed="hit", process_run=True)
    result = A.verify(b)
    assert result["verdict"] == "incomplete" and set(result["gaps"]) == {
        "normal_press_missing", "role_identity_unverified"}


def test_a_missing_evidence_field_does_not_break_the_offline_check():
    b = passing_bundle()
    del next(r for r in b["device"] if r["op"] == "down")["check"]["t_check"]
    assert A.verify(b)["verdict"] == "incomplete"


def test_gate_rejects_a_relabelled_stale_press_at_the_receiver():
    w = one_press(syscall=dict(ms=4))
    at(w, 56, lambda: newer_sample(w, advance=True))
    at(w, 57, lambda: w.port.inflight[0]["check"].update(lease_sample=8))
    w.run(.4)
    assert not delivered(w)


def test_an_accepted_sample_cannot_be_delivered_twice_by_the_simulator():
    w = one_press()
    w.run(.05525)
    d, = delivered(w)
    duplicate = {k: d[k] for k in ("tag", "deadline", "gen", "t_call", "check")}
    assert w.device.port("executor").down(**duplicate) == 0
    b = w.run(.4)
    assert len(delivered(w)) == 1 and not w.device.key_down
    assert A.verify(b)["verdict"] != "pass"  # an extra call without an executor-side invocation


def test_unknown_handle_result_is_never_evidence_of_death(monkeypatch):
    from types import SimpleNamespace
    from research.sekiro_agent import winproc
    monkeypatch.setattr(winproc, "_winapi", SimpleNamespace(WaitForSingleObject=lambda *_: 0xffffffff), raising=False)
    assert winproc.alive(42) is True


def test_damaged_active_membership_cannot_end_clean(tmp_path):
    s, auth = P.StateStore(tmp_path), W.World().auth
    assert s.acquire(auth) == ""
    active = tmp_path / s.ACTIVE
    value = json.loads(active.read_text(encoding="utf-8"))
    del value["procs"]["supervisor"]
    active.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError):
        s.release(auth.session, True)
    assert s.blocked()


def test_guardian_can_resume_when_its_journal_reader_raises():
    w = one_press()

    def lost():
        raise OSError("journal unavailable")
    at(w, 58, lambda: setattr(w.guardian, "read_records", lost))
    at(w, 60, lambda: w.kill("supervisor"))
    b = w.run(.4)
    assert not w.device.key_down and not w.device.game_down
    assert records(b, "guardian", "acted")


def test_gate_and_receipt_round_trip_through_simulator_service(monkeypatch):
    # Pair one-way pipes. Exercise the actual client codec, service loop and role tokens
    # without starting Windows jobs or opening a listener on the test machine.
    from multiprocessing import Pipe
    from threading import Thread
    from types import SimpleNamespace
    from research.sekiro_agent import simdevice

    dev = SimDevice()
    dev.session = "sim01"
    server = object.__new__(simdevice.DeviceServer)
    server.device, server.tokens = dev, {"supervisor": "s", "executor": "e"}
    workers = []

    def client(*args, **kwargs):
        request, send = Pipe(duplex=False)
        receive, reply = Pipe(duplex=False)

        def end(rx, tx):
            def close():
                rx.close()
                tx.close()
            return SimpleNamespace(send_bytes=tx.send_bytes, recv_bytes=rx.recv_bytes, close=close)
        thread = Thread(target=server._serve, args=(end(request, reply),), daemon=True)
        workers.append(thread)
        thread.start()
        return end(receive, send)

    monkeypatch.setattr(simdevice, "Client", client)
    ex = simdevice.DeviceClient("test", b"", "executor", "e")
    sup = simdevice.DeviceClient("test", b"", "supervisor", "s")
    try:
        ack = sup.revoke(1)
        assert sup.proof(ack["seq"])["gen"] == 1
        ex.fault("executor_stall", id="a", point="after_final_check")
        assert dev.log[-1]["point"] == "after_final_check"
        assert ex.down(tag="a1", deadline=time.perf_counter() + 1, gen=0) == 0
        assert ex.down(tag="a1", deadline=time.perf_counter() + 1, gen=1) == 1
        assert sup.proof(sup.fence()["seq"])["may_hold"]
        assert ex.up("a1", "sim01:a1:executor:1") == 1
        last = sup.target()["last"]
        assert sup.proof(last["seq"])["attempt"] == "sim01:a1:executor:1"
    finally:
        ex.close()
        sup.close()
        for worker in workers:
            worker.join(1)
        dev.close()
        remaining = sum(t.is_alive() for t in workers)
        assert remaining == 0


def test_stop_file_beats_delivery_while_both_workers_are_blocked():
    w = one_press(syscall=dict(ms=4))

    def signal():
        w.stop_at = w.clock.t
        w.note("stop_file")
        w.pause("supervisor", W.T0 + .063)
    at(w, 56, signal)
    b = w.run(.4)
    assert downs(w) and not delivered(w)
    assert A.verify(b)["verdict"] == "pass"


def test_checker_rejects_a_premature_final_release_after_fence_failure():
    w = one_press(syscall=dict(ms=4))
    w.supervisor.cleaner.device.fence = lambda: False
    at(w, 56, lambda: w.kill("executor"))
    b = w.run(.4)
    assert not w.device.key_down
    final = records(b, "supervisor", "cleanup_release")[-1]
    final["t_call"] = W.T0 + .056
    assert "premature_final_release" in codes(A.verify(b))


def test_cli_reports_damaged_seal_as_incomplete(tmp_path, capsys):
    b = passing_bundle()
    path = tmp_path / "test"
    A.save(path, b)
    (path / "executor.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        A.main(["check", "--out", str(path)])
    assert e.value.code == 1
    assert json.loads(capsys.readouterr().out)["verdict"] == "incomplete"
