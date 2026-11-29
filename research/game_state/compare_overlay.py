"""Does the logged animation match the dev-menu overlay? (feasibility test, 2026-11-29)

Usage: python -I compare_overlay.py <log.csv> <overlay work dir with frames.csv>

The overlay reading is step 1 of research/ground_truth/scripts/overlay (overlay_extract.py extract): for every video
frame, line 1 of the "Active Anime" list as an animation ID. The log is sekiro_state.py's (60 rows a second, module 2
of the locked-on character as raw bytes).

Module 2 as read on 2026-11-29: ten 0x14-byte entries from 0x20 (animation ID, time before and after this frame's
update, length, 0), the animation updates of the last five frames, two a frame; the write position at 0xE8. The
newest entry is the animation that started last.

What line 1 shows: while two animations blend, line 1 is the outgoing one and the one that just started is on line 2
(ten frames read by eye, 2026-11-29). So the comparison uses the frames where the log holds a single animation for
the rows around it; there line 1 must be that animation.

1. Offset between the video's and the log's clocks: coarse, from the moments line 1 and the log's newest animation
   change to the same ID (the most common difference); fine, the shift within ±0.3 s with the most agreement.
2. Every frame with a log row within 20 ms, classified: agrees; the overlay read a 3 as an 8 or the other way round
   (step 1's digit templates confuse them); the overlay still shows the animation the log had in the 0.5 s before (a
   blend the log's five frames no longer hold); other.
"""
import csv
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ENTRY0, ENTRY, N_ENTRIES = 0x20, 0x14, 10


def entries(raw):
    """Animation IDs of module 2's entries, newest first."""
    b = bytes.fromhex(raw)
    pos = struct.unpack_from("<i", b, 0xE8)[0]
    return [struct.unpack_from("<i", b, ENTRY0 + ENTRY * ((pos - d) % N_ENTRIES))[0] for d in range(1, N_ENTRIES + 1)]


def misread_38(a, b):
    return a != b and all(p == q or {p, q} == {"3", "8"} for p, q in zip(f"{a:06d}", f"{b:06d}"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    log_path, work = Path(sys.argv[1]), Path(sys.argv[2])
    ov = [(float(r["time"]), int(r["anim"][5:])) for r in csv.DictReader(open(work / "frames.csv", encoding="utf-8"))
          if r["line"] == "1" and r["anim"]]
    lg = [r for r in csv.DictReader(open(log_path, encoding="utf-8")) if r["boss_raw"]]
    lt = np.array([float(r["t_unix"]) for r in lg])
    ents = [entries(r["boss_raw"]) for r in lg]
    newest = np.array([e[0] for e in ents])
    single = np.array([len(set(e)) == 1 for e in ents])
    print(f"overlay: {len(ov)} frames with line 1; log: {len(lg)} rows with a target")

    # 1. offset
    o_chg = [(t, a) for (t, a), (_, p) in zip(ov[1:], ov) if a != p]
    l_chg = {}
    for i in range(1, len(lg)):
        if newest[i] != newest[i - 1]:
            l_chg.setdefault(int(newest[i]), []).append(lt[i])
    diffs = [x - t for t, a in o_chg for x in l_chg.get(a, [])]
    coarse = Counter(round(d, 1) for d in diffs).most_common(1)[0][0]
    ot = np.array([t for t, _ in ov])
    oa = np.array([a for _, a in ov])

    def classify(off):
        j = np.clip(np.searchsorted(lt, ot + off), 1, len(lt) - 1)
        j = np.where(np.abs(lt[j - 1] - ot - off) < np.abs(lt[j] - ot - off), j - 1, j)
        near = np.abs(lt[j] - ot - off) <= 0.02
        steady = np.array([single[max(0, k - 2):k + 3].all() for k in j])
        return j, near & steady

    best = None
    for d in np.arange(-0.3, 0.3001, 1 / 120):
        j, keep = classify(coarse + d)
        score = np.mean(oa[keep] == newest[j[keep]]) if keep.any() else 0
        if best is None or score > best[0]:
            best = (score, coarse + d)
    off = best[1]
    print(f"offset (log clock - video clock): {off:.3f} s")

    # 2. classify
    j, keep = classify(off)
    cats = Counter()
    for k in np.nonzero(keep)[0]:
        a, i = int(oa[k]), int(j[k])
        if a == newest[i]:
            cats["agrees"] += 1
        elif misread_38(a, int(newest[i])):
            cats["overlay read 3 and 8 the other way round"] += 1
        elif any(a in ents[x] for x in range(max(0, i - 30), i)):
            cats["overlay still shows the animation before (blend)"] += 1
        else:
            cats["other"] += 1
    n = sum(cats.values())
    print(f"\n{n} frames where the log holds one animation (and a log row within 20 ms):")
    for k, v in cats.most_common():
        print(f"  {k:50s} {v:6d} {v / n:7.2%}")
    print(f"  agreement without the overlay's 3/8 misreads: "
          f"{cats['agrees'] / (n - cats['overlay read 3 and 8 the other way round']):.2%}")


if __name__ == "__main__":
    main()
