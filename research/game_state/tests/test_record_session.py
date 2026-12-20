"""The recorder's binding (record_session.py, plan item 30) is what the measurement checks (m8_measure.binding_problems):
one recording ID in the state file and the binding, both files' SHA-256, their times on one clock."""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "research/game_state"))
import m8_measure as mm  # noqa: E402
import record_session as rs  # noqa: E402


def files(where, rid, t=(500.0, 800.0)):
    where.mkdir(parents=True, exist_ok=True)
    log, status = where / f"fights_{rid}.csv", where / f"status_{rid}.jsonl"
    log.write_text("t_perf,t_unix,who\n" + "".join(f"{x},{x + 1e9},wolf\n" for x in t), encoding="utf-8")
    rows = [{"type": "header", "recording_id": rid}] + [{"t_perf": t[0] + 3 + k, "charmless_active": None} for k in range(0, 296, 5)]
    status.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return log, status


def bound(where, rid, version_ok=True):
    log, status = files(where, rid)
    binding = where / f"recording_{rid}.json"
    binding.write_text(json.dumps(rs.bind(rid, log, status, 1.0, version_ok, [0, 0])), encoding="utf-8")
    return {"name": rid, "log": str(log), "status": str(status), "binding": str(binding)}


def test_what_the_recorder_binds_the_measurement_accepts(tmp_path):
    rec = bound(tmp_path, "2026-12-19_120000_abcd1234")
    assert mm.binding_problems(rec) == []
    b = json.loads(Path(rec["binding"]).read_text(encoding="utf-8"))
    assert b["csv"]["t_perf"] == [500.0, 800.0] and b["status"]["t_perf"] == [503.0, 798.0] and b["exe_sha256"]


def test_a_state_file_of_another_recording_or_another_version_is_refused(tmp_path):
    one, two = bound(tmp_path / "1", "rid-one"), bound(tmp_path / "2", "rid-two")
    assert any("not this recording's" in p for p in mm.binding_problems({**one, "status": two["status"]}))
    assert any("another game version" in p for p in mm.binding_problems(bound(tmp_path / "3", "rid-three", version_ok=False)))
