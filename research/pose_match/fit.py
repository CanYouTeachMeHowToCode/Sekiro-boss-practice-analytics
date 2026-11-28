"""How well the pose model finds Genichiro's joints: the true skeleton from the animation file, fitted to the keypoints.

Run in the pose environment after probe.py:
    python -I research/pose_match/fit.py bones     export the bones of every animation the probe saw (posexport BONES=1)
    python -I research/pose_match/fit.py report    joint errors, left/right swaps, single-frame animation ranking, sheets

The overlay says which animation plays and how far in (frames.csv), so the true 3D skeleton of every probe frame is
known: the animation's bones at round(t * 30) (the data's 30 frames a second), X mirrored (the game's data is
left-handed). The camera is not known, so it is fitted: the boss's heading relative to the camera (YAWS), the camera's
pitch (PITCHES), and a scale and 2D offset (weak perspective, solved in closed form, weighted by the pose model's
scores). Errors are in centimetres on the boss: the fitted scale is pixels per metre.

Ranking: the same fit against every frame (every 2nd) of every attack animation the probe saw of that character; the
animation whose best frame fits best is the answer. This uses one frame and no timing, so it is a lower bound for
what a short sequence could do.
Everything written goes to POSE (outside the repository): skeletons and frames are game- and recording-derived.
"""
import csv
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "ground_truth" / "scripts" / "render"))
import gallery as g  # noqa: E402
from common import exe, tool_env  # noqa: E402

POSE = Path.home() / ".sekiro-research" / "pose"
# COCO keypoint -> bone(s) of the animation skeleton (several: their mean). Ears (3, 4) have no bone.
JOINTS = {0: ("L_Eye", "R_Eye"), 1: ("L_Eye",), 2: ("R_Eye",), 5: ("L_UpperArm",), 6: ("R_UpperArm",),
          7: ("L_Forearm",), 8: ("R_Forearm",), 9: ("L_Hand",), 10: ("R_Hand",), 11: ("L_Thigh",), 12: ("R_Thigh",),
          13: ("L_Calf",), 14: ("R_Calf",), 15: ("L_Foot",), 16: ("R_Foot",)}
KP = list(JOINTS)
NAMES = {0: "nose/eyes", 1: "L eye", 2: "R eye", 5: "L shoulder", 6: "R shoulder", 7: "L elbow", 8: "R elbow",
         9: "L wrist", 10: "R wrist", 11: "L hip", 12: "R hip", 13: "L knee", 14: "R knee", 15: "L ankle", 16: "R ankle"}
SWAP = [0, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11, 14, 13]         # positions in KP after a left/right swap
LIMBS = [(5, 6), (5, 7), (7, 9), (6, 8), (8, 10), (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (1, 2)]


def rotations(yaws, pitches):
    R = []
    for p in pitches:
        cp, sp = np.cos(np.radians(p)), np.sin(np.radians(p))
        Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
        for y in yaws:
            cy, sy = np.cos(np.radians(y)), np.sin(np.radians(y))
            R.append(Rx @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]))
    return np.array(R, np.float32)


FINE = rotations(range(0, 360, 5), range(-15, 40, 5))
COARSE = rotations(range(0, 360, 15), (0, 15, 30))


def bones_file(char, anim):
    return POSE / "bones" / f"{char}_a{g.hkx_of(char, anim):06d}_bones.csv"


_SK = {}


def skeleton(char, anim):
    """(frames, len(KP), 3) joint positions, X mirrored."""
    key = (char, anim)
    if key not in _SK:
        p = bones_file(char, anim)
        head = open(p, encoding="utf-8").readline().strip().split(",")
        col = {h: i for i, h in enumerate(head)}
        D = np.loadtxt(p, delimiter=",", skiprows=1, dtype=np.float32)
        out = np.stack([np.mean([D[:, [col[b + ".x"], col[b + ".y"], col[b + ".z"]]] for b in JOINTS[k]], 0) for k in KP], 1)
        out[:, :, 0] *= -1
        _SK[key] = out
    return _SK[key]


def fit(X, x, w, R):
    """Weak-perspective fit of 3D joints X (..., J, 3) under rotations R (r, 3, 3) to 2D points x (J, 2), weights w (J).
    Returns (error (..., r): weighted RMS in px, s, t, projected points)."""
    P = np.einsum("rij,...kj->...rki", R, X)[..., :2] * np.array([1, -1], np.float32)     # image y points down
    W = w / w.sum()
    Pm = (P * W[:, None]).sum(-2, keepdims=True)
    xm = (x * W[:, None]).sum(0)
    Pc, xc = P - Pm, x - xm
    s = np.maximum((Pc * xc * W[:, None]).sum((-1, -2)) / ((Pc ** 2 * W[:, None]).sum((-1, -2)) + 1e-9), 1e-6)
    proj = s[..., None, None] * Pc + xm
    err = np.sqrt((((proj - x) ** 2).sum(-1) * W).sum(-1))
    return err, s, proj


def height(proj):
    eyes = proj[..., 1:3, :].mean(-2)
    ankles = proj[..., 13:15, :].mean(-2)
    return np.linalg.norm(eyes - ankles, axis=-1)


def load():
    recs = sorted((POSE / "probe").glob("*.npz"))
    return [(p.stem, np.load(p)) for p in recs]


def export_bones():
    seen = {(str(c), int(a)) for _, d in load() for c, a in zip(d["char"], d["anim"])}
    seen |= {(c, a) for c in ("c7100", "c7110") for a in attack_anims(c)}
    (POSE / "bones").mkdir(parents=True, exist_ok=True)
    for char, anim in sorted(seen):
        if bones_file(char, anim).exists():
            continue
        r = subprocess.run([str(exe("posexport")), str(g.GAME / f"{char}.chrbnd.dcx"), str(g.GAME / f"{char}.anibnd.dcx"),
                            str(POSE / "bones"), f"{g.hkx_of(char, anim):06d}", "0"],
                           env=tool_env(BONES="1"), capture_output=True, text=True)
        print(char, anim, r.stdout.strip().splitlines()[-1] if r.returncode == 0 else "FAILED " + r.stderr[-300:], flush=True)


def attack_anims(char):
    """Every attack animation of the character in the castle catalog's chains (the ranking's candidates)."""
    rows, _ = g.catalog()
    out = set()
    for r in rows:
        if r["character"] == char:
            for seq in g.expand(g.parse(r["chain"])):
                out |= {a for a in seq if 3000 <= a < 4000}
    return sorted(out)


def report():
    data = load()
    rows, sheet = [], []
    lib = {}
    for char in ("c7100", "c7110"):
        names, poses = [], []
        for a in attack_anims(char):
            if bones_file(char, a).exists():
                S = skeleton(char, a)[::2]
                names += [a] * len(S)
                poses.append(S)
        lib[char] = (np.array(names), np.concatenate(poses))
    for rec, d in data:
        for i in range(len(d["frame"])):
            char, anim, t = str(d["char"][i]), int(d["anim"][i]), float(d["t"][i])
            S = skeleton(char, anim)
            X = S[min(len(S) - 1, int(round(t * 30)))]
            x = d["kp"][i][KP].astype(np.float32)
            sc = d["score"][i][KP].astype(np.float32)
            w = np.where(sc > 0.3, sc, 0.0) + 1e-3
            err, s, proj = fit(X, x, w, FINE)
            k = int(np.argmin(err))
            errs, s2, _ = fit(X, x[SWAP], w[SWAP], FINE)
            cm = 100.0 / max(float(s[k]), 1e-6)          # s is px per metre; a collapsed fit gives huge errors
            dist = np.minimum(np.linalg.norm(proj[k] - x, axis=-1) * cm, 100.0)
            # ranking over the library, coarse rotations, by the fit's residual in px
            names, L = lib[char]
            best = fit(L, x, w, COARSE)[0].min(-1)
            per = {}
            for a_, v in zip(names, best):
                per[a_] = min(per.get(a_, 1e9), float(v))
            order = sorted(per, key=per.get)
            rank = order.index(anim) + 1 if anim in per else -1
            rows.append({"rec": rec, "frame": int(d["frame"][i]), "char": char, "anim": anim, "t": t,
                         "box": int(d["box"][i][0] >= 0), "confident": int((sc > 0.3).sum()),
                         "err_cm": min(float(err[k]) * cm, 100.0),
                         "err_swapped_cm": min(float(errs.min()) * 100.0 / max(float(s2.flat[int(np.argmin(errs))]), 1e-6), 100.0),
                         "rank": rank, "candidates": len(per), "top1": order[0],
                         **{f"d{j}": float(dist[n]) for n, j in enumerate(KP)},
                         **{f"s{j}": float(sc[n]) for n, j in enumerate(KP)}})
            sheet.append((min(float(err[k]) * cm, 100.0), rec, i, proj[k], anim, t, rank))
    out = POSE / "fit"
    out.mkdir(exist_ok=True)
    with open(out / "fit.csv", "w", newline="", encoding="utf-8") as fh:
        w_ = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w_.writeheader()
        w_.writerows(rows)
    summary(rows)
    sheets(sheet, dict(data))


def summary(rows):
    n = len(rows)
    print(f"{n} frames, {len({r['anim'] for r in rows})} animations; person box held the lock-on dot in "
          f"{sum(r['box'] for r in rows)}; 6+ confident joints (score > 0.3) in {sum(r['confident'] >= 6 for r in rows)}")
    for name, R in (("all", rows), ("box held the dot", [r for r in rows if r["box"]])):
        E = np.array([r["err_cm"] for r in R])
        print(f"{name} ({len(R)}): fitted RMS joint error median {np.median(E):.0f} cm, 75% {np.percentile(E, 75):.0f} cm; "
              f"frames under 10 cm {np.mean(E < 10):.0%}, under 20 cm {np.mean(E < 20):.0%}")
    sw = sum(1 for r in rows if r["err_swapped_cm"] < 0.8 * r["err_cm"])
    print(f"left/right swapped fits clearly better: {sw}/{n}")
    print("per joint: share within 10 cm (within 20 cm), mean score")
    for j in KP:
        D = np.array([r[f"d{j}"] for r in rows])
        S = np.array([r[f"s{j}"] for r in rows])
        print(f"  {NAMES[j]:<11} {np.mean(D < 10):5.0%} ({np.mean(D < 20):4.0%})  score {S.mean():.2f}")
    for char in ("c7100", "c7110"):
        R = [r for r in rows if r["char"] == char]
        if R:
            rk = np.array([r["rank"] for r in R])
            print(f"single-frame ranking {char}: {len(R)} frames, {R[0]['candidates']} candidate animations; "
                  f"true animation first {np.mean(rk == 1):.0%}, top 3 {np.mean((rk >= 1) & (rk <= 3)):.0%}, "
                  f"top 5 {np.mean((rk >= 1) & (rk <= 5)):.0%}, median rank {np.median(rk):.0f}")


def sheets(items, data, n=20):
    """Two sheets of n frames each: spread over the error range (best to worst), detected joints green, fitted truth red."""
    items = sorted(items, key=lambda x: x[0])
    pick = [items[int(round(q))] for q in np.linspace(0, len(items) - 1, n)]
    tiles = []
    for e, rec, i, proj, anim, t, rank in pick:
        d = data[rec]
        img = d["img"][i].copy()
        k = img.shape[0] / d["region"][i][2]
        x = d["kp"][i][KP] * k
        sc = d["score"][i][KP]
        P = proj * k
        idx = {j: n_ for n_, j in enumerate(KP)}
        for a, b in LIMBS:
            cv2.line(img, tuple(np.int32(P[idx[a]])), tuple(np.int32(P[idx[b]])), (40, 40, 230), 2, cv2.LINE_AA)
        for a, b in LIMBS:
            if sc[idx[a]] > 0.3 and sc[idx[b]] > 0.3:
                cv2.line(img, tuple(np.int32(x[idx[a]])), tuple(np.int32(x[idx[b]])), (60, 220, 60), 1, cv2.LINE_AA)
        for n_ in range(len(KP)):
            cv2.circle(img, tuple(np.int32(x[n_])), 3, (60, 220, 60) if sc[n_] > 0.3 else (0, 200, 255), -1, cv2.LINE_AA)
        cv2.rectangle(img, (0, 0), (img.shape[1], 22), (0, 0, 0), -1)
        cv2.putText(img, f"{anim} t{t:.2f} err {e:.0f}cm rank {rank}", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(img)
    rows = [np.hstack(tiles[r * 5:(r + 1) * 5]) for r in range(len(tiles) // 5)]
    sheet = np.vstack(rows)
    half = sheet.shape[0] // 2
    cv2.imwrite(str(POSE / "fit" / "sheet_1.jpg"), sheet[:half], [cv2.IMWRITE_JPEG_QUALITY, 85])
    cv2.imwrite(str(POSE / "fit" / "sheet_2.jpg"), sheet[half:], [cv2.IMWRITE_JPEG_QUALITY, 85])
    print("sheets:", POSE / "fit" / "sheet_1.jpg", POSE / "fit" / "sheet_2.jpg")


if __name__ == "__main__":
    {"bones": export_bones, "report": report}[sys.argv[1]]()
