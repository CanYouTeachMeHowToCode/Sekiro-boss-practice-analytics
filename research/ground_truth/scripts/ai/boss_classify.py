"""Classify every TAE entry of a boss's characters for the completeness review (the bosses after castle Genichiro).

Usage: python -I boss_classify.py <boss> <tae_dir> <out.csv> <deferred.md>
    boss         owl_father (catalog_data/<boss>.py holds the rules for animations that cannot hurt, OTHER)
    tae_dir      tae_dump.py output: <character>_tae.json
    out.csv      every entry with its class, confidence and basis
    deferred.md  the entries that are not in a move, readable, as a draft that is not reviewed

Also reads the owner-approved action table (semantic/<boss>_actions.csv), the reachability table and the logs.

Classes (CLAUDE.md section 31): mapped_to_semantic_move, non_combat, locomotion, hit_reaction, cinematic_or_scripted,
duplicate_or_shared, unused_or_unreachable, unknown. Only an entry with an attack, throw or projectile event can hurt
Wolf: each of those is either in the action table, or the fight cannot play it, with the reason. As for castle Genichiro
(owner, 2026-10-13), the owner reviews the first group only; the rest is a draft, looked up again when a fight shows an
attack that is not in the action table. Confidence: 高 the owner confirmed it or the AI and the logs agree; 中 a steady
pattern in the logs; 低 only its ID block or the animation it reuses.
"""
import csv
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
GT = HERE.parent.parent
if len(sys.argv) != 5:
    raise SystemExit(__doc__)
BOSS, TAE_DIR, OUT_CSV, OUT_MD = sys.argv[1:5]
spec = importlib.util.spec_from_file_location("catalog_data", HERE / "catalog_data" / f"{BOSS}.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
DAMAGE = ("attack", "throw", "bullet")
CLASS_ZH = {"mapped_to_semantic_move": "属于招式", "duplicate_or_shared": "被借用的源动画", "unused_or_unreachable": "这场战斗出不来",
            "non_combat": "非招式(格挡、弹刀、侧步、待机、飞行)", "hit_reaction": "受击和反应", "locomotion": "移动",
            "cinematic_or_scripted": "忍杀、死亡和演出", "unknown": "unknown"}


def rows_of(name):
    return list(csv.DictReader(open(GT / name, encoding="utf-8")))


def aid(name):
    """a000_003000 -> 3000, a100_003055 -> 100003055: the ID the game, the logs and the tables use (a boss can play
    several animation sets, Sword Saint Isshin a000 and a100)."""
    return int(name[1:4]) * 1_000_000 + int(name[5:])


reach = {(r["character"], aid(r["anim"])): r for r in rows_of(f"engine/{D.REACHABILITY}")}
NOT_MOVES = getattr(D, "NOT_MOVES", {})
actions = {(r["character"], int(r["anim"])): r for r in rows_of(f"semantic/{D.SLUG}_actions.csv")}
seen = Counter()
for obs in D.OBSERVATIONS:
    for r in rows_of(f"{obs}/occurrences.csv"):
        seen[(r["character"], aid(r["anim"]))] += 1


def other(c, n):
    for chars, ids, cls, basis, conf_seen, conf_unseen in D.OTHER:
        if c in chars and n in ids:
            return cls, basis, conf_seen if seen[(c, n)] else conf_unseen
    return "unknown", "没有攻击判定、投技和飞行物,不会伤到你;日志里没出现,AI 也不请求,没有其他证据", "低"


rows = []
for c in dict.fromkeys(D.AIS.values()):
    tae = json.load(open(f"{TAE_DIR}/{c}_tae.json", encoding="utf-8"))["animations"]
    imports = {a["id_int"]: aid(a["imports_from"]) for a in tae if a["kind"] == "import_other_anim"}
    users = defaultdict(list)
    for x, src in imports.items():
        users[src].append(x)
    for a in tae:
        n = a["id_int"]
        r, act = reach[(c, n)], actions.get((c, n))
        hkx = a.get("hkx")
        note = f"完全借用 {imports[n]:06d}" if n in imports else (
            f"画面用 {hkx[5:] if hkx.startswith('a000') else hkx}" if hkx and aid(hkx) != n else "")
        if act:
            cls, conf = "mapped_to_semantic_move", "高" if act["owner_review"] == "通过" else "中"
            basis = f"动作表:{act['owner_name'] or act['move_zh']}({'你审核通过' if conf == '高' else act['owner_review']})"
        elif (c, n) in NOT_MOVES:          # owner-ruled: an attack window, but no move of this fight
            cls, conf, basis = getattr(D, "NOT_MOVE_CLASS", {}).get((c, n), "non_combat"), "高", NOT_MOVES[(c, n)]
        elif r["category"] in DAMAGE:
            shared = [x for x in users[n] if (c, x) in actions]
            if shared:
                cls, conf = "duplicate_or_shared", "高"
                basis = "动画和事件被 " + "、".join(f"{x:06d}" for x in shared) + " 完全借用"
            elif r["fight_status"] in ("reachable", "recorded", "reachable_not_recorded", "recorded_not_requested_by_ai"):
                cls, conf, basis = "unknown", "低", "能伤人、这场战斗会出,但不在动作表里"
            else:
                cls, conf, basis = "unused_or_unreachable", "高", "这场战斗出不来:" + r["fight_not_reachable_reason"]
                if r["requested_by_other_ai"]:
                    basis += ";其他 AI 会用:" + r["requested_by_other_ai"]
        else:
            cls, basis, conf = other(c, n)
        rows.append({"character": c, "anim": a["id"], "tae_category": r["category"], "fight_status": r["fight_status"],
                     "recorded": seen[(c, n)], "class": cls, "confidence": conf,
                     "move": (act["owner_name"] or act["move_zh"]) if act else "", "basis": basis, "note": note})

with open(OUT_CSV, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

chars = list(D.CHARACTERS)
hurts = [r for r in rows if r["tae_category"] in DAMAGE]
rest = [r for r in rows if r["class"] != "mapped_to_semantic_move"]
md = [f"# {D.TITLE}:动作表以外的 TAE 编号(草稿,不审核)", "",
      f"由 `scripts/ai/boss_classify.py` 生成,全部编号的数据在 `engine/{Path(OUT_CSV).name}`。", "",
      f"- 一共 {len(rows)} 个编号,全部分了类。能伤到你的 {len(hurts)} 个里,分到 unknown 的 "
      f"{sum(r['class'] == 'unknown' for r in hurts)} 个。",
      f"- {len(rows) - len(rest)} 个在你批准的动作表 `semantic/{D.SLUG}_actions.md` 里。其余 {len(rest)} 个只做分类草稿,不审核,和弦一郎一样(你定,2026-10-13)。",
      f"- 以后打{D.TITLE.split('(')[0]}时见到动作表里没有的攻击,先在这里查它的分类和依据。",
      "- 置信度:高 = 你已确认,或 AI 和日志一致;中 = 日志里有稳定的规律;低 = 只凭编号段,或它借用的动画。", "",
      "| 分类 | " + " | ".join(D.CHARACTERS[c][1] for c in chars) + " | 其中能伤到你 |", "|---|" + "---|" * (len(chars) + 1)]
for cls, zh in CLASS_ZH.items():
    rc = [r for r in rows if r["class"] == cls]
    md.append(f"| {zh}(`{cls}`) | " + " | ".join(str(sum(r["character"] == c for r in rc)) for c in chars)
              + f" | {sum(r['tae_category'] in DAMAGE for r in rc)} |")
md.append("| 合计 | " + " | ".join(str(sum(r["character"] == c for r in rows)) for c in chars) + f" | {len(hurts)} |")
for cls, zh in CLASS_ZH.items():
    rc = [r for r in rest if r["class"] == cls]
    if rc:
        md += ["", f"## {zh}(`{cls}`,{len(rc)} 个)", "", "| 编号 | 类别 | 日志里 | 置信度 | 依据 | 备注 |", "|---|---|---|---|---|---|"]
        md += [f"| {r['character']} {r['anim'][5:] if r['anim'].startswith('a000') else r['anim']} | {r['tae_category']} | {r['recorded']} | {r['confidence']} | "
               f"{r['basis'].replace('|', '｜')} | {r['note'] or '—'} |" for r in rc]
Path(OUT_MD).parent.mkdir(parents=True, exist_ok=True)
open(OUT_MD, "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")

sys.stdout.reconfigure(encoding="utf-8")
print(len(rows), "TAE entries;", len(hurts), "can hurt;", sum(r["class"] == "unknown" for r in hurts), "of them unknown")
for cls in CLASS_ZH:
    print(f"  {cls:25s}", sum(r["class"] == cls for r in rows))
print("unknown:", [(r["character"], r["anim"]) for r in rows if r["class"] == "unknown"])
print("recorded but unknown:", [(r["character"], r["anim"]) for r in rows if r["class"] == "unknown" and r["recorded"]] or "none")
