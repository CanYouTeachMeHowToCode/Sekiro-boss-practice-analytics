"""A1 shadow mode (HISTORY.md; ARCHITECTURE.md section 4): the A0 tracker on the running game, read-only, with what the
agent would do recorded and never done.

    python -m research.sekiro_agent.shadow live --out <dir> [--sample-hz 60|120] [--attack 3004] [--lead-ms 100]
    python -m research.sekiro_agent.shadow replay --log <log.csv[.gz]> [--attack 3004] [--lead-ms 100]
        [--write <decisions.jsonl>] [--decisions <a live run's decisions.jsonl>]
    python -m research.sekiro_agent.shadow check --out <dir> [--id <session id>]

Run from the repository root. `live` waits for sekiro.exe 1.06 and reads Wolf and the boss placements 60 or 120 times
a second (--sample-hz, default 60) through research/game_state/sekiro_state.py (the process opened for reading only,
ReadProcessMemory; nothing written, nothing injected). Reads keep to planned slots, slot k at k / hz seconds after the
first: a slot more than half a period overdue is skipped and counted, never caught up in a burst (Schedule). Each
sample goes to ThreatTracker.step() as in A0, then to the policy below. One run of the game writes, into --out (keep
it outside the repository):
    session_<id>.csv        the rows it consumed: the companion log's columns plus `fg` (the game in the foreground),
                            `slot` (the read's planned slot; sampling.py splits a session by it) and `age_ms` (the
                            observation's age when the policy checked it)
    decisions_<id>.jsonl    one record per decision or change of one, with the clock times of the live run
    timing_<id>.csv         one row per read: its sample number and slot, slots skipped before it, planned time,
                            start, end of the read, the policy's check, end of the decision (perf_counter seconds),
                            the process's CPU time, whether the selected boss's animation record changed
    summary_<id>.json       counts, the checks that blocked, latencies, rates, CPU, what could not be read
`replay` runs the same steps over a recorded log, a session file or any companion log; --decisions compares them with
a live run's records and reports the first sample where they differ. `check --out <dir>` checks a live run end to end:
its four files, nothing sent, timing against the session, the replay, the attack hit by hit, and the paired report.

The policy (owner, 2026-12-19): one attack, by default Tomoe's 3004 (Two-Hit Slash). For each of its hits:
    seen          the candidate: a play of the attack was seen
    would_press   the warning (the hit's window is within the lead): the frame on which the agent would press guard
                  for a deflect. `press` is true only when every check passed; `blocked` lists the others:
                    locked  the boss is locked on (a row of the selected boss's entity says locked = 1)
                    fresh   the sample came within MAX_INTERVAL_S of the one before, and the tracker saw no gap,
                            stale or out-of-order read on it
                    age     the observation was at most MAX_AGE_S old when the policy checked it (from the read's
                            start; live runs write it into the session as `age_ms`, so a replay checks the same
                            value; a log without it has an unknown age)
                    focus   the game was in the foreground
                  A check that could not be read is unknown and blocks, as a false one does.
    withdrawn     the play stopped after would_press: the pending press is dropped (the note says why)
    dropped       the play stopped before would_press: there was nothing to do
    too_late      the window was reached without a warning (lead skipped, a gap, or first seen past it)
    reached       the window's start was reached (animation time: not contact, not a deflect); after a would_press
                  it carries after_warning_ms and warning_press (whether that warning was allowed)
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
MAX_AGE_S = 0.05            # the same scale for the observation's own age when checked (review, 2026-12-19)
SAMPLE_HZ = (60, 120)      # the read rates A1 supports; 60 is the default (owner, 2026-12-19)
FIELDS = ["t_perf", "t_unix", "who", "chr", "entity", "npc_param", "think_param", "locked", "hp", "hpmax", "post",
          "postmax", "x", "y", "z", "raw", "fg", "slot", "age_ms"]
TIMING_FIELDS = ["sample", "slot", "skipped", "t_plan", "t_start", "t_read_end", "t_check", "t_decided", "cpu_s", "boss",
                 "ring_changed"]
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
    slot: int | None = None         # the read's planned slot (sessions); None for logs without one
    age_ms: float | None = None     # the observation's age when checked (sessions); None: unknown


def _flag(value):
    return {"1": True, "0": False}.get(value or "", None)


def _number(value, kind):
    try:
        return None if value in (None, "") else kind(value)
    except ValueError:
        return None


def frame_of(index, t, rows, stats, read=(None, None)):
    """The frame of one sample's rows (dicts with the same t_perf). The boss rows are decoded as replay.to_samples
    decodes them, so the sample is A0's. The slot and the age come from the rows, as written by a live run."""
    members, locked, fg, slot, age = [], {}, None, None, None
    for row in rows:
        fg = _flag(row.get("fg")) if row.get("fg") not in (None, "") else fg
        slot = _number(row.get("slot"), int) if slot is None else slot
        age = _number(row.get("age_ms"), float) if age is None else age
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
    return Frame(Sample(index, t, tuple(members)), locked, fg, *read, slot=slot, age_ms=age)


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

    def __init__(self, tracker, attack=ATTACK, max_interval_s=MAX_INTERVAL_S, max_age_s=MAX_AGE_S):
        self.tracker, self.attack, self.max_interval_s, self.max_age_ms = tracker, attack, max_interval_s, max_age_s * 1000
        self.prev_t = None
        self.pressed = {}           # threat -> its would_press record
        self.unsupported = set()    # threats of other attacks already recorded
        self.counts = Counter()

    def checks(self, frame, entity, interval_ok, read_ok):
        fresh = None if interval_ok is None else (interval_ok and read_ok)
        age = None if frame.age_ms is None else frame.age_ms <= self.max_age_ms + 1e-9
        return {"locked": frame.locked.get(entity), "fresh": fresh, "age": age, "focus": frame.fg}

    def step(self, frame):
        s = frame.sample
        interval_ok = None if self.prev_t is None else s.t - self.prev_t <= self.max_interval_s + 1e-9
        interval_ms = None if self.prev_t is None else round((s.t - self.prev_t) * 1000, 1)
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
                r = self.record(e, "would_press", press=not blocked, blocked=blocked, checks=checks,
                                interval_ms=interval_ms, age_ms=frame.age_ms)
                self.pressed[e.threat] = r
                out.append(r)
            elif e.kind == "late":
                out.append(self.record(e, "too_late"))
            elif e.kind == "reached":
                r = self.record(e, "reached")
                w = self.pressed.get(e.threat)
                if w is not None:       # after its warning, allowed or not (before 2026-12-19: `after_press_ms`)
                    r["after_warning_ms"] = round((e.t - w["t"]) * 1000, 1)
                    r["warning_press"] = w["press"]
                out.append(r)
            elif e.kind == "cancelled":
                out.append(self.record(e, "withdrawn" if e.threat in self.pressed else "dropped"))
            elif e.kind == "unresolved":
                out.append(self.record(e, "unresolved"))
        for r in out:
            r["slot"] = frame.slot
        return out

    def settle(self):
        return [dict(self.record(e, "unresolved"), settlement=True, slot=None) for e in self.tracker.settle()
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


# ------------------------------------------------------------------------------------------------- one attack, per hit


def attack_hits(records, attack=ATTACK):
    """What happened to each hit of `attack` in decision records (live or replayed), keyed by fight, entity, playback,
    animation and hit. Records written before 2026-12-19 have `after_press_ms`, which meant after any warning."""
    out = {}
    for r in records:
        if r.get("anim") != attack or r.get("hit") is None:
            continue
        key = (r["fight"], r["entity"], r["playback"], r["anim"], r["hit"])
        h = out.setdefault(key, {"key": key, "hit": r["hit"], "t": r["t"], "kinds": Counter(), "press": None,
                                 "blocked": [], "to_go_ms": None, "age_ms": None, "interval_ms": None,
                                 "after_warning_ms": None})
        h["kinds"][r["kind"]] += 1
        if r["kind"] == "would_press" and h["kinds"]["would_press"] == 1:
            h.update(press=r["press"], blocked=r["blocked"], to_go_ms=r["to_go_ms"], age_ms=r.get("age_ms"),
                     interval_ms=r.get("interval_ms"), warned_t=r["t"])
        elif r["kind"] == "reached":
            h["after_warning_ms"] = r.get("after_warning_ms", r.get("after_press_ms"))
    return out


HIT_COLUMNS = ("seen", "would_press", "allowed", "blocked", "reached", "reached_after_allowed", "reached_after_blocked",
               "withdrawn", "dropped", "too_late", "unresolved", "duplicate_would_press")


def hit_table(hits):
    """Per hit number and in all: plays seen, warned, allowed or blocked (with each reason; one warning can have
    several), reached after an allowed or a blocked warning, withdrawn, dropped, too late, unresolved."""
    rows = {}
    for h in sorted(hits.values(), key=lambda h: h["hit"]):
        for key in (h["hit"], "all"):
            c = rows.setdefault(key, Counter())
            k = h["kinds"]
            c["seen"] += bool(k["seen"])
            c["would_press"] += bool(k["would_press"])
            c["duplicate_would_press"] += max(0, k["would_press"] - 1)
            c["allowed"] += h["press"] is True
            c["blocked"] += h["press"] is False
            for b in h["blocked"]:
                c[f"blocked_by_{b}"] += 1
            c["reached"] += bool(k["reached"])
            c["reached_after_allowed"] += bool(k["reached"]) and h["press"] is True
            c["reached_after_blocked"] += bool(k["reached"]) and h["press"] is False
            for kind in ("withdrawn", "dropped", "too_late", "unresolved"):
                c[kind] += bool(k[kind])
    return rows


def format_hit_table(rows, attack):
    lines = [f"attack {attack}, per hit:", "  hit  " + " ".join(f"{c:>13}" for c in HIT_COLUMNS) + "  blocked by"]
    for key in sorted((k for k in rows if k != "all")) + (["all"] if "all" in rows else []):
        c = rows[key]
        why = ", ".join(f"{k[11:]} {v}" for k, v in sorted(c.items()) if k.startswith("blocked_by_")) or "-"
        lines.append(f"  {key!s:<4} " + " ".join(f"{c[col]:>13}" for col in HIT_COLUMNS) + f"  {why}")
    if not rows:
        lines.append("  (no play of the attack)")
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------ check a live run

PASS, NOT_COVERED, PROBLEM = "pass", "valid_but_attack_not_covered", "capture_or_replay_problem"


def check(out, rid=None, paired_out=None, say=print):
    """A live run checked end to end: its four files, nothing sent, the timing file against the session, the replay
    record by record, the target and the foreground read, no duplicate or stale allowed warning, the attack hit by
    hit, and the same-fight paired report. Returns the result (also written to check_<id>.json):
        pass                          at least one hit of the attack was allowed (press true) and then reached
        valid_but_attack_not_covered  the data is sound but no hit of the attack gave that (the reason says why)
        capture_or_replay_problem     something above failed; the problems are listed in the order found"""
    from . import sampling      # sampling imports this module
    out, problems, notes = Path(out), [], []
    found = sorted(out.glob(f"summary_{rid}.json" if rid else "summary_*.json"), key=lambda p: p.stat().st_mtime)
    if not found:
        return _verdict(out, None, PROBLEM, ["no summary_<id>.json: the live run did not end normally"], notes, {}, say)
    if len(found) > 1:
        notes.append(f"{len(found)} sessions in the folder; checked the latest")
    summary = json.loads(found[-1].read_text(encoding="utf-8"))
    rid, attack, lead = summary["id"], summary["attack"], summary["lead_ms"]
    files = {k: out / v for k, v in summary["files"].items()}
    missing = [k for k in ("session", "decisions", "timing", "summary") if k not in files or not files[k].is_file()]
    if missing:
        return _verdict(out, rid, PROBLEM, [f"missing files: {missing}"], notes, {}, say)
    live = [json.loads(x) for x in files["decisions"].read_text(encoding="utf-8").splitlines() if x.strip()]
    if summary.get("sent") != 0 or any(r.get("sent") is not False for r in live):
        problems.append("a record or the summary says something was sent")
    if summary.get("frames", 0) < 1:
        problems.append("no frame was read")
    reader = replay.LogReader(files["session"])
    reads, key = [], None
    for row in reader:
        if row.get("t_perf") != key:
            key = row.get("t_perf")
            reads.append(row.get("slot"))
    if reader.truncated:
        problems.append(f"the session file is cut: {reader.error}")
    with open(files["timing"], newline="", encoding="utf-8") as fh:
        timing = list(csv.DictReader(fh))
    slots = [int(t["slot"]) for t in timing]
    if len(timing) != summary.get("frames"):
        problems.append(f"timing has {len(timing)} reads, the summary {summary.get('frames')}")
    if [int(t["sample"]) for t in timing] != list(range(len(timing))):
        problems.append("timing's sample numbers are not 0, 1, 2, ...")
    if any(b <= a for a, b in zip(slots, slots[1:])):
        problems.append("timing's slots do not increase")
    skips = [int(t["skipped"]) for t in timing]
    if slots and skips != [slots[0]] + [b - a - 1 for a, b in zip(slots, slots[1:])]:
        problems.append("skipped slots do not match the gaps between slots")
    if [str(x) for x in slots] != reads:
        problems.append("the session's slots differ from timing's")
    records, settled, _, _ = offline(files["session"], attack, lead)
    diff = first_difference(live, [*records, *settled])
    if diff is not None:
        problems.append(f"the replay differs at record {diff[0]}: live {diff[1]} / replay {diff[2]}")
    boss_reads = sum(int(t["boss"]) for t in timing)
    if not boss_reads:
        problems.append(f"the selected boss (entities {sorted(replay.BOSS.characters)}) was never read")
    if summary.get("frames") and summary.get("focus_unknown_frames") == summary["frames"]:
        problems.append("the foreground was never read")
    hits = attack_hits(live, attack)
    table = hit_table(hits)
    allc = table.get("all", Counter())
    if allc["duplicate_would_press"]:
        problems.append(f"{allc['duplicate_would_press']} duplicate would_press for one hit")
    limit_age, limit_int = MAX_AGE_S * 1000, MAX_INTERVAL_S * 1000
    stale = [r for r in live if r["kind"] == "would_press" and r["press"] and
             (r["blocked"] or r.get("age_ms") is None or r["age_ms"] > limit_age + 1e-9 or
              r.get("interval_ms") is None or r["interval_ms"] > limit_int + 1e-9)]
    if stale:
        problems.append(f"{len(stale)} allowed warning(s) with a failed or unknown check, first {stale[0]}")
    paired_dir = Path(paired_out) if paired_out else out / f"paired_{rid}"
    try:
        sampling.write_paired(sampling.paired(files["session"], lead), paired_dir)
    except (ValueError, OSError) as exc:
        problems.append(f"the paired comparison failed: {exc}")
    good = [h for h in hits.values() if h["press"] is True and h["kinds"]["reached"]]
    details = {"session": rid, "sample_hz": summary.get("sample_hz"), "actual_hz": summary.get("actual_hz"),
               "frames": summary.get("frames"), "boss_reads": boss_reads, "skipped_slots": sum(skips),
               "observation_age_ms": summary.get("observation_age_ms"),
               "read_to_decision_ms": summary.get("read_to_decision_ms"),
               "reader_could_not_read": summary.get("reader_could_not_read"), "records": len(live),
               "attack": attack, "per_hit": {str(k): dict(v) for k, v in table.items()},
               "allowed_then_reached": [{k: h.get(k) for k in ("key", "warned_t", "to_go_ms", "age_ms", "interval_ms",
                                                              "after_warning_ms")} for h in good],
               "paired_report": str(paired_dir / "paired_report.md")}
    say(format_hit_table(table, attack))
    if problems:
        return _verdict(out, rid, PROBLEM, problems, notes, details, say)
    if good:
        return _verdict(out, rid, PASS, [f"{len(good)} hit(s) of {attack} allowed, then reached"], notes, details, say)
    if not hits:
        why = f"{attack} was never seen"
    elif not allc["would_press"]:
        why = f"every play of {attack} stopped before a warning ({allc['dropped']} dropped)"
    elif not allc["allowed"]:
        why = "every warning was blocked: " + ", ".join(f"{k[11:]} {v}" for k, v in sorted(allc.items())
                                                       if k.startswith("blocked_by_"))
    else:
        why = f"{allc['allowed']} allowed warning(s), none reached (withdrawn {allc['withdrawn']})"
    return _verdict(out, rid, NOT_COVERED, [why], notes, details, say)


def _verdict(out, rid, verdict, reasons, notes, details, say):
    result = {"verdict": verdict, "reasons": reasons, "notes": notes, **details}
    if rid:
        (Path(out) / f"check_{rid}.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    say(json.dumps({k: result[k] for k in result if k != "per_hit"}, indent=1, default=str))
    say(f"verdict: {verdict}" + "".join(f"\n  - {r}" for r in reasons))
    return result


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
    """Planned read times on a fixed grid, slot k at t0 + k / hz. The slot to read is the one after the last read
    unless that one is more than half a period overdue; then it is the first slot that is not. It is chosen again on
    every wake-up (wait_for_slot), so neither a slow read nor a late wake-up turns into a burst of catch-up reads. The
    slots jumped over are skipped: the gap between two read slots, minus one, counted once."""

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

    def wait_for_slot(self, prev, clock, sleep):
        """(slot, start): the slot to read after `prev` (None before the first read), sleeping until it is due. After
        every sleep the slot is chosen again from the clock, so an overslept slot is skipped, not read late."""
        while True:
            now = clock()
            slot, _ = self.next_after(-1 if prev is None else prev, now)
            wait = self.planned(slot) - now
            if wait <= 0:
                return slot, now
            sleep(wait)


class GameReader:
    """Frames of the running game, read as sekiro_state.py's `fights` logger reads them (one row for Wolf and one for
    each loaded boss placement), plus the foreground, on the slots of a Schedule. Read-only. It looks for new placements once a
    second, and every look_s while none that it knows is locked on."""

    def __init__(self, game, ss, hz=60, clock=time.perf_counter, sleep=time.sleep, look_s=1.0):
        self.g, self.ss, self.hz, self.clock, self.sleep, self.look_s = game, ss, hz, clock, sleep, look_s
        self.diag = Counter()       # what could not be read: boss_record_missing, boss_position_missing

    def frames(self):
        g, ss = self.g, self.ss
        places = {v for v, w in ss.placement_ids().items() if any(x.startswith("entity") for x in w)}

        def raw_of(chr_ins):
            regs = dict(ss.module_regions(g, chr_ins)) if chr_ins else {}
            b = g.read(regs[ss.RAW_SLOT], ss.RAW_LEN) if ss.RAW_SLOT in regs else None
            return b.hex() if b else ""
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
        tracked, last_list, held = {}, -1.0, False
        sched = Schedule(self.hz, self.clock())
        prev = None
        while g.running():
            slot, start = sched.wait_for_slot(prev, self.clock, self.sleep)
            skipped = slot - (0 if prev is None else prev + 1)
            if start - last_list > (1.0 if held else self.look_s):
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
                if b is None:                   # the placement could not be read: no row, the tracker sees no boss
                    self.diag["boss_record_missing"] += 1
                    continue
                if b.get("pos") is None:        # its animation still counts; lock-on unknown, so it blocks
                    self.diag["boss_position_missing"] += 1
                    locked, xyz = "", ("", "", "")
                else:
                    locked = int(lock is not None and ss.dist(b["pos"], lock) < 3.0)
                    xyz = tuple(f"{v:.3f}" for v in b["pos"])
                rows.append(dict(zip(FIELDS, [tp, tu, "boss", f"{c:#x}", ent, npc, think, locked, b.get("hp"),
                                              b.get("hpmax"), b.get("post"), b.get("postmax"), *xyz, raw_of(c), fg,
                                              slot])))
            rows = [{k: "" if v is None else str(v) for k, v in r.items()} for r in rows]
            held = any(r["locked"] == "1" for r in rows)
            yield rows, ReadTiming(slot, sched.planned(slot), start, self.clock(), skipped)
            prev = slot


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
    timings, last_raws, cpu0, ages = [], None, cpu_clock(), []
    say(f"shadow {rid}: attack {attack}, lead {lead_ms:g} ms, {hz} Hz; nothing is sent; writing to {out}")
    with open(paths["session"], "w", newline="", encoding="utf-8") as sf, \
            open(paths["decisions"], "w", encoding="utf-8") as df, \
            open(paths["timing"], "w", newline="", encoding="utf-8") as tf:
        w, tw = csv.DictWriter(sf, FIELDS), csv.DictWriter(tf, TIMING_FIELDS)
        w.writeheader()
        tw.writeheader()
        try:
            for rows, rt in reader.frames():
                now = float(rows[0]["t_perf"])
                t0 = now if t0 is None else t0
                t_check = clock()           # the observation's age at the check, written so a replay checks the same
                age = f"{(t_check - rt.start) * 1000:.3f}"
                rows = [dict(r, age_ms=age) for r in rows]
                frame = frame_of(n, now - t0, rows, stats, (rt.end - rt.start, rt.end))
                recs = shadow.step(frame)
                done = clock()
                w.writerows(rows)           # after the decision: writing never delays it
                ages.append(float(age))
                raws = boss_raws(rows, replay.BOSS.characters)
                timing = {"sample": n, "slot": rt.slot, "skipped": rt.skipped, "t_plan": rt.plan, "t_start": rt.start,
                          "t_read_end": rt.end, "t_check": t_check, "t_decided": done, "cpu_s": cpu_clock() - cpu0,
                          "boss": int(bool(raws)),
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
               **rates(timings, cpu_clock() - cpu0, hz), "observation_age_ms": percentiles(ages),
               "reader_could_not_read": dict(getattr(reader, "diag", {}))}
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
    ck = sub.add_parser("check", help="check a live run end to end")
    ck.add_argument("--out", required=True, help="the live run's folder")
    ck.add_argument("--id", help="the session id (default: the latest in the folder)")
    ck.add_argument("--paired-out", help="where to write the paired report (default: <out>/paired_<id>)")
    for p in (lv, rp):
        p.add_argument("--attack", type=int, default=ATTACK, help=f"the one attack the policy handles (default {ATTACK})")
        p.add_argument("--lead-ms", type=float, default=100.0, help="warning lead in animation time (default 100)")
    a = ap.parse_args(argv)
    if a.mode == "live":
        live(a.out, a.attack, a.lead_ms, a.sample_hz)
        return 0
    if a.mode == "check":
        return 0 if check(a.out, a.id, a.paired_out)["verdict"] != PROBLEM else 1
    records, settled, stats, _ = offline(a.log, a.attack, a.lead_ms)
    fg_unknown = stats.pop("focus_unknown")
    print(json.dumps(summarize(records, settled, stats, fg_unknown=fg_unknown, frames_n=stats["samples"]), indent=1))
    print(format_hit_table(hit_table(attack_hits([*records, *settled], a.attack)), a.attack))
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
