"""Records the M8 fights read-only (plan item 30, 2026-12-19): for each run of the game, the 60-frame log
(sekiro_state.py fights) and the game's state (game_status.py watch), started together and bound by one recording ID.
When the game exits, a binding file is written with both files' SHA-256, their first and last times on the one clock
they share (time.perf_counter on this machine), the game version and the commit that recorded. m8_measure.py checks
all of it when a measurement is prepared, sealed and scored: a state file of another recording, or a file changed or
cut short afterwards, is found.

Usage: python -I record_session.py <out dir>        waits for the game; one recording per run of it; until Ctrl+C,
                                                     or <out dir>/STOP
Writes into <out dir>: fights_<id>.csv, status_<id>.jsonl, recording_<id>.json (<id>: the date, the time and 8 random
hex digits). Another game version than 1.06 is not recorded: the reader refuses it, and so does this.

Read-only, as the two readers: nothing is written to the game.
"""
import csv
import hashlib
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sekiro_state as ss  # noqa: E402

FOREVER_S = 7 * 24 * 3600


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def times_of_log(path):
    first = last = None
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            first = first if first is not None else float(r["t_perf"])
            last = float(r["t_perf"])
    return first, last


def times_of_status(path):
    first = last = None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("type") != "header":
                first = first if first is not None else r["t_perf"]
                last = r["t_perf"]
    return first, last


def commit():
    run = lambda *a: subprocess.run(["git", *a], cwd=HERE, capture_output=True, text=True).stdout.strip()  # noqa: E731
    return {"commit": run("rev-parse", "HEAD") or None, "clean": not run("status", "--porcelain")}


def bind(recording_id, log, status, started, version_ok, exits=None):
    """The binding of one recording: what m8_measure.binding_problems() reads."""
    return {"recording_id": recording_id, "started_unix": started, "ended_unix": round(time.time(), 3),
            "version_ok": version_ok, "exe_sha256": ss.EXE_106_SHA256 if version_ok else None, "recorded_by": commit(),
            "clock": "time.perf_counter of this machine: the log's t_perf and the state's t_perf",
            "csv": {"path": Path(log).name, "sha256": sha256(log), "bytes": Path(log).stat().st_size, "t_perf": times_of_log(log)},
            "status": {"path": Path(status).name, "sha256": sha256(status), "bytes": Path(status).stat().st_size,
                       "t_perf": times_of_status(status)},
            "exit_codes": exits}


def record(out):
    """One run of the game: both readers until it exits, then the binding."""
    g = ss.Game()
    if not g.version_ok():
        print("sekiro.exe is not version 1.06, which the readers were built for: not recorded", flush=True)
        while g.running():
            time.sleep(3)
        return None
    started = round(time.time(), 3)
    rid = time.strftime("%Y-%m-%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
    log, status, binding = out / f"fights_{rid}.csv", out / f"status_{rid}.jsonl", out / f"recording_{rid}.json"
    py = [sys.executable, "-I", "-u"]
    readers = [subprocess.Popen(py + [str(HERE / "sekiro_state.py"), "fights", str(log)]),
               subprocess.Popen(py + [str(HERE / "game_status.py"), "watch", str(FOREVER_S), str(status), rid])]
    print(f"{time.strftime('%H:%M:%S')} recording {rid}", flush=True)
    exits = [p.wait() for p in readers]
    if not log.exists() or not status.exists():
        print(f"{time.strftime('%H:%M:%S')} {rid}: a reader wrote nothing (exit codes {exits}); no binding", flush=True)
        return None
    binding.write_text(json.dumps(bind(rid, log, status, started, True, exits), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{time.strftime('%H:%M:%S')} {rid} bound: {binding.name}", flush=True)
    return binding


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    print(f"waiting for the game; recordings go to {out}", flush=True)
    while not (out / "STOP").exists():
        try:
            ss.Game()
        except SystemExit:
            time.sleep(3)
            continue
        record(out)
        time.sleep(3)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    try:
        main(sys.argv[1])
    except KeyboardInterrupt:
        print("stopped", flush=True)
