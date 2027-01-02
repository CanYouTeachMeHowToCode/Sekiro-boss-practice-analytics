"""A1 sampling comparison (HISTORY.md, "Sampling rate"): what reading twice per game frame changes, on one recording.

    python -m research.sekiro_agent.sampling paired --log <session_<id>.csv> [--lead-ms 100] [--out <dir>]
    python -m research.sekiro_agent.sampling runs <summary_<id>.json> ... [--out <file.md>]

`paired` replays one recording three times: the full stream, its even sampling slots and its odd ones (a 120 Hz
session gives 120 Hz and 60 Hz at two phases 8.33 ms apart). The rows of one read stay together: reads are grouped by
the session's `slot` column, and a skipped slot stays a gap. A log without slots (a companion log, A0's fixture) is
grouped by runs of the same t_perf and numbered in order, so skipped reads cannot be seen there. All three streams keep
the recording's clock (t from its first read; replay.to_samples would restart a stream at 0, so the recording is
decoded once and the streams take their reads from it), get their own tracker and see only their own reads. They are
paired only afterwards: same entity, animation and hit, the play's start (read time minus animation time) within two
game frames, closest first, so a play that one stream missed does not shift the others' playback numbers. The
reference is the full stream's first sight of each window (its `reached`). A stream's lead is that time minus its own
warning; its difference is its warning minus the full stream's (positive: the full stream warned earlier).

Even and odd come from one fight: two phases of the same plays, not two samples. A replay says nothing about CPU cost,
scheduling, input latency or deflects. `runs` tabulates the summaries of native 60 and 120 Hz sessions for those.
"""
import argparse
import csv
import json
import math
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import replay, shadow

PAIR_TOL_S = 2 / 60         # two game frames between the play starts two streams estimate
SAME_S = 1e-4               # t_perf has four decimals
STREAMS = (("full", lambda slot: True), ("even", lambda slot: slot % 2 == 0), ("odd", lambda slot: slot % 2 == 1))


@dataclass(frozen=True)
class Read:
    slot: int
    t: float                # seconds since the recording's first read
    rows: tuple


def reads(rows, stats):
    """(the recording's reads in order, whether slots came from a `slot` column). A row that cannot be read is counted
    in stats["invalid_rows"] and left out; a slot not above the one before is counted in stats["slot_out_of_order"]."""
    out, key, group, t0, slotted, cur = [], None, [], None, None, None
    for row in rows:
        if "who" not in row:
            raise ValueError("not a companion log: rows need a `who` column")
        try:
            if None in row or None in row.values():
                raise ValueError("incomplete row")
            now = float(row["t_perf"])
            slot = int(row["slot"]) if row.get("slot") not in (None, "") else None
        except (TypeError, ValueError):
            stats["invalid_rows"] += 1
            continue
        slotted = (slot is not None) if slotted is None else slotted
        if slotted != (slot is not None):
            stats["invalid_rows"] += 1
            continue
        k = slot if slotted else row["t_perf"]
        if k != key:
            if key is not None:
                out.append(Read(cur[0], cur[1], tuple(group)))
            t0 = now if t0 is None else t0
            number = slot if slotted else len(out)
            if out and number <= out[-1].slot:
                stats["slot_out_of_order"] += 1
            key, group, cur = k, [], (number, now - t0)
        group.append(row)
    if key is not None:
        out.append(Read(cur[0], cur[1], tuple(group)))
    return out, bool(slotted)


def decode(rs, stats):
    """One A0 sample per read, numbered by its slot, on the recording's clock (decoded once for all streams)."""
    return [shadow.frame_of(r.slot, r.t, r.rows, stats).sample for r in rs]


@dataclass
class Hit:
    key: tuple              # fight, entity, playback, animation, hit: the stream's own numbering
    entity: int
    anim: int
    hit: int
    start: float | None     # the play's start on the recording's clock: read time minus animation time
    first: dict = field(default_factory=dict)       # kind -> the first event of that kind
    counts: Counter = field(default_factory=Counter)

    @property
    def outcome(self):
        for kind in ("late", "reached", "cancelled", "unresolved"):
            if kind in self.first:
                return kind
        return "open"


def hits(events, settled):
    out = {}
    for e in [*events, *settled]:
        if e.hit is None:
            continue
        h = out.get(e.threat)
        if h is None:
            h = out[e.threat] = Hit(e.threat, e.entity, e.anim, e.hit, None)
        h.counts[e.kind] += 1
        h.first.setdefault(e.kind, e)
        if h.start is None and e.elapsed_s is not None:
            h.start = e.t - e.elapsed_s
    return list(out.values())


def pair(full, other, tol=PAIR_TOL_S):
    """([(full hit, other hit)], full hits unmatched, other hits unmatched). Same entity, animation and hit number, play
    starts within tol, closest first; playback numbers are not used."""
    by = {}
    for j, o in enumerate(other):
        by.setdefault((o.entity, o.anim, o.hit), []).append(j)
    cands = []
    for i, f in enumerate(full):
        for j in by.get((f.entity, f.anim, f.hit), ()):
            o = other[j]
            if f.start is not None and o.start is not None and abs(f.start - o.start) <= tol:
                cands.append((abs(f.start - o.start), i, j))
    used_f, used_o, pairs = set(), set(), []
    for _, i, j in sorted(cands):
        if i not in used_f and j not in used_o:
            used_f.add(i)
            used_o.add(j)
            pairs.append((full[i], other[j]))
    pairs.sort(key=lambda p: (p[0].start, p[0].anim, p[0].hit))
    return pairs, [f for i, f in enumerate(full) if i not in used_f], [o for j, o in enumerate(other) if j not in used_o]


def nearest_rank(values, q):
    if not values:
        return None
    v = sorted(values)
    return v[max(0, math.ceil(q * len(v)) - 1)]


def ms(x):
    return None if x is None else round(x * 1000, 2)


def stream_counts(hs, stats):
    c = Counter()
    for h in hs:
        c["candidates"] += 1
        for kind in ("warning", "reached", "cancelled", "late", "unresolved"):
            c[kind] += bool(h.counts[kind])
        c["cancelled_after_warning"] += "cancelled" in h.first and h.first["cancelled"].note == "after_warning"
        c["duplicate_warnings"] += max(0, h.counts["warning"] - 1)
    return {**c, **{k: stats[k] for k in ("repeated", "stale", "gaps", "out_of_order", "discontinuous")}}


def compare(full_hits, other_hits):
    """Per-hit rows and the summary of one stream against the full stream."""
    pairs, lost, extra = pair(full_hits, other_hits)
    rows = []
    for f, o in pairs:
        ref, fw, ow = f.first.get("reached"), f.first.get("warning"), o.first.get("warning")
        rows.append({"anim": f.anim, "hit": f.hit, "play_start_s": round(f.start, 4), "full_outcome": f.outcome,
                     "outcome": o.outcome, "full_warning_s": fw and round(fw.t, 4), "warning_s": ow and round(ow.t, 4),
                     "reference_s": ref and round(ref.t, 4),
                     "full_lead_ms": ms(ref.t - fw.t) if ref and fw else None,
                     "lead_ms": ms(ref.t - ow.t) if ref and ow else None,
                     "diff_ms": ms(ow.t - fw.t) if fw and ow else None,
                     "same_numbering": f.key == o.key})
    leads = [r["lead_ms"] for r in rows if r["lead_ms"] is not None]
    diffs = [r["diff_ms"] for r in rows if r["diff_ms"] is not None]
    target = [f for f in full_hits if "warning" in f.first and "reached" in f.first]
    warned = {id(f) for f, o in pairs if "warning" in o.first}
    same = SAME_S * 1000
    summary = {"matched": len(pairs), "unmatched_full": len(lost), "unmatched_this": len(extra),
               "renumbered": sum(not r["same_numbering"] for r in rows),
               "missed_warnings": sum(id(f) not in warned for f in target),
               "extra_warnings": sum("warning" in o.first for o in extra),
               "outcome_differs": sum(r["full_outcome"] != r["outcome"] for r in rows),
               "shortest_lead_ms": min(leads) if leads else None, "p05_lead_ms": nearest_rank(leads, 0.05),
               "median_diff_ms": nearest_rank(diffs, 0.5), "full_earlier": sum(d > same for d in diffs),
               "same": sum(abs(d) <= same for d in diffs), "full_later": sum(d < -same for d in diffs)}
    return rows, summary, lost, extra


def paired(log, lead_ms=100.0):
    """The three-stream comparison of one recording (see the module docstring), as a dict."""
    reader = replay.LogReader(log)
    out = compare_rows(reader, lead_ms)
    return {"log": str(log), "sha256": replay.sha256(Path(log)), "commit": replay.git("rev-parse", "HEAD"),
            "truncated": reader.truncated, **out}


def compare_rows(rows, lead_ms=100.0):
    """paired() on log rows (dicts) instead of a file."""
    stats = Counter()
    rs, slotted = reads(rows, stats)
    if not rs:
        raise ValueError("no readable rows")
    samples = decode(rs, stats)
    out = {"lead_ms": lead_ms, "slots_from": "slot column" if slotted else "t_perf runs (skipped reads not visible)",
           "reads": len(rs), "span_s": round(rs[-1].t, 3),
           "skipped_slots": sum(b.slot - a.slot - 1 for a, b in zip(rs, rs[1:])) if slotted else None,
           "input": stats, "streams": {}, "against_full": {}, "hits": {}, "found": {}}
    gaps = [b.t - a.t for a, b in zip(rs, rs[1:])]
    out["median_read_interval_ms"] = ms(nearest_rank(gaps, 0.5))
    found = {}
    for name, keep in STREAMS:
        tracker = replay.make_tracker(lead_ms)
        events, settled = replay.replay([s for s in samples if keep(s.index)], tracker)
        found[name] = hits(events, settled)
        out["found"][name] = found[name]
        out["streams"][name] = {"reads": sum(keep(r.slot) for r in rs), **stream_counts(found[name], tracker.stats)}
    full = found["full"]
    full_leads = [ms(f.first["reached"].t - f.first["warning"].t) for f in full
                  if "warning" in f.first and "reached" in f.first]
    out["full_shortest_lead_ms"] = min(full_leads) if full_leads else None
    out["full_p05_lead_ms"] = nearest_rank(full_leads, 0.05)
    out["unmatched"] = {}
    for name in ("even", "odd"):
        rows, summary, lost, extra = compare(full, found[name])
        out["against_full"][name], out["hits"][name] = summary, rows
        out["unmatched"][name] = {"full": [unmatched(h) for h in lost], "this": [unmatched(h) for h in extra]}
    out["input"] = dict(stats)
    return out


def unmatched(h):
    return {"anim": h.anim, "hit": h.hit, "key": list(h.key), "play_start_s": h.start and round(h.start, 4),
            "outcome": h.outcome, "warned": "warning" in h.first}


def fmt(x):
    return "–" if x is None else (f"{x:g}" if isinstance(x, (int, float)) else str(x))


def report(r):
    """The comparison as Markdown."""
    s, a = r["streams"], r["against_full"]
    lines = [f"# Same-fight sampling comparison: {Path(r['log']).name}", "",
             f"sha256 `{r['sha256'][:16]}…`, commit `{r['commit'][:7]}`, lead {r['lead_ms']:g} ms (A0's reference "
             f"setting, not a live press time). {r['reads']} reads over {r['span_s']} s, median interval "
             f"{fmt(r['median_read_interval_ms'])} ms; slots from {r['slots_from']}; skipped slots "
             f"{fmt(r['skipped_slots'])}; truncated {r['truncated']}; input {r['input'] or '{}'}.", "",
             "| stream | reads | candidates | warnings | reached | cancelled (after warning) | late | unresolved | "
             "duplicate warnings | repeated | stale | gaps |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, _ in STREAMS:
        c = s[name]
        lines.append(f"| {name} | {c['reads']} | {c.get('candidates', 0)} | {c.get('warning', 0)} | "
                     f"{c.get('reached', 0)} | {c.get('cancelled', 0)} ({c.get('cancelled_after_warning', 0)}) | "
                     f"{c.get('late', 0)} | {c.get('unresolved', 0)} | {c.get('duplicate_warnings', 0)} | "
                     f"{c['repeated']} | {c['stale']} | {c['gaps']} |")
    lines += ["", f"Full stream: shortest lead {fmt(r['full_shortest_lead_ms'])} ms, p05 {fmt(r['full_p05_lead_ms'])} ms "
              "(from its warning to its own first sight of the window).", "",
              "| against full | matched | unmatched (full / this) | renumbered | missed warnings | extra warnings | "
              "outcome differs | shortest lead ms | p05 lead ms | median diff ms | full earlier / same / later |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name in ("even", "odd"):
        x = a[name]
        lines.append(f"| {name} | {x['matched']} | {x['unmatched_full']} / {x['unmatched_this']} | {x['renumbered']} | "
                     f"{x['missed_warnings']} | {x['extra_warnings']} | {x['outcome_differs']} | "
                     f"{fmt(x['shortest_lead_ms'])} | {fmt(x['p05_lead_ms'])} | {fmt(x['median_diff_ms'])} | "
                     f"{x['full_earlier']} / {x['same']} / {x['full_later']} |")
    lines += ["", "Leads are measured to the full stream's first sight of the window; diff is the stream's warning "
              "minus the full stream's.", ""]
    for name in ("even", "odd"):
        odd_ones = [h for h in r["hits"][name] if h["diff_ms"] or h["full_outcome"] != h["outcome"]]
        lines += [f"## {name}: hits that differ from the full stream ({len(odd_ones)} of {len(r['hits'][name])})", ""]
        if odd_ones:
            lines += ["| anim | hit | play start s | full warning s | warning s | lead ms | diff ms | outcome |",
                      "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
            for h in odd_ones[:60]:
                lines.append(f"| {h['anim']} | {h['hit']} | {h['play_start_s']} | {fmt(h['full_warning_s'])} | "
                             f"{fmt(h['warning_s'])} | {fmt(h['lead_ms'])} | {fmt(h['diff_ms'])} | "
                             f"{h['full_outcome']} → {h['outcome']} |")
            if len(odd_ones) > 60:
                lines.append(f"| … {len(odd_ones) - 60} more in paired_hits.csv | | | | | | | |")
            lines.append("")
        un = r["unmatched"][name]
        if un["full"] or un["this"]:
            lines += [f"Unmatched: full {un['full']}; this {un['this']}", ""]
    lines += ["**Limits.** Even and odd are two phases of the same fight, not independent samples. A replay shows what "
              "the same game frames look like at half the reads; it cannot show CPU cost, scheduling, input latency or "
              "whether a deflect would succeed."]
    return "\n".join(lines) + "\n"


def write_paired(r, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "paired.json").write_text(json.dumps({k: v for k, v in r.items() if k != "found"}, indent=1),
                                     encoding="utf-8")
    (out / "paired_report.md").write_text(report(r), encoding="utf-8")
    cols = ["stream", "anim", "hit", "play_start_s", "full_outcome", "outcome", "full_warning_s", "warning_s",
            "reference_s", "full_lead_ms", "lead_ms", "diff_ms", "same_numbering"]
    with open(out / "paired_hits.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols)
        w.writeheader()
        for name in ("even", "odd"):
            for h in r["hits"][name]:
                w.writerow({"stream": name, **h})


def runs_table(summaries):
    """Native live sessions side by side (shadow.py's summary files)."""
    def p(d, keys=("p50", "p95", "p99", "max")):
        return " / ".join(fmt(d.get(k)) for k in keys) if d else "–"
    lines = ["| session | Hz set / actual / with boss | reads | boss s | skipped | repeated / stale / gaps | "
             "interval ms p50/p95/p99/max | read ms p50/p95/p99/max | read→decision ms p50/p95/p99/max | "
             "start late ms p95/max | CPU % of a core | game frame time | ring changes/s | would press (press) | sent |",
             "| --- | --- | ---: | ---: | ---: | --- | --- | --- | --- | --- | ---: | --- | ---: | --- | ---: |"]
    for s in summaries:
        t, a = s.get("tracker", {}), s.get("actual_hz", {})
        wp = s.get("would_press", {})
        lines.append(f"| {s['id']} | {s.get('sample_hz', '–')} / {fmt(a.get('overall'))} / {fmt(a.get('boss_loaded'))} | "
                     f"{s['frames']} | {fmt(s.get('boss_loaded_s'))} | {fmt(s.get('skipped_slots'))} | "
                     f"{t.get('repeated', 0)} / {t.get('stale', 0)} / {t.get('gaps', 0)} | "
                     f"{p(s.get('read_interval_ms'))} | {p(s.get('read_duration_ms'))} | "
                     f"{p(s.get('read_to_decision_ms'))} | {p(s.get('start_late_ms'), ('p95', 'max'))} | "
                     f"{fmt(s.get('cpu', {}).get('percent_of_one_core'))} | {s.get('game_frame_time', 'not_measured')} | "
                     f"{fmt(s.get('ring_changes_per_s'))} | {wp.get('total', 0)} ({wp.get('press', 0)}) | {s['sent']} |")
    lines += ["", "Each row is one session; compare like with like (the same attack and hit), not totals across "
              "sessions, since the boss's choices differ between fights. Samples per percentile are in the summaries."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m research.sekiro_agent.sampling", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    pa = sub.add_parser("paired", help="one recording: full, even and odd slots")
    pa.add_argument("--log", required=True, help="a session_<id>.csv, or any companion log (no slots)")
    pa.add_argument("--lead-ms", type=float, default=100.0, help="warning lead in animation time (default 100)")
    pa.add_argument("--out", help="a folder outside the repository for paired_report.md, paired_hits.csv, paired.json")
    ru = sub.add_parser("runs", help="native 60 and 120 Hz sessions side by side")
    ru.add_argument("summaries", nargs="+", help="summary_<id>.json files of live sessions")
    ru.add_argument("--out", help="write the table to this .md as well")
    a = ap.parse_args(argv)
    if a.mode == "paired":
        r = paired(a.log, a.lead_ms)
        print(report(r))
        if a.out:
            write_paired(r, a.out)
        return 0
    table = runs_table([json.loads(Path(f).read_text(encoding="utf-8")) for f in a.summaries])
    print(table)
    if a.out:
        Path(a.out).write_text(table, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
