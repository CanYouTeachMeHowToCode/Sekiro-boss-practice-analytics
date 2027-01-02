"""A0 offline replay: feed a game-state log to the threat tracker one sample at a time (HISTORY.md).

    python -m research.sekiro_agent.replay --log backend/tests/data/tomoe_mortal_blade.csv.gz --lead-ms 100
        [--events] [--check-prefixes]

Run from the repository root. The log is the companion format (analysis/sekiro_analysis/gamelog/fights.py): rows with
the same t_perf form one sample, in the order they were written. The boss is bosses.TOMOE, found by entity; its windows
are attribution.tables(bosses.TOMOE).windows (the raw CSV values), limited to the animations of its approved action
table. Reading reuses fights.open_log and fights.entries; nothing of the completed-fight analysis is used.

--events prints every online event; --check-prefixes replays every prefix of the log from scratch and compares its
events with the same prefix of the full run (the end-of-input settlement is not part of either).
"""
import argparse
import csv
import hashlib
import struct
import subprocess
import sys
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .threats import BossRow, Sample, ThreatTracker

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "analysis"))      # as the research scripts do; production code never imports this
from sekiro_analysis.gamelog import attribution, bosses, fights  # noqa: E402

BOSS = bosses.TOMOE


class LogReader:
    """The rows of a log, one at a time (plain CSV or .gz). A stream that ends early is read up to the cut and marked
    truncated; the rows before it are kept."""

    def __init__(self, path):
        self.path = Path(path)
        self.truncated = False
        self.error = ""

    def __iter__(self):
        try:
            with fights.open_log(self.path) as fh:
                yield from csv.DictReader(fh)
        except (EOFError, OSError, zlib.error, csv.Error, UnicodeDecodeError) as exc:
            self.truncated = True
            self.error = f"{type(exc).__name__}: {exc}"


def to_samples(rows, stats):
    """Samples from log rows (dicts), one per run of rows with the same t_perf. Only boss rows are decoded; a row that
    cannot be read is counted in stats["invalid_rows"] (stats["last_row_invalid"] says whether it was the last)."""
    t0, key, t, members, index = None, None, None, [], 0
    for row in rows:
        stats["last_row_invalid"] = 0
        if "who" not in row:
            raise ValueError("not a companion log: rows need a `who` column")
        try:
            if None in row or None in row.values():     # fewer or more fields than the header: a cut line
                raise ValueError("incomplete row")
            tp = row["t_perf"]
            now = float(tp)
        except (TypeError, ValueError):
            stats["invalid_rows"] += 1
            stats["last_row_invalid"] = 1
            continue
        if tp != key:
            if key is not None:
                yield Sample(index, t, tuple(members))
                index += 1
            t0 = now if t0 is None else t0
            key, t, members = tp, now - t0, []
        if row["who"] != "boss":
            continue
        if not row.get("raw"):
            stats["boss_rows_without_record"] += 1
            continue
        try:
            members.append(BossRow(int(row["entity"]), row["chr"], tuple(fights.entries(row["raw"]))))
        except (TypeError, ValueError, struct.error):
            stats["invalid_rows"] += 1
            stats["last_row_invalid"] = 1
    if key is not None:
        yield Sample(index, t, tuple(members))


def melee_table(boss=BOSS):
    """((character, animation) -> ((hit, earliest window start), ...) sorted by start, unlisted keys): the boss's melee
    (kind `attack`) windows, one per hit number, for the animations its approved action table lists."""
    t = attribution.tables(boss)
    chars = set(boss.characters.values())
    hits = {}
    for (char, anim), rows in t.windows.items():
        if char not in chars:
            continue
        for kind, hit, start, _end in rows:
            if kind == "attack":
                h = hits.setdefault((char, anim), {})
                h[int(hit)] = min(start, h.get(int(hit), start))
    listed = (lambda k: k in t.action) if t.action else (lambda k: True)
    melee = {k: tuple(sorted(v.items(), key=lambda hv: (hv[1], hv[0]))) for k, v in hits.items() if listed(k)}
    return melee, frozenset(k for k in hits if not listed(k))


def make_tracker(lead_ms, boss=BOSS, eps=None):
    melee, unlisted = melee_table(boss)
    extra = {} if eps is None else {"eps": eps}
    return ThreatTracker(boss.characters, boss.attempt, melee, unlisted, lead_ms / 1000, fights.GONE, **extra)


def replay(samples, tracker):
    """(online events, end-of-input settlement)."""
    events = []
    for s in samples:
        events += tracker.step(s)
    return events, tracker.settle()


def prefix_divergence(samples, lead_ms, eps=None):
    """None when every prefix of `samples`, replayed from scratch, gives the full run's events up to that sample;
    otherwise (prefix length, the prefix's events, the full run's events up to it)."""
    full, _ = replay(samples, make_tracker(lead_ms, eps=eps))
    for k in range(1, len(samples) + 1):
        got, _ = replay(samples[:k], make_tracker(lead_ms, eps=eps))
        last = samples[k - 1].index
        want = [e for e in full if e.sample <= last]
        if got != want:
            return k, got, want
    return None


def sha256(path, text=False):
    data = Path(path).read_bytes()
    if text:                        # the checkout's line endings must not change a table's identity
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def git(*args):
    try:
        out = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


@dataclass
class Run:
    log: Path
    lead_ms: float
    events: list
    settlement: list
    stats: Counter
    truncated: bool
    error: str
    samples: list = field(repr=False, default_factory=list)


def run(log, lead_ms, eps=None):
    reader, stats = LogReader(log), Counter()
    samples = list(to_samples(reader, stats))
    tracker = make_tracker(lead_ms, eps=eps)
    events, settlement = replay(samples, tracker)
    stats.update(tracker.stats)
    truncated = reader.truncated or bool(stats["last_row_invalid"])
    return Run(Path(log), lead_ms, events, settlement, stats, truncated, reader.error, samples)


def counts(events, settlement):
    k = Counter(e.kind for e in events)
    return {"candidates": k["candidate"], "warnings": k["warning"], "reached": k["reached"], "late": k["late"],
            "cancelled": k["cancelled"],
            "cancelled_after_warning": sum(e.kind == "cancelled" and "after_warning" in e.note for e in events),
            "unresolved": k["unresolved"] + len(settlement), "unlisted_playbacks": k["unlisted"]}


def threats(events, settlement):
    """threat -> {kind: first event of that kind}, in the order the candidates appeared."""
    out = {}
    for e in [*events, *settlement]:
        if e.hit is not None:
            out.setdefault(e.threat, {}).setdefault(e.kind, e)
    return out


def _f(x, nd=3):
    return "-" if x is None else f"{x:.{nd}f}"


def report(r):
    table_files = [attribution.TABLES / BOSS.windows] + ([attribution.TABLES / BOSS.actions] if BOSS.actions else [])
    commit = git("rev-parse", "HEAD") or "unknown"
    dirty = git("status", "--porcelain", "--", *[str(p) for p in table_files])
    st = r.stats
    c = counts(r.events, r.settlement)
    lines = [
        "Sekiro Agent A0 - offline replay",
        f"log        {r.log.as_posix()}  sha256 {sha256(r.log)}",
        f"boss       {BOSS.slug}  entities " + ", ".join(f"{e} -> {ch}" for e, ch in BOSS.characters.items()),
        f"commit     {commit}" + ("  (tables modified in the worktree)" if dirty else ""),
        *[f"table      {p.relative_to(REPO).as_posix()}  sha256(LF) {sha256(p, text=True)}" for p in table_files],
        f"lead       {r.lead_ms:g} ms of animation time  (eps {make_tracker(r.lead_ms).eps * 1000:g} ms)",
        f"input      samples {st['samples']}, boss rows {st['boss_rows']}, other entities {st['other_entity_rows']}, "
        f"repeated {st['repeated']}, stale {st['stale']}, out of order {st['out_of_order']}, gaps {st['gaps']}, "
        f"discontinuous {st['discontinuous']}, invalid rows {st['invalid_rows']}, "
        f"truncated {'yes' if r.truncated else 'no'}" + (f" ({r.error})" if r.error else ""),
        "counts     " + ", ".join(f"{k} {v}" for k, v in c.items()),
        "",
        "threat (fight/entity/playback/anim/hit)  window  candidate@t  warning@t (elapsed, to go)  "
        "reached@t (elapsed)  log lead  outcome",
    ]
    for key, ev in threats(r.events, r.settlement).items():
        cand, warn, reach = ev.get("candidate"), ev.get("warning"), ev.get("reached")
        end = reach or ev.get("cancelled") or ev.get("unresolved")
        outcome = end.kind + (f" ({end.note})" if end.note else "") if end else "open"
        if ev.get("late"):
            outcome += f", late ({ev['late'].note})"
        lines.append(
            f"{key[0]}/{key[1]}/{key[2]}/{key[3]}/{key[4]:<4}".ljust(41)
            + f"{_f(cand.window_s if cand else None, 4):>7}  {_f(cand.t if cand else None):>10}  "
            + (f"{_f(warn.t):>9} ({_f(warn.elapsed_s)}, {_f(warn.window_s - warn.elapsed_s)})" if warn else f"{'-':>24}")
            + "  " + (f"{_f(reach.t):>9} ({_f(reach.elapsed_s)})" if reach else f"{'-':>17}")
            + f"  {_f(reach.t - warn.t) if reach and warn else '-':>8}  {outcome}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m research.sekiro_agent.replay", description=__doc__.split("\n")[0])
    ap.add_argument("--log", required=True, help="a companion game-state log (.csv or .csv.gz)")
    ap.add_argument("--lead-ms", type=float, default=100.0, help="warning lead in animation time (default 100)")
    ap.add_argument("--events", action="store_true", help="print every online event")
    ap.add_argument("--check-prefixes", action="store_true", help="replay every prefix and compare with the full run")
    a = ap.parse_args(argv)
    r = run(a.log, a.lead_ms)
    print(report(r))
    if a.events:
        print("\nsample  t        kind        fight/entity/playback/anim/hit  window  elapsed  note")
        for e in [*r.events, *r.settlement]:
            tag = "  (settlement)" if e in r.settlement else ""
            print(f"{e.sample:<7} {e.t:<8.3f} {e.kind:<11} {e.fight}/{e.entity}/{e.playback}/{e.anim}/{e.hit}".ljust(62)
                  + f"{_f(e.window_s, 4):>7}  {_f(e.elapsed_s):>7}  {e.note}{tag}")
    if a.check_prefixes:
        bad = prefix_divergence(r.samples, a.lead_ms)
        if bad is None:
            print(f"\nprefix check: all {len(r.samples)} prefixes give the full run's events up to their last sample")
        else:
            k, got, want = bad
            i = next((i for i, (g, w) in enumerate(zip(got, want)) if g != w), min(len(got), len(want)))
            print(f"\nprefix check FAILED at prefix {k}: event {i}: prefix "
                  f"{got[i] if i < len(got) else None} vs full {want[i] if i < len(want) else None}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
