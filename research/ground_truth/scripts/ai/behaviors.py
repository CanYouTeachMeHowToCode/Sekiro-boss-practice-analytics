"""What each damage window of a boss does: the behavior, attack and bullet params behind every TAE judge ID.

Usage: python -I behaviors.py <attack_windows.csv> <out.csv> --npc c5060=50601010,c5070=50700000 [--events c5060:990,c5070:100]

    attack_windows.csv  attack_windows.py output (character, anim, kind, judge, ...)
    --npc               each character's NpcParam row in the fight (characters/<boss>.json): its behaviorVariationId
                        picks the behavior rows, BehaviorParam ID = 200000000 + variation * 1000 + judge
    --events            judges fired by event scripts (2003[05] Shoot Bullet), not by a TAE window

Game files are read (read-only) from game_dir in research/ground_truth/local.config; field names come from the param
layouts in param_layouts_dir (scripts/engine/param_layout.py). One row per (character, judge):
    ref          attack (AtkParam_Npc) or bullet (Bullet, whose atkBullet_Id is an AtkParam_Npc row)
    atk_phys     AtkPhys of the attack, or of the bullet's attack; for a bullet, the largest along its child bullets
    atk_stam     AtkStam (posture damage, by its use in the game; the layout's name is a community guess)
    sp_effects   SpEffects the attack or bullet applies (AtkParam spEffect0-4, Bullet spEffectId0-4), children included
    children     child bullets (hitBulletId, bulletEmitter_bulletId), followed to the end
    anims        the animations whose windows use this judge, or the event that fires it
Derived numbers only; no game asset is copied.
"""
import configparser
import csv
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine"))
sys.path.insert(0, str(HERE))
from bnd_names import LOCAL_CONFIG, read_dcx  # noqa: E402
from param_layout import Layout  # noqa: E402
from params import load_bnd, rows  # noqa: E402


def option(name):
    if name in sys.argv:
        i = sys.argv.index(name)
        return sys.argv[i + 1]
    return ""


if len(sys.argv) < 5 or "--npc" not in sys.argv:
    raise SystemExit(__doc__)
win_path, out_path = sys.argv[1:3]
NPC = dict((c, int(n)) for c, n in (x.split("=") for x in option("--npc").split(",")))
EVENTS = [(c, int(j)) for c, j in (x.split(":") for x in option("--events").split(",") if x)]

cfg = configparser.ConfigParser()
cfg.read(LOCAL_CONFIG, encoding="utf-8")
P = load_bnd(read_dcx(Path(cfg["paths"]["game_dir"]) / "param/gameparam/gameparam.parambnd.dcx"))
npc, _ = rows(P["NpcParam.param"])
beh, _ = rows(P["BehaviorParam.param"])
atk, _ = rows(P["AtkParam_Npc.param"])
bul, _ = rows(P["Bullet.param"])
L_NPC, L_BEH, L_ATK, L_BUL = (Layout(x) for x in ("NPC_PARAM_ST", "BEHAVIOR_PARAM_ST", "ATK_PARAM_ST", "BULLET_PARAM_ST"))
VARIATION = {c: L_NPC.read(npc[n])["behaviorVariationId"] for c, n in NPC.items()}

uses = defaultdict(list)
kinds = {}
for r in csv.DictReader(open(win_path, encoding="utf-8")):
    if r["character"] in NPC and r["kind"] != "peril":
        key = (r["character"], int(r["judge"]))
        if r["anim"] not in uses[key]:
            uses[key].append(r["anim"])
        kinds[key] = r["kind"]
for c, j in EVENTS:
    uses[(c, j)].append("event")
    kinds.setdefault((c, j), "event bullet")


def attack(aid):
    if aid in (-1, 0) or aid not in atk:
        return None
    a = L_ATK.read(atk[aid])
    return a


def effects(d, keys):
    return [d[k] for k in keys if d[k] not in (-1, 0)]


ATK_FX = [f"spEffect{i}" for i in range(5)]
BUL_FX = [f"spEffectId{i}" for i in range(5)]

out = []
for (c, j), anims in sorted(uses.items()):
    bid = 200000000 + VARIATION[c] * 1000 + j
    row = {"character": c, "judge": j, "window": kinds[(c, j)], "behavior_id": bid, "ref": "", "ref_id": "",
           "atk_id": "", "atk_phys": "", "atk_stam": "", "damage_level": "", "throw_type": "", "disable_guard": "",
           "sp_effects": "", "children": "", "anims": " ".join(anims)}
    if bid not in beh:
        row["ref"] = "missing behavior row"
        out.append(row)
        continue
    b = L_BEH.read(beh[bid])
    row["ref_id"] = b["refId"]
    if b["refType"] == 0:
        row["ref"] = "attack"
        a = attack(b["refId"])
        if a:
            row.update(atk_id=b["refId"], atk_phys=a["AtkPhys"], atk_stam=a["AtkStam"], damage_level=a["damageLevel"],
                       throw_type=a["ThrowTypeID"] or "", disable_guard=a["disableGuard"] or "",
                       sp_effects=" ".join(map(str, effects(a, ATK_FX))))
    elif b["refType"] == 1:
        row["ref"] = "bullet"
        todo, seen, phys, stam, fx, atk_ids = [b["refId"]], [], [], [], [], []
        while todo:
            x = todo.pop(0)
            if x in seen or x not in bul:
                continue
            seen.append(x)
            d = L_BUL.read(bul[x])
            fx += effects(d, BUL_FX)
            a = attack(d["atkBullet_Id"])
            if a:
                atk_ids.append(d["atkBullet_Id"])
                phys.append(a["AtkPhys"])
                stam.append(a["AtkStam"])
                fx += effects(a, ATK_FX)
            todo += [y for y in (d["hitBulletId"], d["bulletEmitter_bulletId"]) if y not in (-1, 0)]
        row.update(atk_id=" ".join(map(str, atk_ids)), atk_phys=max(phys) if phys else 0, atk_stam=max(stam) if stam else 0,
                   sp_effects=" ".join(map(str, dict.fromkeys(fx))), children=" ".join(map(str, seen[1:])))
    else:
        row["ref"] = f"refType {b['refType']}"
    out.append(row)

with open(out_path, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(out)
print(f"wrote {out_path}: {len(out)} judges; variations {VARIATION}")
