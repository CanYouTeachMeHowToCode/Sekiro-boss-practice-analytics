"""The failure part of the step 3 measurement: reliability.py's report on the step 3 test recordings only.

Usage: python -I step3_report.py <out dir> <recording id> [<recording id> ...] [--predictions <file>]

Runs reliability.report() unchanged, limited to the given recordings (their failure_predictions.csv, written by
review_export.py, against the owner's blind answers), and writes reliability_report.md and reliability_failures.csv to
<out dir> instead of research/failure_attribution/work/, so the M2 / version 2 reports there stay as they are.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "failure_attribution/scripts"))
import reliability  # noqa: E402


def main():
    args = [a for a in sys.argv[1:]]
    if "--predictions" in args:
        i = args.index("--predictions")
        del args[i:i + 2]
    out, ids = Path(args[0]), set(args[1:])
    out.mkdir(parents=True, exist_ok=True)
    every = reliability.recordings()
    missing = ids - every.keys()
    if missing:
        raise SystemExit(f"not in recordings.json: {sorted(missing)}")
    reliability.recordings = lambda: {i: every[i] for i in ids}
    reliability.WORK = out
    reliability.report("all")


if __name__ == "__main__":
    main()
