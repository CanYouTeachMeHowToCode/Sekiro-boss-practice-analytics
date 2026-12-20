"""Hands a game-state log to the review and reliability tools of research/failure_attribution (companion plan step 3).

Usage: python -I review_export.py <log.csv> <recording id> <offset> [<video>]   (with the video: also the thumbnails)

<offset>: the log's t_unix minus the video's time (from Wolf's HP drops; on 2026-11-30 nine drops agreed to 0.03 s).
The recording id is the video's entry in research/failure_attribution/recordings.json ("set": "test", no overlay, so
review_events.py shows it in the blind 招式 view).

Runs the frozen analysis (log_answers.py: fights, events, failure_answers.merge) on the log without changing it, then
writes in research/failure_attribution/work/<recording id>/, in video time:
- The recording's "boss" in recordings.json picks the analysis's boss (castle Genichiro when it has none).
- events.csv, in the HUD pipeline's format (events.py): the failure events (damage, death, posture_break) with keys
  type@time (0.1 s), plus for the 事件 view the resurrections, Wolf's deathblows (castle Genichiro's HP from more than
  1 to 1 or less, or c7110's to 0; Owl's and Sword Saint Isshin's from more than 1 to 1 or less; the Way of Tomoe Genichiro is c7110) and the lightning reversals that cost HP. hp_before / hp_after are shares of Wolf's
  maximum HP.
- failure_predictions.csv: the failures with failure_answers' columns, plus candidates (each product move the failure
  names, "slug:1") and certain. certain is 1 when the failure names exactly one product move and has no flag other
  than 多个候选动画 (several candidate animations of the same move): the plan's 有把握, only one move could have hit.
  This was fixed before any test result was looked at (2026-11-30; all 43 failures of the development logs were sure).
- thumbs/<key>.jpg: six frames around each event, as hud_pipeline.thumbnails() makes them, labelled with the log's HP.

The blind 招式 view sends the page only the time, type, phase and events of a failure (review_events.BLIND_KEEP), so
the move answers stay off the page.
"""
import csv
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "failure_attribution/scripts"))
import log_answers as la  # noqa: E402
from common import analysis_boss, boss_of, recordings  # noqa: E402

fa = la.fa
WORK = la.REPO / "research/failure_attribution/work"
EVENT_FIELDS = ["key", "type", "time_s", "frame", "hp_before", "hp_after", "linked", "note"]
OFFSETS, THUMB_W, THUMB_H = (-1.0, -0.5, -0.15, 0.15, 0.5, 1.0), 400, 225     # as hud_pipeline.py
SURE_FLAGS = {"多个候选动画"}


def wolf_hpmax(path):
    """Wolf's maximum HP: the most common value in the log (a row read during loading can hold another)."""
    counts = Counter(int(r["hpmax"]) for r in csv.DictReader(open(path, encoding="utf-8"))
                     if r["who"] == "wolf" and r["hpmax"])
    if not counts:
        raise SystemExit("no Wolf row with his maximum HP")
    return counts.most_common(1)[0][0]


def main():
    log, rec_id, offset = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3])
    first = next(csv.DictReader(open(log, encoding="utf-8")))
    base = float(first["t_unix"]) - offset            # video time of the log's first row
    boss = analysis_boss(boss_of(recordings()[rec_id]))
    frames = la.read_frames(log, boss)
    hpmax = wolf_hpmax(log)
    out = WORK / rec_id
    (out / "thumbs").mkdir(parents=True, exist_ok=True)
    video = Path(sys.argv[4]) if len(sys.argv) > 4 else None
    vt = lambda t: base + t  # noqa: E731
    used, events_out, rows_out = set(), [], []

    def key_of(kind, t):
        k = f"{kind}@{t:.1f}"
        if k in used:
            k = f"{kind}@{t:.2f}"
        used.add(k)
        return k

    for n, f in enumerate(la.split_fights(frames, boss), 1):
        sub = frames[f["start"]:f["end"]]
        if len(sub) < 60 or not any(b for _, _, b in sub):
            continue
        ov = la.LogOverlay(f"{log.stem}-fight-{n}", sub, boss)
        events = la.wolf_events(frames, ov, f["start"], f["end"])
        rename = {}
        for e in events:
            t = vt(e["t"])
            rename[e["key"]] = key_of(e["type"], t)
        for e in events:
            e["key"] = rename[e["key"]]
            if e.get("linked"):
                e["linked"] = rename[e["linked"]]
            e["t"] = vt(e["t"])
            e["time_s"] = f"{e['t']:.3f}"
        rows = fa.merge(events, boss)
        for r in rows:
            moves = r["move"].split()
            flags = [x for x in r["flags"].split("；") if x] if r["flags"] else []
            r["candidates"] = " ".join(f"{m}:1" for m in moves)
            r["certain"] = "1" if len(moves) == 1 and set(flags) <= SURE_FLAGS else "0"
        rows_out += rows
        for e in events:
            note = e.get("note", "")
            if e["type"] == "posture_break":
                note = f"Wolf {e['break_anim']}"
            events_out.append({"key": e["key"], "type": e["type"], "time_s": e["time_s"],
                               "hp_before": f"{e['hp_before'] / hpmax:.3f}" if "hp_before" in e else "",
                               "hp_after": f"{e['hp_after'] / hpmax:.3f}" if "hp_after" in e else "",
                               "linked": e.get("linked", ""), "note": note})
        for t, a, b in ov.reversals:
            events_out.append({"key": key_of("reversal", vt(t)), "type": "reversal", "time_s": f"{vt(t):.3f}",
                               "hp_before": f"{a / hpmax:.3f}", "hp_after": f"{b / hpmax:.3f}", "linked": "",
                               "note": "lightning reversal (Wolf caught the lightning in the air and sent it back)"})
        prev_wolf, prev_boss = None, {}
        for t, wolf, bosses in sub:
            if wolf is not None:
                if prev_wolf == 0 and wolf[0] > 0:
                    events_out.append({"key": key_of("resurrection", vt(t)), "type": "resurrection",
                                       "time_s": f"{vt(t):.3f}", "hp_before": "0.000",
                                       "hp_after": f"{wolf[0] / hpmax:.3f}", "linked": "", "note": ""})
                prev_wolf = wolf[0]
            for model, (chr_, hp, _) in bosses.items():
                p = prev_boss.get(model)
                if p and p[0] == chr_ and ((model in ("c7100", "c5060", "c5400") and p[1] > 1 >= hp) or (model == "c7110" and p[1] > 0 == hp)):
                    events_out.append({"key": key_of("deathblow", vt(t)), "type": "deathblow", "time_s": f"{vt(t):.3f}",
                                       "hp_before": "", "hp_after": "", "linked": "",
                                       "note": f"{model} HP {p[1]} -> {hp}"})
                prev_boss[model] = (chr_, hp)

    cap = cv2.VideoCapture(str(video)) if video else None
    fps = cap.get(cv2.CAP_PROP_FPS) if cap else 60.0
    events_out.sort(key=lambda e: float(e["time_s"]))
    for e in events_out:
        e["frame"] = str(round(float(e["time_s"]) * fps))
    with open(out / "events.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=EVENT_FIELDS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(events_out)
    rows_out.sort(key=lambda r: float(r["time_s"]))
    with open(out / "failure_predictions.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fa.FIELDS + ["candidates", "certain"], lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows_out)
    print(f"{len(events_out)} events, {len(rows_out)} failures -> {out}")
    if cap is None:
        return
    hp_at = [(vt(t), w[0] / hpmax) for t, w, _ in frames if w is not None]
    ts = np.array([x for x, _ in hp_at])
    for k, e in enumerate(events_out):
        cells = []
        for off in OFFSETS:
            t = float(e["time_s"]) + off
            cap.set(cv2.CAP_PROP_POS_MSEC, max(t, 0) * 1000)
            ok, frame = cap.read()
            if not ok:
                frame = np.zeros((1440, 2560, 3), np.uint8)
            cell = cv2.resize(frame, (THUMB_W, THUMB_H), interpolation=cv2.INTER_AREA)
            hp = hp_at[int(np.argmin(abs(ts - t)))][1] if len(ts) else 0.0
            cv2.rectangle(cell, (0, 0), (THUMB_W, 22), (0, 0, 0), -1)
            cv2.putText(cell, f"{off:+.2f}s  HP {hp:.2f}", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1,
                        cv2.LINE_AA)
            cells.append(cell)
        cv2.imwrite(str(out / "thumbs" / f"{e['key']}.jpg"), np.vstack([np.hstack(cells[:3]), np.hstack(cells[3:])]),
                    [cv2.IMWRITE_JPEG_QUALITY, 85])
    print(f"{len(events_out)} thumbnails in {out / 'thumbs'}")


if __name__ == "__main__":
    main()
