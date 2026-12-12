"""Where Wolf's animations happen in a recording: up to N starts of each animation asked for, as times in the video, for
the owner to look at (V4 M8 step 1). Read-only.

Usage: python -I wolf_examples.py <log.csv> <offset> <n> <anim> [<anim> ...]

    offset   the log's t_unix minus the video's time (measure_prep.py offset)
The starts are spread over the log (first, middle, last ...), each with the boss animation playing then.
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "analysis"))
sys.path.insert(0, str(HERE))
from sekiro_analysis.gamelog import fights  # noqa: E402
from wolf_animations import MODEL  # noqa: E402


def main():
    log, offset, n = sys.argv[1], float(sys.argv[2]), int(sys.argv[3])
    wanted = {int(a) for a in sys.argv[4:]}
    found = {a: [] for a in wanted}
    last, key, boss = set(), None, {}
    with fights.open_log(log) as fh:
        for r in csv.DictReader(fh):
            if r["who"] == "boss" and r["entity"] and int(r["entity"]) in MODEL and r["raw"]:
                e = fights.entries(r["raw"])
                if e:
                    boss[MODEL[int(r["entity"])]] = (e[0][0] % 100_000_000, e[0][2])
            if r["who"] != "wolf" or not r["raw"]:
                continue
            cur = set(fights.entries(r["raw"]))          # a start: an entry created in this frame (fights.wolf_starts)
            for a, tb, ta in cur - last:
                if a in wanted and tb == 0.0 and ta > 0:
                    found[a].append((float(r["t_unix"]) - offset, dict(boss)))
            last = cur
    for a in sorted(found):
        l = found[a]
        pick = [l[round(i * (len(l) - 1) / max(n - 1, 1))] for i in range(min(n, len(l)))] if l else []
        print(a, f"{len(l)} starts:", "; ".join(
            f"{int(v // 60)}:{v % 60:04.1f}" + "".join(f" {m} {b}@{bt:.2f}" for m, (b, bt) in sorted(bs.items())) for v, bs in pick))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
