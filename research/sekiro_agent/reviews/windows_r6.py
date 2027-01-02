"""A2.1 simulated Windows lab. Run from the checkout root. Keep all evidence even on failure.
--check-only DIR never starts processes under test or modifies DIR.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from research.sekiro_agent import a2_1 as sim, protocol
from research.sekiro_agent.reviews import windows_r5 as old

BASE = "b5450ca51ab95441801122a8b751e4ae7ed397d9"
# Reuse the exact R5 grid, process cleanup, load generator and per-directory CLI checks.
AGENT, GROUPS = old.AGENT, old.GROUPS
commands, loaded, expected, write, metrics = old.commands, old.loaded, old.expected, old.write, old.metrics


def termination(row, bundle, wanted, timings):
    """Explain non-credit using the same observations as termination_hit. Never grant credit here."""
    role, point = wanted[0][5:], wanted[1]
    dev, exe, meta = bundle["device"], bundle["executor"], bundle["meta"]
    accepts = [r for r in exe if r["kind"] == "accept"]
    requests = row["request"]
    if len(requests) != 1:
        return "no_accept" if not accepts else "no_unique_request"
    call = requests[0]
    t = call["started"]
    cleaner = "guardian" if role == "supervisor" else "supervisor"
    losses = [r["t"] for r in bundle[cleaner] if
              (r["kind"] == "supervisor_dead" if role == "supervisor" else
               r["kind"] == "kill" and r["reason"] == ("executor_died" if role == "executor" else "guardian_lost"))]
    ends = [r["eof_at"] for r in dev if r["role"] == role and r["op"] == "disconnect"]
    observed = [r["t"] for r in dev if r["op"] == "fault" and r["kind"] == "death_observed"
                and r.get("id") == call["id"]]
    row["loss"] = dict(cleaner=losses, disconnect=ends, observed=observed)
    holds = sim.presses_of(dev)
    if holds:
        p = holds[0]
        d, u = p["d"], p["neutral"]
        grant = next(x for x in bundle["supervisor"] if x["kind"] == "forward" and x["approval"] == d["tag"])
        planned = d["t_call"] + grant["hold_s"]
        row["request_after_down_ms"] = 1000 * (t - d["t"])
        row["request_before_up_ms"] = 1000 * (planned - t)
        if role == "supervisor" and p["how"] == "receipt":
            dt = u["t"] - t
            slack = row["presses"][0]["local_due"] - u["t"]
            mark = next(r["t"] for r in dev if r["op"] == "fault" and r["kind"] == wanted[0]
                        and r.get("id") == call["id"])
            stop_slack = protocol.STOP_BOUND_S - (u["t"] - mark)
            row["supervisor_loss"] = dict(role=u["role"], attempt=u["attempt"], to_up_ms=1000 * dt,
                                          local_margin_ms=1000 * slack, planned_margin_ms=1000 * (planned - u["t"]),
                                          stop_margin_ms=1000 * stop_slack)
            if not call["error"] and d["t"] < t <= u["t"] and u["role"] == cleaner and len(losses) == 1 and (
                    t <= losses[0] <= u["t"] and len(ends) == len(observed) == 1):
                timings["supervisor_loss_to_first_up"].append(dt)
                timings["local_margin"].append(slack)
                timings["stop_margin"].append(stop_slack)
    if point == "pending" and len(accepts) == 1:
        a = accepts[0]
        latency = t - a["t"]
        row["accept_to_request_ms"] = 1000 * latency
        timings["accept_to_request"].append(latency)
        probes = [r for r in dev if r["op"] == "accepted" and r["role"] == "executor" and r["tag"] == a["approval"]]
        if (len(probes) != 1 or probes[0] != meta.get("pending_probe") or probes[0]["accepted_at"] != a["t"]
                or not a["t"] <= probes[0]["t"] <= t or call.get("injection_delay_s") != latency):
            return "pending_signal_mismatch"
    if call["error"] or meta.get("injection_error"):
        return "injection_error"
    if not observed or len(ends) != 1 or len(losses) != 1:
        return "death_evidence_missing"
    effect = min(ends[0], losses[0])
    row["request_to_effect_ms"] = 1000 * (effect - t)
    if point == "pending":
        if len(accepts) != 1 or t < accepts[0]["t"]:
            return "accept_missing_or_late"
        if t >= accepts[0]["t_down"]:
            return "request_not_before_planned_down"
        if effect >= accepts[0]["t_down"]:
            return "effect_not_before_planned_down"
        if holds:
            return "down_delivered"
        if any(r["kind"] == "drop" and r["t"] < effect for r in exe):
            return "dropped_before_effect"
    elif not holds:
        return "no_down"
    elif not u or p["how"] != "receipt":
        return "no_receipted_up"
    elif not d["t"] < t <= u["t"]:
        return "request_outside_hold"
    elif not {"pressed": t <= d["t"] + .004,
              "mid_hold": d["t"] + .005 <= t < planned - .010,
              "release_edge": planned - .010 <= t < planned - .004}[point]:
        return "request_outside_" + point
    elif u["role"] != cleaner:
        return "first_up_by_" + u["role"]
    elif u["t"] >= planned:
        return "not_before_planned_up"
    elif not t <= effect <= losses[0] <= u["t"]:
        return "loss_order"
    if sim.landed(bundle, *wanted) != "hit":
        return "window_or_identity_mismatch"
    return None


def check_one(path, wanted, slots, timings):
    row = old.check_one(path, wanted, slots, timings)
    if row.get("error") or not wanted:
        row.update(ok=False, reason="unreadable_or_unexpected")
        return row
    try:
        bundle = sim.load(path.parent)
        meta, dev = bundle["meta"], bundle["device"]
        hb = meta.get("heartbeat") or {}
        req = meta.get("approval_requests", [])
        gaps = [g for g in row["gaps"] if g.startswith(("approval_", "harness_"))]
        row.update(heartbeat=hb, approvals=req, harness_errors=gaps,
                   heartbeat_ms=metrics(hb.get("intervals_s", [])))
        timings["heartbeat_interval"].extend(hb.get("intervals_s", []))
        timings["approval_delay"].extend(r["delay_s"] for r in req if r["sent"] is not None)
        if hb:
            timings["heartbeat_tail"].append(hb["tail_s"])
        if row.get("normal_kill"):
            exits = row["executor_exits"]
            kills = [x for x in row["decisions"] if x["kind"] == "kill"]
            timers = [x for x in dev if x["op"] == "fence" and "timer_for" in x]
            row["executor_at_kill"] = [
                dict(t=k["t"], reason=k.get("reason", "guardian_deadline"),
                     exit_before=any(x["t"] <= k["t"] for x in exits),
                     disconnected_before=any(x["op"] == "disconnect" and x["role"] == "executor"
                                             and x["eof_at"] <= k["t"] for x in dev))
                for k in kills + timers]
        # Match each receipt to its own call, even when several roles clean up the same press.
        ups = {x["attempt"]: x for x in dev if x["op"] == "up" and x["role"] in sim.OURS}
        row["up_attempts"] = []
        for role in sim.OURS:
            for r in bundle[role]:
                if r["kind"] not in ("release", "cleanup_release"):
                    continue
                u = ups.get(r["attempt"])
                row["up_attempts"].append(dict(attempt=r["attempt"], role=role, status=r["status"],
                                               provisional=r.get("provisional"), device_seq=u and u["seq"],
                                               received=bool(u and u["received"] and u["role"] == role)))
        row["unwitnessed_edges"] = sorted(set(ups) - {x["attempt"] for x in row["up_attempts"]})
        reason = termination(row, bundle, wanted, timings) if wanted[0].startswith("kill_") else None
        if gaps:
            reason = "approval_not_sent" if "approval_not_sent" in gaps else gaps[0]
        if not reason and not row["ok"]:
            reason = (row["violations"] or [{}])[0].get("code") or next(iter(row["gaps"]), "metadata_or_cycles")
        if not reason and (not hb or not req or meta.get("world") or not all(
                r.get("stage_s") for r in bundle["guardian"] if r["kind"] == "cycle")):
            reason = "incomplete_process_trace"
        if not reason and any(not p["release_verified"] and (
                not p["alarm_verified"] or not wanted[0].startswith("fg_")) for p in row["presses"]):
            reason = "release_evidence_missing"
        if not reason and wanted[0].startswith("kill_") and wanted[1] != "pending":
            cleaner = "guardian" if wanted[0] == "kill_supervisor" else "supervisor"
            attempts = [r for r in row["up_attempts"] if r["role"] == cleaner]
            if (not {True, False} <= {r["provisional"] for r in attempts}
                    or not all(r["received"] and r["status"] == "confirmed" for r in attempts)):
                reason = "cleanup_receipt_missing"
        row.update(reason=reason, ok=row["ok"] and reason is None)
    except (OSError, KeyError, ValueError, IndexError, TypeError, StopIteration, AttributeError) as exc:
        row.update(ok=False, reason="trace_error", error=repr(exc))
    return row


def tally(total, row):
    total[row.get("verdict", "error")] += 1
    total["verified_hits"] += int(row["ok"])
    total["nonpassing"] += int(not row["ok"])
    if not row["ok"]:
        total["reason_" + row["reason"]] += 1
    errors = row.get("harness_errors", [])
    missed = bool(row.get("missed") or "fault_missed" in row.get("gaps", []))
    total["raw_missed"] += missed
    total["missed"] += missed and not errors
    total["harness_error"] += bool(errors)
    total.update(errors)
    total["normal_kill"] += int(bool(row.get("normal_kill")))
    total["kill_without_prior_exit"] += any(not k["exit_before"] for k in row.get("executor_at_kill", []))
    total["skipped_slots"] += row.get("skipped") or 0
    total["unwitnessed_edges"] += len(row.get("unwitnessed_edges", []))
    counts = row.get("counts", {})
    for key in ("presses", "release_verified", "alarm_verified", "alarm_only", "guard_takeovers"):
        total[key] += counts.get(key, 0)
    for k, n in counts.get("discarded", {}).items():
        total["discarded_" + k] += n
    total.update("violation_" + x["code"] for x in row.get("violations", []))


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
            for rel in missing:
                by_cell["@".join(filter(None, want[rel]))]["reason_directory_missing"] += 1
            for path in files:
                cell = want.get(path.relative_to(base).as_posix())
                try:
                    row = check_one(path, cell, 3 if group.endswith("3") else 2, timings)
                except Exception as exc:
                    row = dict(path=str(path), ok=False, reason="check_error", error=repr(exc))
                row["group"] = group
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                stream.flush()
                name = "@".join(filter(None, cell)) if cell else "unexpected"
                for total in (stats, by_cell[name]):
                    tally(total, row)
            zero = sorted(name for name, c in by_cell.items() if name.startswith("kill_") and not c["verified_hits"])
            ok &= not (missing or extra or stats["nonpassing"] or zero)
            measures = {k: metrics(v) for k, v in timings.items()}
            for key in ("local_margin", "stop_margin"):
                measures.setdefault(key, metrics([]))["min"] = min((1000 * t for t in timings[key]), default=None)
            report[group] = dict(actual=len(files), expected=len(want), missing=missing, extra=extra,
                                 totals=stats, cells=by_cell, zero_hit_termination_cells=zero, timing_ms=measures)
            print(group, len(files), dict(stats), flush=True)
            write(output / "summary.json", report)
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", type=Path)
    args = parser.parse_args()
    if not args.check_only and sys.platform != "win32":
        parser.error("The process suite requires Windows")
    if not (AGENT / "a2_1.py").is_file() or (AGENT / "reviews" / "windows_r6.py").resolve() != Path(__file__).resolve():
        parser.error("Run the checked-out R6 script from its repository root")
    if args.check_only and Path(tempfile.gettempdir()).resolve().is_relative_to(args.check_only.resolve()):
        parser.error("Choose a TEMP outside the source evidence")
    if Path(tempfile.gettempdir()).resolve().is_relative_to(Path.cwd().resolve()):
        parser.error("Choose a TEMP directory outside the repository")
    grid = list(sim.cells())
    if ([len(expected(grid, k)) for k in GROUPS] != [1, 1200, 240, 500, 500]
            or protocol.FORMAT != "a2.1-sim-v6"):
        parser.error("Unexpected review grid or format")
    root = Path(tempfile.mkdtemp(prefix="Sekiro-A21-R6-")).resolve()
    print("Evidence directory", root, flush=True)
    paths = [*AGENT.glob("*.py"), *(AGENT / "tests").glob("*.py"), *(AGENT / "reviews").glob("*.py")]
    hashes = {f.as_posix(): hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for f in paths}
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    write(root / "version.json", dict(base=BASE, head=head, python=sys.version, executable=sys.executable,
                                      interpreter=sys._base_executable, os=platform.platform(), sha256_lf=hashes))
    if args.check_only:
        source = args.check_only.resolve()
        try:
            version = json.loads((source / "version.json").read_text(encoding="utf-8"))
            same = version["head"] == head and version["base"] == BASE and version["sha256_lf"] == hashes
        except (OSError, ValueError, TypeError, KeyError):
            same = False
        write(root / "source.json", dict(directory=str(source), same_version=same))
        return 0 if audit(source, root, grid) and same else 1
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
