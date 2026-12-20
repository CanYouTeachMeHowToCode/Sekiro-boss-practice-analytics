"""Score a video-pipeline run on a step 3 test recording against the owner's answers for the log version.

Usage: python -I compare_video.py <recording id> <video run id> <out dir> [--rechecked]

The owner reviewed the events of the log version (review_export.py) and labelled their failures blind. A video run
(analysis/sekiro_analysis pipeline.analyze() into research/failure_attribution/work/<video run id>/) has its own events,
at slightly different times. To score it on the same answers, the answers are translated, mechanically:
- each event of the video run is paired with the owner's reviewed event of the same type within PAIR_S, one to one,
  nearest first. The HUD reader dates an event from its onset on screen: on 2026-11-29-castle-1 version 5's events
  came 0.70 s before to 0.20 s after the log's (mostly 0.1-0.47 s before), and the next nearest was 41 s away, so
  PAIR_S is 1.0 s (review_events' tolerance for posture breaks), not its 0.3 s for one detector's reruns;
- a reviewed event that is real (correct, or added as missed) and has no video event becomes "missed" for the video run;
- a video event with no reviewed event at its time is false ("wrong"): the log reads Wolf's HP and posture exactly, and
  the owner checked every log event, so there was no such event. They are listed in the output;
- the failure labels keep their moves; their event keys become the paired video events' keys (a missed one keeps its
  own key, which the scoring reads as a missed real event).
The translated answers go to <out dir>/answers/, and reliability.report() runs on the video run with them, writing
reliability_report.md to <out dir>. The labels are the blind ones (failure_truth_blind.csv when the owner later
corrected one in the tool); --rechecked uses failure_truth.csv and the owner's recheck (failure_recheck.csv: the move the
owner confirmed after rewatching replaces the label), as step3_report.py does.
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "failure_attribution/scripts"))
import reliability  # noqa: E402
from review_events import drop_repeats  # noqa: E402

PAIR_S = 1.0
FIELDS_EV = ["key", "type", "time_s", "verdict", "note", "updated"]


def read(path):
    return list(csv.DictReader(open(path, encoding="utf-8"))) if path.exists() else []


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\r\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    rec_id, run_id, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    rechecked = "--rechecked" in sys.argv
    every = reliability.recordings()
    rec = every[rec_id]
    ann = reliability.annotation_dir(rec)
    reviews = read(ann / "hud_events.csv")
    blind = ann / "failure_truth_blind.csv"
    truth = read(ann / "failure_truth.csv" if rechecked or not blind.exists() else blind)
    if rechecked:
        fix = {r["key"]: r["program_move"] for r in read(ann / "failure_recheck.csv") if r["recheck"].startswith("program right")}
        for t in truth:
            if t["key"] in fix:
                t["move"], t["note"] = fix[t["key"]], (t["note"] + " [rechecked]").strip()
    video = drop_repeats(read(reliability.work_dir(run_id) / "events.csv"))

    pairs, used_v = {}, set()
    cands = []
    for i, r in enumerate(reviews):
        for j, e in enumerate(video):
            if r["type"] == e["type"] and abs(float(r["time_s"]) - float(e["time_s"])) <= PAIR_S:
                cands.append((abs(float(r["time_s"]) - float(e["time_s"])), i, j))
    for _, i, j in sorted(cands):
        if i not in pairs and j not in used_v:
            pairs[i] = j
            used_v.add(j)

    rows, rename, missed, false = [], {}, [], []
    for i, r in enumerate(reviews):
        r = dict(r)
        if i in pairs:
            e = video[pairs[i]]
            rename[r["key"]] = e["key"]
            r["key"], r["time_s"] = e["key"], e["time_s"]
        elif r["verdict"] in ("correct", "missed"):
            r["verdict"] = "missed"
            missed.append(r)
        rows.append(r)
    for j, e in enumerate(video):
        if j not in used_v:
            false.append(e)
            rows.append({"key": e["key"], "type": e["type"], "time_s": e["time_s"], "verdict": "wrong",
                         "note": "no such event in the log", "updated": ""})
    for t in truth:
        t["events"] = " ".join(rename.get(k, k) for k in t["events"].split())
        t["key"] = rename.get(t["key"], t["key"])
    answers = out / "answers"
    answers.mkdir(parents=True, exist_ok=True)
    write(answers / "hud_events.csv", FIELDS_EV, sorted(rows, key=lambda r: float(r["time_s"])))
    write(answers / "failure_truth.csv", reliability.TRUTH_FIELDS if hasattr(reliability, "TRUTH_FIELDS") else list(truth[0]),
          truth)

    reliability.recordings = lambda: {run_id: {**rec, "id": run_id}}
    reliability.annotation_dir = lambda r: answers
    reliability.WORK = out
    reliability.report("all")
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"paired {len(pairs)} events; real events the video run missed: "
          f"{[(m['type'], m['time_s']) for m in missed if m['type'] in reliability.FAILURE_TYPES]}; "
          f"video events not in the log: {[(e['type'], e['time_s']) for e in false]}")


if __name__ == "__main__":
    main()
