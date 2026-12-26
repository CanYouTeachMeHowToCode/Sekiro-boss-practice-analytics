"""R5. Only virtual clocks, simulated endpoints, and processes created by the test."""
from types import SimpleNamespace
from unittest.mock import Mock
import threading

import pytest

import a2_1_world as W
from test_a2_1 import codes, downs, one_press
from test_a2_1_r4 import at, hung, newer_sample, records
from research.sekiro_agent import a2_1 as A, protocol as P, winproc


@pytest.mark.parametrize("slots", [2, 3])
@pytest.mark.parametrize("resume", [112, 114, 160, 600])
def test_live_but_unscheduled_supervisor(slots, resume):
    w = hung("before_up", hold_silent_s=slots * P.SLOT_S)
    at(w, 104, lambda: w.pause("supervisor", W.T0 + resume / 1000))
    b = w.run(.75)
    r = A.verify(b)
    p, = r["presses"]
    assert p["local_due"] == pytest.approx(W.T0 + .105 + P.SLOT_S, abs=1e-8)
    assert r["verdict"] == "pass", r["violations"]
    u = A.presses_of(b["device"])[0]["neutral"]
    assert u["role"] == "guardian" and .105 <= u["t"] - W.T0 <= .105 + P.SLOT_S
    assert p["release_verified"]


def test_two_absent_cleaners_remain_a_violation():
    w = hung("before_up")
    for name in ("supervisor", "guardian"):
        at(w, 104, lambda name=name: w.pause(name, W.T0 + .16))
    r = A.verify(w.run(.5))
    assert {"local_deadline", "over_hold_cap", "release_bound"} <= codes(r)


@pytest.mark.parametrize("kind", ["stop", "cancel"])
@pytest.mark.parametrize("gate", [True, False])
def test_deaf_executor_is_a_violation_even_if_refused(kind, gate):
    w = one_press(gate=gate)
    apply = w.executor._apply
    w.executor._apply = lambda m: None if m["type"] in ("revoke", "stop") else apply(m)
    at(w, 52.5, lambda: w.driver.send(kind, reason="test", scope="all"))
    b = w.run(.5)
    d, = downs(w)
    assert any(m["t"] < d["check"]["t_check"] and m["type"] in ("stop", "revoke")
               for m in records(b, "executor", "recv"))
    assert d["delivered"] != gate
    r = A.verify(b)
    assert "call_after_known_revoke" in codes(r), (r["verdict"], r["anomalies"])


@pytest.mark.parametrize("gate", [True, False])
def test_newer_sample_between_check_and_call(gate):
    w = one_press(gate=gate, executor_fault=dict(point="after_final_check", action="stall", ms=3))
    at(w, 55.25, lambda: newer_sample(w))
    b = w.run(.45)
    d, = downs(w)
    assert any(d["check"]["t_check"] < m["t"] <= d["t_call"] and m["sample"] == 8
               for m in records(b, "executor", "recv"))
    r = A.verify(b)
    assert ("call_after_known_revoke" in codes(r)) != gate
    if gate:
        assert r["verdict"] == "pass" and d["reason"] == "superseded"


def terminal_bundle(role, ms, *, effective=True, observed=True, delay=4.4):
    # The device sees EOF first, cleanup beats the harness's handle wait.
    w = one_press()
    fid = []

    def request():
        fid.append(w.note("kill_" + role))
        w.faults.append(dict(kind="terminate_call", id=fid[0], role=role, started=w.clock(), error=None,
                             t=w.clock()))

    def disconnect():
        w.device._record(role, "disconnect")
        w.kill(role, quiet=True)

    at(w, ms, request)
    if effective:
        at(w, ms + 1, disconnect)
    if observed:
        at(w, ms + delay, lambda: w.device.call("harness", "fault", kind="death_observed", id=fid[0]))
    b = w.run(.5)
    b["meta"].update(process_run=True)
    return b


@pytest.mark.parametrize("role", ["executor", "guardian", "supervisor"])
@pytest.mark.parametrize("point, ms", [("pending", 53.5), ("pressed", 56), ("mid_hold", 80), ("release_edge", 97)])
def test_death_observation_can_follow_the_cleanup(role, point, ms):
    b = terminal_bundle(role, ms)
    assert A.landed(b, "kill_" + role, point) == "hit"
    if point != "pending":
        u = A.presses_of(b["device"])[0]["neutral"]
        assert u["role"] in ("supervisor", "guardian") and u["t"] < W.T0 + .105


@pytest.mark.parametrize("effective, observed", [(False, False), (True, False), (False, True)])
def test_request_or_handle_alone_is_not_an_early_cleanup(effective, observed):
    b = terminal_bundle("executor", 80, effective=effective, observed=observed)
    assert A.landed(b, "kill_executor", "mid_hold") == "miss"


def test_direct_interpreter_for_job_and_handles(monkeypatch):
    import subprocess
    from pathlib import Path
    base = str(Path("C:/Python310/python.exe").absolute())
    child = SimpleNamespace(pid=123)
    start = Mock(return_value=child)
    monkeypatch.setattr(winproc, "WINDOWS", True)
    monkeypatch.setattr(winproc, "sys", SimpleNamespace(executable="venv/Scripts/python.exe", _base_executable=base))
    monkeypatch.setattr(subprocess, "STARTUPINFO", Mock(), raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    monkeypatch.setattr(subprocess, "Popen", start)
    winproc.spawn("research.sekiro_agent.executor", {})
    assert Path(start.call_args.args[0][0]) == Path(base)


def test_late_beater_skips_slots_instead_of_catching_up(monkeypatch):
    rig = A.Rig.__new__(A.Rig)
    rig.clock = W.Clock(0)
    rig.stopped = threading.Event()
    rig.meta = {}
    rig.seq = rig.sample = 0
    rig.requests, rig.beating, rig.connected, rig.blocked = [], True, True, False
    sent = []

    def send(kind, **hb):
        sent.append((rig.clock(), hb["slot"]))
        if len(sent) == 1:
            rig.clock.t = 4.75 * P.SLOT_S
        if len(sent) == 3:
            rig.stopped.set()

    rig._send = send
    monkeypatch.setattr(A.time, "sleep", lambda dt: setattr(rig.clock, "t", rig.clock.t + dt))
    rig._beat()
    assert sent[1][0] != sent[2][0], sent
    assert [t / P.SLOT_S for t, _ in sent] == pytest.approx([0, 5, 6])
    assert [slot for _, slot in sent] == [1, 6, 7]


def test_guardian_retries_after_200_ms_without_delaying_release():
    w = one_press()
    original, attempts = w.store.lockout, []

    def busy(*args, **kwargs):
        attempts.append(w.clock())
        if w.clock() < W.T0 + .260:
            raise TimeoutError
        return original(*args, **kwargs)

    w.store.lockout = busy
    at(w, 60, lambda: w.kill("supervisor"))
    b = w.run(1)
    ups = [d for d in b["device"] if d["op"] == "up" and d["received"]]
    assert len(ups) >= 2 and ups[-1]["t"] <= attempts[0] < W.T0 + .093
    assert any(e["reason"] == "supervisor_died" for e in b["lockout"]), attempts
    assert len(attempts) < 20
    assert A.verify(b)["verdict"] == "pass"


@pytest.mark.parametrize("slots", [2, 3])
@pytest.mark.parametrize("action", ["hang", "crash"])
@pytest.mark.parametrize("point", ["after_down", "before_up"])
def test_long_supervisor_gap_in_each_loaded_fault(slots, action, point):
    w = one_press(hold_silent_s=slots * P.SLOT_S, executor_fault=dict(action=action, point=point))
    # Pause after the last pre-press status, or +16 ms as in the long Windows gap.
    at(w, 54 if point == "after_down" else 71, lambda: w.pause("supervisor", W.T0 + .567))
    b = w.run(.75)
    p, = A.presses_of(b["device"])
    assert p["neutral"]["role"] == "guardian"
    assert p["neutral"]["t"] <= p["d"]["t_call"] + .05 + P.SLOT_S
    r = A.verify(b)
    assert r["verdict"] == "pass", (r["violations"], r["gaps"])
    assert any(x["fault"].startswith("executor:") and not x["overdue"] for x in r["bounds"]), r["bounds"]


def test_guardian_cannot_hide_expired_silence_after_both_cleaners_resume():
    w = hung()
    at(w, 60, lambda: w.pause("supervisor", W.T0 + .16))
    at(w, 60, lambda: w.pause("guardian", W.T0 + .108))
    r = A.verify(w.run(.5))
    assert "release_bound" in codes(r)


def test_late_supervisor_and_executor_recovery_with_a_live_guardian():
    w = one_press()
    at(w, 56, lambda: w.pause("executor", W.T0 + .103))
    at(w, 60, lambda: w.pause("supervisor", W.T0 + .104))
    b = w.run(.4)
    assert A.presses_of(b["device"])[0]["neutral"]["role"] == "guardian"
    assert A.verify(b)["verdict"] == "pass"



@pytest.mark.parametrize("case", ["B7a", "B7b", "late_status"])
def test_live_guardian_prevents_old_audit_overruns(case):
    # The unchanged schedules from the old negative controls, now with the guard running.
    from test_a2_1_r4 import inject
    if case == "B7a":
        w = hung()
        at(w, 60, lambda: w.pause("supervisor", W.T0 + .110))
        at(w, 109, lambda: w.kill("executor"))
    elif case == "B7b":
        w = one_press()

        def silent():
            w.driver.silent_at = w.clock()
            w.note("agent_silent")
        at(w, 60, silent)
        at(w, 60.1, lambda: (w.pause("executor", W.T0 + .098), w.pause("supervisor", W.T0 + .098)))
    else:
        w = hung()
        at(w, 60, lambda: w.pause("supervisor", W.T0 + .104))
        inject(w, 100, 900, state="holding", gen=0)
    b = w.run(.4)
    r = A.verify(b)
    assert r["verdict"] == "pass" and r["counts"]["release_verified"] == 1
    assert A.presses_of(b["device"])[0]["neutral"]["role"] == "guardian"
    assert r["bounds"] and all(not x["overdue"] for x in r["bounds"])



@pytest.mark.parametrize("mutation", ["wrong_id", "wrong_role", "wrong_request", "late", "self", "no_eof"])
def test_reject_unrelated_or_late_evidence(mutation):
    b = terminal_bundle("executor", 80)
    f = next(r for r in b["faults"] if r["kind"] == "terminate_call")
    u = A.presses_of(b["device"])[0]["neutral"]
    if mutation == "wrong_id":
        f["id"] = "elsewhere"
    elif mutation == "wrong_role":
        f["role"] = "guardian"
    elif mutation == "wrong_request":
        f["started"] = W.T0 + .052
    elif mutation == "late":
        u["t"] = W.T0 + .10501
    elif mutation == "self":
        u["role"] = "executor"
    else:
        b["device"] = [d for d in b["device"] if d["op"] != "disconnect"]
    assert A.landed(b, "kill_executor", "mid_hold") == "miss"


def test_persistent_store_failure_remains_unverified():
    w = one_press()
    w.store.lockout = Mock(side_effect=TimeoutError)
    at(w, 60, lambda: w.kill("supervisor"))
    b = w.run(2.3)
    acted, = records(b, "guardian", "acted")
    assert acted["unsaved"] and acted["t"] > W.T0 + 2
    r = A.verify(b)
    assert r["verdict"] == "incomplete" and not r["counts"]["alarm_verified"]
    assert r["counts"]["release_verified"] == 1


def test_normal_kill_is_not_a_clean_pass():
    w = hung("before_up")
    b = w.run(.45)
    b["meta"].update(expect=["normal", None])
    r = A.verify(b)
    assert r["verdict"] == "incomplete" and "normal_unexpected_kill" in r["gaps"]


def test_cancel_of_previous_sample_does_not_cancel_a_new_grant():
    w = one_press()
    at(w, 30, lambda: w.driver.send("cancel", scope="all", reason="old"))
    b = w.run(.4)
    assert downs(w)[0]["delivered"]
    assert A.verify(b)["verdict"] == "pass"


def test_guardian_does_not_touch_a_new_owner_hold_after_executor_release():
    w = one_press()
    at(w, 110, lambda: w.set_fg("other"))
    at(w, 111, lambda: w.device.call("owner", "down"))
    at(w, 160, lambda: w.device.call("owner", "up"))
    b = w.run(.4)
    assert not [x for x in b["device"] if x["role"] == "guardian" and x["op"] == "up"]


def test_new_heartbeat_rejection_is_counted_separately_from_a_missed_cell():
    w = one_press(executor_fault=dict(point="after_final_check", action="stall", ms=3))
    at(w, 55.25, lambda: newer_sample(w))
    b = w.run(.45)
    r = A.verify(b)
    assert "fault_missed" not in r["gaps"] and r["verdict"] == "pass"
    assert r["counts"]["discarded"] == dict(superseded=1, expired=0, lease=0, late=0)



@pytest.mark.parametrize("role", ["executor", "supervisor", "guardian"])
def test_a_virtual_kill_marker_cannot_prove_a_kill(role):
    w = one_press()
    at(w, 80, lambda: w.note("kill_" + role))
    assert A.landed(w.run(.5), "kill_" + role, "mid_hold") == "miss"
