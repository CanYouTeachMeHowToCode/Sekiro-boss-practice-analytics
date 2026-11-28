"""Pose-model probe on the dev-menu recordings (pose-match feasibility, step 1, 2026-11-28).

Run in the pose environment, never the research one (its OpenCV must stay as it is):
    ~/.venvs/sekiro-pose/Scripts/python.exe -I research/pose_match/probe.py [frames per recording, default 50]
(that environment: pip install rtmlib==0.0.16 onnxruntime==1.23.2; the models download on first use)

For each dev-menu recording with frame-level answers (research/ground_truth/observations/vanilla/genichiro/<id>/frames.csv)
it picks frames where the boss plays one attack animation alone (line 1 only, a000_003xxx) and the lock-on dot is tracked
(work/<id>/boss_track.csv), spread over as many animations as possible. Each frame is read, the overlay masked, and a
REGION px square (at 2560x1440) cut around the lock-on point; YOLOX (HumanArt) finds people and the box holding the
lock-on point is kept (no box: the whole square), then RTMPose-x (body7, the 17 COCO keypoints) reads the joints.

Writes POSE/probe/<id>.npz: frame, anim, t (seconds into the animation), char, dot, region (x0, y0, side, frame px),
box (region px, -1 when no person box held the dot), keypoints (17x2, region px), scores, and the region images at
SHEET px for review sheets. Everything is derived from the owner's recordings, so POSE is outside the repository.
"""
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from rtmlib import RTMPose, YOLOX

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
from sekiro_analysis.overlay_mask import mask_overlay  # noqa: E402

OBS = ROOT / "research" / "ground_truth" / "observations" / "vanilla" / "genichiro"
WORK = ROOT / "research" / "failure_attribution" / "work"
POSE = Path.home() / ".sekiro-research" / "pose"
RECS = ["2026-10-09-castle", "2026-10-13-castle", "2026-10-16-castle-4", "2026-10-16-castle-5",
        "2026-11-27-castle-1", "2026-11-27-castle-2"]
REGION, DROP, SHEET = 1000, 80, 384
DET = "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/yolox_x_8xb8-300e_humanart-a39d44ed.zip"
POSE_MODEL = ("https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/"
              "rtmpose-x_simcc-body7_pt-body7_700e-384x288-71d7b7e9_20230629.zip")


def video_of(rec):
    v = WORK / "overlay" / rec / "video.json"
    if v.exists() and Path(json.load(open(v, encoding="utf-8"))["video"]).exists():
        return Path(json.load(open(v, encoding="utf-8"))["video"])
    import configparser    # the file was moved since: find it by name in recordings_dir
    cfg = configparser.ConfigParser()
    cfg.read(ROOT / "research" / "ground_truth" / "local.config", encoding="utf-8")
    name = Path(json.load(open(OBS / rec / "recording.json", encoding="utf-8"))["video"]["file_name"]).name
    return next(Path(cfg["paths"]["recordings_dir"]).rglob(name))


def pick(rec, n, rng):
    track = {int(r["frame"]): r for r in csv.DictReader(open(WORK / rec / "boss_track.csv", encoding="utf-8"))
             if r["state"] == "dot"}
    by_anim = {}
    for r in csv.DictReader(open(OBS / rec / "frames.csv", encoding="utf-8")):
        f, l1 = int(r["frame"]), r["line1"]
        if f in track and l1.startswith("003") and not r["line2"] and r["character"]:
            a, t = l1.split("@")
            by_anim.setdefault(a, []).append((f, float(t), r["character"][:5], track[f]))
    for v in by_anim.values():
        rng.shuffle(v)
    out, anims = [], sorted(by_anim)
    rng.shuffle(anims)
    while len(out) < n and any(by_anim.values()):
        for a in anims:
            if by_anim[a] and len(out) < n:
                out.append((a,) + by_anim[a].pop())
    return sorted(out, key=lambda x: x[1])


def main(n):
    det = YOLOX(DET, model_input_size=(640, 640), score_thr=0.3, backend="onnxruntime", device="cpu")
    pose = RTMPose(POSE_MODEL, model_input_size=(288, 384), backend="onnxruntime", device="cpu")
    (POSE / "probe").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261128)
    for rec in RECS:
        out = POSE / "probe" / f"{rec}.npz"
        if out.exists():
            continue
        rows = pick(rec, n, rng)
        cap = cv2.VideoCapture(str(video_of(rec)))
        res = {k: [] for k in ("frame", "anim", "t", "char", "dot", "region", "box", "kp", "score", "img")}
        for a, f, t, ch, tr in rows:
            cap.set(cv2.CAP_PROP_POS_FRAMES, f)
            ok, frame = cap.read()
            if not ok:
                continue
            frame = mask_overlay(frame)
            s = frame.shape[1] / 2560
            side = int(REGION * s)
            dx, dy = int(tr["x"]), int(tr["y"])
            x0, y0 = dx - side // 2, dy + int(DROP * s) - side // 2
            pad = cv2.copyMakeBorder(frame, side, side, side, side, cv2.BORDER_CONSTANT, value=(0, 0, 0))
            img = pad[y0 + side:y0 + 2 * side, x0 + side:x0 + 2 * side].copy()
            px, py = dx - x0, dy - y0
            boxes = det(img)
            hold = [b for b in boxes if b[0] <= px <= b[2] and b[1] <= py <= b[3]]
            if hold:
                box = min(hold, key=lambda b: abs((b[0] + b[2]) / 2 - px))
            else:
                box = np.array([-1, -1, -1, -1], float)
            kp, sc = pose(img, bboxes=[box if hold else [px - 220 * s, py - 220 * s, px + 220 * s, py + 400 * s]])
            res["frame"].append(f); res["anim"].append(int(a)); res["t"].append(t); res["char"].append(ch)
            res["dot"].append((px, py)); res["region"].append((x0, y0, side)); res["box"].append(box)
            res["kp"].append(kp[0]); res["score"].append(sc[0])
            res["img"].append(cv2.resize(img, (SHEET, SHEET), interpolation=cv2.INTER_AREA))
        np.savez_compressed(out, **{k: np.array(v) for k, v in res.items()})
        held = sum(1 for b in res["box"] if b[0] >= 0)
        print(f"{rec}: {len(res['frame'])} frames, {len(set(res['anim']))} animations, person box held the dot in {held}",
              flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 50)
