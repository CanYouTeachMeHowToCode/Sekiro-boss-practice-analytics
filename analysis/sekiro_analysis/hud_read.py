"""Read Wolf's HP and posture from the game HUD.

Research use (research/failure_attribution/scripts/hud_read.py runs these functions):
    python -I hud_read.py cache  <video> <cache.npz> [--step N]   decode once, keep per-column HUD colours
    python -I hud_read.py series <cache.npz> <out.csv>             HP, posture and HUD visibility per frame

The cache keeps, for every N-th frame (default: 30 a second, sampling.step), the median HSV colour of each column of the HUD strips, so
thresholds can be tuned without decoding the video again. The hue median is taken with the hue rotated by 90, since red
sits at both ends of the range; caches built before this was fixed read some red columns as cyan and must be rebuilt.
Frames go through mask_overlay() first, like everywhere in the pipeline, although these strips never touch the overlay.

Geometry, measured at 2560×1440 and scaled to other resolutions:
    HP bar       rows 1304–1314, x 148–980 (left edge to right end cap) for the owner's bar. The bar is shorter with
                 fewer prayer necklaces (x 148–505 in the owner's clips of 2026-11-17): series() finds the cap's place
                 in the video (bar_end) and reads the bar up to it.
    posture bar  rows 1238–1247, x 1280 ± 290; a white pin marks the centre (± 6)
    boss HP bar  rows 122–142, x 151–695, top left under the deathblow markers. Only rows 124–131 are read: in the
                 dev-menu recordings the overlay's "[Active Anime]" header (left visible on purpose) crosses the lower
                 rows.
Colours (OpenCV HSV, H 0–179):
    HP           red: H <= 12 or >= 168, S >= 70, V >= 80; just lost (pale): S <= 45, V >= 120; empty track: V <= 70.
                 At another size than 2560×1440 (the cache keeps the scale) the ~2 px end cap is resampled into the
                 strip's last two columns and blends into one of them (1080p: V ≈ 110 next to ≈ 155), so only the
                 brighter of the two has to pass; and the video's colour at half resolution (4:2:0) tints the thin cap
                 with the red bar beside it (S 39–65 at 1080p against 3–5 at 1440p), so its saturation may reach
                 CAP_S_SCALED. At 2560×1440 the test is unchanged.
                 The HUD is on screen when the bar's right end cap (the strip's last two columns: light grey, S <= 30,
                 V >= 120, at least 40 brighter than the track just left of it) shows, or when every column reads as
                 red, pale or dark track on a screen that is not black. The empty track is see-through, so with little
                 HP and the red low-HP vignette it can read V 71–96; the cap does not change (rec 2026-10-16-castle-1
                 40–44 s). A fade to black, a cutscene and the pause menu have no cap.
    boss HP      red: H <= 12 or >= 168, S >= 70, V >= 70; just lost (pale): S <= 45, V >= 90; empty track: V <= 70.
                 Wolf's deathblow takes all the remaining HP at once: the red goes pale, then drains.
    posture      the posture is the bright part growing from the centre: V >= 140, S >= 120, warm hue (H <= 35 or
                 >= 170). It turns from yellow (H ≈ 25) to orange-red (H ≈ 13) as it fills. The track around it is
                 dimmer (V ≈ 70–130), orange or red. The ends of the bar taper to a point, so a full bar can read as
                 little as 0.84.
    break line   when Wolf's posture breaks, the bar turns for a few tenths of a second into a thin bright red line
                 about twice its width, without the end chevrons (rows ≈ 1242–1251, reaching x 1280 ± 450 or further).
                 A full bar cleared by Wolf's own deathblow or at a resurrection only turns dark red and keeps its
                 shape and chevrons (± 290). The line is measured where the normal bar never reaches, x 1280 ± 340–450,
                 on rows 1243–1250, against rows 1232–1239 just above: red hue (H >= 165 or <= 6), S >= 100, V >= 75,
                 and at least 30 brighter or 50 more saturated than the rows above, so it shows in dark scenes and on
                 snow.
The output columns: frame, time_s, hud (HP bar on screen), hp, hp_lost (0..1 of the bar), posture_bar (posture bar on
screen), posture (0..1 of PO_HALF), break_line (share of line-coloured columns on the weaker side, 0..1), boss_bar
(boss HP bar on screen), boss_hp, boss_lost (0..1 of the bar), boss_v (median brightness of the boss bar strip, which
does not change when Wolf is hit but falls to 0 when the screen fades to black).
"""
import csv

import cv2
import numpy as np

from . import sampling
from .overlay_mask import BASE_H, BASE_W, mask_overlay

HP_ROWS, HP_X0, HP_X1 = (1304, 1314), 148, 980
PO_ROWS, PO_CX, PO_HALF, PIN = (1238, 1247), 1280, 290, 6
LINE_ROWS, ABOVE_ROWS, LINE_IN, LINE_OUT = (1243, 1250), (1232, 1239), 340, 450
BOSS_ROWS, BOSS_X0, BOSS_X1 = (124, 131), 151, 695
CAP_S_SCALED = 80


def columns(frame, rows, x0, x1):
    h, w = frame.shape[:2]
    sx, sy = w / BASE_W, h / BASE_H
    part = frame[int(rows[0] * sy):int(rows[1] * sy) + 1, int(x0 * sx):int(x1 * sx)]
    part = cv2.resize(part, (x1 - x0, part.shape[0]), interpolation=cv2.INTER_AREA) if sx != 1 else part
    hsv = cv2.cvtColor(part, cv2.COLOR_BGR2HSV).astype(np.int16)
    hsv[..., 0] = (hsv[..., 0] + 90) % 180        # red sits at both ends of the hue range (0 and 179): rotate it to the
    med = np.median(hsv, axis=0)                   # middle so a column of 178s and 1s does not have a median of 90
    med[:, 0] = (med[:, 0] + 90) % 180
    return med.astype(np.uint8)


def cache(video, out, step=None, progress=None, frames=None):
    """Writes the cache to `out`, reading every `step`-th frame (default: 30 a second, sampling.step); `progress`
    (optional) is called with the fraction of the video read; `frames` (optional) with the number and the decoded,
    unmasked image of every frame read, so another step reads them without decoding the video again
    (phase_read.Reader, version 4)."""
    cap = cv2.VideoCapture(str(video))
    fps, total = cap.get(cv2.CAP_PROP_FPS), max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = step or sampling.step(fps)
    read, hp, po, line, boss = [], [], [], [], []
    n = 0
    while cap.grab():
        if n % step == 0:
            ok, frame = cap.retrieve()
            if frames:
                frames(n, frame)
            frame = mask_overlay(frame)
            read.append(n)
            hp.append(columns(frame, HP_ROWS, HP_X0, HP_X1))
            po.append(columns(frame, PO_ROWS, PO_CX - PO_HALF, PO_CX + PO_HALF))
            sides = [(PO_CX - LINE_OUT, PO_CX - LINE_IN), (PO_CX + LINE_IN, PO_CX + LINE_OUT)]
            line.append(np.vstack([np.hstack([columns(frame, LINE_ROWS, a, b), columns(frame, ABOVE_ROWS, a, b)])
                                   for a, b in sides]))
            boss.append(columns(frame, BOSS_ROWS, BOSS_X0, BOSS_X1))
        n += 1
        if n % 600 == 0 and progress:
            progress(n / total)
    width = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    np.savez_compressed(out, frame=np.array(read), fps=fps, hp=np.stack(hp), posture=np.stack(po), line=np.stack(line),
                        boss=np.stack(boss), scale=width / BASE_W)
    print(f"{n} frames, {len(read)} cached from {video}")


def run_from(mask, start, max_gap=4):
    """Length of the run of True values from `start`, allowing short gaps."""
    end, gaps = start, 0
    for x in range(start, mask.size):
        if mask[x]:
            end, gaps = x + 1, 0
        else:
            gaps += 1
            if gaps > max_gap:
                break
    return end - start


def read_hp(cols, scale=1.0):
    h, s, v = (cols[:, i].astype(int) for i in range(3))
    red = ((h <= 12) | (h >= 168)) & (s >= 70) & (v >= 80)
    pale = (s <= 45) & (v >= 120)
    dark = v <= 70
    n = red.size
    hp = run_from(red, 0)
    lost = run_from(pale, hp) if hp < n else 0
    if scale == 1.0:
        cap = (s[-2:] <= 30).all() and (v[-2:] >= 120).all() and v[-2:].mean() - v[-8:-3].mean() >= 40
    else:   # scaled to 832 columns, the ~2 px cap blends into its neighbour: the brighter of the two columns must pass
        c = int(np.argmax(v[-2:])) - 2
        cap = s[c] <= CAP_S_SCALED and v[c] >= 120 and v[c] - v[-8:-3].mean() >= 40
    hud = bool(cap) or ((red | pale | dark).mean() >= 0.9 and v.mean() > 25)
    return hud, hp / n, lost / n


def read_posture(cols):
    h, s, v = (cols[:, i].astype(int) for i in range(3))
    c = PO_HALF
    fill = (v >= 140) & (s >= 120) & ((h <= 35) | (h >= 170))
    right = run_from(fill, c + PIN)
    left = run_from(fill[::-1], c + PIN)
    reach = min(left, right)            # the bar grows symmetrically; the shorter side resists stray colour
    return reach > 2, (PIN + reach) / PO_HALF if reach > 2 else 0.0


def read_boss(cols):
    h, s, v = (cols[:, i].astype(int) for i in range(3))
    red = ((h <= 12) | (h >= 168)) & (s >= 70) & (v >= 70)
    pale = (s <= 45) & (v >= 90)
    dark = v <= 70
    n = red.size
    hp = run_from(red, 0)
    lost = run_from(pale, hp) if hp < n else 0
    return (red | pale | dark).mean() >= 0.9, hp / n, lost / n


def cap_at(cols, scale=1.0):
    """The column where the HP bar's end cap starts in one frame, or None: the first bright, greyish column with the
    dark track or the red bar just left of it."""
    h, s, v = (cols[:, i].astype(int) for i in range(3))
    red = ((h <= 12) | (h >= 168)) & (s >= 70) & (v >= 80)
    dark = v <= 70
    cap = (s <= (40 if scale == 1.0 else CAP_S_SCALED)) & (v >= 120)
    return next((c for c in range(20, len(v) - 1) if cap[c] and v[c] - v[c - 7:c - 2].mean() >= 40
                 and (red[c - 6:c - 1] | dark[c - 6:c - 1]).mean() >= 0.8), None)


def bar_end(hp, scale=1.0):
    """The column where the HP bar ends in this video, from the cap's most frequent place, or None when no place is
    frequent enough. The bar's length follows Wolf's vitality (prayer necklaces), so it is fixed through one fight."""
    found = [c for c in (cap_at(cols, scale) for cols in hp) if c is not None]
    if not found:
        return None
    values, counts = np.unique(found, return_counts=True)
    k = int(np.argmax(counts))
    return int(values[k]) if counts[k] >= max(50, 0.3 * len(found)) else None


def hp_cut(hp, scale=1.0):
    """(the cap's column, where each frame's HP strip is read up to) for the HP strips of one video. A shorter bar ends
    inside the strip: it is read up to and with its cap, so the cap is the last two columns as for the full bar. A bar
    that ends at the strip's end (every recording before 2026-11-17), or whose cap is not found often enough, is read
    whole: the cut is None."""
    end = bar_end(hp, scale)
    width = len(hp[0]) if len(hp) else 0
    return end, (end + 2 if end is not None and end < width - 4 else None)


def read_line(cols):
    h, s, v, s_above, v_above = (cols[:, i].astype(int) for i in (0, 1, 2, 4, 5))
    red = ((h >= 165) | (h <= 6)) & (s >= 100) & (v >= 75) & ((v - v_above >= 30) | (s - s_above >= 50))
    half = red.size // 2
    return min(red[:half].mean(), red[half:].mean())


def series(cache_file, out):
    d = np.load(cache_file)
    if "line" not in d or "boss" not in d:
        raise ValueError(f"{cache_file} has no break-line or boss HP strip: rebuild it (hud_pipeline.py <id> --recache)")
    fps = float(d["fps"])
    scale = float(d["scale"]) if "scale" in d else 1.0        # caches from before 2026-11-14 are all 2560×1440
    end, cut = hp_cut(d["hp"], scale)
    width = d["hp"].shape[1]
    print(f"HP bar: cap at column {end} of {width}" + (f", read up to column {cut}" if cut else ", whole strip"))
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["frame", "time_s", "hud", "hp", "hp_lost", "posture_bar", "posture", "break_line", "boss_bar", "boss_hp",
                    "boss_lost", "boss_v"])
        for n, hp_cols, po_cols, line_cols, boss_cols in zip(d["frame"], d["hp"], d["posture"], d["line"], d["boss"]):
            hud, hp, lost = read_hp(hp_cols[:cut] if cut else hp_cols, scale)
            bar, posture = read_posture(po_cols) if hud else (False, 0.0)
            line = read_line(line_cols) if hud else 0.0
            boss_bar, boss_hp, boss_lost = read_boss(boss_cols)
            w.writerow([int(n), f"{n / fps:.3f}", int(hud), f"{hp:.4f}", f"{lost:.4f}", int(bar), f"{posture:.4f}",
                        f"{line:.3f}", int(boss_bar), f"{boss_hp:.4f}" if boss_bar else "0.0000",
                        f"{boss_lost:.4f}" if boss_bar else "0.0000", f"{np.median(boss_cols[:, 2]):.1f}"])
    print(f"wrote {out}")
