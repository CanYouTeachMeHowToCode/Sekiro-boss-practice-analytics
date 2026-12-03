"""The failure part of the step 3 measurement: reliability.py's report on the step 3 test recordings only.

Usage: python -I step3_report.py <out dir> <recording id> [<recording id> ...] [--rechecked]

Runs reliability.report() unchanged, limited to the given recordings (their failure_predictions.csv, written by
review_export.py, against the owner's blind answers), and writes reliability_report.md and reliability_failures.csv to
<out dir> instead of research/failure_attribution/work/, so the M2 / version 2 reports there stay as they are.
The answers are copied to <out dir>/answers-<recording id>/ first. Without --rechecked they are the blind labels as
the owner left the blind view (failure_truth_blind.csv, where the owner later corrected a label in the tool, else
failure_truth.csv): the numbers as measured. --rechecked uses failure_truth.csv (with the owner's corrections) and the
owner's recheck of the disagreements (failure_recheck.csv: where the owner confirmed the program's move after
rewatching, that move replaces the label).
"""
import csv
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "failure_attribution/scripts"))
import reliability  # noqa: E402
from common import boss_of  # noqa: E402
from review_events import product_moves  # noqa: E402


def main():
    rechecked = "--rechecked" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--rechecked"]
    out, ids = Path(args[0]), set(args[1:])
    out.mkdir(parents=True, exist_ok=True)
    every = reliability.recordings()
    missing = ids - every.keys()
    if missing:
        raise SystemExit(f"not in recordings.json: {sorted(missing)}")
    bosses = {boss_of(every[i]) for i in ids}
    if len(bosses) > 1:
        raise SystemExit(f"one boss at a time: {sorted(bosses)}")
    reliability.ZH = {m["slug"]: m["zh"] for m in product_moves(bosses.pop())}
    original = reliability.annotation_dir
    copies = {}
    for i in ids:
        src, dst = original(every[i]), out / f"answers-{i}"
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy(src / "hud_events.csv", dst / "hud_events.csv")
        fix = {}
        if rechecked and (src / "failure_recheck.csv").exists():
            fix = {r["key"]: r["program_move"] for r in csv.DictReader(open(src / "failure_recheck.csv", encoding="utf-8"))
                   if r["recheck"].startswith("program right")}
        truth = src / ("failure_truth.csv" if rechecked or not (src / "failure_truth_blind.csv").exists()
                       else "failure_truth_blind.csv")
        rows = list(csv.DictReader(open(truth, encoding="utf-8")))
        for r in rows:
            if r["key"] in fix:
                r["move"], r["note"] = fix[r["key"]], (r["note"] + " [rechecked]").strip()
        with open(dst / "failure_truth.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=reliability.TRUTH_FIELDS, lineterminator="\r\n")
            w.writeheader()
            w.writerows(rows)
        copies[i] = dst
    reliability.annotation_dir = lambda r: copies[r["id"]]
    reliability.recordings = lambda: {i: every[i] for i in ids}
    reliability.WORK = out
    reliability.report("all")


if __name__ == "__main__":
    main()
