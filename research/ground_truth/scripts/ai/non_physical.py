"""The attacks of the supported bosses that carry damage other than physical (V4 M8, research/failure_attribution/plan_m8.md):
a perfect deflect stops the physical part of a hit only, so these still cost Wolf HP when he deflects them (the Way of
Tomoe's Mortal Blade, AtkMag; owner, 2026-12-12: only the Suzaku's Lotus Umbrella or Divine Confetti stop it).

Usage: python -I non_physical.py <out.csv>

For every damage window (attack, bullet, throw) of each boss's attack-windows table, the behavior row of the boss's NpcParam
(characters/*.json, owner-confirmed) gives the attack, or the bullet whose attacks (children included) are read; the row
is written when AtkMag, AtkFire or AtkThun is not 0. Game files are read (read-only) from game_dir in local.config;
derived numbers only.
"""
import configparser
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine"))
sys.path.insert(0, str(HERE))
from bnd_names import LOCAL_CONFIG, read_dcx  # noqa: E402
from param_layout import Layout  # noqa: E402
from params import load_bnd, rows  # noqa: E402

ENGINE = HERE.parents[1] / "engine"
# (product boss, attack-windows table, character -> NpcParam row of the fight's entity, characters/*.json)
BOSSES = [
    ("genichiro-ashina", "genichiro_attack_windows.csv", {"c7100": 71001000, "c7110": 71100000}),
    ("genichiro-way-of-tomoe", "genichiro_attack_windows.csv", {"c7110": 71101000}),
    ("owl-father", "owl_father_attack_windows.csv", {"c5060": 50601010, "c5070": 50700000}),
    ("isshin-sword-saint", "sword_saint_isshin_attack_windows.csv", {"c5400": 54000000}),
]
ELEMENTS = ("AtkMag", "AtkFire", "AtkThun")


def main():
    cfg = configparser.ConfigParser()
    cfg.read(LOCAL_CONFIG, encoding="utf-8")
    P = load_bnd(read_dcx(Path(cfg["paths"]["game_dir"]) / "param/gameparam/gameparam.parambnd.dcx"))
    npc, _ = rows(P["NpcParam.param"])
    beh, _ = rows(P["BehaviorParam.param"])
    atk, _ = rows(P["AtkParam_Npc.param"])
    bul, _ = rows(P["Bullet.param"])
    L_NPC, L_BEH, L_ATK, L_BUL = (Layout(x) for x in ("NPC_PARAM_ST", "BEHAVIOR_PARAM_ST", "ATK_PARAM_ST", "BULLET_PARAM_ST"))

    def attacks(b):
        """The AtkParam_Npc rows a behavior row hits with: its attack, or its bullet's and the children's."""
        if b["refType"] == 0:
            return [b["refId"]] if b["refId"] in atk else []
        if b["refType"] != 1:
            return []
        todo, seen, out = [b["refId"]], set(), []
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
        judges = {}
        for r in csv.DictReader(open(ENGINE / table, encoding="utf-8")):
            if r["character"] in npcs and r["kind"] in ("attack", "bullet", "throw"):
                j = judges.setdefault((r["character"], int(r["judge"])), {"kind": r["kind"], "anims": []})
                if int(r["anim"]) not in j["anims"]:
                    j["anims"].append(int(r["anim"]))
        for (c, judge), j in sorted(judges.items()):
            bid = 200000000 + variation[c] * 1000 + judge
            if bid not in beh:
                continue
            rowsa = [L_ATK.read(atk[a]) for a in attacks(L_BEH.read(beh[bid]))]
            dmg = {k: max((a[k] for a in rowsa), default=0) for k in ("AtkPhys", *ELEMENTS)}
            if any(dmg[k] for k in ELEMENTS):
                for anim in j["anims"]:
                    out.append({"boss": slug, "character": c, "anim": anim, "judge": judge, "kind": j["kind"],
                                "atk_phys": dmg["AtkPhys"], "atk_mag": dmg["AtkMag"], "atk_fire": dmg["AtkFire"],
                                "atk_thun": dmg["AtkThun"]})
    with open(sys.argv[1], "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(f"wrote {sys.argv[1]}: {len(out)} rows")


if __name__ == "__main__":
    main()
