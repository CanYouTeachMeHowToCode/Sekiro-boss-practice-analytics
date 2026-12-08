"""Draft a boss's action -> move table, for the owner to review row by row (the bosses after castle Genichiro).

Usage: python -I boss_actions.py <boss> <out.csv> <out.md>
    boss    owl_father; the rules, moves and proposals are in catalog_data/<boss>.py

One row per animation that can hit Wolf. The owner's rule (2026-12-02): a hit counts for the move of the action that hit,
by the response it needs; the AI chains (boss_catalog.py) are evidence. The evidence of a row: its damage from the
params, its plays per phase in the game-state logs, what came directly before and after it there, and the chains it is in.

The owner's marks, reasons and names are read back from the .md and .csv and kept, by character and animation. An empty
name cell means the proposed name.
"""
import csv
import importlib.util
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
GT = HERE.parent.parent
if len(sys.argv) != 4:
    raise SystemExit(__doc__)
BOSS, OUT_CSV, OUT_MD = sys.argv[1:4]
spec = importlib.util.spec_from_file_location("catalog_data", HERE / "catalog_data" / f"{BOSS}.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
GAP = 0.35
REACT = {0, 4, 9999, 12000, 13800, 40000, 41500}


def rows_of(name):
    return list(csv.DictReader(open(GT / name, encoding="utf-8")))


def aid(name):
    """a000_003000 -> 3000, a100_003055 -> 100003055: the ID the game, the logs and the tables use (a boss can play
    several animation sets, Sword Saint Isshin a000 and a100)."""
    return int(name[1:4]) * 1_000_000 + int(name[5:])


info = {(r["character"], aid(r["anim"])): r for r in rows_of(f"engine/{D.REACHABILITY}")}
catalog = rows_of(f"semantic/{D.SLUG}_catalog.csv")
chains = defaultdict(list)
damage = {}
for r in catalog:
    for a in (r["attack_anims"] + " " + r["throw_anims"] + " " + r["bullet_anims"]).split():
        chains[(r["character"], int(a))].append(r["entry"])
    for a, peril, text in re.findall(r"(\d{4,9})(危?)\(([^)]*)\)", r["damage"]):
        damage[(r["character"], int(a))] = (peril, text)


def reaction(a):
    a %= 100_000_000
    return a in REACT or 8000 <= a < 10000 or a >= 400000


plays, seen = Counter(), defaultdict(list)
for obs in D.OBSERVATIONS:
    for r in rows_of(f"{obs}/occurrences.csv"):
        a = aid(r["anim"])
        plays[(r["character"], a, r["phase"])] += 1
        seen[(obs, r["fight"], r["character"])].append((float(r["t_s"]), a, float(r["reached_s"])))
before, after = defaultdict(Counter), defaultdict(Counter)
for (_, _, char), l in seen.items():
    l = sorted(x for x in l if not reaction(x[1]))
    for x, y in zip(l, l[1:]):
        if y[0] <= x[0] + x[2] + GAP:
            after[(char, x[1])][y[1]] += 1
            before[(char, y[1])][x[1]] += 1
hit = Counter()
for obs in D.OBSERVATIONS:
    for r in rows_of(f"{obs}/losses.csv"):
        for c, a in {(c, aid(a)) for c, a in re.findall(r"(c\d{4}) (a\d{3}_\d{6})", r["in_window"])}:
            hit[(c, a)] += 1


def top(counter, n=4):
    return " ".join(f"{a}×{k}" for a, k in counter.most_common(n))


# ---------------------------------------------------------------- the owner's review, kept on regeneration
HEAD = "| 动作 | 审核 | 理由 | 招式名称(空 = 用建议) |"
kept = {}
if Path(OUT_CSV).exists() and Path(OUT_MD).exists():
    for ln in open(OUT_MD, encoding="utf-8").read().splitlines():
        m = re.match(r"^\| (c\d{4}-\d+) \|([^|]*)\|([^|]*)\|([^|]*)\|", ln)
        if m:
            clean = [x.strip() for x in m.groups()[1:]]
            kept[m[1]] = (clean[0] or "☐",) + tuple("" if x in ("", "—") else x for x in clean[1:])


def status(mark):
    return "不通过" if "❌" in mark else "通过" if "✅" in mark else "待审核"


rows = []
for char, anims, slug, why, ask in D.ACTIONS:
    for a in anims:
        zh, en, response, source = D.MOVES[slug]
        r = info[(char, a)]
        peril, text = damage.get((char, a), ("", ""))
        key = f"{char}-{a}"
        mark, reason, owner_name = kept.get(key, ("☐", "", ""))
        phases = "、".join(p for p in D.PHASES if r[f"fight_ai_phase{p}"] == "yes")
        n = [plays[(char, a, p)] for p in D.PHASES]
        rows.append({
            "key": key, "character": char, "anim": a, "phases": phases,
            "kind": "危" if peril else {"bullet": "飞行物", "throw": "投技"}.get(r["category"], "普通"),
            "damage": text, "recorded": "/".join(map(str, n)), "hits_in_log": hit[(char, a)],
            "before": top(before[(char, a)]), "after": top(after[(char, a)]),
            "chains": " ".join(chains[(char, a)]), "order": list(D.MOVES).index(slug), "move_slug": slug, "move_zh": zh, "move_en": en,
            "response": response and f"{response}({source})", "decided": (f"你定({D.OWNER_RULED[(char, a)]})" if isinstance(D.OWNER_RULED, dict) else "你定(2026-12-02)")
            if (char, a) in D.OWNER_RULED else "",
            "basis": why, "question": ask, "mark": mark, "owner_review": status(mark), "owner_reason": reason,
            "owner_name": owner_name})

have = {(r["character"], r["anim"]) for r in rows}
need = {k for k in chains}
if have != need:
    raise SystemExit(f"rows and damage animations differ: missing {sorted(need - have)}, extra {sorted(have - need)}")

FIELDS = [k for k in rows[0] if k != "mark"]
with open(OUT_CSV, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=FIELDS)
    w.writeheader()
    w.writerows({k: r[k] for k in FIELDS} for r in rows)

# ---------------------------------------------------------------- the review sheet
chars = list(D.CHARACTERS)


def cell(x):
    return (str(x) or "—").replace("|", "｜")


DONE = all(r["owner_review"] == "通过" for r in rows)
md = [f"# {D.TITLE}:动作 → 招式" + ("(你已全部批准)" if DONE else "(草稿,待你审核)"), "",
      f"由 `scripts/ai/boss_actions.py` 生成,数据在 `{Path(OUT_CSV).name}`。每一行是一个会打中你的动画。AI 连段在 "
      f"`{D.SLUG}_catalog.md`,只作证据,不用审。", "",
      f"## 原则({getattr(D, 'RULES_TITLE', '你定,2026-12-02')})", ""]
md += [f"- {x}" for x in D.RULES]
md += [] if DONE else ["- 其余归类都是**建议**。“决定”一栏写着“你定”的,是你已经说过的;其他的等你审。"]
md += ["",
       "## 怎么审核", "",
       f"在终端运行 `python -I research/ground_truth/scripts/ai/catalog_review.py 8765 {BOSS}`,浏览器打开 http://127.0.0.1:8765。"
       "点 ✅ / ❌,❌ 写理由;名字不合适就在“招式名称”里填你要的(空着 = 用建议)。也可以直接改这个文件,不要用竖线。", "",
       "“录到”是日志里" + "/".join(f"第 {p} 阶段" for p in D.PHASES) + "的次数;“打中过”是日志里落在这个动画伤害窗口内的掉血次数;"
       "“之前”“之后”是日志里紧挨着的动作和次数。", "",
       "## 统计", "", "| | " + " | ".join(D.CHARACTERS[c][1] for c in chars) + " |", "|---|" + "---|" * len(chars),
       "| 动作 | " + " | ".join(str(sum(r["character"] == c for r in rows)) for c in chars) + " |"]
for st, mark in (("通过", "✅"), ("不通过", "❌"), ("待审核", "☐")):
    md.append(f"| 审核 {mark} {st} | " + " | ".join(
        str(sum(r["owner_review"] == st and r["character"] == c for r in rows)) for c in chars) + " |")
md += ["", "## 建议的招式", "", "| 招式 | 英文 | 动作 | 录到(合计) | 打中过 | 应对 |", "|---|---|---|---|---|---|"]
for slug, (zh, en, response, source) in D.MOVES.items():
    rs = [r for r in rows if r["move_slug"] == slug]
    total = sum(sum(map(int, r["recorded"].split("/"))) for r in rs)
    md.append("| " + " | ".join(cell(x) for x in (
        zh, en, " ".join(r["key"].replace("c5060-", "") for r in rs), total, sum(r["hits_in_log"] for r in rs),
        response and f"{response}({source})")) + " |")
md += ["", "录到次数是动画的次数:一次连斩里的 3000 和 3001 在这里算 2 个,统计招式次数时算 1 次。", "", "## 逐个动作", "",
       HEAD + " 建议的招式 | 阶段 | 类型 | 伤害 | 录到 | 打中过 | 之前 | 之后 | AI 连段 | 应对 | 依据 | 想问你 | 决定 |",
       "|---" * 17 + "|"]
for r in rows:
    md.append("| " + " | ".join([r["key"], r["mark"], r["owner_reason"], r["owner_name"]] + [cell(x) for x in (
        r["move_zh"], r["phases"], r["kind"], r["damage"], r["recorded"], r["hits_in_log"], r["before"], r["after"],
        r["chains"], r["response"], r["basis"], r["question"], r["decided"])]) + " |")
md.append("")
open(OUT_MD, "w", encoding="utf-8", newline="\n").write("\n".join(md))

sys.stdout.reconfigure(encoding="utf-8")
print(len(rows), "actions,", len({r["move_slug"] for r in rows if r["move_slug"]}), "moves proposed,",
      sum(bool(r["question"]) for r in rows), "rows with a question,", sum(r["owner_review"] != "待审核" for r in rows), "reviewed")
