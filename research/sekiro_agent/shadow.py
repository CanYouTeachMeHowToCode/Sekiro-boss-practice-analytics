"""A1 shadow mode (README.md; ARCHITECTURE.md section 4): the A0 tracker on the running game, read-only, with what the
agent would do recorded and never done.

    python -m research.sekiro_agent.shadow live --out <dir> [--sample-hz 60|120] [--attack 3004] [--lead-ms 100]
    python -m research.sekiro_agent.shadow replay --log <log.csv[.gz]> [--attack 3004] [--lead-ms 100]
        [--write <decisions.jsonl>] [--decisions <a live run's decisions.jsonl>]

Run from the repository root. `live` waits for sekiro.exe 1.06 and reads Wolf and the boss placements 60 or 120 times
a second (--sample-hz, default 60) through research/game_state/sekiro_state.py (the process opened for reading only,
ReadProcessMemory; nothing written, nothing injected). Reads keep to planned slots, slot k at k / hz seconds after the
first: a slot more than half a period overdue is skipped and counted, never caught up in a burst (Schedule). Each
sample goes to ThreatTracker.step() as in A0, then to the policy below. One run of the game writes, into --out (keep
it outside the repository):
    session_<id>.csv        the rows it consumed: the companion log's columns plus `fg` (the game in the foreground)
                            and `slot` (the read's planned slot); sampling.py splits a session by slot
    decisions_<id>.jsonl    one record per decision or change of one, with the clock times of the live run
    timing_<id>.csv         one row per read: slot, slots skipped before it, planned time, start, end of the read,
                            end of the decision (perf_counter seconds), the process's CPU time, whether the selected
                            boss's animation record changed since the read before
    summary_<id>.json       counts, the checks that blocked, latencies, rates, CPU, what could not be read
`replay` runs the same steps over a recorded log, a session file or any companion log; --decisions compares them with
a live run's records and reports the first sample where they differ.

The policy (owner, 2026-12-19): one attack, by default Tomoe's 3004 (Two-Hit Slash). For each of its hits:
    seen          the candidate: a play of the attack was seen
    would_press   the warning (the hit's window is within the lead): the frame on which the agent would press guard
                  for a deflect. `press` is true only when every check passed; `blocked` lists the others:
                    locked  the boss is locked on (a row of the selected boss's entity says locked = 1)
                    fresh   the sample came within MAX_INTERVAL_S of the one before, and the tracker saw no gap,
                            stale or out-of-order read on it
                    focus   the game was in the foreground
                  A check that could not be read is unknown and blocks, as a false one does.
    withdrawn     the play stopped after would_press: the pending press is dropped (the note says why)
    dropped       the play stopped before would_press: there was nothing to do
    too_late      the window was reached without a warning (lead skipped, a gap, or first seen past it)
    reached       the window's start was reached (animation time: not contact, not a deflect)
    unresolved    the play may have stopped in a gap, or its fight or instance ended; settle() adds end_of_input
Warnings of every other attack are recorded once per hit as not_supported. Every record has `sent: false`: A1 has no
code that can press anything. Player inputs are not read (`player_input: not_observed`); Wolf's animations are in the
session file. The decision path sees only the current and earlier samples (A0's invariant 1).
"""
import argparse
import csv
import ctypes
import json
import math
import struct
import sys
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from . import replay
from .threats import BossRow, Sample
from sekiro_analysis.gamelog import fights  # noqa: E402  (replay puts analysis/ on the path)

ATTACK = 3004               # Tomoe's Two-Hit Slash: common in the development logs, and often cut short
MAX_INTERVAL_S = 0.05       # three game frames: a longer wait since the sample before is not a fresh observation
SAMPLE_HZ = (60, 120)      # the read rates A1 supports; 60 is the default (owner, 2026-12-19)
FIELDS = ["t_perf", "t_unix", "who", "chr", "entity", "npc_param", "think_param", "locked", "hp", "hpmax", "post",
          "postmax", "x", "y", "z", "raw", "fg", "slot"]
TIMING_FIELDS = ["slot", "skipped", "t_plan", "t_start", "t_read_end", "t_decided", "cpu_s", "boss", "ring_changed"]
LIVE_ONLY = ("read_ms", "latency_ms")       # fields only a live run has; replay leaves them out
STATE_STATS = ("gaps", "stale", "out_of_order")


@dataclass(frozen=True)
class Frame:
    """One sample with what the policy checks besides the boss's animation: lock-on per entity and the foreground
    (True, False or None when not read), and, live, how long the read took and when it ended (perf_counter)."""
    sample: Sample
    locked: dict
    fg: bool | None
    read_s: float | None = None
    read_end: float | None = None


def _flag(value):
    return {"1": True, "0": False}.get(value or "", None)


def frame_of(index, t, rows, stats, read=(None, None)):
    """The frame of one sample's rows (dicts with the same t_perf). The boss rows are decoded as replay.to_samples
    decodes them, so the sample is A0's."""
    members, locked, fg = [], {}, None
    for row in rows:
        fg = _flag(row.get("fg")) if row.get("fg") not in (None, "") else fg
        if row.get("who") != "boss":
            continue
        if not row.get("raw"):
            stats["boss_rows_without_record"] += 1
            continue
        try:
            members.append(BossRow(int(row["entity"]), row["chr"], tuple(fights.entries(row["raw"]))))
        except (TypeError, ValueError, struct.error):
            stats["invalid_rows"] += 1
            continue
        locked[int(row["entity"])] = _flag(row.get("locked"))
    return Frame(Sample(index, t, tuple(members)), locked, fg, *read)


def frames(rows, stats):
    """Frames from log rows, one per run of rows with the same t_perf, numbered and timed as replay.to_samples does
    (t from the first sample). A row that cannot be read is counted in stats["invalid_rows"] and left out."""
    t0, key, t, group, index = None, None, None, [], 0
    for row in rows:
        if "who" not in row:
            raise ValueError("not a companion log: rows need a `who` column")
        try:
            if None in row or None in row.values():
                raise ValueError("incomplete row")
            now = float(row["t_perf"])
        except (TypeError, ValueError):
            stats["invalid_rows"] += 1
            continue
        if row["t_perf"] != key:
            if key is not None:
                yield frame_of(index, t, group, stats)
                index += 1
            t0 = now if t0 is None else t0
            key, t, group = row["t_perf"], now - t0, []
        group.append(row)
    if key is not None:
        yield frame_of(index, t, group, stats)


class Shadow:
    """The A1 policy over the A0 tracker: step(frame) returns that frame's records (see the module docstring)."""

    def __init__(self, tracker, attack=ATTACK, max_interval_s=MAX_INTERVAL_S):
        self.tracker, self.attack, self.max_interval_s = tracker, attack, max_interval_s
        self.prev_t = None
        self.pressed = {}           # threat -> its would_press record
        self.unsupported = set()    # threats of other attacks already recorded
        self.counts = Counter()

    def checks(self, frame, entity, interval_ok, read_ok):
        fresh = None if interval_ok is None else (interval_ok and read_ok)
        return {"locked": frame.locked.get(entity), "fresh": fresh, "focus": frame.fg}

    def step(self, frame):
        s = frame.sample
        interval_ok = None if self.prev_t is None else s.t - self.prev_t <= self.max_interval_s + 1e-9
        before = {k: self.tracker.stats[k] for k in STATE_STATS}
        events = self.tracker.step(s)
        if self.tracker.stats["out_of_order"] == before["out_of_order"]:
            self.prev_t = s.t
        read_ok = all(self.tracker.stats[k] == before[k] for k in STATE_STATS)
        out = []
        for e in events:
            self.counts[e.kind] += 1
            if e.hit is None:
                continue
            if e.anim != self.attack:
                if e.kind == "warning" and e.threat not in self.unsupported:
                    self.unsupported.add(e.threat)
                    out.append(self.record(e, "not_supported"))
                continue
            if e.kind == "candidate":
                out.append(self.record(e, "seen"))
            elif e.kind == "warning":
                checks = self.checks(frame, e.entity, interval_ok, read_ok)
                blocked = [k for k, v in checks.items() if v is not True]
                r = self.record(e, "would_press", press=not blocked, blocked=blocked, checks=checks)
                self.pressed[e.threat] = r
                out.append(r)
            elif e.kind == "late":
                out.append(self.record(e, "too_late"))
            elif e.kind == "reached":
                r = self.record(e, "reached")
                if e.threat in self.pressed:
                    r["after_press_ms"] = round((e.t - self.pressed[e.threat]["t"]) * 1000, 1)
                out.append(r)
            elif e.kind == "cancelled":
                out.append(self.record(e, "withdrawn" if e.threat in self.pressed else "dropped"))
            elif e.kind == "unresolved":
                out.append(self.record(e, "unresolved"))
        return out

    def settle(self):
        return [dict(self.record(e, "unresolved"), settlement=True) for e in self.tracker.settle()
                if e.hit is not None and e.anim == self.attack]

    @staticmethod
    def record(e, kind, **extra):
        return {"sample": e.sample, "t": round(e.t, 4), "kind": kind, "fight": e.fight, "entity": e.entity,
                "playback": e.playback, "anim": e.anim, "hit": e.hit, "window_s": e.window_s,
                "elapsed_s": None if e.elapsed_s is None else round(e.elapsed_s, 4),
                "to_go_ms": None if e.elapsed_s is None or e.window_s is None else round((e.window_s - e.elapsed_s) * 1000, 1),
                "note": e.note, **extra, "player_input": "not_observed", "sent": False}


def make_shadow(attack=ATTACK, lead_ms=100.0):
    return Shadow(replay.make_tracker(lead_ms), attack)


def run_frames(fs, shadow):
    """(online records, end-of-input records) of the frames."""
    out = []
    for f in fs:
        out += shadow.step(f)
    return out, shadow.settle()


def offline(log, attack=ATTACK, lead_ms=100.0):
    """(records, end-of-input records, stats, the shadow) of a recorded log. stats also counts the frames whose
    foreground was not read (focus_unknown) and keeps the intervals between samples (intervals_ms, not a count)."""
    stats = Counter()
    shadow = make_shadow(attack, lead_ms)
    fs = list(frames(replay.LogReader(log), stats))
    records, settled = run_frames(fs, shadow)
    stats.update(shadow.tracker.stats)
    stats["focus_unknown"] = sum(f.fg is None for f in fs)
    return records, settled, stats, shadow


def comparable(r):
    return {k: v for k, v in r.items() if k not in LIVE_ONLY}


def first_difference(live, offline_records):
    """None when a live run's records equal the replay's (live-only fields aside), else (position, live, replay)."""
    a, b = [comparable(r) for r in live], [comparable(r) for r in offline_records]
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i, x, y
    if len(a) != len(b):
        i = min(len(a), len(b))
        return i, a[i] if i < len(a) else None, b[i] if i < len(b) else None
    return None


def percentiles(values, ps=(50, 95, 99)):
    if not values:
        return {}
    v = sorted(values)
    out = {f"p{p}": round(v[min(len(v) - 1, max(0, -(-p * len(v) // 100) - 1))], 3) for p in ps}
    return {**out, "max": round(v[-1], 3), "n": len(v)}


def summarize(records, settled, stats, intervals_ms=(), latencies_ms=(), reads_ms=(), fg_unknown=0, frames_n=0):
    kinds = Counter(r["kind"] for r in [*records, *settled])
    pressed = [r for r in records if r["kind"] == "would_press"]
    return {"frames": frames_n, "records": dict(kinds),
            "would_press": {"total": len(pressed), "press": sum(r["press"] for r in pressed),
                            "blocked_by": dict(Counter(b for r in pressed for b in r["blocked"]))},
            "sent": sum(r["sent"] for r in records), "tracker": {k: stats[k] for k in sorted(stats)},
            "frame_interval_ms": percentiles(list(intervals_ms)), "read_ms": percentiles(list(reads_ms)),
            "decision_latency_ms": percentiles(list(latencies_ms)), "focus_unknown_frames": fg_unknown}


# ------------------------------------------------------------------------------------------------------------ live


def foreground_pid():
    """The process ID owning the foreground window, or None (user32 queries only; nothing is sent)."""
    try:
        user32 = ctypes.WinDLL("user32")
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value or None
    except (AttributeError, OSError):
        return None


@dataclass(frozen=True)
class ReadTiming:
    """One read of the live loop on the perf_counter clock: its planned slot and time, its start and end, and how many
    planned slots just before it were skipped."""
    slot: int
    plan: float
    start: float
    end: float
    skipped: int = 0


class Schedule:
    """Planned read times on a fixed grid, slot k at t0 + k / hz. After a read, the next slot is the one after it
    unless that one is more than half a period overdue; then it is the first slot that is not. The slots jumped over
    are counted as skipped: a slow read never turns into a burst of catch-up reads that would inflate the rate."""

    def __init__(self, hz, t0):
        if hz not in SAMPLE_HZ:
            raise ValueError(f"sample rate {hz} Hz: A1 supports {SAMPLE_HZ}")
        self.hz, self.period, self.t0 = hz, 1 / hz, t0

    def planned(self, slot):
        return self.t0 + slot * self.period

    def next_after(self, slot, now):
        """(next slot, slots skipped) after `slot`, given the clock now."""
        nxt = max(slot + 1, math.ceil((now - self.t0) / self.period - 0.5 - 1e-9))
        return nxt, nxt - slot - 1


class GameReader:
    """Frames of the running game, read as sekiro_state.py's `fights` logger reads them (one row for Wolf and one for
    each loaded boss placement), plus the foreground, on the slots of a Schedule. Read-only."""

    def __init__(self, game, ss, hz=60, clock=time.perf_counter, sleep=time.sleep):
        self.g, self.ss, self.hz, self.clock, self.sleep = game, ss, hz, clock, sleep

    def frames(self):
        g, ss = self.g, self.ss
        places = {v for v, w in ss.placement_ids().items() if any(x.startswith("entity") for x in w)}

        def raw_of(chr_ins):
            regs = dict(ss.module_regions(g, chr_ins)) if chr_ins else {}
            b = g.read(regs[ss.RAW_SLOT], ss.RAW_LEN) if ss.RAW_SLOT in regs else None
            return b.hex() if b else ""
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
        tracked, last_list = {}, -1.0
        sched = Schedule(self.hz, self.clock())
        slot, skipped = 0, 0
        while g.running():
            wait = sched.planned(slot) - self.clock()
            if wait > 0:
                self.sleep(wait)
            start = self.clock()
            if start - last_list > 1.0:
                tracked, last_list = {}, start
                for e in g.enemies():
                    ent = g.i32(e["chr"] + ss.ENTITY)
                    if ent in places:
                        tracked[e["chr"]] = (ent, g.i32(e["chr"] + ss.NPC_PARAM), g.i32(e["chr"] + ss.THINK_PARAM))
            pid = foreground_pid()
            fg = "" if pid is None else ("1" if pid == g.pid else "0")
            tp, tu = f"{start:.4f}", f"{time.time():.4f}"
            p = g.player() or {}
            pos = p.get("pos") or ("", "", "")
            rows = [dict(zip(FIELDS, [tp, tu, "wolf", f"{p['chr']:#x}" if p.get("chr") else "", "", "", "", "",
                                      p.get("hp", ""), p.get("hpmax", ""), p.get("post", ""), p.get("postmax", ""),
                                      *(f"{v:.3f}" if v != "" else "" for v in pos), raw_of(p.get("chr")), fg,
                                      slot]))]
            lock = g.lock_point()
            for c, (ent, npc, think) in tracked.items():
                b = g.character(c)
                if b is None:
                    continue
                locked = int(lock is not None and ss.dist(b["pos"], lock) < 3.0)
                rows.append(dict(zip(FIELDS, [tp, tu, "boss", f"{c:#x}", ent, npc, think, locked, b["hp"], b["hpmax"],
                                              b["post"], b["postmax"], *(f"{v:.3f}" for v in b["pos"]), raw_of(c), fg,
                                              slot])))
            rows = [{k: "" if v is None else str(v) for k, v in r.items()} for r in rows]
            yield rows, ReadTiming(slot, sched.planned(slot), start, self.clock(), skipped)
            slot, skipped = sched.next_after(slot, self.clock())


def boss_raws(rows, characters):
    """The animation records of the selected boss's rows of one read (empty when it is not loaded)."""
    out = []
    for r in rows:
        if r.get("who") == "boss" and r.get("entity", "").lstrip("-").isdigit() and int(r["entity"]) in characters:
            out.append(r.get("raw", ""))
    return tuple(out)


def rates(timings, cpu_s, hz):
    """The live run's sampling figures from its timing rows (dicts of TIMING_FIELDS as numbers): the rate overall and
    while the selected boss was loaded (read intervals over their seconds; a repeated read counts as a read), the
    rate at which the boss's animation record changed, skipped slots, how late reads started against their plan, how
    long reads and read-to-decision took, and the process's CPU time over the wall time."""
    starts = [t["t_start"] for t in timings]
    span = starts[-1] - starts[0] if len(starts) > 1 else 0.0
    fight_n, fight_s = 0, 0.0
    for a, b in zip(timings, timings[1:]):
        if a["boss"] and b["boss"]:
            fight_n, fight_s = fight_n + 1, fight_s + b["t_start"] - a["t_start"]
    changes = sum(b["ring_changed"] for a, b in zip(timings, timings[1:]) if a["boss"] and b["boss"])
    wall = timings[-1]["t_decided"] - timings[0]["t_start"] if timings else 0.0
    return {"sample_hz": hz,
            "actual_hz": {"overall": round((len(starts) - 1) / span, 2) if span else None,
                          "boss_loaded": round(fight_n / fight_s, 2) if fight_s else None},
            "boss_loaded_s": round(fight_s, 3),
            "ring_changes_per_s": round(changes / fight_s, 2) if fight_s else None,
            "skipped_slots": sum(t["skipped"] for t in timings),
            "start_late_ms": percentiles([(t["t_start"] - t["t_plan"]) * 1000 for t in timings]),
            "read_interval_ms": percentiles([(b - a) * 1000 for a, b in zip(starts, starts[1:])]),
            "read_duration_ms": percentiles([(t["t_read_end"] - t["t_start"]) * 1000 for t in timings]),
            "read_to_decision_ms": percentiles([(t["t_decided"] - t["t_start"]) * 1000 for t in timings]),
            "cpu": {"process_s": round(cpu_s, 3), "wall_s": round(wall, 3),
                    "percent_of_one_core": round(100 * cpu_s / wall, 1) if wall > 0 else None,
                    "measures": "this Python process: reading, decisions and writing (time.process_time)"},
            "game_frame_time": "not_measured"}


def run_live(reader, out, attack=ATTACK, lead_ms=100.0, say=print, clock=time.perf_counter, hz=60,
             cpu_clock=time.process_time):
    """One session: every frame of `reader` (rows, ReadTiming) through the shadow, written as it goes. Returns the
    summary."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rid = time.strftime("%Y-%m-%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
    paths = {k: out / f"{k}_{rid}.{ext}" for k, ext in (("session", "csv"), ("decisions", "jsonl"), ("timing", "csv"),
                                                         ("summary", "json"))}
    shadow, stats = make_shadow(attack, lead_ms), Counter()
    records, intervals, latencies, reads, fg_unknown, n, t0, prev = [], [], [], [], 0, 0, None, None
    timings, last_raws, cpu0 = [], None, cpu_clock()
    say(f"shadow {rid}: attack {attack}, lead {lead_ms:g} ms, {hz} Hz; nothing is sent; writing to {out}")
    with open(paths["session"], "w", newline="", encoding="utf-8") as sf, \
            open(paths["decisions"], "w", encoding="utf-8") as df, \
            open(paths["timing"], "w", newline="", encoding="utf-8") as tf:
        w, tw = csv.DictWriter(sf, FIELDS), csv.DictWriter(tf, TIMING_FIELDS)
        w.writeheader()
        tw.writeheader()
        try:
            for rows, rt in reader.frames():
                w.writerows(rows)
                now = float(rows[0]["t_perf"])
                t0 = now if t0 is None else t0
                frame = frame_of(n, now - t0, rows, stats, (rt.end - rt.start, rt.end))
                recs = shadow.step(frame)
                done = clock()
                raws = boss_raws(rows, replay.BOSS.characters)
                timing = {"slot": rt.slot, "skipped": rt.skipped, "t_plan": rt.plan, "t_start": rt.start,
                          "t_read_end": rt.end, "t_decided": done, "cpu_s": cpu_clock() - cpu0, "boss": int(bool(raws)),
                          "ring_changed": int(bool(raws) and last_raws is not None and raws != last_raws)}
                last_raws = raws or None
                timings.append(timing)
                tw.writerow({k: f"{v:.6f}" if isinstance(v, float) else v for k, v in timing.items()})
                if prev is not None:
                    intervals.append((now - prev) * 1000)
                prev, n = now, n + 1
                reads.append((rt.end - rt.start) * 1000)
                fg_unknown += frame.fg is None
                for r in recs:
                    r["read_ms"], r["latency_ms"] = round((rt.end - rt.start) * 1000, 3), round((done - rt.end) * 1000, 3)
                    latencies.append(r["latency_ms"])
                    df.write(json.dumps(r) + "\n")
                    if r["kind"] in ("would_press", "withdrawn", "too_late"):
                        say(f"  {r['t']:9.3f} s  {r['kind']:<11} {r['anim']} hit {r['hit']}  to go {r['to_go_ms']} ms"
                            + (f"  press {r['press']} blocked {r['blocked']}" if r["kind"] == "would_press" else "")
                            + (f"  ({r['note']})" if r["note"] else ""))
                records += recs
                if n % 3600 == 0:
                    sf.flush()
                    df.flush()
                    tf.flush()
        except KeyboardInterrupt:
            pass
        settled = shadow.settle()
        for r in settled:
            df.write(json.dumps(r) + "\n")
    stats.update(shadow.tracker.stats)
    summary = {"id": rid, "attack": attack, "lead_ms": lead_ms, "files": {k: p.name for k, p in paths.items()},
               **summarize(records, settled, stats, intervals, latencies, reads, fg_unknown, n),
               **rates(timings, cpu_clock() - cpu0, hz)}
    paths["summary"].write_text(json.dumps(summary, indent=1), encoding="utf-8")
    say(json.dumps(summary, indent=1))
    return summary


def live(out, attack, lead_ms, hz=60):
    sys.path.insert(0, str(replay.REPO / "research/game_state"))
    import sekiro_state as ss       # Windows only; read-only (its docstring)
    print("waiting for sekiro.exe ...", flush=True)
    while True:
        try:
            g = ss.Game()
            break
        except SystemExit:
            time.sleep(3)
    if not g.version_ok():
        raise SystemExit("sekiro.exe is not version 1.06, which the reader was built for: nothing recorded")
    run_live(GameReader(g, ss, hz), out, attack, lead_ms, say=lambda s: print(s, flush=True), hz=hz)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m research.sekiro_agent.shadow", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    lv = sub.add_parser("live", help="the running game, read-only")
    lv.add_argument("--out", required=True, help="a folder outside the repository")
    lv.add_argument("--sample-hz", type=int, choices=SAMPLE_HZ, default=60, help="reads per second (default 60)")
    rp = sub.add_parser("replay", help="a recorded log or session file")
    rp.add_argument("--log", required=True)
    rp.add_argument("--write", help="write the records to this .jsonl")
    rp.add_argument("--decisions", help="a live run's decisions_<id>.jsonl to compare with")
    for p in (lv, rp):
        p.add_argument("--attack", type=int, default=ATTACK, help=f"the one attack the policy handles (default {ATTACK})")
        p.add_argument("--lead-ms", type=float, default=100.0, help="warning lead in animation time (default 100)")
    a = ap.parse_args(argv)
    if a.mode == "live":
        live(a.out, a.attack, a.lead_ms, a.sample_hz)
        return 0
    records, settled, stats, _ = offline(a.log, a.attack, a.lead_ms)
    fg_unknown = stats.pop("focus_unknown")
    print(json.dumps(summarize(records, settled, stats, fg_unknown=fg_unknown, frames_n=stats["samples"]), indent=1))
    if a.write:
        Path(a.write).write_text("".join(json.dumps(r) + "\n" for r in [*records, *settled]), encoding="utf-8")
    if a.decisions:
        live_records = [json.loads(x) for x in Path(a.decisions).read_text(encoding="utf-8").splitlines() if x.strip()]
        diff = first_difference(live_records, [*records, *settled])
        if diff is None:
            print(f"the live run's {len(live_records)} records equal the replay's")
        else:
            i, x, y = diff
            print(f"first difference at record {i}:\n  live   {x}\n  replay {y}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
