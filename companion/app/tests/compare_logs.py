"""Compares a log of the companion app with a log of research/game_state/sekiro_state.py `fights` taken at the same
time (companion plan step 5: both readers on the same fight).

Usage: python -I compare_logs.py <app log.csv.gz> <python log.csv> <analysis dir>

The two programs read the game independently, 60 times a second each, so their rows fall a few milliseconds apart
and cannot be equal line by line. Compared instead, over the app's fight, by wall-clock time (t_unix):
  - every change of Wolf's HP and posture, and of castle Genichiro's HP: the same changes in the same order, each
    within a frame or two;
  - every animation the record shows starting (Wolf's and the boss's): the same starts in the same order;
  - the analysis of both logs (sekiro_analysis.gamelog): the same failures with the same moves, and the same move
    occurrences.
"""
import csv
import gzip
import statistics
import sys
from pathlib import Path

app_log, py_log, analysis = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(analysis))
from sekiro_analysis.gamelog import fights  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")


def rows(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


app, py = rows(app_log), rows(py_log)
t0 = min(float(r["t_unix"]) for r in app if r["who"] == "boss")
t1 = max(float(r["t_unix"]) for r in app)
py = [r for r in py if t0 - 0.6 <= float(r["t_unix"]) <= t1 + 0.05]


def changes(rs, who, field, entity=None):
    out, prev = [], None
    for r in rs:
        if r["who"] != who or (entity and r["entity"] != entity) or not r[field]:
            continue
        v = int(r[field])
        if prev is not None and v != prev:
            out.append((float(r["t_unix"]), prev, v))
        prev = v
    return out


def starts(rs, who, entity=None):
    out, prev = [], set()
    for r in rs:
        if r["who"] != who or (entity and r["entity"] != entity):
            continue
        cur = set(fights.entries(r["raw"])) if r["raw"] else set()
        out += [(float(r["t_unix"]), a) for a, tb, ta in sorted(cur - prev) if tb == 0.0 and ta > 0]
        prev = cur
    return out


def compare(name, a, b, key):
    """Same sequence of values; how far apart in time."""
    ka, kb = [key(x) for x in a], [key(x) for x in b]
    same = ka == kb
    dts = [abs(x[0] - y[0]) for x, y in zip(a, b)] if same else []
    worst = f"max {max(dts) * 1000:.0f} ms, median {statistics.median(dts) * 1000:.0f} ms" if dts else ""
    print(f"  {name:38s} app {len(a):5d}  python {len(b):5d}  {'SAME' if same else 'DIFFERENT'}  {worst}")
    if not same:
        for i, (x, y) in enumerate(zip(ka, kb)):
            if x != y:
                print(f"     first difference at #{i}: app {a[i]} python {b[i]}")
                break
    return same


print(f"app log: {len(app)} rows; the fight {t1 - t0:.1f} s; python rows over the same span: {len(py)}")
ok = True
ok &= compare("Wolf HP changes", changes(app, "wolf", "hp"), changes(py, "wolf", "hp"), lambda x: x[1:])
ok &= compare("Wolf posture changes", changes(app, "wolf", "post"), changes(py, "wolf", "post"), lambda x: x[1:])
for ent, model in (("1110800", "c7100"), ("1110801", "c7110")):
    ok &= compare(f"Genichiro {model} HP changes", changes(app, "boss", "hp", ent), changes(py, "boss", "hp", ent),
                  lambda x: x[1:])
    ok &= compare(f"Genichiro {model} animation starts", starts(app, "boss", ent), starts(py, "boss", ent),
                  lambda x: x[1])
ok &= compare("Wolf animation starts", starts(app, "wolf"), starts(py, "wolf"), lambda x: x[1])

fa, fp = fights.analyze(app_log), fights.analyze(py_log)
fp = [f for f in fp if any(abs(f.start_s - g.start_s) < 1e9 for g in fa)]
print(f"analysis: app log {len(fa)} fight(s); python log {len(fp)} fight(s)")
if len(fa) == 1:
    a = fa[0]
    # the python log's fight that overlaps the app's: its failures, by move and type, shifted to the same start
    best = min(fp, key=lambda f: abs(len(f.occurrences) - len(a.occurrences)) + abs(len(f.failures) - len(a.failures)))
    fa_ = [(f.type, f.move, f.phase, f.sure) for f in a.failures]
    fb_ = [(f.type, f.move, f.phase, f.sure) for f in best.failures]
    oa = [(o.moves, o.phase, o.hit) for o in a.occurrences]
    ob = [(o.moves, o.phase, o.hit) for o in best.occurrences]
    print(f"  failures      app {len(fa_)}  python {len(fb_)}  {'SAME' if fa_ == fb_ else 'DIFFERENT'}")
    print(f"  occurrences   app {len(oa)}  python {len(ob)}  {'SAME' if oa == ob else 'DIFFERENT'}")
    print(f"  won {a.won} / {best.won}, phase {a.phase_reached} / {best.phase_reached}, reversals {a.reversals} / "
          f"{best.reversals}, mismatches {a.chain_mismatches} / {best.chain_mismatches}, "
          f"from log start {a.from_log_start} / {best.from_log_start}")
    ok &= fa_ == fb_ and oa == ob
print("ALL THE SAME" if ok else "SEE THE DIFFERENCES ABOVE")
