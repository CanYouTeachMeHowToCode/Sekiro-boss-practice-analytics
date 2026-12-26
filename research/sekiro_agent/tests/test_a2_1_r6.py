"""R6 counterexamples. Only virtual times, simulated devices and temporary files."""
import math
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import a2_1_world as W
from test_a2_1 import downs, one_press
from test_a2_1_r4 import at, records
from research.sekiro_agent import a2_1 as A, guardian, protocol as P, supervisor


@pytest.mark.parametrize("ms", [56, 80, 97, 104.5])
@pytest.mark.parametrize("delay", [.020, .200, None])
def test_n1_first_up_before_any_tail(ms, delay):
    w = one_press(job_delay=.250)
    w.run(ms / 1000)
    d, = downs(w)
    assert w.device.key_down
    g = w.guardian
    calls = []

    def cold():
        calls.append(w.device.key_down)
        if delay is None:
            raise OSError("unreadable")
        w.clock.t += delay
        return [], False

    g.cleaner.read_records = cold
    w.kill("supervisor")
    g.tick()
    assert g.state == "acting" and not w.procs["executor"].runs(w.clock())
    first, = [x for x in w.device.log if x["op"] == "up" and x["received"]]
    assert first["t"] < d["t_call"] + .050 + P.SLOT_S and not any(calls)
    assert not w.device.key_down and not w.device.game_down
    w.clock.t += .3
    w.procs["executor"].state = "dead"
    g.tick()
    assert calls and not any(calls)
    r1, r2 = records(w.bundle(), "guardian", "cleanup_release")
    assert r1["attempt"] != r2["attempt"] and r1["ok"] and r2["ok"]
    assert r1["provisional"] and not r2["provisional"]
    if delay is None:
        assert "cleanup_read_failed" in g.cleaner.markers


@pytest.mark.parametrize("cause", ["executor_died", "guardian_lost", "release_overdue", "executor_silent"])
def test_n1_supervisor_before_disk(cause):
    w = one_press()
    w.run(.104)
    s = w.supervisor
    if cause == "release_overdue":
        w.clock.t = s.takeover_at + .0001
    elif cause == "executor_silent":
        s.exec_seen = w.clock() - s.silent_limit() - .001
    else:
        w.kill(cause.split("_")[0])
    reads = []

    def cold():
        reads.append(w.device.key_down)
        w.clock.t += .2
        return [], False

    s.stop_requested = lambda: cold() and False
    s.read_executor = s.cleaner.read_records = cold
    s.poll()
    p, = A.presses_of(w.device.log)
    assert not any(reads) and p["neutral"]["t"] < p["d"]["t_call"] + .05 + P.SLOT_S
    assert s.cleaner.reason == cause


def test_n1_dead_supervisor_first_up_precedes_flush_and_termination(tmp_path):
    w = one_press()
    w.run(.104)
    g = w.guardian
    journal = P.Journal(tmp_path / "guard", "guardian", w.clock)
    real = journal.stream
    seen = []

    def flush():
        seen.append(w.device.key_down)
        real.flush()
    journal.stream = SimpleNamespace(write=real.write, flush=flush, close=real.close)
    g.j = g.cleaner.j = journal
    w.kill("supervisor")
    g.executor.terminate = lambda: seen.append(w.device.key_down)
    g.tick()
    journal.close()
    assert seen and not any(seen)


def test_n1_acting_timer_covers_failed_first_up_during_death_wait():
    w = one_press(job_delay=.2)
    w.run(.104)
    g = w.guardian
    w.kill("supervisor")
    real = g.cleaner.device.up
    g.cleaner.device.up = Mock(side_effect=OSError("first up lost"))
    g.tick()
    g.cleaner.device.up = real
    assert g.state == "acting"
    w.clock.t = W.T0 + .108
    g.tick()
    assert not w.device.key_down and not w.device.game_down
    assert not g.cleaner.done


def beater():
    rig = A.Rig.__new__(A.Rig)
    rig.clock, rig.stopped = W.Clock(0.), threading.Event()
    rig.seq = rig.sample = 0
    rig.requests, rig.beating, rig.connected, rig.blocked = [], True, True, False
    rig.meta, rig.auth = {}, W.World().auth
    return rig


@pytest.mark.parametrize("style", ["coarse", "late2", "late5", "gil"])
def test_n2_delayed_wakes_still_renew_without_bursts(style, monkeypatch):
    rig = beater()
    times = []

    def sleep(dt):
        if style == "coarse":
            rig.clock.t += .015625
        elif style == "gil":
            rig.clock.t += .042 if len(times) % 4 == 1 else .004
        else:
            # Every wake after the first is 2.5 or 5 ms past a fixed slot.
            rig.clock.t = (math.floor(rig.clock.t / P.SLOT_S) + 1) * P.SLOT_S + (
                .0025 if style == "late2" else .005)
        if rig.clock.t >= .5:
            rig.stopped.set()

    def send(kind, **hb):
        times.append(rig.clock())
        return True

    rig._send = send
    monkeypatch.setattr(A.time, "sleep", sleep)
    rig._beat()
    assert len(times) >= 10 and times[-1] > .4
    assert all(P.SLOT_S - 1e-9 <= b - a <= .055 for a, b in zip(times, times[1:]))


def test_n2_tail_counts_even_if_no_subsequent_send(monkeypatch):
    rig = beater()
    rig._send = Mock(return_value=True)

    def stall(dt):
        rig.clock.t = 12.5 * P.SLOT_S
        rig.stopped.set()

    monkeypatch.setattr(A.time, "sleep", stall)
    rig._beat()
    assert rig.seq == 1
    assert rig.meta.get("skipped_slots") == 12
    assert rig.meta["heartbeat"]["tail_s"] == rig.clock()
    assert rig.meta["heartbeat"]["stalled"]


def test_n2_timeout_cannot_emit_later_or_pass(monkeypatch):
    rig = beater()
    assert rig.approve(timeout=0) is None
    sent = []
    rig._send = lambda kind, **kw: sent.append(kind) or True
    monkeypatch.setattr(A.time, "sleep", lambda _: rig.stopped.set())
    rig._beat()
    assert "approve" not in sent
    b = one_press().run(.4)
    b["meta"].update(rig.meta)
    r = A.verify(b)
    assert r["verdict"] == "incomplete" and "approval_not_sent" in r["gaps"]
    assert "fault_missed" not in r["gaps"]


@pytest.mark.parametrize("where", ["during_check", "after_check"])
def test_n3_no_begin_past_deadline(where):
    w = one_press()
    ex = w.executor

    def advance():
        ex.fault = lambda point: None
        w.clock.t = ex.pending["expires"] + .000017
        return False

    def hook(point):
        if point == "before_final_check" and where == "during_check":
            ex.stop_requested = advance
        if point == "after_final_check" and where == "after_check":
            advance()
    ex.fault = hook
    while not any(r["kind"] == "check" for r in ex.j):
        assert w.clock() < W.T0 + .07
        w.step()
    c, = records(w.bundle(), "executor", "check")
    assert c["t_check"] <= c["deadline"] and not downs(w)
    assert records(w.bundle(), "executor", "drop")[0]["reason"] == "expired"
    assert records(w.bundle(), "executor", "abandon")[0]["reason"] == "expired"
    assert ex.budget == 0


@pytest.mark.parametrize("role", ["executor", "guardian", "supervisor"])
def test_n4_pending_uses_memory_and_same_delay(tmp_path, monkeypatch, role):
    fake = Mock(out=tmp_path, meta={"missed": False}, clock=W.Clock())
    fake.approve.return_value = "abc"
    fake.device.log = [dict(role="executor", op="accepted", tag="abc", t=W.T0)]
    fake.wait_for.side_effect = lambda predicate, *a, **kw: predicate()
    fake.finish.return_value = {}
    monkeypatch.setattr(A, "Rig", lambda *a, **kw: fake)
    monkeypatch.setattr(A.time, "sleep", lambda _: None)
    monkeypatch.setattr(A, "read_journal", lambda _: pytest.fail("cold pending probe"))
    A.run_cell(tmp_path, "kill_" + role, "pending")
    fake.approve.assert_called_once_with(delay=.006, hold=.05)
    fake.fault.assert_called_once_with("kill_" + role)


def test_n5_guardian_cycle_includes_stage_costs():
    w = one_press()
    g = w.guardian
    trace = supervisor.LoopTrace(g.j, w.clock)
    guardian.trace_guardian(g, trace)
    real = g.device.target

    def slow():
        w.clock.t += .012
        return real()
    g.device.target = slow
    before = w.clock()
    guardian.guardian_cycle(g, trace, None)
    cycle = g.j.records[-1]
    assert cycle["kind"] == "cycle" and cycle["stage_s"]["watch"] >= .01199
    assert cycle["elapsed"] >= w.clock() - before - .000001 and "wait" in cycle["stage_s"]


@pytest.mark.parametrize("slots", [2, 3])
def test_p1c_late_writer_gap_survives_queued_status(slots):
    w = one_press(hold_silent_s=slots * P.SLOT_S)
    at(w, 60, lambda: w.pause("executor", W.T0 + .060 + slots * P.SLOT_S + .001))
    at(w, 60, lambda: w.pause("supervisor", W.T0 + .060 + slots * P.SLOT_S + .003))
    b = w.run(.5)
    b["meta"]["expect"] = ["normal", None]
    result = A.verify(b)
    assert result["counts"]["kills"] == ["executor_silent"]
    assert result["verdict"] == "incomplete" and result["gaps"] == ["normal_unexpected_kill"]
    assert result["counts"]["release_verified"] == 1
    kill, = records(b, "supervisor", "kill")
    assert any(not x["why"] and x["mt"] - kill["last_seen"] > slots * P.SLOT_S
               and x["seq"] < kill["seq"] for x in records(b, "supervisor", "xmsg"))


def test_p1c_unread_pipe_is_not_fresh_evidence():
    w = one_press()
    at(w, 60, lambda: w.extra.update({("executor", "supervisor"): .032}))
    b = w.run(.5)
    b["meta"]["expect"] = ["normal", None]
    r = A.verify(b)
    k, = records(b, "supervisor", "kill")
    assert any(k["last_seen"] < x["t"] < k["t"] for x in records(b, "executor", "xsend"))
    assert k["reason"] == "executor_silent" and r["verdict"] == "incomplete"
    assert r["counts"]["release_verified"] == 1 and not r["violations"]
