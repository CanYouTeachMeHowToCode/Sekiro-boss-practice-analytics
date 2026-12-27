"""A2.1 as real Windows processes: supervisor, executor in the supervisor's kill-on-close job, and guardian, against
the simulated key served from the test process. Real termination, real job, real inherited handles; no real input."""
import json
import sys
import time

import pytest

from research.sekiro_agent import a2_1, protocol as P

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="A2.1 process runs need Windows")
HOLD = 0.050


def session(tmp_path, name="run", state="state", **kw):
    return a2_1.Rig(tmp_path / name, tmp_path / state, **kw)


def press(rig, hold=HOLD):
    time.sleep(0.05)
    rig.approve(delay=0.005, hold=hold)
    return rig.wait_for(rig.down, 1.0)


def at(rig, down, offset):
    rig.wait_for(lambda: rig.clock() >= down["t"] + offset, 1.0)


def journal(rig, name):
    return [json.loads(line) for line in (rig.out / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if line]


def kinds(rig, name, kind):
    return [r for r in journal(rig, name) if r["kind"] == kind]


def test_one_session_presses_once_releases_on_time_and_ends_clean(tmp_path):
    rig = session(tmp_path)
    down = press(rig)
    time.sleep(0.15)
    result = rig.finish()
    assert result["verdict"] == "pass", result["violations"]
    assert result["counts"]["presses"] == 1 and result["counts"]["releases"] == {"executor:confirmed": 1}
    up = next(r for r in rig.device.log if r["op"] == "up")
    # Device times include two pipe trips of different lengths: a release may look up to a few microseconds early.
    assert HOLD - 0.001 <= up["t"] - down["t"] <= HOLD + P.SLOT_S
    assert kinds(rig, "supervisor", "armed")[0]["job"] is True
    assert P.StateStore(tmp_path / "state").blocked() == []


def test_killing_the_supervisor_mid_hold_ends_the_executor_and_the_guardian_releases(tmp_path):
    rig = session(tmp_path)
    down = press(rig)
    at(rig, down, 0.020)
    rig.fault("kill_supervisor")
    assert rig.wait_for(lambda: not rig.winproc.alive(rig.handles["executor"]), 2.0)   # the job ended it
    result = rig.finish()
    assert result["verdict"] == "pass", result["violations"]
    guardian_ops = [r["op"] for r in rig.device.log if r["role"] == "guardian" and r["op"] in ("fence", "up")]
    assert guardian_ops[:1] == ["fence"]                  # it fences the executor before anything else
    # The release comes from the guardian, or from the executor itself if it saw the supervisor go first.
    assert "up" in guardian_ops or result["counts"]["releases"].get("executor:confirmed") == 1
    assert result["counts"]["markers"] == ["supervisor_died"] and not rig.device.key_down
    assert result["bounds"][0]["release_ms"] <= P.STOP_BOUND_S * 1000
    with pytest.raises(RuntimeError):                     # the next session is refused until the owner recovers
        session(tmp_path, name="next")
    refused = [json.loads(x) for x in (tmp_path / "next/supervisor.jsonl").read_text().splitlines()][-1]
    assert refused["kind"] == "refuse_start" and refused["reason"].startswith("blocked:")   # stale lock, lockout


@pytest.mark.parametrize("action", ["hang", "stall"])
def test_an_executor_stuck_after_its_final_check_is_terminated_before_any_cleanup(tmp_path, action):
    rig = session(tmp_path, executor_fault=dict(point="after_final_check", action=action, ms=60.0))
    time.sleep(0.05)
    rig.approve(delay=0.005)
    time.sleep(0.3)
    result = rig.finish()
    assert result["verdict"] == "pass", result["violations"]
    assert result["counts"]["presses"] == 0                     # never resumed: no late press after the cleanup
    sup = [r["kind"] for r in journal(rig, "supervisor")]
    # Fence, terminate and release at once (round three), then once more after the confirmed death.
    assert sup.index("fence") < sup.index("terminate") < sup.index("cleanup_release") < sup.index("executor_dead")
    assert len(sup) - 1 - sup[::-1].index("cleanup_release") > sup.index("executor_dead")
    assert kinds(rig, "supervisor", "kill")[0]["reason"] in ("executor_silent", "release_overdue")


def test_an_executor_that_dies_after_pressing_is_released_by_the_supervisor(tmp_path):
    rig = session(tmp_path, executor_fault=dict(point="after_down", action="crash"))
    press(rig)
    time.sleep(0.2)
    result = rig.finish()
    assert result["verdict"] == "pass", result["violations"]
    # One final release, or a provisional one first when the death took longer than a slot to confirm.
    assert set(result["counts"]["releases"]) == {"supervisor:confirmed"} and not rig.device.key_down
    assert kinds(rig, "supervisor", "kill")[0]["reason"] in ("executor_died", "executor_lost")


@pytest.mark.parametrize("fault", ["stop_file", "kill_guardian", "agent_eof", "agent_silent", "kill_executor"])
def test_a_fault_mid_hold_releases_within_its_bound_and_locks_the_session(tmp_path, fault):
    rig = session(tmp_path)
    down = press(rig)
    at(rig, down, 0.020)
    rig.fault(fault)
    time.sleep(0.2)
    result = rig.finish()
    assert result["verdict"] == "pass", result["violations"]
    assert result["bounds"], (result["counts"]["stops"], result["counts"]["releases"], rig.out)
    bound = result["bounds"][0]
    assert bound["release_ms"] is not None and bound["release_ms"] <= bound["bound_ms"]
    assert not rig.device.key_down and result["counts"]["lockouts"]


def test_an_elevated_window_blocks_the_release_locks_out_and_needs_the_owner(tmp_path):
    rig = session(tmp_path)
    down = press(rig)
    at(rig, down, 0.020)
    rig.fault("foreground", state="elevated")
    time.sleep(0.2)
    result = rig.finish()
    assert result["verdict"] == "pass", result["violations"]
    assert rig.device.key_down
    _assert_elevated_markers(result["counts"]["markers"], a2_1.load(rig.out), down["seq"])
    release = kinds(rig, "executor", "release")[0]
    assert release["status"] == "unconfirmed" and release["query"] is None    # no zero taken for proof
    with pytest.raises(RuntimeError):
        session(tmp_path, name="refused")
    with pytest.raises(PermissionError):           # the run is sealed: its device takes no more calls
        rig.owner_tap()
    assert P.StateStore(tmp_path / "state").recover("pressed and released the key with the game in front")
    again = session(tmp_path, name="after_recovery")
    assert again.finish()["verdict"] == "pass"


def _assert_elevated_markers(markers, run, press_seq):
    expected = [("supervisor", "release_unconfirmed"), ("supervisor", "cleanup_unconfirmed")]
    guard = [r for r in run["device"] if r["role"] == "guardian" and r["op"] in ("fence", "up")]
    if guard:
        # The timer can beat shutdown. One timer rescue and its final cleanup produce one extra alarm.
        assert [r["op"] for r in guard] == ["fence", "up", "up"]
        fence, rescue, final = guard
        assert fence.get("timer_for") == press_seq and rescue["seq"] == fence["seq"] + 1
        journal = run["guardian"]
        assert [r["press_seq"] for r in journal if r["kind"] == "deadline" and r["intervened"]] == [press_seq]
        fences = [(r["reason"], r["device_seq"]) for r in journal if r["kind"] == "fence"]
        assert fences == [("guardian_deadline", fence["seq"])]
        assert rescue["attempt"] != final["attempt"]
        assert all(r["fg"] == "elevated" and not r["delivered"] and not r["received"] for r in (rescue, final))
        releases = [(r["provisional"], r["attempt"], r["status"]) for r in journal if r["kind"] == "cleanup_release"]
        assert releases == [(True, rescue["attempt"], "unconfirmed"), (False, final["attempt"], "unconfirmed")]
        expected.append(("guardian", "cleanup_unconfirmed"))

    # verify() lists the supervisor first. Concurrent LOCKOUT writes can reach disk in either order.
    assert markers == [reason for _, reason in expected]
    persisted = [(r["who"], r["reason"]) for r in run["supervisor"] + run["guardian"] if r["kind"] == "persist"]
    assert persisted == expected
    entries = [(r["who"], r["reason"]) for r in run["lockout"] if r["session"] == run["auth"]["session"]]
    assert sorted(entries) == sorted(expected)


def test_a_changed_run_file_is_rejected_by_the_check(tmp_path):
    rig = session(tmp_path)
    press(rig)
    time.sleep(0.1)
    assert rig.finish()["verdict"] == "pass"
    with (rig.out / "device.jsonl").open("a", encoding="utf-8") as stream:
        stream.write("{}\n")
    with pytest.raises(ValueError, match="device.jsonl changed"):
        a2_1.load(rig.out)


def test_the_job_alone_ends_its_processes_when_its_last_holder_closes():
    """Codex: in the supervisor test the guardian also terminates the executor, so its death does not prove the job.
    Here nothing else touches the child."""
    import subprocess
    from research.sekiro_agent import winproc
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        job = winproc.Job()
        job.assign(child._handle)
        assert job.contains(child._handle) and winproc.alive(child._handle)
        job.close()
        child.wait(5)
        assert child.returncode is not None
    finally:
        if child.poll() is None:
            child.kill()


def test_the_supervisor_records_that_the_guardian_is_outside_the_job(tmp_path):
    rig = session(tmp_path)
    time.sleep(0.05)
    rig.finish()
    jobs = kinds(rig, "supervisor", "jobs")[0]
    assert jobs["executor_in_job"] is True and jobs["guardian_in_job"] is False
