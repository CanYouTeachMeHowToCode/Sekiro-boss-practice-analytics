"""Run from the patched repo root with python -B <kit>/windows_r4.py. Simulation only."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

MODULE = "research.sekiro_agent.a2_1"
BASE = "d69d0d862dcd84d2f67a7a6f9bd926838c2ce1fc"
KIT = Path(__file__).resolve().parent
TESTS = Path("research/sekiro_agent/tests")


def put(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def expected(cells, group, runs=20):
    if group == "sim":
        return {"result.json": ["normal", None]}
    return {f"{kind + ('-' + point if point else '')}/{index}/run/result.json": [kind, point]
            for kind, point in cells if group == "soak2" or kind == "normal" or kind.startswith("executor_")
            for index in range(runs)}


def check_one(path, wanted, slots):
    cmd = [sys.executable, "-B", "-m", MODULE, "check", "--out", str(path.parent)]
    p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    row = dict(path=str(path), rc=p.returncode, expected=wanted)
    try:
        v = json.loads(p.stdout)
        row.update(verdict=v["verdict"], gaps=v["gaps"], violations=v["violations"], counts=v["counts"],
                   bounds=v["bounds"], presses=v["presses"])
        meta = json.loads(path.read_text(encoding="utf-8"))["meta"]
        row.update(missed=meta.get("missed"), landed=meta.get("landed"), cell=meta.get("expect"))
        def records(name):
            lines = (path.parent / (name + ".jsonl")).read_text(encoding="utf-8").splitlines()
            return [json.loads(line) for line in lines if line]
        dev, sup = records("device"), records("supervisor")
        row["events"] = [x for x in dev if x["op"] in ("fault", "down", "up", "fence", "revoke", "set_foreground")]
        row["decisions"] = [x for x in sup if x["kind"] in ("forward", "kill", "stop", "receipt", "release_seen")]
        row["normal_kill"] = row["cell"] == ["normal", None] and bool(v["counts"].get("kills"))
        row["slots_ok"] = any(x["kind"] == "armed" and abs(x["hold_silent_s"] * 120 - slots) < 1e-7 for x in sup)
        row["ok"] = bool(p.returncode == 0 and v["verdict"] == "pass" and row["cell"] == wanted and
                         row["missed"] is False and row["landed"] == "hit" and row["slots_ok"] and
                         not row["normal_kill"] and meta.get("process_run"))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        row.update(ok=False, error=str(exc), stderr=p.stderr[-1000:])
    return row


def audit(root, output, cells, runs=20):
    report, ok = {}, True
    with (output / "checks.jsonl").open("x", encoding="utf-8") as log:
        for group in ("sim", "soak2", "soak3"):
            base = root / group
            want = expected(cells, group, runs)
            files = sorted(base.rglob("result.json"))
            found = {f.relative_to(base).as_posix() for f in files}
            missing, extra = sorted(set(want) - found), sorted(found - set(want))
            stats = Counter()
            for f in files:
                row = check_one(f, want.get(f.relative_to(base).as_posix()), 3 if group == "soak3" else 2)
                row["group"] = group
                log.write(json.dumps(row, ensure_ascii=False) + "\n")
                log.flush()
                stats[row.get("verdict", "error")] += 1
                stats["missed"] += int(bool(row.get("missed") or "fault_missed" in row.get("gaps", [])))
                stats["normal_kill"] += int(bool(row.get("normal_kill")))
                stats["nonpassing"] += int(not row["ok"])
                for k in ("presses", "alarm_only", "release_verified", "alarm_verified"):
                    stats[k] += row.get("counts", {}).get(k, 0)
                for item in row.get("violations", []):
                    stats["violation:" + item["code"]] += 1
            ok &= not (missing or extra or stats["nonpassing"])
            report[group] = dict(actual=len(files), expected=len(want), missing=missing, extra=extra, totals=dict(stats))
            print(group, len(files), dict(stats), flush=True)
    put(output / "summary.json", report)
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", type=Path, help="Offline recheck of sim, soak2 and soak3 in a prior run")
    args = parser.parse_args()
    if not args.check_only and sys.platform != "win32":
        parser.error("The process suite requires Windows")
    if not TESTS.is_dir():
        parser.error("Start from the patched repository root")
    manifest = json.loads((KIT / "sources.json").read_text(encoding="utf-8"))
    for name, digest in manifest.items():
        data = Path(name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != digest:
            parser.error("File differs from the review version: " + name)
    sys.path.insert(0, str(Path.cwd()))
    from research.sekiro_agent.a2_1 import cells
    grid = list(cells())
    assert len(grid) == 60 and len(expected(grid, "soak3")) == 240
    if Path(tempfile.gettempdir()).resolve().is_relative_to(Path.cwd().resolve()):
        parser.error("Choose a TEMP directory outside the repository")
    root = Path(tempfile.mkdtemp(prefix="Sekiro-A21-R4-")).resolve()
    print("Evidence directory", root, flush=True)
    if args.check_only:
        return audit(args.check_only.resolve(), root, grid)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTEST_ADDOPTS="-p no:cacheprovider", TMP=str(root),
               TEMP=str(root), TMPDIR=str(root))
    for key in ("A2_1_MATRIX_RUNS", "A2_1_HOLD_SILENT_SLOTS"):
        env.pop(key, None)
    run = ["-m", MODULE]
    commands = {
        "process": ["-m", "pytest", "-q", str(TESTS / "test_a2_1_process.py"), "--basetemp", str(root / "proc-tmp")],
        "platform": ["-m", "pytest", "-q", str(TESTS / "test_a2_1_r3.py"), "-k", "a4_d or c4_a",
                     "--basetemp", str(root / "r3-tmp")],
        "regressions": ["-m", "pytest", "-q", str(TESTS / "test_a2_1_r4.py"), "--basetemp", str(root / "r4-tmp")],
        "sim": run + ["sim", "--out", str(root / "sim"), "--state", str(root / "sim-state")],
        "soak2": run + ["soak", "--out", str(root / "soak2"), "--runs", "20"],
        "soak3": run + ["soak", "--out", str(root / "soak3"), "--runs", "20", "--hold-silent-slots", "3",
                        "--only", "executor_", "normal"],
    }
    codes = {}
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    for name, argv in commands.items():
        with (root / (name + ".log")).open("xb") as log:
            p = subprocess.run([sys.executable, "-B", *argv], env=env, stdout=log, stderr=subprocess.STDOUT)
        codes[name] = p.returncode
        put(root / "commands.json", dict(base=BASE, head=head, python=sys.version, os=platform.platform(),
                                         commands=commands, exits=codes))
        print(name, p.returncode, flush=True)
    checked = audit(root, root, grid)
    return checked and not any(codes.values())


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
