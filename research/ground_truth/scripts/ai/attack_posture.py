"""How much posture each attack of the supported bosses is worth (AtkParam_Npc AtkStam), for the settlement check of the M8
measurement (research/game_state/m8_settlement.py, research/failure_attribution/plan_m8.md item 16): in the local logs a
deflect costs Wolf AtkStam times a number that is the same for a whole save (about 4.04 on the owner's, 3.78 for the
shots), a guard twice that, and an attack with AtkStam 0 costs nobody any posture. And how fast each projectile flies
(speed_min and speed_max, m/s, from the Bullet row's initial and maximum velocity), for telling which shot of a volley
met Wolf; blank for one that does not fly straight at him (a bomb, a fire, a lightning: no speed, or it hits by a child).

Usage: python -I attack_posture.py <out.csv>

One row per judge of every attack and bullet window of each boss's attack-windows table, found as non_physical.py finds
them. Game files are read (read-only) from game_dir in local.config; derived numbers only.
"""
import configparser
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine"))
sys.path.insert(0, str(HERE))
from bnd_names import LOCAL_CONFIG, read_dcx  # noqa: E402
from non_physical import BOSSES, ENGINE  # noqa: E402
from param_layout import Layout  # noqa: E402
from params import load_bnd, rows  # noqa: E402


def main():
    cfg = configparser.ConfigParser()
    cfg.read(LOCAL_CONFIG, encoding="utf-8")
    P = load_bnd(read_dcx(Path(cfg["paths"]["game_dir"]) / "param/gameparam/gameparam.parambnd.dcx"))
    npc, beh, atk, bul = (rows(P[f"{n}.param"])[0] for n in ("NpcParam", "BehaviorParam", "AtkParam_Npc", "Bullet"))
    L_NPC, L_BEH, L_ATK, L_BUL = (Layout(x) for x in ("NPC_PARAM_ST", "BEHAVIOR_PARAM_ST", "ATK_PARAM_ST", "BULLET_PARAM_ST"))

    def attacks(b):
        """The AtkParam_Npc rows a behavior row hits with: its attack, or its bullet's and the children's."""
        if b["refType"] == 0:
            return [b["refId"]] if b["refId"] in atk else []
        todo, seen, out = [b["refId"]] if b["refType"] == 1 else [], set(), []
        while todo:
            x = todo.pop(0)
            if x in seen or x not in bul:
                continue
            seen.add(x)
            d = L_BUL.read(bul[x])
            if d["atkBullet_Id"] in atk:
                out.append(d["atkBullet_Id"])
            todo += [y for y in (d["hitBulletId"], d["bulletEmitter_bulletId"]) if y not in (-1, 0)]
        return out

    out = []
    for slug, table, npcs in BOSSES:
        variation = {c: L_NPC.read(npc[n])["behaviorVariationId"] for c, n in npcs.items()}
        for r in csv.DictReader(open(ENGINE / table, encoding="utf-8")):
            bid = 200000000 + variation.get(r["character"], 0) * 1000 + int(r["judge"] or 0)
            if r["character"] not in npcs or r["kind"] not in ("attack", "bullet") or bid not in beh:
                continue
            stams = sorted({L_ATK.read(atk[a])["AtkStam"] for a in attacks(L_BEH.read(beh[bid]))})
            b = L_BEH.read(beh[bid])
            d = L_BUL.read(bul[b["refId"]]) if b["refType"] == 1 and b["refId"] in bul else None
            speeds = sorted((d["initVellocity"], d["maxVellocity"])) if d and d["hitBulletId"] in (-1, 0) else (0, 0)
            speeds = speeds if speeds[0] >= 20 else ("", "")
            if stams:
                out.append({"boss": slug, "character": r["character"], "anim": r["anim"], "kind": r["kind"], "judge": r["judge"],
                            "hit": r["hit"], "start_s": r["start_s"], "atk_stam": " ".join(map(str, stams)),
                            "speed_min": speeds[0], "speed_max": speeds[1]})
    with open(sys.argv[1], "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(f"wrote {sys.argv[1]}: {len(out)} rows")


if __name__ == "__main__":
    main()
