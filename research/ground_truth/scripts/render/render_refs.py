"""Synthetic reference recordings: every catalog chain rendered as the pipeline crops a real fight (plan B, 2026-11-29).

Usage: python -I render_refs.py <worker index> <worker count>    renders its share of the chains into render_dir/refs
       python -I render_refs.py features                          DINOv2 features of every synthetic recording (GPU)

For each branch of each approved catalog move (as gallery.py plays them), and for each lock-on camera in CAMERAS, a
folder render_dir/refs/<entry>_<branch>_<camera>/ that move_match.Rec reads like a real work folder:
    boss_track.csv     frame, time_s, state (always "dot"), x, y, ncc
    boss_crops.npz     256x256 JPEG crops, as analysis/sekiro_analysis/boss_track.py stores them
    events.csv         header only
    refs.json          one reference per damage window: animation, hit, kind, time in the folder, entry, character
The camera keeps a horizontal distance and angle from the boss's chest (the vertex nearest the chest centre in the
rest pose), 1.6 m up, and looks at it, like the lock-on camera; it follows the boss, so the boss keeps the size a
lock-on fight shows (a fixed camera let a dashing boss fill the crop, 2026-11-29); the 2560x1440 frame (vertical field of
view FOV) is cropped as boss_track.py does: a 640 px square centred 80 px below the lock-on point, scaled to 256.
The chain is padded with its first pose for PAD_BEFORE and its last for PAD_AFTER, so every reference has the 1.5 s
before and 1.0 s after that a comparison reads. Background: a flat dark colour close to the castle roof at night.
Everything written is derived from the game's assets: render_dir is outside the repository.
"""
import csv
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gallery as g  # noqa: E402
from common import RENDER  # noqa: E402

OUT = RENDER / "refs"
CAMERAS = {f"d{d}a{a:+d}": (d, a) for d in (5, 8) for a in (-30, 0, 30)}
FOV = 45.0
W, H, CROP, DROP, SIZE = 2560, 1440, 640, 80, 256
PAD_BEFORE, PAD_AFTER = 1.5, 1.0
BG = (50, 47, 45)          # BGR, dark blue-grey
F = (H / 2) / np.tan(np.radians(FOV) / 2)
LIGHT = np.array([0.3, 0.6, -0.75], np.float32) / np.linalg.norm([0.3, 0.6, -0.75])


def chest_vertex(char):
    """Index of the rest-pose vertex nearest the chest centre (front of the body at 1.35 m)."""
    rows = list(csv.DictReader(open(RENDER / char / f"{char}_verts.csv")))
    V = np.array([[float(r["x"]), float(r["y"]), float(r["z"])] for r in rows], np.float32)
    return int(np.argmin(np.linalg.norm(V - np.array([0.0, 1.35, -0.12]), axis=1)))


def crop(V, T, cam, look):
    """The 256x256 crop of the frame a camera at `cam` aiming at `look` would show (painter's algorithm)."""
    fwd = (look - cam) / np.linalg.norm(look - cam)
    right = np.cross(fwd, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    rel = V - cam
    P = np.stack([rel @ right, rel @ up, rel @ fwd], -1)
    tri = P[T]
    keep = tri[:, :, 2].min(1) > 0.1
    tri = tri[keep]
    sx = W / 2 + F * tri[:, :, 0] / tri[:, :, 2]
    sy = H / 2 - F * tri[:, :, 1] / tri[:, :, 2]
    s = SIZE / CROP
    u = (sx - (W / 2 - CROP / 2)) * s
    v = (sy - (H / 2 + DROP - CROP / 2)) * s
    inside = (u.max(1) >= 0) & (u.min(1) < SIZE) & (v.max(1) >= 0) & (v.min(1) < SIZE)
    tri, u, v = tri[inside], u[inside], v[inside]
    wv = V[T][keep][inside]
    n = np.cross(wv[:, 1] - wv[:, 0], wv[:, 2] - wv[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    gray = 35 + 110 * np.abs(n @ LIGHT)          # dark, like the boss in the night footage
    xy = np.clip(np.stack([u, v], -1), -2 * SIZE, 3 * SIZE).round().astype(np.int32)
    img = np.empty((SIZE, SIZE, 3), np.uint8)
    img[:] = BG
    for i in np.argsort(-tri[:, :, 2].mean(1)):
        c = int(gray[i])
        cv2.fillConvexPoly(img, xy[i], (c, c, c), cv2.LINE_AA)
    return img


def chain(char, entry, k, anims, T, wins, chest):
    """Render one chain branch for every camera; returns the folders written."""
    tmp = RENDER / f"tmp_refs_{entry}_{k}"
    tmp.mkdir(parents=True, exist_ok=True)
    plan, B = [], np.eye(4)
    for j, a in enumerate(anims):
        root = g.export(char, a, tmp, 600)
        n = len(root)
        if j < len(anims) - 1 and wins.get(a):
            n = min(n, int(round((max(e for _, _, e in wins[a]) + 0.4) * 30)) + 1)
        plan.append((a, n, root, B.copy()))
        B = root[n - 1] @ B

    def frames():
        for a, n, root, base in plan:
            for f in range(n):
                V = np.fromfile(tmp / f"{char}_a{g.hkx_of(char, a):06d}_f{f}.bin", np.float32).reshape(-1, 3)
                V = (np.hstack([V, np.ones((len(V), 1), np.float32)]) @ (root[f] @ base))[:, :3]
                yield V * np.array([-1, 1, 1], np.float32)

    # references: every damage window, at the moment it opens (projectiles: when fired), in folder time
    refs, t0 = [], PAD_BEFORE
    for a, n, root, base in plan:
        for kind, s, e in sorted(wins.get(a, []), key=lambda w: w[1]):
            if s * 30 < n:
                hit = sum(1 for kd, s2, _ in wins.get(a, []) if kd in ("attack", "throw") and s2 <= s) if kind != "bullet" else None
                refs.append({"anim": a, "hit": hit, "kind": kind, "t": round(t0 + s, 4), "entry": entry, "char": char})
        t0 += n / 30
    pre, post = int(round(PAD_BEFORE * 30)), int(round(PAD_AFTER * 30))
    written = []
    for name, (dist, ang) in CAMERAS.items():
        offset = np.array([np.sin(np.radians(ang)) * dist, 0.0, -np.cos(np.radians(ang)) * dist], np.float32)
        crops = []
        for V in frames():
            look = V[chest]
            cam = np.array([look[0] + offset[0], 1.6, look[2] + offset[2]], np.float32)   # follows the boss
            crops.append(crop(V, T, cam, look))
        crops = [crops[0]] * pre + crops + [crops[-1]] * post
        d = OUT / f"{entry}_{k}_{name}"
        d.mkdir(parents=True, exist_ok=True)
        blobs = [cv2.imencode(".jpg", c, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes() for c in crops]
        np.savez(d / "boss_crops.npz", data=np.frombuffer(b"".join(blobs), np.uint8),
                 offsets=np.cumsum([0] + [len(x) for x in blobs]))
        with open(d / "boss_track.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "time_s", "state", "x", "y", "ncc"])
            for i in range(len(crops)):
                w.writerow([i, f"{i / 30:.3f}", "dot", W // 2, H // 2, "1.000"])
        (d / "events.csv").write_text("key,type,time_s,frame,hp_before,hp_after,linked,note\n", encoding="utf-8")
        (d / "refs.json").write_text(json.dumps({"camera": name, "anims": anims, "refs": refs}, indent=1), encoding="utf-8")
        written.append(d)
    shutil.rmtree(tmp)
    return written


def features():
    from sekiro_analysis.boss_features import features as feats
    for d in sorted(OUT.iterdir()):
        if (d / "boss_crops.npz").exists() and not (d / "boss_feats_small14.npy").exists():
            feats(d, device="cuda")


if __name__ == "__main__":
    if sys.argv[1] == "features":
        sys.path.insert(0, str(g.GT.parents[1] / "analysis"))
        features()
        sys.exit()
    w, nw = int(sys.argv[1]), int(sys.argv[2])
    rows, _ = g.catalog()
    T = {c: g.tris(c) for c in g.CHR}
    W_ = {c: g.windows(c) for c in g.CHR}
    chest = {c: chest_vertex(c) for c in g.CHR}
    for r in rows[w::nw]:
        char = r["character"]
        for k, anims in enumerate(g.expand(g.parse(r["chain"]))[:3]):
            if (OUT / f"{r['entry']}_{k}_{next(iter(CAMERAS))}" / "refs.json").exists():
                continue
            out = chain(char, r["entry"], k, anims, T[char], W_[char], chest[char])
            print(r["entry"], k, "→".join(map(str, anims)), len(out), "cameras", flush=True)
