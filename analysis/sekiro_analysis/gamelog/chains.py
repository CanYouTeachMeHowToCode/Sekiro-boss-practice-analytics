"""The catalog's AI chains, and the chain check of a run of animations (V3.1; moved here from
research/ground_truth/scripts/ai/chain_check.py, which keeps its report and calls this).

The tables are copies of the owner-approved research files (tables/, checked against research/ground_truth by the
backend's tests); bosses.Boss names each boss's (catalog, classes). Castle Genichiro's, the default:
    genichiro_catalog.csv                                      the approved chains (the chain column)
    genichiro_castle_tae_classes.csv, ..._tae_deferred.csv     the class of every TAE entry (reactions, movement...)

An animation is named by its ID as the game and the logs give it: a boss that plays a second animation set (Sword Saint
Isshin's phases 2-3 play a100) has IDs of 100,000,000 + n there, and a chain of that set is written "a100: ..." with the
numbers inside the set. The other bosses' IDs are below 1,000,000 and read as before.

Each chain is turned into, per phase, the animations it can start with, the ones it can end with, and every
"a can be followed by b" step; a phase condition in the chains (Boss.chain_phases; Genichiro's only one is 剩余忍杀数
≤ 1, true in phase 2 only) is resolved, so 3030 → 3067 is allowed in phase 2 and not in phase 1. The interrupt
triggers, the boss's deflects and the reactions it reports are Boss.interrupts, .parry and .reactions.

transitions() takes the animations of one fight, puts those that appear in some chain in order of their first frame,
and gives each, with the previous one, a verdict:
    链内衔接        "previous → this" is a step of some chain
    打断衔接        this is an Interrupt option and its trigger is visible (INTERRUPTS, read from the catalog's
                    trigger column); some triggers, such as the player using an item, are not on screen
    拼刀后选招       this starts a Kengeki option, and a clash is visible: he deflected (3100-3103) or an
                    84xx-87xx reaction played in between
    主动选招 / 弹刀 / 被打中后   this starts an Act, Parry / ShootReaction or Damaged option
    事件播放        an event script plays it (Owl's 3035), or the logic script on an event's command (his bird's 3030)
    回生后后跳       a back step (5201 / 5211) that starts within REVIVAL_SPAN of Wolf getting up from a death (`revivals`,
                    fights.REVIVALS): the common AI (common_func_NTC) steps back once while its target has SpEffect
                    110015, which Wolf's revival animations add at 0-0.1 s for 0.25 s. Every boss does it; in the local
                    logs 38 of 39 revivals were followed by it 0.01-0.05 s later (owner, 2026-12-13: Isshin's had no
                    explanation, the others' were taken for an Act or a Parry option)
    对不上          none of the above
A phase in Boss.carryover starts while the boss still runs the previous phase's AI: until his first animation from
another set, the animations listed there are looked up in the previous phase's chains (Isshin's a000 deflect 3100 at the
start of phase 2, before 3015 brings the spear and the a100 set; owner, 2026-12-13).
For a new option, the previous chain is "打完了" when the previous animation can end some chain, "被打断" when a
reaction (hit_reaction class) played in between or the new option is a Parry, ShootReaction or Damaged one, and
otherwise "中途停下" (an AI condition such as distance may have stopped it).
"""
import csv
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from . import bosses

TABLES = Path(__file__).resolve().parent / "tables"
REVIVAL_BACKSTEPS = {5201, 5211}        # the common AI's back steps (common_func_NTC), in any animation set
REVIVAL_SPAN = 0.35                     # SpEffect 110015 lasts from 0-0.1 s into Wolf's revival, then 0.25 s
FIELDS = ["recording", "time", "phase", "character", "prev", "anim", "gap_s", "between", "verdict", "chain", "detail",
          "entries"]


def parse(s):
    """Chain text → ("seq", items) | ("alt", [(cond, seq)]) | ("anim", id) | ("empty",). "5202/5203" and
    "3100 / 3101" are a choice of animations."""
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
                choice = [m.group()]
                i += len(m.group())
                while more := re.match(r" ?/ ?(\d+)", s[i:]):
                    choice.append(more.group(1))
                    i += len(more.group())
                items.append(("anim", choice[0]) if len(choice) == 1 else
                             ("alt", [("", ("anim", a)) for a in choice[:-1]] + [("否则", ("anim", choice[-1]))]))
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


def anim_id(name):
    """The animation's ID as a string from its TAE name: a000_003000 -> "3000", a100_003000 -> "100003000"."""
    return str(int(name[1:4]) * 1_000_000 + int(name[5:]))


def shift(node, offset):
    """A parsed chain with its animation IDs moved into an animation set (a100: offset 100,000,000)."""
    if node[0] == "anim":
        return ("anim", str(int(node[1]) + offset))
    if node[0] == "seq":
        return ("seq", [shift(x, offset) for x in node[1]])
    if node[0] == "alt":
        return ("alt", [(c, shift(x, offset)) for c, x in node[1]])
    return node


def parse_chain(s):
    """A catalog chain, "a100: " and all."""
    m = re.match(r"a(\d{3}): (.*)$", s)
    return shift(parse(m.group(2)), int(m.group(1)) * 1_000_000) if m else parse(s)


def decide(cond, phase, boss=bosses.GENICHIRO):
    """True / False when the condition is fixed in this phase of the boss's fight (Boss.chain_phases), None when it is
    not."""
    if cond == "否则":
        return True
    if cond in boss.chain_phases:
        return phase in boss.chain_phases[cond]
    return None


def walk(node, phase, boss=bosses.GENICHIRO):
    """(first animations, last animations, can be empty, steps) of a chain node in one phase."""
    kind = node[0]
    if kind == "anim":
        return {node[1]}, {node[1]}, False, set()
    if kind == "empty":
        return set(), set(), True, set()
    if kind == "alt":
        first, last, steps, empty, closed = set(), set(), set(), False, False
        for cond, sub in node[1]:
            d = decide(cond, phase, boss)
            if d is False:
                continue
            f, l, n, e = walk(sub, phase, boss)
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
        f, l, n, e = walk(item, phase, boss)
        steps |= e | {(x, y) for x in last for y in f}
        first |= f if empty else set()
        last = l | (last if n else set())
        empty = empty and n
    return first, last, empty, steps


class Chains:
    """A boss's chains (bosses.Boss.catalog) turned into steps, and the class of each TAE entry (Boss.classes):
    step     (character, phase, a, b) -> entries
    start    (character, phase, b) -> {(entry, option kind)}
    end      (character, phase, a) -> entries
    members  character -> every animation in some chain
    klass    (character, animation) -> class"""

    def __init__(self, boss):
        self.boss = boss
        self.catalog = list(csv.DictReader(open(TABLES / boss.catalog, encoding="utf-8")))
        self.step, self.start, self.end = defaultdict(set), defaultdict(set), defaultdict(set)
        self.members = defaultdict(set)
        for r in self.catalog:
            node = parse_chain(r["chain"])
            kinds = {re.sub(r"\d+$", "", o.split(":")[1]) for o in r["ai_options"].split("、")}
            for ph in r["phases"].split("、"):
                f, l, _, e = walk(node, ph, boss)
                for a, b in e:
                    self.step[(r["character"], ph, a, b)].add(r["entry"])
                for b in f:
                    self.start[(r["character"], ph, b)] |= {(r["entry"], k) for k in kinds}
                for a in l:
                    self.end[(r["character"], ph, a)].add(r["entry"])
                self.members[r["character"]] |= f | l | {x for st in e for x in st}
        self.klass = {}
        for f in boss.classes:
            for r in csv.DictReader(open(TABLES / f, encoding="utf-8")):
                self.klass[(r["character"], anim_id(r["anim"]))] = r["class"]


@lru_cache(maxsize=None)
def _chains(boss):
    return Chains(boss)


def chains_of(boss=bosses.GENICHIRO):
    """The chains of a boss, read once."""
    return _chains(boss)


# castle Genichiro's, under the names the research scripts import. Interrupt options: what makes each fire, from the
# catalog's trigger column (Boss.interrupts).
catalog = chains_of().catalog
STEP, START, END, MEMBERS, CLASS = (chains_of().step, chains_of().start, chains_of().end, chains_of().members,
                                    chains_of().klass)
INTERRUPTS = bosses.GENICHIRO.interrupts
PARRY = bosses.GENICHIRO.parry


def reaction_84_87(x):
    """An 84xx-87xx clash reaction, in any animation set."""
    return 8400 <= int(x) % 1_000_000 < 8800


def clash(a, between, boss=bosses.GENICHIRO):
    return a in boss.parry or any(reaction_84_87(x) for x in between)


def mmss(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def transitions(name, occ, seen_steps=None, reactions=None, confirmed=None, boss=bosses.GENICHIRO, revivals=()):
    """The chain verdict of every animation of one recording or fight (`occ`: rows with the columns of the overlay
    readings' occurrences.csv), in order. Adds the chain steps seen to `seen_steps` and the reactions of
    Boss.reactions (Genichiro's 8604 / 8704) to `reactions`. `confirmed`: (name, m:ss) -> what the owner confirmed
    happened, for off-screen interrupt triggers. `revivals`: when Wolf started getting up from a death, in the time of
    the rows (a game-state log has them; the dev-menu overlay does not)."""
    c = chains_of(boss)
    seen_steps = set() if seen_steps is None else seen_steps
    reactions = [] if reactions is None else reactions
    confirmed = confirmed or {}
    rows = []
    for o in occ:
        o["id"], o["ch"] = anim_id(o["anim"]), o["character"][:5]
        o["sf"], o["ef"] = int(o["start_frame"]), int(o["end_frame"])
        o["st"], o["et"] = float(o["start_time"]), float(o["end_time"])
    occ.sort(key=lambda o: (o["sf"], o["ef"]))
    for i, o in enumerate(occ):          # Genichiro's 8604 / 8704: the attack before and the attack after
        if o["id"] in boss.reactions:
            atk = [x for x in occ if x["id"].startswith("30") and len(x["id"]) == 4]
            before = [x for x in atk if x["sf"] < o["sf"]][-1:]
            after = [x for x in atk if x["sf"] > o["sf"]][:1]
            reactions.append((name, mmss(o["st"]), o["phase"], o["id"], before, after))
    switch = {}                          # (character, phase) -> the frame of its first animation from another set
    for o in occ:
        if int(o["id"]) >= 1_000_000:
            switch.setdefault((o["ch"], o["phase"]), o["sf"])
    prev = None
    for o in occ:
        ch, ph, b = o["ch"], o["phase"], o["id"]
        if b not in c.members.get(ch, ()):
            continue
        carry = boss.carryover.get(ph)          # the phase whose chains it is looked up in
        o["look"] = carry[0] if carry and b in carry[1] and o["sf"] < switch.get((ch, ph), float("inf")) else ph
        if prev is None or prev["phase"] != ph:
            rows.append({"recording": name, "time": mmss(o["st"]), "phase": ph, "character": ch, "prev": "",
                         "anim": b, "gap_s": "", "between": "", "verdict": "阶段开始", "chain": "",
                         "detail": f"第一次读到时已经播到 {o['t_first']} 秒" if float(o["t_first"]) > 0.3 else "",
                         "entries": " ".join(sorted({e for e, _ in c.start.get((ch, o["look"], b), ())}))})
            prev = o
            continue
        a = prev["id"]
        between = [x["id"] for x in occ if prev["sf"] < x["sf"] < o["sf"] and x["id"] not in c.members[ch]]
        reaction = [x for x in between if c.klass.get((ch, x)) == "hit_reaction"]
        starts = c.start.get((ch, o["look"], b), set())
        kinds = {k for _, k in starts}
        verdict, detail, entries, chain = "", "", set(), ""
        if c.step.get((ch, ph, a, b)):
            verdict, entries = "链内衔接", c.step[(ch, ph, a, b)]
            seen_steps.add((ch, ph, a, b))
        else:
            rule = boss.interrupts.get((ch, b)) if "Interrupt" in kinds else None
            backstep = int(b) % 1_000_000 in REVIVAL_BACKSTEPS
            revived = next((r for r in revivals if 0 <= o["st"] - r <= REVIVAL_SPAN), None) if backstep else None
            if revived is not None:
                verdict = "回生后后跳"
                detail = f"狼回生后 {o['st'] - revived:.2f} 秒(通用 AI:目标身上有特效 110015 时后跳一次)"
            elif rule and (a in rule[0] or set(between) & rule[1]):
                verdict = "打断衔接"
                detail = f"前面是 {a}" if a in rule[0] else "中间有 " + " ".join(sorted(set(between) & rule[1]))
            elif "Kengeki" in kinds and clash(a, between, boss):
                verdict, detail = "拼刀后选招", ("他弹刀 " + a) if a in boss.parry else "中间有 " + " ".join(x for x in between if reaction_84_87(x))
            elif "Act" in kinds:
                verdict = "主动选招"
            elif kinds & {"Event", "Logic.Main"}:
                verdict = "事件播放"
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
            if verdict != "对不上" and o["look"] != ph:
                detail = "; ".join(x for x in (f"换动画套之前,仍是第 {o['look']} 阶段的 AI", detail) if x)
            if verdict != "对不上":
                if c.end.get((ch, prev["look"], a)):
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
