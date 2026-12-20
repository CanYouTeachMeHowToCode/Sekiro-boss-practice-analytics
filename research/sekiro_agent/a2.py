"""A2: Tomoe 3004 offline replay, read-only live dry run and verification."""
import argparse
import csv
from dataclasses import asdict
from itertools import groupby
import json
from pathlib import Path
import signal
import sys
import time

from . import evaluation, replay, shadow
from .deflect import Profile
from .dry_run import DryRun

FORMAT = "tomoe-3004-dry-v1"


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True)


def write_json(path, value):
    path.write_text(json.dumps(value, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def batches(log):
    reader = replay.LogReader(log)
    for _, batch in groupby(reader, key=lambda r: r["t_perf"]):
        rows = list(batch)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError("incomplete CSV row")
        yield rows
    if reader.truncated:
        raise ValueError("truncated log: " + reader.error)


def prepare(out):
    out = Path(out).resolve()
    if out.is_relative_to(replay.REPO):
        raise ValueError("keep A2 sessions outside the repository")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("choose a new or empty output directory")
    return out


def replay_log(log, profile, end="end_of_input"):
    run, records = DryRun(profile), []
    for rows in batches(log):
        events, _ = run.step(rows)
        records.extend(events)
    records.extend(run.finish(end))
    if not run.samples or run.stats["invalid_rows"]:
        raise ValueError("empty or invalid session")
    return run, records


def report(out, log, run, records, source, end, hz=None, settings=()):
    if not run.samples or run.stats["invalid_rows"]:
        raise ValueError("empty or invalid session")
    # This is the only call into completed-fight analysis. The causal trace is already closed.
    result = evaluation.summarize(records, evaluation.observed_hits(log))
    result.update(format=FORMAT, source=source, commit=replay.git("rev-parse", "HEAD"),
                  profile=asdict(run.profile), calibrated=False, sample_hz=hz,
                  samples=run.samples, end=end, stop=run.arbiter.stopped, tracker_stats=dict(run.tracker.stats),
                  input="not_observed", settings=list(settings), log_sha256=replay.sha256(log),
                  trace_sha256=replay.sha256(out / "trace.jsonl"))
    write_json(out / "report.json", result)
    return result


def offline(log, out, profile):
    out = prepare(out)
    run, records = replay_log(log, profile)
    with (out / "trace.jsonl").open("x", encoding="utf-8") as trace:
        for r in records:
            print(encode(r), file=trace)
    return report(out, log, run, records, "replay", "end_of_input")


def capture(reader, out, profile, hz, status=None, clock=time.perf_counter, should_stop=None):
    """Same frame source as A1. Status metadata never enters a decision."""
    out = prepare(out)
    log = out / "session.csv"
    run, records, settings = DryRun(profile), [], []
    end, last_status = "end_of_input", None
    with (out / "trace.jsonl").open("x", encoding="utf-8") as trace, \
            log.open("x", encoding="utf-8", newline="") as session, \
            (out / "timing.csv").open("x", encoding="utf-8", newline="") as timing:
        writer = csv.DictWriter(session, shadow.FIELDS)
        writer.writeheader()
        ticks = csv.writer(timing)
        ticks.writerow(["sample", "slot", "t_sample_start", "t_read_end", "t_decide"])
        try:
            for rows, rt in reader.frames():
                if should_stop is not None and should_stop():
                    end = "user_stop"
                    break
                events, age = run.step(rows, lambda: (clock() - rt.start) * 1000)
                ticks.writerow([run.samples - 1, rt.slot, rt.start, rt.end, clock()])
                writer.writerows(dict(row, age_ms=age) for row in rows)
                records.extend(events)
                for r in events:
                    print(encode(r), file=trace)
                # Check both difficulty flags after Wolf loads. Keep unknowns explicit.
                if status is not None and (last_status is None or rt.start - last_status >= 1.0):
                    snap = status.snapshot()
                    last_status = rt.start
                    settings.append(dict(sample=run.samples - 1, **{k: snap.get(k) for k in
                                         ("t_perf", "load", "settled", "charmless_active",
                                          "demon_bell_active", "why")}))
        except KeyboardInterrupt:
            end = "user_stop"
        except Exception:
            end = "reader_error"
            raise
        finally:
            for r in run.finish(end):
                records.append(r)
                print(encode(r), file=trace)
    return report(out, log, run, records, "live_dry", end, hz, settings)


def check(out):
    """Verify a complete capture without trusting any live plan or consulting a live clock."""
    out = Path(out)
    summary = json.loads((out / "report.json").read_text(encoding="utf-8"))
    if summary["format"] != FORMAT or summary["source"] != "live_dry" or summary["sent"] != 0:
        raise ValueError("not an A2 dry capture")
    log, trace = out / "session.csv", out / "trace.jsonl"
    if replay.sha256(log) != summary["log_sha256"]:
        raise ValueError("session changed")
    run, records = replay_log(log, Profile(**summary["profile"]), summary["end"])
    lines = trace.read_text(encoding="utf-8").splitlines()
    for i, r in enumerate(records):
        if i >= len(lines) or lines[i] != encode(r):
            raise ValueError(f"first differing record {i}, sample {r['sample']}")
    if len(lines) != len(records) or replay.sha256(trace) != summary["trace_sha256"]:
        raise ValueError("trace changed")
    with (out / "timing.csv").open(encoding="utf-8", newline="") as stream:
        timing = list(csv.DictReader(stream))
    if len(timing) != run.samples or summary["samples"] != run.samples:
        raise ValueError("sample count mismatch")
    prev_slot = -1
    for i, (group, tick) in enumerate(zip(batches(log), timing)):
        start, read, done = (float(tick[k]) for k in ("t_sample_start", "t_read_end", "t_decide"))
        sample = group[0]
        checked = start + float(sample["age_ms"]) / 1000
        if (int(tick["sample"]) != i or tick["slot"] != sample["slot"]
                or int(tick["slot"]) <= prev_slot or abs(start - float(sample["t_perf"])) > 0.000051
                or not start <= read <= done or not read - 1e-6 <= checked <= done + 1e-6):
            raise ValueError(f"bad timing at sample {i}")
        prev_slot = int(tick["slot"])
    expected = evaluation.summarize(records, evaluation.observed_hits(log))
    if (run.arbiter.stopped != summary["stop"] or dict(run.tracker.stats) != summary["tracker_stats"]
            or any(encode(summary[k]) != encode(v) for k, v in expected.items())):
        raise ValueError("report differs from replay")
    return {"replay_identical": True, "records": len(records), "samples": run.samples,
            "counts": expected["counts"], "coverage": expected["coverage"], "sent": 0, "agent_deflect_rate": None}


def live(out, profile, hz):
    if sys.platform != "win32":
        raise ValueError("live dry runs require Windows and the game running")
    sys.path.insert(0, str(replay.REPO / "research/game_state"))
    import sekiro_state as ss
    import game_status
    game = ss.Game()
    if not game.version_ok():
        raise ValueError("expected Sekiro 1.06")
    print(f"Tomoe 3004, {hz} Hz, dry only. Stop with Ctrl+C and wait for the report.", flush=True)
    # Ctrl+C requests a clean stop between samples, never halfway through a CSV group.
    stop = False

    def request_stop(*_):
        nonlocal stop
        stop = True

    previous = signal.signal(signal.SIGINT, request_stop)
    try:
        return capture(shadow.GameReader(game, ss, hz), out, profile, hz,
                       game_status.StatusReader(game), should_stop=lambda: stop)
    finally:
        signal.signal(signal.SIGINT, previous)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("replay", "live", "check"):
        cmd = modes.add_parser(mode)
        cmd.add_argument("--out", required=True, type=Path)
        if mode != "check":
            cmd.add_argument("--profile", type=Path, help="trial profile JSON, in seconds")
        if mode == "replay":
            cmd.add_argument("--log", required=True, type=Path)
        if mode == "live":
            cmd.add_argument("--sample-hz", type=int, choices=shadow.SAMPLE_HZ, default=60)
    args = parser.parse_args(argv)
    try:
        if args.mode == "check":
            print(encode(check(args.out)))
            return
        cfg = json.loads(args.profile.read_text(encoding="utf-8")) if args.profile else {}
        profile = Profile(**cfg)
        if args.mode == "live":
            result = live(args.out, profile, args.sample_hz)
        else:
            result = offline(args.log, args.out, profile)
        keys = ("source", "samples", "counts", "coverage", "stop", "sent", "agent_deflect_rate")
        print(encode({k: result[k] for k in keys}))
        print(args.out / "report.json")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
