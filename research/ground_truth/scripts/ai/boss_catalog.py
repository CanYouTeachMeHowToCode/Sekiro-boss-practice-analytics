"""Draft a boss's move catalog from its AI chains, TAE, params and game-state logs (the bosses after castle Genichiro).

Usage: python -I boss_catalog.py <boss> <decompiled_ai_dir> <out.csv> <out.md>
    boss                 owl_father (its names, triggers and candidates are in catalog_data/<boss>.py)
    decompiled_ai_dir    lua50_decompile.py output: <ai>_battle.txt

Reads from research/ground_truth: engine/<boss>'s reachability, attack windows and behaviors tables, and the
occurrences.csv of the observations named in catalog_data.

An AI option (ActNN, KengekiNN, a request inside Interrupt or Parry) usually requests one complete move chain. Options
with the same chain become one entry. An entry is a move candidate when its chain has an attack, throw or projectile
animation; the rest (guards, steps, the bird's flight) are listed as not moves. The throw follow-ups the game plays are
part of their catch's chain. Families, wiki candidates and triggers are proposals with their basis; the project owner
confirms every entry in the 审核 and 理由 columns of the .md, which are read back and kept when the catalog is
regenerated (matched by options, not by entry number).

`steps_seen` is what the log shows: of the plays of an animation, how many were followed directly by the chain's next one
(the next animation began within GAP of its end; reactions, guards and locomotion in between break the step). The
denominator counts every play of that animation, whichever option asked for it.
"""
import csv
import importlib.util
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
GT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import ai_flowchart as af  # noqa: E402

if len(sys.argv) != 5:
    raise SystemExit(__doc__)
BOSS, AI_DIR, OUT_CSV, OUT_MD = sys.argv[1:5]
spec = importlib.util.spec_from_file_location("catalog_data", HERE / "catalog_data" / f"{BOSS}.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
GAP = 0.35
DAMAGE = ("attack", "throw", "bullet")


def rows_of(name):
    return list(csv.DictReader(open(GT / name, encoding="utf-8")))


# ---------------------------------------------------------------- engine facts
info = {(r["character"], int(r["anim"][5:])): r for r in rows_of(f"engine/{D.REACHABILITY}")}
behavior = {(r["character"], r["judge"]): r for r in rows_of(f"engine/{D.BEHAVIORS}")}
windows = defaultdict(list)
for r in rows_of(f"engine/{D.WINDOWS}"):
    windows[(r["character"], int(r["anim"]))].append(r)


def hits_of(char, anim):
    """Distinct attack and throw windows of an animation, with the physical and posture damage of each, and its 危."""
    out, last = [], {}
    for w in sorted((x for x in windows[(char, anim)] if x["kind"] in ("attack", "throw")),
                    key=lambda x: (x["judge"], float(x["start_s"]))):
        if w["judge"] in last and float(w["start_s"]) <= last[w["judge"]] + 0.001:
            last[w["judge"]] = float(w["end_s"])
            continue
        last[w["judge"]] = float(w["end_s"])
        b = behavior.get((char, w["judge"]))
        if b and (b["atk_phys"] not in ("", "0") or b["atk_stam"] not in ("", "0")):
            out.append((float(w["start_s"]), f"物{b['atk_phys']}躯{b['atk_stam']}"))
    return [x for _, x in sorted(out)]


def describe(char, anim):
    h = hits_of(char, anim)
    shots = sorted({x["judge"] for x in windows[(char, anim)] if x["kind"] == "bullet"}, key=int)
    peril = any(x["kind"] == "peril" for x in windows[(char, anim)])
    parts = [" + ".join(h) if h else ""]
    if shots:
        parts.append(f"飞行物 {shots[0]}" + (f"–{shots[-1]}" if len(shots) > 1 else ""))
    return f"{anim}" + ("危" if peril else "") + f"({'; '.join(p for p in parts if p) or '无伤害数值'})"


# ---------------------------------------------------------------- what the logs show
REACT = {0, 4, 9999, 12000, 13800, 40000, 41500}


def reaction(a):
    return a in REACT or 8000 <= a < 10000 or a >= 400000


plays, seen = Counter(), defaultdict(list)                  # (char, anim, phase), then fight's plays
for obs in D.OBSERVATIONS:
    for r in rows_of(f"{obs}/occurrences.csv"):
        a = int(r["anim"][5:])
        plays[(r["character"], a, r["phase"])] += 1
        seen[(obs, r["fight"], r["character"])].append((float(r["t_s"]), a, float(r["reached_s"])))
steps, total = Counter(), Counter()                         # (char, a, b) followed directly; (char, a) plays
for (_, _, char), l in seen.items():
    l = sorted(x for x in l if not reaction(x[1]))
    for i, (t, a, reached) in enumerate(l):
        total[(char, a)] += 1
        nxt = l[i + 1] if i + 1 < len(l) else None
        if nxt and nxt[0] <= t + reached + GAP:
            steps[(char, a, nxt[1])] += 1


def alternatives(text):
    """Split "[c: A ｜ d: B]" contents at depth 0."""
    depth, out, cur = 0, [], ""
    for ch in text:
        depth += (ch == "[") - (ch == "]")
        if ch == "｜" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return out + [cur]


def sequence(text):
    """Split "A → [B] → C" at depth 0."""
    depth, out, cur, i = 0, [], "", 0
    while i < len(text):
        depth += (text[i] == "[") - (text[i] == "]")
        if text.startswith(" → ", i) and depth == 0:
            out.append(cur)
            cur, i = "", i + 3
            continue
        cur += text[i]
        i += 1
    return out + [cur]


def paths(text):
    """Every animation sequence the chain allows; a condition in front of ":" is dropped, "5202/5203" is a choice."""
    result = [[]]
    for part in sequence(text.strip()):
        part = part.strip()
        if part.startswith("[") and part.endswith("]"):
            opts = []
            for alt in alternatives(part[1:-1]):
                alt = alt.strip()
                body = alt.split(": ", 1)[1] if ": " in alt else alt
                opts += paths(body) if body.strip() not in ("—", "") else [[]]
            if " ｜ " not in part and "否则" not in part:
                opts.append([])                             # an optional step
        elif re.fullmatch(r"\d+(/\d+)*", part):
            opts = [[int(x)] for x in part.split("/")]
        else:
            nums = [int(x) for x in re.findall(r"\b\d{4,5}\b", part)]
            opts = [[n] for n in nums] or [[]]
        result = [r + o for r in result for o in opts]
    return result


# ---------------------------------------------------------------- entries
options = defaultdict(set)                                  # (ai, option) -> animations it requests
for (char, anim), r in info.items():
    for p in filter(None, r["fight_ai_paths"].split("; ")):
        if ":" not in p:
            continue
        ai, fn = p.split(":")
        options[(ai, D.SPLIT[fn](anim) if fn in D.SPLIT else fn)].add((char, anim))
for opt, (char, anims) in D.EVENT_MOVES.items():
    options[("event", opt)] |= {(char, a) for a in anims}

funcs = {ai: af.split_functions(open(f"{AI_DIR}/{ai}_battle.txt", encoding="utf-8").read()) for ai in D.AIS}
entries = {}
for (ai, opt), anims in sorted(options.items()):
    key = (ai, opt)
    if key in D.CHAINS:
        chain = D.CHAINS[key]
    elif ":" in opt:
        raise SystemExit(f"{ai} {opt}: no chain in catalog_data")
    elif f"Goal.{opt}" in funcs[ai]:
        body = funcs[ai][f"Goal.{opt}"]
        chain = af.inline(af.parse_function(body), af.reg_names(body), af.num_regs(body))
    else:
        chain = " / ".join(str(a) for _, a in sorted(anims))      # the logic script
    char = next(c for c, _ in anims)
    e = entries.setdefault((char, chain), {"character": char, "chain": chain, "keys": [], "anims": set()})
    e["keys"].append(key)
    e["anims"] |= {a for _, a in anims}
    e["anims"] |= {D.FOLLOW_UPS[x] for x in anims if x in D.FOLLOW_UPS}

missing = [k for k in options if k not in D.TRIGGERS and k[0] != "507000"]
if missing:
    raise SystemExit(f"no trigger written for {missing}")

rows = []
for (char, chain), e in entries.items():
    anims, keys = sorted(e["anims"]), e["keys"]
    cats = {a: info[(char, a)]["category"] for a in anims}
    combat = [a for a in anims if cats[a] in DAMAGE]
    rec = {a: {p: plays[(char, a, p)] for p in D.PHASES} for a in anims}
    phases = sorted({p for k in keys for p in (D.PHASE_OF.get(k) or "".join(D.PHASES))}) if char != "c5070" else ["2"]
    have = [a for a in combat if any(rec[a].values())]
    evidence = ("" if not combat else "日志里见过" if len(have) == len(combat) else "部分见过" if have else "仅静态证据")
    pairs = []
    for path in paths(chain):
        for a, b in zip(path, path[1:]):
            if (a, b) not in pairs and a != b:
                pairs.append((a, b))
    pick = lambda table, default: next((table[k] for k in keys if k in table), default)      # noqa: E731
    fam, wiki = pick(D.FAMILY, ("", "", "")), pick(D.WIKI, ("", ""))
    notes = [D.NOTES[k] for k in keys if k in D.NOTES]
    ask = [D.ASK[k] for k in keys if k in D.ASK]
    trig = [D.TRIGGERS[k] for k in keys if k in D.TRIGGERS] or ([D.BIRD] if char == "c5070" else [])
    rows.append({
        "character": char, "phases": "、".join(phases), "kind": "move" if combat else "not_move",
        "ai_options": "、".join(f"{ai}:{o}" for ai, o in keys), "chain": chain,
        "trigger": "；".join(dict.fromkeys(trig)),
        "damage": "; ".join(describe(char, a) for a in combat),
        "attack_anims": " ".join(str(a) for a in anims if cats[a] == "attack"),
        "throw_anims": " ".join(str(a) for a in anims if cats[a] == "throw"),
        "bullet_anims": " ".join(str(a) for a in anims if cats[a] == "bullet"),
        "other_anims": " ".join(str(a) for a in anims if cats[a] == "other"),
        "recorded": " ".join(f"{a}:" + "/".join(str(rec[a][p]) for p in D.PHASES) for a in anims),
        "steps_seen": " ".join(f"{a}→{b}:{steps[(char, a, b)]}/{total[(char, a)]}" for a, b in pairs),
        "evidence": evidence,
        "family_proposed": fam[0], "variant_proposed": fam[1], "family_basis": fam[2] and f"动画 {fam[2]}",
        "wiki_candidate": wiki[0], "wiki_basis": wiki[1], "owner_labels": "",
        "notes": "；".join(notes), "ask_owner": "；".join(ask),
    })

rows.sort(key=lambda r: (r["character"], r["kind"], min(e for e in (
    int(x) for x in (r["attack_anims"] + " " + r["bullet_anims"] + " " + r["other_anims"]).split()))))
counter = defaultdict(int)
for r in rows:
    pre = D.CHARACTERS[r["character"]][0] + ("-N" if r["kind"] == "not_move" else "")
    counter[pre] += 1
    r["entry"] = f"{pre}-{counter[pre]:02d}"
shared = defaultdict(list)
for r in rows:
    for a in (r["attack_anims"] + " " + r["throw_anims"] + " " + r["bullet_anims"]).split():
        shared[(r["character"], a)].append(r["entry"])
for r in rows:
    r["shares_animations_with"] = " ".join(sorted({
        x for a in (r["attack_anims"] + " " + r["throw_anims"] + " " + r["bullet_anims"]).split()
        for x in shared[(r["character"], a)] if x != r["entry"]}))

# ---------------------------------------------------------------- the owner's review, kept on regeneration
HEAD = "| 条目 | 审核 | 理由 |"
STATUS = (("通过", "✅"), ("不通过", "❌"), ("待审核", "☐"))


def status(mark):
    return "不通过" if "❌" in mark else "通过" if "✅" in mark else "待审核"


def previous():
    if not (Path(OUT_CSV).exists() and Path(OUT_MD).exists()):
        return {}
    key = {r["entry"]: (r["character"], r["ai_options"]) for r in csv.DictReader(open(OUT_CSV, encoding="utf-8"))}
    out = {}
    for line in open(OUT_MD, encoding="utf-8").read().splitlines():
        m = re.match(r"^\| (\w(?:-N)?-\d+) \|([^|]*)\|([^|]*)\|", line)
        if m and m[1] in key:
            reason = m[3].strip()
            out[key[m[1]]] = (m[2].strip() or "☐", "" if reason in ("", "—") else reason)
    return out


kept = previous()
for r in rows:
    r["review_mark"], r["owner_reason"] = kept.get((r["character"], r["ai_options"]), ("☐", ""))
    r["owner_review"] = status(r["review_mark"])

FIELDS = ["entry", "character", "phases", "kind", "ai_options", "chain", "trigger", "damage", "attack_anims", "throw_anims",
          "bullet_anims", "other_anims", "recorded", "steps_seen", "evidence", "family_proposed", "variant_proposed",
          "family_basis", "wiki_candidate", "wiki_basis", "owner_labels", "shares_animations_with", "notes", "ask_owner",
          "owner_review", "owner_reason"]
with open(OUT_CSV, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=FIELDS)
    w.writeheader()
    w.writerows({k: r[k] for k in FIELDS} for r in rows)

# ---------------------------------------------------------------- the review sheet
moves = [r for r in rows if r["kind"] == "move"]
chars = list(D.CHARACTERS)


def cell(x):
    return (str(x) or "—").replace("|", "｜")


def count(**want):
    return [sum(all(r[k] == v for k, v in want.items()) and r["character"] == c for r in rows) for c in chars]


def line(label, numbers):
    return f"| {label} | " + " | ".join(map(str, numbers)) + " |"


md = [f"# {D.TITLE}招式目录(草稿,待你审核)", "",
      f"由 `scripts/ai/boss_catalog.py` 生成,数据在 `{Path(OUT_CSV).name}`。依据是反编译的战斗 AI、TAE、参数,和读内存的日志 "
      + "、".join(f"`{o}`" for o in D.OBSERVATIONS) + "。没有画面,画面请在 DS Anim Studio 里看(别保存游戏文件)。", "",
      "- 一行是 AI 能请求的一整串动画,通常就是玩家眼中的一招。同一个动画可能出现在几行里,见“共用动画”。",
      "- “伤害”是每个动画里判定的数值:`物` 物理、`躯` 躯干;编号后的“危”是动画里有危字。",
      "- “录到”是三场日志里的次数,写成 第 1 阶段/第 2 阶段。",
      "- “每一步”是动画链里前一个动画之后,紧接着出下一个的次数 / 前一个动画一共出的次数(分母包括别的选项请求的);中间被你打断、弹刀的不算。",
      "- 招式族、wiki 候选和触发条件都是**建议**,依据写在后面。没有一条是你确认过的。",
      "- “想问你”是文件里看不出来、要你看画面才能定的。", "",
      "## 怎么审核", "",
      f"用鼠标审核:在终端运行 `python -I research/ground_truth/scripts/ai/catalog_review.py 8765 {BOSS}`,"
      "然后在 VS Code 里 Ctrl+Shift+P → Simple Browser: Show,打开 http://127.0.0.1:8765。点击会直接写进这个文件。", "",
      "也可以直接改这个文件:把“审核”栏的 ☐ 改成 ✅ 或 ❌,❌ 时在“理由”栏写原因(不要用竖线)。部分同意也标 ❌,把哪里不对写在理由里。", "",
      "## 统计", "",
      line("", [D.CHARACTERS[c][1] for c in chars]), "|---|" + "---|" * len(chars)]
for ev in ("日志里见过", "部分见过", "仅静态证据"):
    md.append(line(ev, count(kind="move", evidence=ev)))
md += [line("招式候选合计", count(kind="move")), line("不算招式", count(kind="not_move"))]
for st, mark in STATUS:
    md.append(line(f"审核 {mark} {st}", count(owner_review=st)))
md.append("")

COLS = "| 阶段 | 动画链 | 触发 | 伤害 | 录到 | 每一步 | 证据 | 建议的招式族 | wiki 候选 | 共用动画 | 说明 | 想问你 |"
for char in chars:
    md += [f"## 招式候选:{D.CHARACTERS[char][1]}", "", HEAD + COLS[1:], "|---" * 15 + "|"]
    for r in (x for x in moves if x["character"] == char):
        fam = " / ".join(x for x in (r["family_proposed"], r["variant_proposed"]) if x)
        wiki = r["wiki_candidate"] + (f"(依据:{r['wiki_basis']})" if r["wiki_basis"] else "")
        md.append("| " + " | ".join([r["entry"], r["review_mark"], r["owner_reason"]] + [cell(x) for x in (
            r["phases"], r["chain"], r["trigger"], r["damage"], r["recorded"], r["steps_seen"], r["evidence"], fam, wiki,
            r["shares_animations_with"], r["notes"], r["ask_owner"])]) + " |")
    md.append("")
md += ["## 不算招式(建议)", "", "这些选项请求的动画没有攻击判定、投技或飞行物。全集里其余的编号(受击、忍杀、移动等)在完整性审查里分类。", "",
       HEAD + " 阶段 | AI 选项 | 动画 | 录到 | 触发 |", "|---|---|---|---|---|---|---|---|"]
for r in rows:
    if r["kind"] == "not_move":
        md.append("| " + " | ".join([r["entry"], r["review_mark"], r["owner_reason"]] + [cell(x) for x in (
            r["phases"], r["ai_options"], r["other_anims"], r["recorded"], r["trigger"])]) + " |")
md.append("")
open(OUT_MD, "w", encoding="utf-8", newline="\n").write("\n".join(md))

sys.stdout.reconfigure(encoding="utf-8")
print(len(rows), "entries:", len(moves), "move candidates,", len(rows) - len(moves), "not moves")
covered = {(r["character"], int(a)) for r in rows for k in ("attack_anims", "throw_anims", "bullet_anims")
           for a in r[k].split()}
left = [(c, a) for (c, a), x in info.items() if x["category"] in DAMAGE and (c, a) not in covered
        and any(x[f"fight_ai_phase{p}"] == "yes" for p in D.PHASES)]
print("reachable damage animations in no entry:", left or "none")
played = [(c, a) for (c, a), x in info.items() if x["category"] in DAMAGE and (c, a) not in covered
          and any(plays[(c, a, p)] for p in D.PHASES)]
print("damage animations in the logs in no entry:", played or "none")
