"""The catalog's AI chains, and the chain check of a run of animations (V3.1; moved here from
research/ground_truth/scripts/ai/chain_check.py, which keeps its report and calls this).

The tables are copies of the owner-approved research files (tables/, checked against research/ground_truth by the
backend's tests):
    genichiro_catalog.csv                                      the approved chains (the chain column)
    genichiro_castle_tae_classes.csv, ..._tae_deferred.csv     the class of every TAE entry (reactions, movement...)

Each chain is turned into, per phase, the animations it can start with, the ones it can end with, and every
"a can be followed by b" step; the only phase condition in the chains (剩余忍杀数 ≤ 1, true in phase 2 only) is
resolved, so 3030 → 3067 is allowed in phase 2 and not in phase 1.

transitions() takes the animations of one fight, puts those that appear in some chain in order of their first frame,
and gives each, with the previous one, a verdict:
    链内衔接        "previous → this" is a step of some chain
    打断衔接        this is an Interrupt option and its trigger is visible (INTERRUPTS, read from the catalog's
                    trigger column); some triggers, such as the player using an item, are not on screen
    拼刀后选招       this starts a Kengeki option, and a clash is visible: he deflected (3100-3103) or an
                    84xx-87xx reaction played in between
    主动选招 / 弹刀 / 被打中后   this starts an Act, Parry / ShootReaction or Damaged option
    对不上          none of the above
For a new option, the previous chain is "打完了" when the previous animation can end some chain, "被打断" when a
reaction (hit_reaction class) played in between or the new option is a Parry, ShootReaction or Damaged one, and
otherwise "中途停下" (an AI condition such as distance may have stopped it).
"""
import csv
import re
from collections import defaultdict
from pathlib import Path

TABLES = Path(__file__).resolve().parent / "tables"
FIELDS = ["recording", "time", "phase", "character", "prev", "anim", "gap_s", "between", "verdict", "chain", "detail",
          "entries"]


def parse(s):
    """Chain text → ("seq", items) | ("alt", [(cond, seq)]) | ("anim", id) | ("empty",)."""
    i = 0

    def ws():
        nonlocal i
        while i < len(s) and s[i] == " ":
            i += 1

    def seq():
        nonlocal i
        items = []
        while True:
            ws()
            if s[i] == "[":
                items.append(alt())
            elif s[i] == "—":
                i += 1
                items.append(("empty",))
            else:
                m = re.match(r"\d+", s[i:])
                assert m, s[i:i + 30]
                items.append(("anim", m.group()))
                i += len(m.group())
            ws()
            if i < len(s) and s[i] == "→":
                i += 1
                continue
            return ("seq", items)

    def alt():
        nonlocal i
        i += 1
        branches = []
        while True:
            j = s.index(":", i)
            cond = s[i:j].strip()
            i = j + 1
            branches.append((cond, seq()))
            ws()
            if s[i] == "｜":
                i += 1
                continue
            assert s[i] == "]", s[i:i + 30]
            i += 1
            return ("alt", branches)

    node = seq()
    assert i == len(s), s[i:]
    return node


def decide(cond, phase):
    """True / False when the condition is fixed in this phase of the castle fight, None when it is not."""
    if cond == "否则":
        return True
    if cond == "剩余忍杀数 ≤ 1":
        return phase == "2"
    return None


def walk(node, phase):
    """(first animations, last animations, can be empty, steps) of a chain node in one phase."""
    kind = node[0]
    if kind == "anim":
        return {node[1]}, {node[1]}, False, set()
    if kind == "empty":
        return set(), set(), True, set()
    if kind == "alt":
        first, last, steps, empty, closed = set(), set(), set(), False, False
        for cond, sub in node[1]:
            d = decide(cond, phase)
            if d is False:
                continue
            f, l, n, e = walk(sub, phase)
            first |= f
            last |= l
            steps |= e
            empty |= n
            if d is True:
                closed = True
                break
        return first, last, empty or not closed, steps
    first, last, empty, steps = set(), set(), True, set()
    for item in node[1]:
        f, l, n, e = walk(item, phase)
        steps |= e | {(x, y) for x in last for y in f}
        first |= f if empty else set()
        last = l | (last if n else set())
        empty = empty and n
    return first, last, empty, steps


catalog = list(csv.DictReader(open(TABLES / "genichiro_catalog.csv", encoding="utf-8")))
STEP = defaultdict(set)    # (character, phase, a, b) -> entries
START = defaultdict(set)   # (character, phase, b) -> {(entry, option kind)}
END = defaultdict(set)     # (character, phase, a) -> entries
MEMBERS = defaultdict(set)
for r in catalog:
    node = parse(r["chain"])
    kinds = {re.sub(r"\d+$", "", o.split(":")[1]) for o in r["ai_options"].split("、")}
    for ph in r["phases"].split("、"):
        f, l, _, e = walk(node, ph)
        for a, b in e:
            STEP[(r["character"], ph, a, b)].add(r["entry"])
        for b in f:
            START[(r["character"], ph, b)] |= {(r["entry"], k) for k in kinds}
        for a in l:
            END[(r["character"], ph, a)].add(r["entry"])
        MEMBERS[r["character"]] |= f | l | {x for st in e for x in st}

CLASS = {}
for f in ("genichiro_castle_tae_classes.csv", "genichiro_castle_tae_deferred.csv"):
    for r in csv.DictReader(open(TABLES / f, encoding="utf-8")):
        CLASS[(r["character"], r["anim"][-6:].lstrip("0") or "0")] = r["class"]

# Interrupt options: what makes each fire, from the catalog's trigger column. (previous animations, reactions in
# between); a trigger that is not on screen is named in the third field.
INTERRUPTS = {
    ("c7100", "3092"): ({"3063", "3068"}, set(), ""),
    ("c7110", "3092"): ({"3063", "3068"}, set(), ""),
    ("c7100", "3017"): ({"3040", "3092"}, set(), ""),
    ("c7110", "3018"): ({"3040"}, set(), ""),
    ("c7110", "3008"): ({"3040"}, set(), "你使用道具"),
    ("c7110", "3009"): ({"3008"}, set(), ""),
    ("c7100", "3023"): ({"3044"}, set(), "你使用道具"),
    ("c7110", "3080"): (set(), {"8604", "8704"}, ""),
}
PARRY = {"3100", "3101", "3102", "3103"}


def clash(a, between):
    return a in PARRY or any(8400 <= int(x) < 8800 for x in between)


def mmss(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def transitions(name, occ, seen_steps=None, reactions=None, confirmed=None):
    """The chain verdict of every animation of one recording or fight (`occ`: rows with the columns of the overlay
    readings' occurrences.csv), in order. Adds the chain steps seen to `seen_steps` and the 8604 / 8704 reactions to
    `reactions`. `confirmed`: (name, m:ss) -> what the owner confirmed happened, for off-screen interrupt triggers."""
    seen_steps = set() if seen_steps is None else seen_steps
    reactions = [] if reactions is None else reactions
    confirmed = confirmed or {}
    rows = []
    for o in occ:
        o["id"], o["ch"] = o["anim"][-6:].lstrip("0") or "0", o["character"][:5]
        o["sf"], o["ef"] = int(o["start_frame"]), int(o["end_frame"])
        o["st"], o["et"] = float(o["start_time"]), float(o["end_time"])
    occ.sort(key=lambda o: (o["sf"], o["ef"]))
    for i, o in enumerate(occ):          # 8604 / 8704: the attack before and the attack after
        if o["id"] in ("8604", "8704"):
            atk = [x for x in occ if x["id"].startswith("30") and len(x["id"]) == 4]
            before = [x for x in atk if x["sf"] < o["sf"]][-1:]
            after = [x for x in atk if x["sf"] > o["sf"]][:1]
            reactions.append((name, mmss(o["st"]), o["phase"], o["id"], before, after))
    prev = None
    for o in occ:
        ch, ph, b = o["ch"], o["phase"], o["id"]
        if b not in MEMBERS.get(ch, ()):
            continue
        if prev is None or prev["phase"] != ph:
            rows.append({"recording": name, "time": mmss(o["st"]), "phase": ph, "character": ch, "prev": "",
                         "anim": b, "gap_s": "", "between": "", "verdict": "阶段开始", "chain": "",
                         "detail": f"第一次读到时已经播到 {o['t_first']} 秒" if float(o["t_first"]) > 0.3 else "",
                         "entries": " ".join(sorted({e for e, _ in START.get((ch, ph, b), ())}))})
            prev = o
            continue
        a = prev["id"]
        between = [x["id"] for x in occ if prev["sf"] < x["sf"] < o["sf"] and x["id"] not in MEMBERS[ch]]
        reaction = [x for x in between if CLASS.get((ch, x)) == "hit_reaction"]
        starts = START.get((ch, ph, b), set())
        kinds = {k for _, k in starts}
        verdict, detail, entries, chain = "", "", set(), ""
        if STEP.get((ch, ph, a, b)):
            verdict, entries = "链内衔接", STEP[(ch, ph, a, b)]
            seen_steps.add((ch, ph, a, b))
        else:
            rule = INTERRUPTS.get((ch, b)) if "Interrupt" in kinds else None
            if rule and (a in rule[0] or set(between) & rule[1]):
                verdict = "打断衔接"
                detail = f"前面是 {a}" if a in rule[0] else "中间有 " + " ".join(sorted(set(between) & rule[1]))
            elif "Kengeki" in kinds and clash(a, between):
                verdict, detail = "拼刀后选招", ("他弹刀 " + a) if a in PARRY else "中间有 " + " ".join(x for x in between if 8400 <= int(x) < 8800)
            elif "Act" in kinds:
                verdict = "主动选招"
            elif kinds & {"Parry", "ShootReaction"}:
                verdict = "弹刀"
            elif "Damaged" in kinds and reaction:
                verdict, detail = "被打中后", "中间有 " + " ".join(reaction)
            elif rule and rule[2]:
                verdict, detail = "打断衔接(触发看不到)", f"可能是{rule[2]};前面是 {a}"
            elif starts:
                verdict, detail = "对不上", "起手所属选项的触发在录像里看不到:" + "、".join(sorted(kinds))
            else:
                verdict, detail = "对不上", "不是任何链的起手,也不是上一个动画的后续"
            entries = {e for e, k in starts}
            if verdict != "对不上":
                if END.get((ch, ph, a)):
                    chain = "打完了"
                elif reaction or kinds & {"Parry", "ShootReaction", "Damaged"} and verdict in ("弹刀", "被打中后"):
                    chain = "被打断"
                else:
                    chain = "中途停下"
        if verdict == "打断衔接(触发看不到)" and (name, mmss(o["st"])) in confirmed:
            verdict, detail = "打断衔接(你确认)", confirmed[(name, mmss(o["st"]))]
        rows.append({"recording": name, "time": mmss(o["st"]), "phase": ph, "character": ch, "prev": a, "anim": b,
                     "gap_s": f"{o['st'] - prev['et']:+.2f}", "between": " ".join(between), "verdict": verdict,
                     "chain": chain, "detail": detail, "entries": " ".join(sorted(entries))})
        prev = o
    return rows
