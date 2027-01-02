"""Exercise the v6 evidence path with in-memory cases, never as Windows measurements."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import threading

import pytest

import a2_1_world as W
from test_a2_1 import one_press
from test_a2_1_r5 import terminal_bundle
from test_a2_1_r6 import beater
from research.sekiro_agent import a2_1 as A, protocol as P, simdevice
from research.sekiro_agent.reviews import windows_r6 as lab


def test_receiver_disk_does_not_own_the_edge_lock(tmp_path):
    output = tmp_path / "device.jsonl"
    d = simdevice.SimDevice(log_path=output)
    blocked, resume = threading.Event(), threading.Event()
    real = d.stream.flush

    def slow_disk():
        blocked.set()
        resume.wait(3)
        real()
    d.stream.flush = slow_disk
    with ThreadPoolExecutor() as pool:
        try:
            down = pool.submit(d.port("executor").down, tag="test", deadline=d.clock() + 2, gen=0)
            assert blocked.wait(1)
            assert down.result(timeout=1) == 1
            p = d.port("guardian")
            seq = p.target()["active_seq"]
            assert p.rescue(seq, "timer")["fenced"] and not d.key_down
        finally:
            resume.set()
            d.close()
    assert list(map(json.loads, output.read_text(encoding="utf-8").splitlines())) == d.log


def test_real_send_times_include_slow_approval_and_keep_the_next_lease_away(monkeypatch):
    rig = beater()
    rig.lock, rig.device = threading.Lock(), simdevice.SimDevice(rig.clock, session=rig.auth.session)
    rig.agent_log = P.MemoryJournal("agent", rig.clock)
    sent = []

    class Conn:
        def send_bytes(self, wire):
            m = P.decode(wire)
            rig.clock.t += .001 if m["type"] == "heartbeat" else .005
            sent.append((m["type"], rig.clock()))
            if len(sent) == 4:
                rig.stopped.set()
    rig.conn = Conn()
    monkeypatch.setattr(A.time, "sleep", lambda dt: setattr(rig.clock, "t", rig.clock() + dt))
    waiting = threading.Event()

    class Requests(list):
        def append(self, item):
            super().append(item)
            waiting.set()
    rig.requests = Requests()
    with ThreadPoolExecutor() as pool:
        task = pool.submit(rig.approve, approval="one")
        assert waiting.wait(1)
        rig._beat()
        assert task.result(timeout=1) == "one"
    assert sent[2][1] - sent[1][1] >= P.SLOT_S
    h = rig.meta["heartbeat"]
    assert h["sent"] == [t for kind, t in sent if kind == "heartbeat"]
    assert h["max_s"] == max(h["intervals_s"])
    assert rig.meta["approval_requests"][0]["delay_s"] == sent[1][1]
    assert not list(A.harness_gaps(rig.meta, []))


def test_sealed_metrics_cannot_be_replaced_with_an_empty_or_different_summary():
    h = A.heartbeat_health(0, .13, [0, .01])
    meta = dict(process_run=True, heartbeat=h, skipped_slots=h["skipped"])
    seal = dict(kind="harness_health", heartbeat=h, requests=[])
    assert list(A.harness_gaps(meta, [seal])) == ["harness_heartbeat_stall"]
    assert "harness_health_missing" in A.harness_gaps(meta, [])
    meta["skipped_slots"] = 0
    assert "harness_health_missing" in A.harness_gaps(meta, [seal])


def test_pending_signal_is_observational_and_matches_the_executors_accept():
    w = one_press()
    w.executor.notify_accept = lambda tag, t: w.device.call("executor", "accepted", tag=tag, accepted_at=t)
    b = w.run(.45)
    signal, = [d for d in b["device"] if d["op"] == "accepted"]
    a, = [e for e in b["executor"] if e["kind"] == "accept"]
    assert a["t"] == signal["accepted_at"] <= signal["t"] < a["t_down"]
    assert a["approval"] == signal["tag"]
    assert A.verify(b)["verdict"] == "pass"
    with pytest.raises(PermissionError):
        w.device.call("guardian", "accepted", tag="fake", accepted_at=1)


def test_supervisor_loss_report_uses_first_up_and_marker_for_stop_budget():
    b = terminal_bundle("supervisor", 97)
    for d in b["device"]:
        if d["op"] == "disconnect":
            d["eof_at"] = d["t"]
    row = A.verify(b)
    row["request"] = [r for r in b["faults"] if r["kind"] == "terminate_call"]
    timings = defaultdict(list)
    assert lab.termination(row, b, ["kill_supervisor", "release_edge"], timings) is None
    assert row["supervisor_loss"]["to_up_ms"] == pytest.approx(1.)
    assert row["supervisor_loss"]["stop_margin_ms"] == pytest.approx(1000 * P.STOP_BOUND_S - 1.)
    assert timings["local_margin"][0] == pytest.approx(.007 + P.SLOT_S)


def test_harness_error_and_raw_miss_counted_apart():
    stats = Counter()
    lab.tally(stats, dict(ok=False, reason="approval_not_sent", verdict="incomplete", missed=True,
                         harness_errors=["approval_not_sent", "approval_timeout"]))
    assert stats["approval_not_sent"] == stats["raw_missed"] == stats["harness_error"] == 1
    assert not stats["verified_hits"] and not stats["missed"]


def test_empty_groups_and_invalid_or_virtual_runs_cannot_be_credited(tmp_path, monkeypatch):
    monkeypatch.chdir(A.REPO)
    grid = list(A.cells())
    assert [len(lab.expected(grid, g)) for g in lab.GROUPS] == [1, 1200, 240, 500, 500]
    A.save(tmp_path / "sim", one_press().run(.5))
    path = tmp_path / "sim" / "result.json"
    assert json.loads(path.read_text())["format"] == "a2.1-sim-v6"
    row = lab.check_one(path, ["normal", None], 2, defaultdict(list))
    assert row["rc"] == 0 and not row["ok"] and row["up_attempts"][0]["received"]
    with (path.parent / "device.jsonl").open("a") as stream:
        stream.write("{}\n")
    out = tmp_path / "audit"
    out.mkdir()
    assert not lab.audit(tmp_path, out, grid)
    summary = json.loads((out / "summary.json").read_text())
    assert len(summary["soak2"]["zero_hit_termination_cells"]) == 12
    assert summary["sim"]["totals"]["incomplete"] == 1
    assert summary["soak2"]["cells"]["kill_executor@pending"]["reason_directory_missing"] == 20


def test_acting_query_error_cannot_prevent_final_cleanup():
    w = one_press()
    w.run(.104)
    g = w.guardian
    w.kill("supervisor")
    w.procs["executor"].state = "dead"

    def broken_target():
        raise OSError("lost target reply")
    g.device.target = broken_target
    g.tick()
    assert g.cleaner.done and not w.device.key_down
    assert g.cleaner.final_status == "unconfirmed"
    assert "cleanup_unconfirmed" in g.cleaner.markers
    attempts = [r for r in g.j if r["kind"] == "cleanup_release"]
    assert [r["provisional"] for r in attempts] == [True, False]
    assert attempts[0]["attempt"] != attempts[1]["attempt"]
