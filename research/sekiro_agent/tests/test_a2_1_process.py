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
    assert HOLD <= up["t"] - down["t"] <= HOLD + P.SLOT_S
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
    assert [r["op"] for r in rig.device.log if r["role"] == "guardian"][:1] == ["up"]
    assert result["counts"]["markers"] == ["supervisor_died"] and not rig.device.key_down
    assert result["bounds"][0]["release_ms"] <= P.STOP_BOUND_S * 1000
    with pytest.raises(RuntimeError):                     # the next session is refused until the owner recovers
        session(tmp_path, name="next")
    refused = [json.loads(x) for x in (tmp_path / "next/supervisor.jsonl").read_text().splitlines()][-1]
    assert refused["kind"] == "refuse_start" and refused["reason"].startswith("blocked:lockout")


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
    assert sup.index("terminate") < sup.index("executor_dead") < sup.index("cleanup_release")
    assert kinds(rig, "supervisor", "kill")[0]["reason"] in ("executor_silent", "release_overdue")


def test_an_executor_that_dies_after_pressing_is_released_by_the_supervisor(tmp_path):
    rig = session(tmp_path, executor_fault=dict(point="after_down", action="crash"))
    press(rig)
    time.sleep(0.2)
    result = rig.finish()
    assert result["verdict"] == "pass", result["violations"]
    assert result["counts"]["releases"] == {"supervisor:confirmed": 1} and not rig.device.key_down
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
    # The executor's release and the supervisor's one more try after its exit both went to the elevated window.
    assert rig.device.key_down and result["counts"]["markers"] == ["release_unconfirmed", "cleanup_unconfirmed"]
    release = kinds(rig, "executor", "release")[0]
    assert release["status"] == "unconfirmed" and release["query"] is None    # no zero taken for proof
    with pytest.raises(RuntimeError):
        session(tmp_path, name="refused")
    rig.device.call("harness", "set_foreground", state="target")
    rig.owner_tap()
    assert not rig.device.key_down
    assert P.StateStore(tmp_path / "state").recover("pressed and released the key with the game in front")
    again = session(tmp_path, name="after_recovery")
    assert again.finish()["verdict"] == "pass"


def test_a_changed_run_file_is_rejected_by_the_check(tmp_path):
    rig = session(tmp_path)
    press(rig)
    time.sleep(0.1)
    assert rig.finish()["verdict"] == "pass"
    with (rig.out / "device.jsonl").open("a", encoding="utf-8") as stream:
        stream.write("{}\n")
    with pytest.raises(ValueError, match="device.jsonl changed"):
        a2_1.load(rig.out)
