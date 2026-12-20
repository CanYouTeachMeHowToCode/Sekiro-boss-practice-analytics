"""Whether a video is the recording of a logged fight, and where the fight is in it (owner decision, 2026-11-30: a
player may attach the recording of a fight to its report to get a clip of each failure; the moves and failures always
come from the log, the video only gives the clips).

The check and the alignment are one step. Wolf's HP drops are known exactly from the log (fights.Fight.hp_drops: when,
and the share of his HP before and after). In the video, the HP bar's red part drops at the same moments by the same
share, so a single offset (video time = fight time + offset) lines them up. The video is this fight only when one
offset lines up at least MIN_MATCHED drops, and most of the log's drops inside the video's span (MIN_SHARE), each
within TOLERANCE_S and with the same share of HP lost (within SHARE_TOLERANCE: the share does not depend on how long
the bar is on screen, which grows with the player's maximum HP). Another attempt at the same boss has its hits at other
moments and of other sizes; another boss or an unrelated video has no such drops. When the next best offset lines up
almost as many drops, the answer is not clear and the video is turned away too.

match() needs only the standard library (the backend's tests check it); video_drops() reads the video with OpenCV and
the HUD reader of the video pipeline (hud_read.py), so it runs in the worker's image.
"""
from dataclasses import dataclass

TOLERANCE_S = 0.15          # the video is read 30 times a second; the bar's red part drops on the frame of the hit
SHARE_TOLERANCE = 0.12      # |share lost in the video - share lost in the log|, the share being (before - after) / before
MIN_MATCHED = 3
MIN_SHARE = 0.7             # of the log's drops that fall inside the video
MIN_LEAD = 2                # the best offset must line up this many more drops than any other
VIDEO_MIN_DROP = 0.008      # of the bar's full length: smaller changes are reading noise
VIDEO_SETTLE_S = 0.12       # a drop is measured from the level before it to the level this long after (two hits
                            # 0.17 s apart stay two drops)


@dataclass(frozen=True)
class Drop:
    t: float                # seconds (into the fight for the log, into the video for the video)
    before: float           # the HP level before and after, in any unit: only their ratio is compared
    after: float

    @property
    def share(self) -> float:
        return (self.before - self.after) / self.before if self.before > 0 else 0.0


@dataclass(frozen=True)
class Alignment:
    offset_s: float         # video time = fight time + offset_s
    matched: int            # log drops lined up
    considered: int         # log drops inside the video's span


def _lined_up(log: list[Drop], video: list[Drop], offset: float) -> int:
    """How many log drops have a video drop at fight time + offset (each video drop used once) with the same share."""
    used, n = set(), 0
    for d in log:
        best = None
        for j, v in enumerate(video):
            if j in used or abs(v.t - (d.t + offset)) > TOLERANCE_S or abs(v.share - d.share) > SHARE_TOLERANCE:
                continue
            if best is None or abs(v.t - d.t - offset) < abs(video[best].t - d.t - offset):
                best = j
        if best is not None:
            used.add(best)
            n += 1
    return n


def match(log: list[Drop], video: list[Drop], video_length_s: float) -> tuple[Alignment | None, str | None]:
    """(the alignment, None) when the video is the recording of the logged fight, else (None, why): too_few_hits (the
    log has fewer than MIN_MATCHED drops: nothing to check the video against) or not_this_fight."""
    if len(log) < MIN_MATCHED:
        return None, "too_few_hits"
    candidates = sorted({round(v.t - d.t, 3) for d in log for v in video if abs(v.share - d.share) <= SHARE_TOLERANCE})
    scored = []
    for offset in candidates:
        n = _lined_up(log, video, offset)
        if n >= MIN_MATCHED:
            scored.append((n, offset))
    if not scored:
        return None, "not_this_fight"
    scored.sort(key=lambda x: (-x[0], x[1]))
    n, offset = scored[0]
    # refine: the mean of the lined-up pairs' differences
    pairs = [(d, v) for d in log for v in video
             if abs(v.t - (d.t + offset)) <= TOLERANCE_S and abs(v.share - d.share) <= SHARE_TOLERANCE]
    if pairs:
        offset = sum(v.t - d.t for d, v in pairs) / len(pairs)
    rival = max((m for m, o in scored if abs(o - scored[0][1]) > 2 * TOLERANCE_S), default=0)
    inside = [d for d in log if 0 <= d.t + offset <= video_length_s]
    if n < MIN_MATCHED or n < MIN_SHARE * len(inside) or n - rival < MIN_LEAD:
        return None, "not_this_fight"
    return Alignment(offset_s=round(offset, 3), matched=n, considered=len(inside)), None


def video_drops(video, progress=None) -> tuple[list[Drop], float]:
    """Wolf's HP drops in a video, read from the HP bar 30 times a second, and the video's length in seconds. Times are
    the frames' own timestamps, not frame number / frame rate: a game recording drops frames now and then (Steam's
    recording of 2026-11-30 drifted 2.5 s from its frame count over 4 minutes), and the log's clock does not.
    The bar is read up to its end as the video pipeline reads it (hud_read.hp_cut): with less vitality it is shorter
    than the strip, and read whole the HUD was missed in most frames around a hit (2026-12-19: one of three drops
    found in a recording of a save with fewer prayer necklaces)."""
    import cv2

    from .. import hud_read, sampling
    from ..overlay_mask import mask_overlay

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = sampling.step(fps)
    scale = cap.get(cv2.CAP_PROP_FRAME_WIDTH) / hud_read.BASE_W
    times, strips = [], []
    n = 0
    while cap.grab():
        if n % step == 0:
            ok, frame = cap.retrieve()
            if ok:
                strips.append(hud_read.columns(mask_overlay(frame), hud_read.HP_ROWS, hud_read.HP_X0, hud_read.HP_X1))
                times.append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
        n += 1
        if progress and n % 600 == 0:
            progress(n / total)
    cap.release()
    return drops_of_series(times, levels_of_strips(strips, scale)), (times[-1] if times else n / fps)


def levels_of_strips(strips, scale=1.0) -> list[float | None]:
    """The HP level of each frame's HP strip (hud_read.columns), None where no HUD was read; read up to the bar's end."""
    from .. import hud_read

    _, cut = hud_read.hp_cut(strips, scale)
    levels = []
    for cols in strips:
        hud, hp, _ = hud_read.read_hp(cols[:cut] if cut else cols, scale)
        levels.append(hp if hud else None)
    return levels


def drops_of_series(times: list[float], levels: list[float | None]) -> list[Drop]:
    """The drops of an HP-bar series (None where no HUD was read): the first sample of each fall of at least
    VIDEO_MIN_DROP, with the level VIDEO_SETTLE_S later as its result."""
    out, k = [], 1
    while k < len(times):
        a, b = levels[k - 1], levels[k]
        if a is not None and b is not None and a - b >= VIDEO_MIN_DROP:
            end = k
            while end + 1 < len(times) and times[end + 1] - times[k] <= VIDEO_SETTLE_S:
                end += 1
            settled = [x for x in levels[k:end + 1] if x is not None]
            after = min(settled) if settled else b
            if a - after >= VIDEO_MIN_DROP:
                out.append(Drop(times[k], a, after))
            k = end + 1
            continue
        k += 1
    return out
