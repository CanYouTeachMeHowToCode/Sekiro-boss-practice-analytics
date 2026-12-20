"""A game-state log of a boss fight as ground-truth evidence: which animations were played, when, and what hit Wolf.

Usage: python -I log_observation.py <boss> <fights.csv> <observation_dir>
    boss         owl_father, sword_saint_isshin (Isshin himself, three phases), genichiro_tomoe (the Way of Tomoe
                 Genichiro of the Sword Saint fight, one phase; owner 2026-12-03: done with Isshin, counted apart)
    fights.csv   research/game_state/sekiro_state.py `fights` (local only, never committed)

Writes to <observation_dir>:
    fights.csv       one row per fight: when it was loaded, when each later phase started, the boss's HP at the end,
                     Wolf's deaths
    occurrences.csv  every animation play of the boss's characters: fight, phase, seconds into the log, how far it got
    coverage.csv     every TAE entry of those characters, with the plays in each phase (for reachability.py)
    losses.csv       every HP loss of Wolf, with the boss's damage windows it fell in

Times are seconds from the start of the log. The log has no picture and no overlay: it is what the game's memory says.

A play starts when an animation appears in the character's ten newest entries, or when its time jumps back (the same
animation started again). `reached_s` is the latest time into it. A fight is one instance of the boss in memory. The
next phase starts each time his HP refills after a deathblow (it reads 1 until then). A loss is `in_window` when it fell in a damage
window of engine/<boss>_attack_windows.csv, from BEFORE earlier to AFTER later. A projectile hits after it has left, so
a loss outside every window can still be a projectile's.
"""
import csv
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[2] / "engine"
BOSSES = {"owl_father": {"characters": {1000900: "c5060", 1000901: "c5070"}, "boss": 1000900, "phases": 2,
                         "reachability": "owl_father_ai_reachability.csv",
                         "windows": "owl_father_attack_windows.csv"},
          "sword_saint_isshin": {"characters": {1120860: "c5400"}, "boss": 1120860, "phases": 3,
                                 "reachability": "sword_saint_isshin_ai_reachability.csv",
                                 "windows": "sword_saint_isshin_attack_windows.csv"},
          # same model, AI and TAE as castle Genichiro's phase 3: the castle tables list its entries and windows
          "genichiro_tomoe": {"characters": {1120830: "c7110"}, "boss": 1120830, "phases": 1,
                              "reachability": "genichiro_castle_ai_reachability.csv",
                              "windows": "genichiro_attack_windows.csv"}}
BEFORE, AFTER = 0.05, 0.12          # seconds around a damage window
REFILL = 500                        # an HP rise above this is the refill after a deathblow
RAW_LEN = 2 * 0x120                 # hex characters of one animation record
GONE = 3.0                          # Wolf's rows count for a fight until this long after the boss was last seen


def record(raw):
    """{animation: time into it}, the newest entry of each animation."""
    b = bytes.fromhex(raw)
    pos = struct.unpack_from("<i", b, 0xE8)[0]
    out = {}
    for d in range(1, 11):
        a, _, ta = struct.unpack_from("<iff", b, 0x20 + 0x14 * ((pos - d) % 10))
        if a != -1:
            out.setdefault(a, ta)
    return out


def name(anim):
    return f"a{anim // 1_000_000:03d}_{anim % 1_000_000:06d}"


def read(path, boss):
    """Fights: {"chr", "start", "end", "boss": [(t, hp)], "wolf": [(t, hp, posture)], "plays": [...]}."""
    chars, fights, cur, old, live, t0 = boss["characters"], [], None, {}, {}, None
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["raw"] is None:
                break                                   # the last line can be cut off when the reader is stopped
            t = float(r["t_perf"])
            t0 = t if t0 is None else t0
            t -= t0
            if r["who"] == "wolf":
                if cur is not None and r["hp"] and t - cur["end"] < GONE:
                    cur["wolf"].append((t, int(r["hp"]), int(r["post"])))
                continue
            ent = int(r["entity"])
            if ent not in chars:
                continue
            if ent == boss["boss"]:
                if cur is None or cur["chr"] != r["chr"]:
                    cur = {"chr": r["chr"], "start": t, "end": t, "boss": [], "wolf": [], "plays": []}
                    fights.append(cur)
                cur["boss"].append((t, int(r["hp"])))
            if cur is None:
                continue
            cur["end"] = t
            if len(r["raw"]) < RAW_LEN:
                continue
            key = (ent, r["chr"])
            now, before = record(r["raw"]), old.get(key, {})
            for a, ta in now.items():
                if a not in before or ta < before[a] - BEFORE:
                    live[key + (a,)] = {"character": chars[ent], "anim": a, "t": t, "reached": ta}
                    cur["plays"].append(live[key + (a,)])
                live[key + (a,)]["reached"] = max(live[key + (a,)]["reached"], ta)
            old[key] = now
    return fights


def phase_starts(hp, phases):
    """When each phase after the first started: the refills after a deathblow, at most phases - 1."""
    return [b[0] for a, b in zip(hp, hp[1:]) if a[1] <= 1 and b[1] - a[1] > REFILL][:phases - 1]


def losses(n, f, phase, windows):
    rows, prev = [], f["wolf"][0]
    for t, hp, post in f["wolf"][1:]:
        if hp < prev[1] and not (hp == 1 and prev[1] > 1):      # 1 for a moment after a resurrection
            hits = []
            for p in f["plays"]:
                into = t - p["t"]
                if into < 0 or into > p["reached"] + AFTER:
                    continue
                for kind, judge, a, b in windows.get((p["character"], p["anim"]), []):
                    if kind != "peril" and a - BEFORE <= into <= b + AFTER:
                        hits.append(f"{p['character']} {name(p['anim'])} {kind} {judge}")
            rows.append({"fight": n, "phase": phase(t), "t_s": f"{t:.3f}", "hp_before": prev[1], "hp_after": hp,
                         "posture_before": prev[2], "posture_after": post,
                         "in_window": "; ".join(dict.fromkeys(hits))})
        prev = (t, hp, post)
    return rows


def main(boss_name, log, out):
    boss = BOSSES[boss_name]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    windows = defaultdict(list)
    for w in csv.DictReader(open(ENGINE / boss["windows"], encoding="utf-8")):
        windows[(w["character"], int(w["anim"]))].append((w["kind"], w["judge"], float(w["start_s"]), float(w["end_s"])))

    def write(file, rows):
        with open(out / file, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"{file}: {len(rows)} rows")

    phases = tuple(range(1, boss["phases"] + 1))
    fight_rows, occ_rows, loss_rows, occ = [], [], [], Counter()
    for n, f in enumerate(read(log, boss), 1):
        starts = phase_starts(f["boss"], boss["phases"])

        def phase(t, starts=starts):
            return 1 + sum(t >= s for s in starts)
        for p in f["plays"]:
            occ[(p["character"], p["anim"], phase(p["t"]))] += 1
            occ_rows.append({"fight": n, "phase": phase(p["t"]), "t_s": f"{p['t']:.3f}", "character": p["character"],
                             "anim": name(p["anim"]), "reached_s": f"{p['reached']:.3f}"})
        lost = losses(n, f, phase, windows)
        loss_rows += lost
        fight_rows.append({"fight": n, "start_s": f"{f['start']:.1f}",
                           **{f"phase{p}_s": f"{starts[p - 2]:.1f}" if len(starts) > p - 2 else "" for p in phases[1:]},
                           "end_s": f"{f['end']:.1f}", "boss_hp_at_end": f["boss"][-1][1],
                           "wolf_hp_zero": sum(r["hp_after"] == 0 for r in lost)})
    write("fights.csv", fight_rows)
    write("occurrences.csv", sorted(occ_rows, key=lambda r: (r["fight"], float(r["t_s"]))))
    write("losses.csv", loss_rows)
    seen, cov = set(), []
    for r in csv.DictReader(open(ENGINE / boss["reachability"], encoding="utf-8")):
        if r["character"] not in boss["characters"].values():
            continue                                    # castle Genichiro's table also lists c7100
        a = int(r["anim"][1:4]) * 1_000_000 + int(r["anim"][5:])
        seen.add((r["character"], a))
        cov.append({"character": r["character"], "anim": r["anim"],
                    **{f"occ_phase{p}": occ[(r["character"], a, p)] for p in phases}})
    write("coverage.csv", cov)
    extra = sorted({(c, name(a)) for c, a, _ in occ if (c, a) not in seen})
    print("played but not in the TAE:", extra or "none")
    print(f"HP losses in a damage window: {sum(bool(r['in_window']) for r in loss_rows)} of {len(loss_rows)}")


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in BOSSES:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
