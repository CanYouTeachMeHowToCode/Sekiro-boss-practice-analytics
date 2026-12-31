"""When each of Wolf's animations lets a guard, a step, a jump or a swing through: writes wolf_guard.csv from the game's own animation events.

    python -B research/sekiro_agent/guard_table.py FOLDER       FOLDER: c0000's TAE dumped as aNN.json (tae_dump.py), local

Five facts per animation, in seconds from its start, for every animation a boss fight can have (wolf_classes.csv):
  accept   the cancel window for the guard, JumpTable 117. In 81 local logs all 1,575 guard raises that came out of an
           animation with such a window fall inside it, the earliest one frame after it opens. Landings and the ends of
           deathblows have JumpTable 16 in its place, never both, beside the same other cancels (6 of the raises)
  layer    SpEffect 100285, deflects only: a press here plays the layer 299060, whose perfect-deflect window opens at once and
           lasts 0.3 s, and when this stretch ends the game raises the guard by itself
  struck   SpEffect 100345, being hit: a press here raises the guard with its perfect-deflect window 0.5 s late (502062xx)
  move     the cancel window for a step and a jump, JumpTable 26. In 22 recorded fights 637 of the 640 steps and all 149 jumps that
           came out of an animation with such a window fall inside it; the other three began while he ran off after a fall
  swing    the cancel window for the next blow of his sword, JumpTable 115. In 21 recorded fights none of the 1,698 swings that
           came out of an animation with such a window began before it, the earliest one frame after it opens
"""
import csv
import json
from pathlib import Path
import sys

TABLES = Path(__file__).resolve().parents[2] / "analysis/sekiro_analysis/gamelog/tables"
OUT = Path(__file__).with_name("wolf_guard.csv")
GUARD, MOVE, SWING, LAYER, STRUCK = (117, 16), (26,), (115,), 100285, 100345


def animations(folder):
    """id -> events; an animation that borrows another one's events (imports_from, aNNN_NNNNNN) gets those."""
    raw = {}
    for path in Path(folder).glob("a*.json"):
        for a in json.loads(path.read_text(encoding="utf-8"))["animations"]:
            raw[int(path.stem[1:]) * 1_000_000 + a["id_int"]] = a

    def events(i, seen=()):
        a = raw.get(i)
        if a is None or i in seen:
            return []
        if not a.get("imports_from"):
            return a["events"]
        group, other = a["imports_from"][1:].split("_")
        return events(int(group) * 1_000_000 + int(other), (*seen, i))
    return {i: events(i) for i in raw}


def spans(events, wanted):
    """The windows of the events `wanted` picks, joined where they touch."""
    out = []
    for s, e in sorted((x["start_s"], x["end_s"]) for x in events if wanted(x)):
        if out and s <= out[-1][1] + 0.001:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return " ".join(f"{s:.4g}-{e:.4g}" for s, e in out)


def effect(number_):
    return lambda x: x["name"].startswith("AddSpEffect") and x["params"].get("SpEffectID") == number_


def cancel(ids):
    return lambda x: x["name"] == "JumpTable" and x["params"].get("JumpTableID") in ids


def rows(folder):
    known = animations(folder)
    for r in csv.DictReader(open(TABLES / "wolf_classes.csv", encoding="utf-8")):
        events = known.get(int(r["anim"]), [])
        accept, move, swing = (spans(events, cancel(ids)) for ids in (GUARD, MOVE, SWING))
        if accept or move or swing:
            yield {"anim": r["anim"], "accept": accept, "layer": spans(events, effect(LAYER)) if accept and r["class"] == "deflect" else "",
                   "struck": spans(events, effect(STRUCK)) if accept else "", "move": move, "swing": swing}


if __name__ == "__main__":
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["anim", "accept", "layer", "struck", "move", "swing"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows(sys.argv[1]))
