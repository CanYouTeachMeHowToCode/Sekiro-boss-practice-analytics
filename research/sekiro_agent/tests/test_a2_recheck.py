"""Counterexamples for the zero-output evidence checker and the native harness."""
from dataclasses import replace
import json

import pytest

from research.sekiro_agent import a2_2 as lab, rmb as R, rmb_process as ipc
from research.sekiro_agent.rmb_audit import inspect, seal
from test_a2_2 import held


def test_same_clock_pre_failure_witness_never_allows_recovery():
    d = held()
    d.stop(.104, "cancel")
    watch = d.ready["guardian"]
    old = d.snapshot()
    claim = d.reserve(.104, watch.role, old, watch)
    d.pre_submit_failure(.104, claim)
    assert d.reserve(.104, watch.role, old, watch) is None
    assert d.manual and d.owner


@pytest.mark.parametrize("field", ["receipt", "evidence", "phase", "boolean_key", "boolean_index"])
def test_resealed_stale_retry_and_wrong_types(field):
    raw = json.loads(json.dumps(lab.run("double_fault", 7)["record"]))
    rows = raw["events"]
    if field == "receipt":
        for receipt in [raw["target_receipts"][-1], [r for r in rows if r["kind"] == "received"][-1]]:
            receipt["route"]["at"] = .103
    elif field == "evidence":
        next(x for x in rows if x["kind"] == "claim" and x["index"] == 2).pop("witness", None)
    elif field == "phase":
        claim = next(x for x in rows if x["kind"] == "claim" and x["index"] == 2)
        claim.setdefault("witness", {})["publication"] = 1
    elif field == "boolean_key":
        next(x for x in rows if x["kind"] == "register")["approval"]["key"][-1] = True
    else:
        next(x for x in rows if x["kind"] == "submitted")["index"] = False
    result = inspect(seal(raw))
    assert not result["verified"] and result["status"] != "pass"


def test_dry_bridge_does_not_coerce_bool_key():
    from test_a2 import run, sequence
    first = next(r for r in run(sequence()) if r.get("reason") == "simulated")
    g = replace(lab.fixture(1), key=tuple(first["key"]))
    first["key"][-1] = True
    with pytest.raises(ValueError):
        R.from_decision(g, first)


def test_recheck_needs_persistent_evidence_even_for_negative_controls(tmp_path):
    folder = tmp_path / "state"
    raw = ipc.trial("pre_heartbeat", 0, folder)["record"]
    assert ipc.hit(raw)
    ipc.verify_state(raw, folder)
    lock = folder / ipc.P.StateStore.LOCKOUT
    locked = json.loads(lock.read_bytes())
    locked["entries"][0]["session"] = "another"
    lock.write_text(json.dumps(locked))
    with pytest.raises(ValueError, match="attribution"):
        ipc.verify_state(raw, folder)
    lock.unlink()
    with pytest.raises(ValueError, match="lockout"):
        ipc.verify_state(raw, folder)


def test_wrong_window_stops_entire_group_and_keeps_evidence(tmp_path, monkeypatch):
    real = ipc.trial
    def plant(case, seed, state, windows):
        raw = real(case, seed, state, windows)["record"]
        raw["control_receipts"] = [{"edge": "down"}]
        return seal(raw)
    monkeypatch.setattr(ipc, "trial", plant)
    monkeypatch.setattr(ipc, "CASES", ("pre_heartbeat", "normal"))
    out, state = tmp_path / "out", tmp_path / "fixed"
    result = ipc.run(out, state, 2)
    assert result["first_failure"] == [["pre_heartbeat", 0]] and result["not_run"] == 3
    assert result["counts"]["fail"] == 1 and result == ipc.check(out, state)
    assert not (state / "normal").exists()
    with pytest.raises(OSError):
        ipc.check(out, tmp_path / "unrelated")


@pytest.mark.parametrize("case", lab.CASES)
def test_independent_clock_reconstruction(case):
    from research.sekiro_agent.a2_recount import timings
    item = lab.run(case, 9)
    actual, margins = timings(item["record"])
    verdict = inspect(item)
    assert actual == ("confirmed" if verdict["verified"] else
                      "unconfirmed" if verdict["received_down"] else "no_down")
    assert margins == pytest.approx(verdict["margins_ms"])


def test_torn_witness_does_not_hide_late_release():
    from research.sekiro_agent.a2_recount import timings
    raw = lab.run("normal", 0)["record"]
    rows = raw["events"]
    next(e for e in rows if e["kind"] == "claim").pop("witness")
    up = [e for e in rows if e["kind"] == "received"][-1]
    up["route"]["at"] += .010
    for row in rows[up["n"]:]:
        row["t"] += .010
    raw["target_receipts"][-1]["t"] += .010
    verdict = inspect(seal(raw))
    assert "missing_witness" in verdict["gaps"]
    assert "local_overrun" in verdict["violations"] and verdict["status"] == "fail"
    assert timings(raw)[0] == "late"


def test_second_calculation_uses_sealed_stream(tmp_path):
    from research.sekiro_agent.a2_recount import recount
    dest = tmp_path/"evidence"
    summary = lab.matrix(dest, 2)
    replay = recount(dest)
    assert replay["runs"] == summary["counts"]["runs"]
    assert replay["counts"]["confirmed"] == summary["counts"]["verified"]
    stream = dest/"trials.jsonl"
    stream.write_bytes(stream.read_bytes() + stream.read_bytes().splitlines(keepends=True)[0])
    with pytest.raises(ValueError, match="duplicate"):
        recount(dest)
