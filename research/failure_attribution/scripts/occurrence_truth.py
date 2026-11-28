"""V4 M5 step 1: every move occurrence in the dev-menu recordings, from their overlay readings (the M5 answers).

Usage: python -I occurrence_truth.py [recording id ...]      (default: every recording with overlay readings)

Writes research/ground_truth/observations/<ruleset>/genichiro/<recording>/move_occurrences.csv and prints a summary.

The owner's rule (2026-11-29, plan_m5.md): an occurrence is one play of a product move under the version-2 rules.
  - Plays come from the chain check (observations/.../chain_check.csv): an animation that continues the one before
    (a chain step or a visible interrupt, as failure_answers.CONTINUES) belongs to the same play; any other starts one.
  - Each animation of a play gets its product move as failure_answers.moves_of_hit gives it for a hit: the moves of
    its catalog entries in this phase (narrowed by the chain around it), or the move the version-2 table counts it as
    apart (a plain arrow is Arrow Shot, a Mikiri thrust inside another move is Perilous Thrust). Consecutive
    animations of a play with the same move form one occurrence; a different move starts another.
  - Only animations that reached a damage window count (an attack, a throw or a fired projectile, from
    engine/genichiro_attack_windows.csv): a play stopped before its first damage window is listed as cut, not counted.
  - An occurrence hit Wolf when a failure of failure_answers.csv (the overlay's answers, which the owner reviewed)
    falls inside it with the same move.
"""
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import observation_dir, recordings, work_dir  # noqa: E402
from failure_answers import CONTINUES, MOVES, WINDOWS, moves_of_hit, read  # noqa: E402

DAMAGE = ("attack", "throw", "bullet")
ZH = {m["slug"]: m["zh"] for m in MOVES}
FIELDS = ["index", "phase", "character", "start_s", "end_s", "first_damage_s", "anims", "entries", "moves", "move_zh",
          "apart", "hit", "failures", "note"]


def mmss(s):
    m, sec = s.split(":")
    return int(m) * 60 + float(sec)


def occurrences(rec_id, obs):
    rows = [r for r in read(obs.parent / "chain_check.csv") if r["recording"] == rec_id]
    rows.sort(key=lambda r: mmss(r["time"]))
    occ = defaultdict(list)                       # anim -> [(start, end)] from the overlay readings
    for r in read(obs / "occurrences.csv"):
        occ[int(r["anim"][5:])].append((float(r["start_time"]), float(r["end_time"])))
    # plays and chain-step segments, as failure_answers.Overlay numbers them
    n = seg = 0
    steps = []
    for r in rows:
        if r["verdict"] not in CONTINUES:
            n += 1
        if r["verdict"] != "链内衔接":
            seg += 1
        a = int(r["anim"])
        t = mmss(r["time"])
        s, e = min(occ.get(a, [(t, t)]), key=lambda x: abs(x[0] - t))
        steps.append({"anim": a, "phase": int(r["phase"]), "char": r["character"][:5], "start": s, "end": e,
                      "entries": set(r["entries"].split()), "play": n, "seg": seg, "prev": int(r["prev"]) if r["prev"] else None})
    by_seg = defaultdict(list)
    for st in steps:
        by_seg[st["seg"]].append(st["entries"])
    out, cut, current = [], [], None
    for st in steps:
        narrowed = set.intersection(*by_seg[st["seg"]]) & st["entries"] or st["entries"]
        wins = [w for w in WINDOWS.get((st["char"], st["anim"]), ()) if w[0] in DAMAGE]
        reached = [w for w in wins if st["start"] + w[2] <= st["end"] + 1 / 30]
        if not reached:
            if wins and (current is None or current["play"] != st["play"]):
                cut.append(st)
            continue
        moves, note = moves_of_hit(st["char"], st["anim"], sorted(narrowed), st["phase"], st["prev"])
        slugs = tuple(sorted(m["slug"] for m in moves))
        apart = bool(note) and "版本 2" in note
        first = st["start"] + min(w[2] for w in reached)
        if current and current["play"] == st["play"] and current["moves"] == slugs:
            current["end"] = st["end"]
            current["anims"].append(st["anim"])
            current["entries"] |= narrowed
            continue
        current = {"play": st["play"], "phase": st["phase"], "char": st["char"], "start": st["start"], "end": st["end"],
                   "first": first, "anims": [st["anim"]], "entries": set(narrowed), "moves": slugs, "apart": apart,
                   "failures": []}
        out.append(current)
    # failures: inside the occurrence, same move
    for f in read(work_dir(rec_id) / "failure_answers.csv"):
        t = float(f["time_s"])
        for o in out:
            if o["start"] - 0.2 <= t <= o["end"] + 0.5 and f["move"] in o["moves"]:
                o["failures"].append(f["key"])
                break
    return out, cut


def write(obs, occs):
    with open(obs / "move_occurrences.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\r\n")
        w.writeheader()
        for i, o in enumerate(occs, 1):
            w.writerow({"index": i, "phase": o["phase"], "character": o["char"], "start_s": f"{o['start']:.3f}",
                        "end_s": f"{o['end']:.3f}", "first_damage_s": f"{o['first']:.3f}",
                        "anims": " ".join(map(str, o["anims"])), "entries": " ".join(sorted(o["entries"])),
                        "moves": " | ".join(o["moves"]), "move_zh": " / ".join(ZH.get(m, m) for m in o["moves"]),
                        "apart": int(o["apart"]), "hit": int(bool(o["failures"])), "failures": " ".join(o["failures"]),
                        "note": "" if o["moves"] else "no product move: the chain check found no catalog entry"})


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    recs = recordings()
    ids = sys.argv[1:] or [i for i, r in recs.items() if observation_dir(r)]
    total, hits, cuts, amb, unknown = Counter(), Counter(), 0, 0, 0
    for rec_id in ids:
        obs = observation_dir(recs[rec_id])
        occs, cut = occurrences(rec_id, obs)
        write(obs, occs)
        cuts += len(cut)
        for o in occs:
            key = " / ".join(ZH.get(m, m) for m in o["moves"]) or "（没有产品招式）"
            total[key] += 1
            hits[key] += bool(o["failures"])
            amb += len(o["moves"]) > 1
            unknown += not o["moves"]
        print(f"{rec_id}: {len(occs)} occurrences, {sum(bool(o['failures']) for o in occs)} hit you, "
              f"{len(cut)} plays cut before any damage window")
    print(f"\n{sum(total.values())} occurrences in {len(ids)} recordings; {cuts} cut plays; {amb} with two possible moves; "
          f"{unknown} without a product move")
    print(f"{'move':40s} occurrences  hit you")
    for k, v in total.most_common():
        print(f"  {k:38s} {v:5d} {hits[k]:8d}")


if __name__ == "__main__":
    main()
