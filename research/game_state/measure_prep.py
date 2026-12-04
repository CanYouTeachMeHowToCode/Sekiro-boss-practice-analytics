"""Before a measurement (companion plan step 3, plan_owl_father.md step 7): the automatic checks of a log, and where the log is
in its recording.

Usage: python -I measure_prep.py checks <log.csv> <boss>
       python -I measure_prep.py offset <log.csv> <boss> <video>
    boss    the product slug, such as owl-father

checks, per fight of the boss:
- gaps: pairs of frames more than GAP_S apart (a missed read);
- unknown animations: an ID the boss's TAE classes do not know;
- chain check: plays with the verdict 对不上;
- posture breaks whose posture value did not jump back to its maximum (a break that the analysis may have misread).
None of them names a move, so they can be run before the owner's blind labels (the posture breaks are only counted).

offset: t_unix of the log minus the video's time, for review_export.py and tick_page.py. Each fight's HP drops are lined up
with the drops of Wolf's HP bar in the video (gamelog/align.py, which the worker uses), and every fight must agree within
AGREE_S.
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "analysis"))
sys.path.insert(0, str(HERE.parents[0] / "failure_attribution/scripts"))
from sekiro_analysis.gamelog import align, chains, fights  # noqa: E402
from common import analysis_boss  # noqa: E402

GAP_S, AGREE_S = 0.1, 0.1


def checks(log, boss):
    frames = fights.read_frames(log, boss)
    known = {c: {int(a) for (ch, a) in chains.chains_of(boss).klass if ch == c} for c in boss.characters.values()}
    for n, f in enumerate(fights.split_fights(frames, boss), 1):
        sub = frames[f["start"]:f["end"]]
        if len(sub) < fights.MIN_FRAMES or not any(b for _, _, b in sub):
            continue
        gaps = [(a[0], b[0] - a[0]) for a, b in zip(sub, sub[1:]) if b[0] - a[0] > GAP_S]
        unknown = sorted({(ch, a) for _, _, present in sub for ch, (_, _, ents) in present.items()
                          for a, _, _ in ents if a not in known[ch]})
        ov = fights.LogOverlay(f"fight-{n}", sub, boss)
        rows = [r for o in (ov, *ov.partners) for r in o.chain_rows]
        breaks = fights.break_starts(frames, f["start"], f["end"])
        print(f"fight {n}: {sub[0][0]:.0f}-{sub[-1][0]:.0f} s, phase reached {max(ov.phase)}, "
              f"{'won' if fights.is_won(sub, ov) else 'not won'}; {len(sub)} frames, gaps over {GAP_S} s: {len(gaps)} {gaps[:3]}; "
              f"unknown animations: {unknown or 'none'}; chain check {len(rows)} plays, "
              f"对不上 {sum(r['verdict'] == '对不上' for r in rows)}; posture breaks {len(breaks)}, "
              f"without the refill {sum(not b[2] for b in breaks)}")


def offset(log, boss, video):
    first = next(csv.DictReader(open(log, encoding="utf-8")))
    base = float(first["t_unix"])
    drops, length = align.video_drops(video, lambda p: print(f"\r  reading the HP bar {p:.0%}", end="", file=sys.stderr))
    print(f"\nvideo {length:.1f} s, {len(drops)} HP drops on the bar")
    found = []
    for n, fight in enumerate(fights.analyze(log, boss), 1):
        a, why = align.match([align.Drop(*d) for d in fight.hp_drops], drops, length)
        if a is None:
            print(f"fight {n}: not lined up ({why}; {len(fight.hp_drops)} drops in the log)")
            continue
        found.append(base + fight.start_s - a.offset_s)
        print(f"fight {n}: {a.matched} of {a.considered} drops line up; t_unix - video time = {found[-1]:.3f}")
    if found:
        spread = max(found) - min(found)
        print(f"offset {sum(found) / len(found):.3f}, spread {spread:.3f} s" + ("" if spread <= AGREE_S else "  <-- the fights disagree"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 4 or sys.argv[1] not in ("checks", "offset"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "checks":
        checks(sys.argv[2], analysis_boss(sys.argv[3]))
    else:
        offset(sys.argv[2], analysis_boss(sys.argv[3]), sys.argv[4])
