"""Run from the repository root: python -B research/sekiro_agent/reviews/windows_r5.py
A2.1 simulated devices only. All measurement directories are new and outside the repo.
A nonzero exit preserves the evidence. --check-only DIR checks the original runs into a new directory.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import threading
import time

BASE = "82d299ef356d5ebbdbd413482ec11352fdbdcc6e"
MODULE = "research.sekiro_agent.a2_1"
AGENT = Path("research/sekiro_agent")
GROUPS = ("sim", "soak2", "soak3", "load2", "load3")
LOAD = ("normal", "executor_hang@after_down", "executor_hang@before_up",
        "executor_crash@after_down", "executor_crash@before_up")
MAX_LOAD_S = 3600  # one hard, independent deadline per worker
LOAD_RUNS = 100


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def worker(ready):
    # The only writer of stdin is the launching Python process. EOF also covers
    # abnormal parent death. A hung parent cannot keep this loop alive forever.
    end = time.monotonic() + MAX_LOAD_S
    stop = threading.Event()

    def watch():
        try:
            os.read(0, 1)
        finally:
            stop.set()

    threading.Thread(target=watch, daemon=True).start()
    ready.touch(exist_ok=False)
    while time.monotonic() < end:
        if stop.is_set():
            return 0
        for _ in range(20000):
            pass
    return 2


def cpu_times():
    import ctypes
    idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
    if not ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(x) for x in (idle, kernel, user))):
        raise ctypes.WinError()
    return idle.value, kernel.value + user.value


@contextmanager
def loaded(root):
    """No affinity/priority changes to the test or the OS. Reap only our own Popen handles."""
    workers, ready = [], []
    info = {"logical": os.cpu_count() or 1, "priority": "NORMAL_PRIORITY_CLASS", "cpu_pct": []}
    stop = threading.Event()

    def sample():
        i, t = cpu_times()
        while not stop.wait(1):
            idle, total = cpu_times()
            if total > t:
                info["cpu_pct"].append(round(100 * (1 - (idle - i) / (total - t)), 3))
            i, t = idle, total

    monitor = None
    try:
        for n in range(info["logical"]):
            marker = root / f"ready-{n}"
            workers.append(subprocess.Popen([sys._base_executable, "-B", "-E", "-S", str(Path(__file__).resolve()),
                                             "--worker", str(marker)], stdin=subprocess.PIPE,
                                            creationflags=subprocess.NORMAL_PRIORITY_CLASS))
            ready.append(marker)
        end = time.monotonic() + 30
        while not all(r.exists() for r in ready):
            if any(w.poll() is not None for w in workers) or time.monotonic() > end:
                raise RuntimeError("load did not start")
            time.sleep(.05)
        info["pids"] = [w.pid for w in workers]
        monitor = threading.Thread(target=sample, daemon=True)
        monitor.start()
        time.sleep(2)
        yield info
    finally:
        stop.set()
        if monitor:
            monitor.join(3)
        info["early_exit"] = [p.pid for p in workers if p.poll() is not None]
        for p in workers:
            p.stdin.close()
        deadline = time.monotonic() + 10
        for p in workers:
            try:
                p.wait(max(0., deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                if p.poll() is None:
                    p.kill()
                    p.wait(5)
        info["exits"] = [p.poll() for p in workers]
        info["workers_left"] = sum(x is None for x in info["exits"])
        write(root / "load.json", info)


def expected(grid, group):
    if group == "sim":
        return {"result.json": ["normal", None]}
    entries = {}
    for kind, point in grid:
        cell = f"{kind}@{point}" if point else kind
        if group == "soak3" and kind != "normal" and not kind.startswith("executor_"):
            continue
        if group.startswith("load") and cell not in LOAD:
            continue
        for index in range(LOAD_RUNS if group.startswith("load") else 20):
            entries[f"{cell.replace('@', '-')}/{index}/run/result.json"] = [kind, point]
    return entries


def metrics(values):
    """Nearest rank in milliseconds. No observations is distinct from zero latency."""
    xs = sorted(values)
    return dict(n=len(xs), **{label: round(1000 * xs[math.ceil(q * len(xs)) - 1], 6) if xs else None
                              for label, q in (("p50", .50), ("p99", .99), ("p999", .999), ("max", 1.))})


def records(path, role):
    with (path.parent / (role + ".jsonl")).open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def check_one(path, wanted, slots, timings):
    cmd = [sys.executable, "-B", "-m", MODULE, "check", "--out", str(path.parent)]
    row = dict(path=str(path), expected=wanted, ok=False, rc=None)
    try:
        proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=90)
        row.update(rc=proc.returncode, stderr=proc.stderr[-1000:])
        v = json.loads(proc.stdout)
        row.update(v)
        if "error" in v:
            return row
        meta = json.loads(path.read_text(encoding="utf-8"))["meta"]
        row.update(cell=meta.get("expect"), missed=meta.get("missed"), landed=meta.get("landed"),
                   skipped=meta.get("skipped_slots"), identities=meta.get("identities"))
        dev, sup, guard = (records(path, n) for n in ("device", "supervisor", "guardian"))
        row["request"] = [x for x in records(path, "faults") if x["kind"] == "terminate_call"]
        row["events"] = [x for x in dev if x["op"] in ("fault", "down", "up", "fence", "disconnect", "revoke")]
        row["decisions"] = [x for x in sup if x["kind"] in ("forward", "kill", "stop", "eof", "release_seen")]
        row["guard_decisions"] = [x for x in guard if x["kind"] in ("deadline", "supervisor_dead", "acted")]
        row["normal_kill"] = wanted == ["normal", None] and bool(
            any(x["kind"] == "kill" for x in sup) or v["counts"].get("guard_takeovers"))
        if row["normal_kill"]:
            row["executor_exits"] = [x for x in records(path, "executor") if x["kind"] == "exit"]
        row["slots_ok"] = any(x["kind"] == "armed" and abs(120 * x["hold_silent_s"] - slots) < 1e-7 for x in sup)
        row["slack_ms"] = [1000 * (p["local_due"] - p["t_neutral"]) for p in row["presses"]
                           if p["how"] == "receipt"]
        row["worst_cycle"] = {}
        for name, log in (("guardian", guard), ("supervisor", sup)):
            cycles = [x for x in log if x["kind"] == "cycle"]
            if cycles:
                row["worst_cycle"][name] = max(cycles, key=lambda x: x["elapsed"])
            for x in cycles:
                if x["timeout"] > 0:
                    timings[name + "_wake"].append(max(0., x["woke"] - x["wait_start"] - x["timeout"]))
            for p in row["presses"]:
                u = next((d for d in dev if d["op"] == "up" and d["role"] == name and d.get("received")
                          and d["t"] == p["t_neutral"]), None)
                if u:
                    wake = max((c["woke"] for c in cycles if c["woke"] <= u["t"]), default=None)
                    if wake is not None:
                        timings[name + "_wake_to_up"].append(u["t"] - wake)
        row["ok"] = (proc.returncode == 0 and row["verdict"] == "pass" and meta.get("process_run") is True
                     and row["cell"] == wanted and row["landed"] == "hit" and row["missed"] is False
                     and row["slots_ok"] and not row["normal_kill"] and len(row["worst_cycle"]) == 2)
    except (OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired) as exc:
        row["error"] = str(exc)
    return row


def audit(source, output, grid):
    report, ok = {}, True
    with (output / "checks.jsonl").open("x", encoding="utf-8") as stream:
        for group in GROUPS:
            base = source / group
            want = expected(grid, group)
            files = sorted(base.rglob("result.json"))
            found = {p.relative_to(base).as_posix() for p in files}
            missing, extra = sorted(set(want) - found), sorted(found - set(want))
            stats, by_cell, timings = Counter(), defaultdict(Counter), defaultdict(list)
            for path in files:
                cell = want.get(path.relative_to(base).as_posix())
                row = check_one(path, cell, 3 if group.endswith("3") else 2, timings)
                row["group"] = group
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                stream.flush()
                name = "@".join(filter(None, cell)) if cell else "unexpected"
                for total in (stats, by_cell[name]):
                    total[row.get("verdict", "error")] += 1
                    total["verified_hits"] += int(row["ok"])
                    total["nonpassing"] += int(not row["ok"])
                    total["missed"] += int(bool(row.get("missed") or "fault_missed" in row.get("gaps", [])))
                    total["normal_kill"] += int(bool(row.get("normal_kill")))
                    counts = row.get("counts", {})
                    for key in ("presses", "release_verified", "alarm_verified", "alarm_only", "guard_takeovers"):
                        total[key] += counts.get(key, 0)
                    for k, n in counts.get("discarded", {}).items():
                        total["discarded_" + k] += n
                    total.update("violation_" + x["code"] for x in row.get("violations", []))
            zero = sorted({"@".join(filter(None, c)) for c in want.values() if c[0].startswith("kill_")
                           and not by_cell["@".join(filter(None, c))]["verified_hits"]})
            ok &= not (missing or extra or stats["nonpassing"] or zero)
            measures = {role + key: metrics(timings[role + key]) for role in ("guardian", "supervisor")
                        for key in ("_wake", "_wake_to_up")}
            report[group] = dict(actual=len(files), expected=len(want), missing=missing, extra=extra,
                                 totals=stats, cells=by_cell, zero_hit_termination_cells=zero, timing_ms=measures)
            print(group, len(files), dict(stats), flush=True)
            write(output / "summary.json", report)
    return ok


def commands(root):
    module = ["-m", MODULE]
    steps = {"tests": ["-m", "pytest", "-q", "-rs", str(AGENT / "tests"), "--basetemp", str(root / "test-tmp")],
             "sim": module + ["sim", "--out", str(root / "sim"), "--state", str(root / "sim-state")]}
    for group in GROUPS[1:]:
        load = group.startswith("load")
        args = module + ["soak", "--out", str(root / group), "--hold-silent-slots", group[-1],
                         "--runs", str(LOAD_RUNS if load else 20)]
        if load:
            args.extend(["--only", *LOAD])
        elif group == "soak3":
            args.extend(["--only", "executor_", "normal"])
        steps[group] = args
    return steps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", type=Path)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.check_only and sys.platform != "win32":
        parser.error("The process suite requires Windows")
    if args.worker:
        return worker(args.worker)
    if not (AGENT / "a2_1.py").is_file() or (AGENT / "reviews" / "windows_r5.py").resolve() != Path(__file__).resolve():
        parser.error("Run the checked-out R5 script from its repository root")
    if Path(tempfile.gettempdir()).resolve().is_relative_to(Path.cwd().resolve()):
        parser.error("Choose a TEMP directory outside the repository")
    sys.path.insert(0, str(Path.cwd()))
    from research.sekiro_agent import a2_1, protocol
    grid = list(a2_1.cells())
    if ([len(expected(grid, k)) for k in GROUPS] != [1, 1200, 240, 500, 500]
            or protocol.FORMAT != "a2.1-sim-v5"):
        parser.error("Unexpected review grid or format")
    root = Path(tempfile.mkdtemp(prefix="Sekiro-A21-R5-")).resolve()
    print("Evidence directory", root, flush=True)
    paths = [*AGENT.glob("*.py"), *(AGENT / "tests").glob("*.py"), *(AGENT / "reviews").glob("*.py")]
    hashes = {f.as_posix(): hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for f in paths}
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    write(root / "version.json", dict(base=BASE, head=head, python=sys.version, executable=sys.executable,
                                      interpreter=sys._base_executable, os=platform.platform(), sha256_lf=hashes))
    if args.check_only:
        return 0 if audit(args.check_only.resolve(), root, grid) else 1
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTEST_ADDOPTS="-p no:cacheprovider",
               PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONUTF8="1", TMP=str(root), TEMP=str(root), TMPDIR=str(root))
    for key in ("A2_1_MATRIX_RUNS", "A2_1_HOLD_SILENT_SLOTS"):
        env.pop(key, None)
    steps, codes = commands(root), {}

    def run(name):
        with (root / (name + ".log")).open("xb") as log:
            try:
                p = subprocess.run([sys.executable, "-B", *steps[name]], env=env, stdout=log,
                                   stderr=subprocess.STDOUT)
                codes[name] = p.returncode
            except OSError as exc:
                codes[name] = str(exc)
        write(root / "commands.json", dict(commands=steps, exits=codes))
        print(name, codes[name], flush=True)

    for name in ("tests", "sim", "soak2", "soak3"):
        run(name)
    workload_ok = False
    try:
        with loaded(root) as info:
            info["sample_ranges"] = {}
            for name in ("load2", "load3"):
                first = len(info["cpu_pct"])
                run(name)
                info["sample_ranges"][name] = [first, len(info["cpu_pct"])]
        workload_ok = (all(a < b for a, b in info["sample_ranges"].values())
                       and not info["early_exit"] and not info["workers_left"]
                       and all(x == 0 for x in info["exits"]))
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        write(root / "load-error.json", dict(error=str(exc)))
    checked = audit(root, root, grid)
    return 0 if checked and workload_ok and not any(codes.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
