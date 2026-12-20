"""Every animation Wolf has in the game's files, classed: the completeness review of Wolf's animation table (V4 M8,
plan_m8.md item 25; the owner, 2026-12-16: "狼的动作一定要补全", so that a new boss finds none missing; the owner approved
every part of the draft the same day). Writes the tables the analysis reads. Read-only on the game's files.

Usage: python -I wolf_inventory.py <engine dir> [<draft.md> [<boss-fight review.md>]]
Writes to <engine dir> (research/ground_truth/engine, copied to analysis/sekiro_analysis/gamelog/tables):
  wolf_inventory.csv  every animation: its class, how, the evidence, and whether a boss fight can have it
  wolf_classes.csv    the class table (anim, state, class, tool): every animation a boss fight can have. Left out (the
                      owner, 2026-12-16): what the game cannot play, the scenes of ENV, non-combat states and cut scenes;
                      they show as unknown animations if one ever comes
  wolf_presses.csv    Wolf's guard presses (anim, state, window_start, window_end): every animation a boss fight can have
                      that opens the perfect-deflect window (SpEffect 105010, its times), and every guard raise
                      (ToDeflectGuard) that opens none

The list is the TAE of c0000.anibnd (65 files, a00 ... a250, every animation entry Wolf has), with the behavior graph's
state names (states.csv) and the IDs the graph names that have no TAE entry. Local inputs (game data, never committed):
  gt_work/c0000/tae_json/aNN.json   scripts/engine/bnd_extract_all.py + tae_dump.py of c0000.anibnd.dcx's .tae files
  gt_work/c0000/states.csv          scripts/engine/beh_states.py
  gt_work/c0000/enemy_sets.txt      which enemy's archive (c0000_cXXXX.anibnd.dcx) holds which group's animations
Each animation gets, in this order (the classes of the table before, the owner's, all come out the same):
  unused     the behavior graph names it but no TAE has it: the game cannot play it
  family     the prosthetic groups (a70-a79) are prosthetic, the combat art groups (a100-a110) combat arts, whatever the
             name (several are misspelled: SubAttac, Spacial, Specil); their Add... layers are non_combat
  enemy set  the enemy groups (a200-a250) have no state names: by the last six digits (wolf_animations.BY_ID, then the
             families 50xxxx deathblow start, 51xxxx deathblow, 60xxxx / 61xxxx grabbed)
  name       wolf_animations' rules, with the proposed ones before (PRE_RULES) and after them (POST_RULES), tried on
             every state name it has
  unknown    none of these
and the TAE's say on it: Wolf's attack (InvokeAttackBehavior), a shot (InvokeBulletBehavior), the perfect-deflect window
(SpEffect 105010, the window his guard opens), a used item (ConsumeCurrentGoods), another animation played in its place
(import_other_anim), and the mark of each class among the animations the owner decided (SIGNS): a name-ruled proposal
whose mark is missing, an attack where the class has none, or a perfect-deflect window outside a guard input, is flagged.
A nameless one with the TAE's marks of moving is movement (tae). out.md is for the owner's review: like proposals merged
by name, the ones that bear on a response first.
"""
import re
import csv
import glob
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wolf_animations as WA  # noqa: E402

R = Path("C:/Users/wuyil/.sekiro-research")
GT = R / "gt_work/c0000"
TABLE = Path(__file__).resolve().parents[1] / "ground_truth/engine/wolf_classes.csv"
# the owner's own decisions from before the completeness review (382): marked "decided" in the inventory, which keeps the
# others' rule as their provenance once the whole table is the table before (every class of it is still checked)
INVENTORY = TABLE.with_name("wolf_inventory.csv")

# proposed rules for names the table's rules do not class. PRE come before wolf_animations' rules (a name they would class
# wrongly), POST after them (only for a name none of them classes); first match wins
PRE_RULES = [
    ("HardDeflectStagger", "deflect"),                                  # as 50190501, its _L (owner, 2026-12-13, item 17)
    ("AirDeflectHard", "deflect"), ("AirDeflectEasy", "guard"),        # a deflect or guard in the air, or landing from it
    ("FallDeflect", "guard_input"),                                     # the guard raised while falling (opens 105010)
    ("Item", "item"),                                                   # ItemCandyAttackBuff is an item, not an attack
]
POST_RULES = [
    ("DeflectGuardStart", "guard_input"), ("MoveGuardStart", "guard_input"),
    ("ThrowDef", "grabbed"),      # thrown by the enemy: the Guardian Ape's grab in his first phase (the owner, 2026-12-16)
    ("DeadReturn", "revival"), ("Dead", "death"),
    ("FallHitDmg", "hit"), ("AtkFirst", "own_attack"),
    ("BreakFall", "movement"), ("SelfFall", "movement"), ("Wire", "movement"), ("Crouch", "movement"),
    ("Swim", "non_combat"), ("Dive", "non_combat"), ("Hang", "non_combat"), ("Cover", "non_combat"),
    ("CoveAction", "non_combat"), ("Eavesdrop", "non_combat"), ("Aging", "non_combat"), ("Npc", "non_combat"),
    ("FallReturn", "revival"),                                          # back after a fall, like DeadReturn
]
# the Loaded Umbrella's group (a76: SubAttackGuard..., SubAttackDeflect...): its guard works as the sword's, so its parts
# are proposed as the sword's (deflect, guard, guard input, a broken guard), the tool kept; the owner decides
UMBRELLA = 76
UMBRELLA_RULES = [("SubAttackDeflectHard", "deflect"), ("SubAttackDeflectEasy", "guard"), ("DeflectBreak", "posture_break"),
                  ("SubAttackGuard", "guard_input"), ("SubGuardEnd", "guard_input")]
# scenes no boss fight of the product has: marked in out.md so the owner can pass over them
ENV = ("Swim", "Dive", "Hang", "Aging", "Swamp", "Wall", "Cover", "CoveAction", "Storm", "Water", "Eavesdrop", "Npc", "RedoBell",
       "BloodMessage",
       "Debug", "Statue", "Telescope")
# left out by the owner (2026-12-16): an empty reference among the event animations 710200-710207, no animation of its own
LEFT_OUT = {710208}
# every item Wolf can use goes in, whatever the scene (owner, 2026-12-17: the Homeward Idol was used in a fight, and its
# animation, ItemReturnStatue, had been left out with the idol's scenes). No item of Sekiro's uses these: no goods row
# with a name has their use-animation type (ITEM_BLOOD_MESSAGE*, ITEM_RESERVE_5)
NO_SUCH_ITEM = ("BloodMessage", "Debug")
# the enemy groups, by the last six digits // 10,000 (BY_ID first)
ENEMY_FAMILIES = {50: ("deathblow", "忍杀的起手那一段(50xxxx)"), 51: ("deathblow", "忍杀那一段(51xxxx)"),
                  60: ("grabbed", "被抓、被处决那一段(60xxxx)"), 61: ("grabbed", "被抓、被处决那一段(61xxxx)")}
# a class's mark in the TAE, among the animations the owner decided: (event or SpEffect, share there, share elsewhere)
SIGNS = {"deflect": ("sp150501",), "guard": ("sp100383", "sp100285"), "own_attack": ("InvokeAttackBehavior",),
         "step": ("sp100236",)}
RESPONSE = {"deflect", "guard", "mikiri", "lightning", "step", "jump", "jump_kick", "prosthetic", "combat_art",
            "own_attack", "own_attack_deflected", "guard_input"}


def features(anim):
    out = set()
    for e in anim["events"]:
        n = e["name"]
        if n.startswith("AddSpEffect"):
            out.add(f"sp{e['params'].get('SpEffectID')}")
        elif n == "JumpTable":
            out.add(f"jt{e['params'].get('JumpTableID')}")
        else:
            out.add(n)
    if anim["kind"] != "standard":
        out.add("kind:" + anim["kind"])
    return out


def window(anim):
    w = [(e["start_s"], e["end_s"]) for e in anim["events"]
         if e["name"].startswith("AddSpEffect") and e["params"].get("SpEffectID") == 105010]
    return f"{min(a for a, _ in w):.3f}-{max(b for _, b in w):.3f}" if w else ""


def by_rules(name, anim):
    """The owner's single decisions (wolf_animations.OWNER), PRE_RULES, the table's own rules (wolf_animations.by_name),
    then POST_RULES. An Add... layer is left to the table's rules."""
    if anim in WA.OWNER:
        return WA.OWNER[anim]
    for key, cls in PRE_RULES:
        if key in name and not name.startswith("Add"):
            return cls, f"名字含 {key}(新规则,提议)"
    cls, basis = WA.by_name(name, anim)
    if cls:
        return cls, basis
    for key, cls in POST_RULES:
        if key in name and not name.startswith("Add"):
            return cls, f"名字含 {key}(新规则,提议)"
    return None, ""


def bounds(anim):
    """The perfect-deflect window an animation opens (SpEffect 105010): (start, end) in seconds, or None."""
    w = [(e["start_s"], e["end_s"]) for e in anim["events"]
         if e["name"].startswith("AddSpEffect") and e["params"].get("SpEffectID") == 105010]
    return (round(min(a for a, _ in w), 4), round(max(b for _, b in w), 4)) if w else None


def main():
    engine = Path(sys.argv[1])
    tae = {}
    for p in glob.glob(str(GT / "tae_json/*.json")):
        g = int(os.path.basename(p)[1:-5])
        for a in json.load(open(p, encoding="utf-8"))["animations"]:
            tae[g * 1_000_000 + a["id_int"]] = a
    states = defaultdict(list)
    for r in csv.DictReader(open(GT / "states.csv", encoding="utf-8")):
        if r["state"] not in states[int(r["anim_id"])]:
            states[int(r["anim_id"])].append(r["state"])
    enemy_of = defaultdict(list)
    for line in open(GT / "enemy_sets.txt", encoding="utf-8"):
        chr_, *groups = line.split()
        for x in groups:
            enemy_of[int(x.split("x")[0][1:])].append(chr_)
    table = {int(r["anim"]): r["class"] for r in csv.DictReader(open(TABLE, encoding="utf-8"))}
    feats = {a: features(t) for a, t in tae.items()}
    rows = []
    for a in sorted(set(tae) | set(states)):
        g, local = divmod(a, 1_000_000)
        names = [s for s in states.get(a, []) if not s.startswith("a000_")]
        name = names[0] if names else ""
        family = "base" if g < 70 else "prosthetic" if g < 100 else "art" if g < 200 else "enemy"
        f = feats.get(a, set())
        if a not in tae:
            cls, basis, how = "unused", "行为图里有,TAE 里没有:游戏放不出来", "unused"
        elif g == UMBRELLA and any(k in name for k, _ in UMBRELLA_RULES):
            cls = next(c for k, c in UMBRELLA_RULES if k in name)
            basis, how = f"伞(义手忍具组 a{g}):名字是伞的防御,提议按刀的防御归,记下是伞(要你定)", "family"
        elif family == "prosthetic" and "SubWeaponExpand" in name and ("Walk" in name or "Run" in name):
            # walking or running with the tool out: moving, as the owner's table had 70412002 SubWeaponExpandRun
            cls, basis, how = "movement", f"举着义手忍具走、跑(和你定过的 70412002 SubWeaponExpandRun 一样)", "family"
        elif family in ("prosthetic", "art") and not name.startswith("Add"):
            cls = "prosthetic" if family == "prosthetic" else "combat_art"
            basis, how = (f"义手忍具组 a{g},编号段 {a // 100_000}" if family == "prosthetic" else f"战技组 a{g},编号段 {a // 100_000}"), "family"
        elif family in ("prosthetic", "art"):
            cls, basis, how = "non_combat", "忍具/战技组里的叠加层(Add...)", "family"
        else:
            # every state name it has, the first a rule classes; an enemy group's by its six digits; a nameless one's by
            # the TAE's marks of moving (SpEffects 100295, 100366: 47-53% of the decided movement, none elsewhere)
            cls, basis = next(((c, b) for c, b in (by_rules(n, a) for n in names) if c), (None, ""))
            how = "name"
            if not cls and family == "enemy":
                if local in WA.BY_ID:
                    cls, basis = WA.BY_ID[local]
                elif local // 10_000 in ENEMY_FAMILIES:
                    cls, basis = ENEMY_FAMILIES[local // 10_000]
                how = "enemy"
            if not cls and not names and {"sp100295", "sp100366"} & f:
                cls, basis, how = "movement", "没有状态名;TAE 里有移动的标记(特效 100295/100366)", "tae"
            if not cls:
                cls, basis, how = "unknown", "", "unknown"
        rows.append({"anim": a, "group": f"a{g:03d}", "family": family, "enemy": " ".join(enemy_of.get(g, [])) if g >= 200 else "",
                     "state": name or (states[a][0] if states.get(a) else ""), "other_states": " ".join(names[1:4]),
                     "in_tae": a in tae, "class": cls, "how": how, "basis": basis,
                     "attack": "InvokeAttackBehavior" in f, "shot": "InvokeBulletBehavior" in f,
                     "deflect_window": window(tae[a]) if a in tae else "", "item": "ConsumeCurrentGoods" in f,
                     "imports": "kind:import_other_anim" in f, "flag": "", "was": table.get(a, ""),
                     "all_states": states.get(a, [])})
    changed = [(r["anim"], r["state"], r["was"], r["class"]) for r in rows if r["was"] and r["was"] != r["class"]]
    if changed:
        raise SystemExit(f"classes the owner decided would change: {changed}")
    owner = ({x["anim"] for x in csv.DictReader(open(INVENTORY, encoding="utf-8")) if x["how"] == "decided"}
             if INVENTORY.exists() else {r["anim"] for r in rows if r["was"]})
    for r in rows:
        if r["was"] and str(r["anim"]) in owner:
            r["how"], r["basis"] = "decided", f"{r['basis']}(表里已有,你定过)"
    # the marks of each class among the decided ones, and what a proposal lacks
    for r in rows:
        f = feats.get(r["anim"], set())
        if r["how"] in ("decided", "unused", "unknown"):
            continue
        sign = SIGNS.get(r["class"]) if r["how"] == "name" else None
        notes = []
        if sign and not (set(sign) & f) and not r["imports"]:
            notes.append(f"TAE 里没有{r['class']}的标记({'/'.join(sign)})")
        if r["attack"] and r["class"] not in ("own_attack", "own_attack_deflected", "combat_art", "prosthetic", "jump_kick",
                                                "deathblow", "final_deathblow", "mikiri", "revival", "lightning"):
            notes.append("TAE 里有攻击判定")
        if r["deflect_window"] and r["class"] not in ("guard_input", "prosthetic", "hit"):
            notes.append(f"会打开完美弹开窗口 {r['deflect_window']} 秒")
        r["flag"] = ";".join(notes)
    for r in rows:
        r["boss_fight"] = in_boss_fight(r)
    names = {r["anim"]: r.pop("all_states") for r in rows}
    with open(engine / "wolf_inventory.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=[k for k in rows[0] if k != "was"], lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    kept = [r for r in rows if r["boss_fight"] and r["class"] not in ("unknown", "unused")]
    with open(engine / "wolf_classes.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["anim", "state", "class", "tool"])
        w.writerows([r["anim"], names[r["anim"]][0] if names[r["anim"]] else r["state"], r["class"], tool(r)] for r in kept)
    presses = [r for r in kept if r["anim"] in tae and (bounds(tae[r["anim"]]) or (
        r["class"] == "guard_input" and any("ToDeflectGuard" in n for n in names[r["anim"]])))]
    with open(engine / "wolf_presses.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["anim", "state", "window_start", "window_end"])
        w.writerows([r["anim"], r["state"], *(bounds(tae[r["anim"]]) or ("", ""))] for r in presses)
    if len(sys.argv) > 2:
        write_md(rows, sys.argv[2])
    if len(sys.argv) > 3:
        write_review(rows, sys.argv[3])
    print(f"table: {len(kept)} animations ({sum(bool(r['was']) for r in kept)} as before); presses: {len(presses)}")
    print(len(rows), "animations:", dict(Counter(r["how"] for r in rows)), "| unknown", sum(r["class"] == "unknown" for r in rows))


def in_boss_fight(r):
    """Whether a boss fight can have it (owner, 2026-12-16: only those go into the table for now; the rest, left out, shows
    as an unknown animation if it ever comes). Out: what the game cannot play, the scenes of ENV, and a non-combat state
    or cut scene; an Add... layer stays, it plays all fight long. The owner's decided ones stay, and every item's use
    (owner, 2026-12-17), but those of NO_SUCH_ITEM."""
    if r["was"]:
        return True
    if r["class"] == "unused" or r["anim"] in LEFT_OUT:
        return False
    if r["class"] == "item":
        return not any(k in r["state"] for k in NO_SUCH_ITEM)
    if any(k in n for n in (r["state"], *r["other_states"].split()) for k in ENV):
        return False
    return not (r["class"] == "non_combat" and not r["state"].startswith("Add"))


def write_review(rows, out_md):
    """The second draft for the owner (2026-12-16): the owner approved the response proposals and the umbrella; the rest,
    only what a boss fight can have."""
    zh = {c: WA.CLASSES[c][0] for c in WA.CLASSES}
    zh.update(unused="没用上", unknown="不清楚")
    todo = [r for r in rows if r["how"] != "decided"]
    fight = [r for r in todo if r["boss_fight"]]
    out = [r for r in todo if not r["boss_fight"]]
    why = Counter("游戏放不出来" if r["class"] == "unused" else
                  "游泳、潜水、挂墙、偷听、鬼佛、望远镜等场景" if any(k in n for n in (r["state"], *r["other_states"].split()) for k in ENV)
                  else "非战斗状态和过场" for r in out)
    resp = [r for r in fight if r["class"] in RESPONSE - {"prosthetic", "combat_art"} | {"item"} and r["family"] == "base"]
    umbrella = [r for r in fight if r["group"] == f"a{UMBRELLA:03d}" and r["class"] != "prosthetic"]
    md = ["# 狼的全部动画：补全第二稿（只看 Boss 战）", "",
          f"你定的（2026-12-16）：第 1 条（和应对有关的提议，Boss 战里的 {len(resp)} 个）和第 2 条（伞按刀的防御归，{len(umbrella)} 个）照提议。"
          "其余只看 Boss 战里会出现的。由 `research/game_state/wolf_inventory.py` 生成。", "",
          f"**先去掉、不进分类表的 {len(out)} 个**（以后真在 Boss 战里遇到，程序会报“没见过的动画”）："
          + "；".join(f"{k} {v} 个" for k, v in why.most_common()) + "。", "",
          f"**留下的 {len(fight)} 个**里，除了第 1、2 条已定的，要你定的是下面几节。", ""]
    rule_rows = [r for r in fight if "新规则" in r["basis"]]
    rules = Counter(re.search(r"名字含 (\w+)\(新规则", r["basis"]).group(1) for r in rule_rows)
    md += ["## 3. 新加的名字规则（只算 Boss 战里的）", "", "| 名字含 | 归为 | 归了几个 | 例子 |", "|---|---|---|---|"]
    for k, c in PRE_RULES + POST_RULES:
        if rules.get(k):
            ex = sorted({stem(r["state"]) for r in rule_rows if f"名字含 {k}(" in r["basis"]})[:4]
            md.append(f"| {k} | {zh[c]} | {rules[k]} | {'、'.join(ex)} |")
    enemy = [r for r in fight if r["family"] == "enemy"]
    fam = defaultdict(list)
    for r in enemy:
        fam[(r["class"], r["basis"])].append(r)
    md += ["", f"## 4. 按敌人分的那组（{len(enemy)} 个，按编号规律）", "",
           "每个敌人一组，我们支持的：义父 a221、天守阁弦一郎 a227、巴流 a228、一心 a242/a243；a200–a202 几个敌人共用。", "",
           "| 类别 | 依据 | 个数 |", "|---|---|---|"]
    md += [f"| {zh.get(c, c)} | {b} | {len(rs)} |" for (c, b), rs in sorted(fam.items(), key=lambda x: -len(x[1]))]
    windows = [r for r in rows if r["deflect_window"] and r["boss_fight"]]
    md += ["", f"## 5. “按了防御”从 TAE 生成（Boss 战里的 {len(windows)} 个）", "",
           "现在程序认“按了防御”靠一张手写的表（7 个加一个叠加层）。提议改成：下面每一个都算按了防御，完美弹开窗口按 TAE 的时间。", "",
           "| 动画 | 名字 | 窗口（秒） | 现在手写表里有没有 |", "|---|---|---|---|"]
    from_tae = {50203000, 50203001, 50203002, 50203005, 50203006, 50203300, 299060}
    md += [f"| {r['anim']} | {r['state']} | {r['deflect_window']} | {'有' if r['anim'] in from_tae else '没有'} |" for r in windows]
    bulk = [r for r in fight if r["family"] == "base" and r["class"] not in RESPONSE | {"item"} and "新规则" not in r["basis"]]
    md += ["", f"## 6. 成批的（{len(bulk)} 个，按原有的名字规则）", "", "| 类别 | 名字 | 个数 | 动画 |", "|---|---|---|---|"]
    md += [f"| {zh.get(c, c)} | {s} | {n} | {ids} |" for c, s, n, ids, b, _, e in merged(bulk)]
    odd = [r for r in fight if r["flag"] or r["class"] == "unknown"]
    md += ["", f"## 7. 对不上的和不清楚的（{len(odd)} 个）", "", "| 动画 | 名字 | 提议 | 对不上的地方 |", "|---|---|---|---|"]
    md += [f"| {r['anim']} | {r['state'] or '（没有状态名）'} | {zh.get(r['class'], r['class'])} | "
           f"{r['flag'] or ('导入别的动画' if r['imports'] else '')} |" for r in odd]
    Path(out_md).write_text("\n".join(md) + "\n", encoding="utf-8")


def tool(r):
    """The tool column: a prosthetic's or a combat art's ID range (704 = shuriken, 1103 = the Sakura Dance), and the
    umbrella's (764) on its guard, deflect and broken guard (the owner, 2026-12-16)."""
    if r["class"] in ("prosthetic", "combat_art") or (r["group"] == f"a{UMBRELLA:03d}" and r["class"] != "non_combat"):
        return r["anim"] // 100_000
    return ""


def stem(name):
    """A name without its direction or number: GroundJumpReady_B_L -> GroundJumpReady."""
    s = re.sub(r"(_[A-Za-z0-9]{1,6})+$", "", name) if name else "(没有状态名)"
    return re.sub(r"\d+$", "", s) or name


def merged(rows):
    """Rows of one class and name stem merged: (stem, count, a few IDs, basis, TAE notes)."""
    groups = defaultdict(list)
    for r in rows:
        groups[(r["class"], stem(r["state"]) if r["family"] != "enemy" or r["state"] else f"a{r['anim'] % 1_000_000 // 10_000}xxxx")].append(r)
    out = []
    for (cls, s), rs in sorted(groups.items(), key=lambda x: (x[0][0], -len(x[1]))):
        tae = [x for x in ("攻击判定" if any(r["attack"] for r in rs) else "", "发射物" if any(r["shot"] for r in rs) else "",
                           "弹开窗口" if any(r["deflect_window"] for r in rs) else "") if x]
        env = "不在 Boss 战里" if any(k in s for k in ENV) else ""
        out.append((cls, s, len(rs), " ".join(str(r["anim"]) for r in rs[:3]) + (" …" if len(rs) > 3 else ""),
                    rs[0]["basis"], "、".join(tae), env))
    return out


def write_md(rows, out_md):
    zh = {c: WA.CLASSES[c][0] for c in WA.CLASSES}
    zh.update(unused="没用上", unknown="不清楚")
    how_zh = {"decided": "你定过（分类表里已有）", "unused": "没用上（行为图里有、TAE 里没有）", "family": "按所在组（忍具组、战技组）",
              "enemy": "按编号规律（按敌人分的那组）", "name": "按名字规则", "tae": "按 TAE 的标记", "unknown": "不清楚"}
    todo = [r for r in rows if r["how"] not in ("decided",)]
    md = ["# 狼的全部动画：补全的草稿（等你审）", "",
          f"一共 {len(rows)} 个：游戏 TAE 里的 {sum(r['in_tae'] for r in rows)} 个，加上行为图里有、TAE 里没有的 "
          f"{sum(not r['in_tae'] for r in rows)} 个。你定过的 {sum(r['how'] == 'decided' for r in rows)} 个不变，其余都是提议。"
          "同一类、名字只差方向或编号的合成一行。由 `research/game_state/wolf_inventory.py` 生成。", "",
          ""]
    resp_all = [r for r in todo if r["class"] in RESPONSE - {"prosthetic", "combat_art"} | {"item"} and r["family"] == "base"]
    in_fight = [r for r in resp_all if not any(k in stem(r["state"]) for k in ENV)]
    new_rule = [r for r in todo if "新规则" in r["basis"]]
    open_enemy = [r for r in todo if r["family"] == "enemy" and ("提议" in r["basis"] or "要看录像" in r["basis"])]
    md += ["## 要你定的", "",
           f"1. **和应对有关的提议**（第二节）：{len(resp_all)} 个，其中 Boss 战里可能出现的 {len(in_fight)} 个，重点看这些。",
           f"2. **伞的防御**（第二节末）：按刀的防御归（弹开、格挡、按防御键、被打崩，记下是伞），还是都算义手忍具。",
           f"3. **新加的名字规则**（第五节）：{len(PRE_RULES) + len(POST_RULES)} 条，归了 {len(new_rule)} 个。",
           f"4. **按敌人分的那组**（第四节）：按编号规律归；其中写着“提议”或“要看录像”的 {len(open_enemy)} 个，是以前就没定下来的几种忍杀。",
           f"5. **“按了防御”改成从 TAE 生成**（第六节）：{sum(bool(r['deflect_window']) for r in rows)} 个动画会打开完美弹开窗口，现在的手写表只有 8 个。",
           "6. **成批的**（第七节）：非战斗、移动、受击、死亡、复活、被投、忍杀、没用上，整批确认即可。",
           f"7. **对不上的和不清楚的**（第八、九节）：{sum(bool(r['flag']) for r in rows)} 个和 "
           f"{sum(r['class'] == 'unknown' for r in rows)} 个。",
           "",
           "义手忍具和战技（第三节）按所在组归，每组是一种；除了手里剑和樱舞，哪组是哪种要等以后看到用了才知道，不影响归类。", "",
           "## 一、怎么归的", "", "| 依据 | 个数 |", "|---|---|"]
    md += [f"| {how_zh[k]} | {v} |" for k, v in Counter(r["how"] for r in rows).most_common()]
    md += ["", "| 类别 | 一共 | 你定过 | 提议 |", "|---|---|---|---|"]
    by = defaultdict(list)
    for r in rows:
        by[r["class"]].append(r)
    for c, rs in sorted(by.items(), key=lambda x: -len(x[1])):
        md.append(f"| {zh.get(c, c)} | {len(rs)} | {sum(r['how'] == 'decided' for r in rs)} | {sum(r['how'] != 'decided' for r in rs)} |")
    resp = [r for r in todo if r["class"] in RESPONSE - {"prosthetic", "combat_art"} | {"item"} and r["family"] == "base"]
    md += ["", f"## 二、重点看：和应对有关的提议（{len(resp)} 个）", "",
           "弹开、格挡、识破、雷、跳、你的攻击、你的刀被弹开、按防御键、垫步、道具。", "",
           "| 类别 | 名字 | 个数 | 动画 | 依据 | TAE 里有 | 场景 |", "|---|---|---|---|---|---|---|"]
    md += [f"| {zh.get(c, c)} | {s} | {n} | {ids} | {b} | {t} | {e} |" for c, s, n, ids, b, t, e in merged(resp)]
    umbrella = [r for r in todo if r["group"] == f"a{UMBRELLA:03d}" and r["class"] != "prosthetic"]
    md += ["", f"### 伞（义手忍具 764 号段）的防御（{len(umbrella)} 个，要你定）", "",
           "伞的防御和刀的一样：举伞会打开完美弹开窗口，弹开、格挡、被打破各有动画。提议按刀的防御归（弹开、格挡、按防御键、被打崩），"
           "另外记下用的是伞；不同意的话，这些都算“义手忍具”。", "",
           "| 提议 | 名字 | 个数 | 动画 | 弹开窗口 |", "|---|---|---|---|---|"]
    for c, s, n, ids, b, t, e in merged(umbrella):
        md.append(f"| {zh.get(c, c)} | {s} | {n} | {ids} | {'有' if '弹开窗口' in t else ''} |")
    kit = [r for r in todo if r["family"] in ("prosthetic", "art") and r["class"] in ("prosthetic", "combat_art")]
    md += ["", "## 三、义手忍具和战技（按编号段，一段一种）", "", "| 类别 | 编号段 | 个数 | 已知是什么 | 例子 |", "|---|---|---|---|---|"]
    known = {704: "手里剑（你确认过）", 1103: "樱舞（日志和雷反对得上）"}
    for (cls, k), rs in sorted(Counter((r["class"], r["anim"] // 100_000) for r in kit).items()):
        ex = sorted({stem(r["state"]) for r in kit if r["anim"] // 100_000 == k})[:4]
        md.append(f"| {zh[cls]} | {k} | {rs} | {known.get(k, '待定')} | {'、'.join(ex)} |")
    enemy = [r for r in todo if r["family"] == "enemy"]
    md += ["", "## 四、按敌人分的那组（按编号规律）", "", "| 类别 | 编号规律 | 个数 | 依据 |", "|---|---|---|---|"]
    fam = defaultdict(list)
    for r in enemy:
        fam[(r["class"], r["basis"])].append(r)
    md += [f"| {zh.get(c, c)} | {b.split(':')[0] if b else ''} | {len(rs)} | {b} |" for (c, b), rs in sorted(fam.items(), key=lambda x: -len(x[1]))]
    rules = Counter(re.search(r"名字含 (\w+)\(新规则", r["basis"]).group(1) for r in todo if "新规则" in r["basis"])
    md += ["", "## 五、新加的名字规则（提议）", "", "| 名字含 | 归为 | 归了几个 |", "|---|---|---|"]
    md += [f"| {k} | {zh[c]} | {rules.get(k, 0)} |" for k, c in PRE_RULES + POST_RULES]
    windows = [r for r in rows if r["deflect_window"]]
    md += ["", f"## 六、会打开完美弹开窗口的动画（{len(windows)} 个，TAE 特效 105010）", "",
           "程序认“按了防御”靠一张手写的表（7 个加一个叠加层）。提议改成从 TAE 生成：下面每一个都算按了防御，窗口按 TAE 的时间。", "",
           "| 动画 | 名字 | 窗口（秒） | 现在的类别 |", "|---|---|---|---|"]
    md += [f"| {r['anim']} | {r['state']} | {r['deflect_window']} | {zh.get(r['class'], r['class'])} |" for r in windows]
    bulk = [r for r in todo if r["class"] in ("non_combat", "movement", "hit", "death", "revival", "grabbed", "deathblow",
                                                "final_deathblow", "posture_break", "unused") and r["family"] == "base"]
    md += ["", f"## 七、成批的（{len(bulk)} 个）：非战斗、移动、受击、死亡、复活、被投、忍杀、没用上", "",
           "| 类别 | 名字 | 个数 | 动画 | 依据 | 场景 |", "|---|---|---|---|---|---|"]
    md += [f"| {zh.get(c, c)} | {s} | {n} | {ids} | {b} | {e} |" for c, s, n, ids, b, _, e in merged(bulk)]
    flagged = [r for r in rows if r["flag"]]
    md += ["", f"## 八、TAE 和提议对不上的（{len(flagged)} 个）", "", "| 动画 | 名字 | 提议 | 依据 | 对不上的地方 |", "|---|---|---|---|---|"]
    md += [f"| {r['anim']} | {r['state']} | {zh.get(r['class'], r['class'])} | {r['basis']} | {r['flag']} |" for r in flagged]
    unknown = [r for r in rows if r["class"] == "unknown"]
    md += ["", f"## 九、不清楚（{len(unknown)} 个）", "", "| 动画 | 组 | 名字 | 备注 |", "|---|---|---|---|"]
    md += [f"| {r['anim']} | {r['group']} | {r['state'] or '（没有状态名）'} | {'导入别的动画' if r['imports'] else ''} |" for r in unknown]
    Path(out_md).write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
