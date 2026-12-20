"""Which move a hit on Wolf came from, and the owner's merge rules (moved here from
research/failure_attribution/scripts/failure_answers.py, whose dev-menu overlay reader now builds on this).
Each boss's tables and its own rules are named in bosses.py; the tables and examples below are castle Genichiro's,
the default.

Given, for every frame, the animations Genichiro is playing and how far into each (an Animations source: the overlay
reader of the dev-menu recordings, or fights.LogOverlay for a game-state log), for every damage or posture-break event:
  1. Which animation hit Wolf. At the frame the HP starts to drop, and up to HIT_LOOKBACK before it, an animation is a
     candidate when its time is inside one of its attack windows (tables/genichiro_attack_windows.csv), give or take
     WINDOW_SLACK. Arrows and lightning hit after they are fired, so when no attack window fits, an animation that fired
     a projectile in the BULLET_FLIGHT before the drop is a candidate. Several candidates, or none, are flagged.
  2. Which catalog entry: the chain check (chains.transitions) gives, for every play of an animation, the entries whose
     AI chain explains it.
  3. Which product move: the moveset (tables/genichiro_product_moveset.csv) lists each move's catalog entries and
     phases; P12-20 belongs to two moves, one per phase, so the phase picks. P3-30 (3080) belongs to two moves of
     phase 3, so the animation before it picks (BY_PREVIOUS).
  4. Version 2 (the owner approved the action -> move table on 2026-11-11, tables/genichiro_v2_actions.csv): a hit by
     an animation the table counts apart takes the table's move instead, whatever chain it came in: a plain arrow
     before or after another move is arrow-shot (普通射箭攻击), a Mikiri thrust inside another move (3025, 3080) is
     perilous-thrust (危·突刺).

A boss with an action table (Boss.actions; Owl (Father), owner 2026-12-02) skips 2-4: the move is the one the table gives the
animation that hit, whatever its chain, except where the owner set a rule by context: by the animation before it
(Boss.by_previous) or by the chain entry the chain check leaves it in (Boss.by_entry; the Way of Tomoe Genichiro's 3003
in Act41, 2026-12-07). The chain check still tells which animations are one play. Characters that fight at
the same time (Boss.companions; Owl's bird) are read as partners of the first one, and any of them can have hit.

Failures, merged by the owner's rules (research/failure_attribution/plan.md, 2026-10-16):
  - hits from one play of a move are one failure: the same chain (a chain step or a visible interrupt continues it,
    any other option starts a new one) and the same product move;
  - a death joins the failure of the hit that killed;
  - a posture break joins the hit that broke it (within BREAK_WITH) and every hit taken while Wolf is still staggered
    (PUNISH_WINDOW after it); the failure is attributed to the move that broke the posture. A move of
    Boss.own_after_break (Owl's stomp, owner 2026-12-03) is a failure of its own there.
The failure's type is the most serious of its events: death, then posture break, then damage.

A failure is sure (the plan's 有把握: only one move could have hit) when it names exactly one product move and has no
flag other than 多个候选动画 (several candidate animations of that one move); fixed before the step 3 measurement of the
companion plan looked at any test result (2026-11-30).
"""
import csv
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from . import bosses

TABLES = Path(__file__).resolve().parent / "tables"
HIT_LOOKBACK, WINDOW_SLACK, BULLET_FLIGHT = 0.1, 0.1, 1.5
BREAK_WITH, PUNISH_WINDOW = 0.3, 2.0
CONTINUES = {"链内衔接", "打断衔接", "打断衔接(你确认)"}
# an animation in two product moves of the same phase, settled by the animation before it (bosses.Boss.by_previous)
BY_PREVIOUS = bosses.GENICHIRO.by_previous
SEVERITY = {"death": 3, "posture_break": 2, "damage": 1}
FIELDS = ["key", "time_s", "type", "types", "phase", "events", "hits", "anims", "chain", "entries", "move", "move_zh",
          "move_en", "flags"]
SURE_FLAGS = {"多个候选动画"}


def read(path):
    return list(csv.DictReader(open(path, encoding="utf-8")))


def mmss_to_s(s):
    m, sec = s.split(":")
    return int(m) * 60 + float(sec)


class Tables:
    """A boss's attribution tables (bosses.Boss names the files):
    windows  (character, anim) -> [(kind, hit, start, end)]
    moves    the product moves: slug, zh, en, phases, catalog entries
    v2_move  version 2: (character, animation) -> the move the approved table counts it as, for the animations it
             counts apart
    action   (character, animation) -> the move of the action table, for a boss that has one (then `moves` is the table's)"""

    def __init__(self, boss):
        self.boss = boss
        self.windows = defaultdict(list)
        for r in read(TABLES / boss.windows):
            self.windows[(r["character"], int(r["anim"]))].append(
                (r["kind"], r["hit"], float(r["start_s"]), float(r["end_s"])))
        self.action, listed = {}, {}
        for r in read(TABLES / boss.actions) if boss.actions else ():
            self.action[(r["character"], int(r["anim"]))] = r["move_slug"]
            m = listed.setdefault(r["move_slug"], {"slug": r["move_slug"], "zh": r["move_zh"], "en": r["move_en"],
                                                   "phases": set(), "entries": set()})
            m["phases"] |= set(r["phases"].split("、"))
        self.moves = list(listed.values()) if boss.actions else [{"slug": r["slug"], "zh": r["name_zh"], "en": r["name_en"],
                       "phases": set(r["phases"].split("、")), "entries": set(r["catalog_entries"].split())}
                      for r in read(TABLES / boss.moveset)]
        self.v2_move = {(r["character"], int(r["anim"])): boss.v2_apart[r["proposed_move"]]
                        for r in (read(TABLES / boss.v2_actions) if boss.v2_actions else ())
                        if r["changed"] == "是" and r["proposed_move"] in boss.v2_apart}


@lru_cache(maxsize=None)
def _tables(boss):
    return Tables(boss)


def tables(boss=bosses.GENICHIRO):
    """The tables of a boss, read once."""
    return _tables(boss)


# castle Genichiro's, under the names the research scripts import
WINDOWS = tables().windows
MOVES = tables().moves
V2_APART = bosses.GENICHIRO.v2_apart
V2_MOVE = tables().v2_move


class Animations:
    """What a source of animation readings provides: `frames` (one per reading), `fps`, `chars` (the character of each
    frame), `occ` (animation -> [(start frame, end frame, start time)]), lines(k) (each animation playing at frame k
    and its time into it), and set_chain() called with the chain check's rows. `boss` picks the tables (castle
    Genichiro unless a source sets another)."""

    boss = bosses.GENICHIRO
    partners = ()               # the sources of the characters that fight at the same time (Boss.companions)

    def set_chain(self, rows):
        """The chain check's rows of this recording (chain_check.csv, or chains.transitions() of a game-state log):
        chain and segment numbers, and the catalog entries of each play narrowed by the steps around it."""
        rows.sort(key=lambda r: mmss_to_s(r["time"]))
        self.chain, n, seg = [], 0, 0
        for r in rows:
            if r["verdict"] not in CONTINUES:
                n += 1
            if r["verdict"] != "链内衔接":
                seg += 1
            prev = int(r["prev"]) if r["prev"] else None
            self.chain.append((int(r["anim"]), mmss_to_s(r["time"]), set(r["entries"].split()), n, seg, prev))
        # an animation shared by several entries (the arrow 3018 opens both tides) is settled by the steps around it:
        # the entry must explain every step of the same chain
        steps = defaultdict(list)
        for c in self.chain:
            steps[c[4]].append(c[2])
        self.narrowed = {}
        for i, c in enumerate(self.chain):
            both = set.intersection(*steps[c[4]]) & c[2]
            self.narrowed[i] = both or c[2]

    def lines(self, k):
        raise NotImplementedError

    def occurrence(self, anim, k):
        return next(((s, e, t) for s, e, t in self.occ[anim] if s <= k <= e), None)

    def chain_of(self, anim, start_time):
        """Catalog entries, chain number and previous animation of the play of `anim` that started at start_time."""
        i = min((i for i, c in enumerate(self.chain) if c[0] == anim), key=lambda i: abs(self.chain[i][1] - start_time),
                default=None)
        if i is None or abs(self.chain[i][1] - start_time) > 0.15:
            return [], None, None
        return sorted(self.narrowed[i]), self.chain[i][3], self.chain[i][5]

    def play(self, n):
        """The animations of play number n, in order ("3018 → 3043")."""
        return " → ".join(str(c[0]) for c in self.chain if c[3] == n)

    def candidates(self, f):
        """Animations whose attack window (or a projectile fired just before) fits the hit at frame f."""
        return self.striking(f) or self.shooting(f)

    def striking(self, f):
        found = {}
        windows = tables(self.boss).windows
        for k in range(max(0, f - round(HIT_LOOKBACK * self.fps)), min(f, len(self.frames) - 1) + 1):
            for anim, at in self.lines(k):
                for kind, hit, s, e in windows.get((self.chars[k], anim), ()):
                    # a throw's damage (Throw Atk in the follow-up the game plays after the catch, version 5) hits
                    # like an attack window
                    if kind in ("attack", "throw") and s - WINDOW_SLACK <= at <= e + WINDOW_SLACK:
                        occ = self.occurrence(anim, k)
                        found.setdefault((anim, occ), {"anim": anim, "occ": occ, "how": f"第 {hit} 击", "at": at,
                                                       "char": self.chars[k]})
        return list(found.values())

    def shooting(self, f):
        found = {}
        windows = tables(self.boss).windows
        for k in range(max(1, f - round(BULLET_FLIGHT * self.fps)), min(f, len(self.frames) - 1) + 1):
            before = dict(self.lines(k - 1))
            for anim, at in self.lines(k):
                for kind, hit, s, e in windows.get((self.chars[k], anim), ()):
                    if kind == "bullet" and at >= s and before.get(anim, -1.0) < s:
                        occ = self.occurrence(anim, k)
                        found.setdefault((anim, occ), {"anim": anim, "occ": occ, "at": at, "char": self.chars[k],
                                                       "how": f"飞行物（{(f - k) / self.fps:.2f} 秒前射出）"})
        return list(found.values())


def moves_for(entries, phase, boss=bosses.GENICHIRO):
    return [m for m in tables(boss).moves if m["entries"] & set(entries) and str(phase) in m["phases"]]


def moves_of_hit(char, anim, entries, phase, prev, boss=bosses.GENICHIRO):
    """The product moves a hit by `anim` counts for, and a note on how they were picked: the moves of its chain's
    catalog entries in this phase, narrowed by the animation before it (Boss.by_previous), or the move the version-2
    table counts the animation as (Tables.v2_move)."""
    t = tables(boss)
    if t.action:
        slug, how = t.action.get((char, anim)), ""
        pick = boss.by_previous.get(anim, {}).get(prev)
        if pick:
            slug, how = pick, f"（前面是 {prev}）"
        else:
            for entry, s in boss.by_entry.get(anim, {}).items():
                if entries and set(entries) <= {entry}:
                    slug, how = s, f"（在 {entry} 里）"
        return [m for m in t.moves if m["slug"] == slug], how
    apart = t.v2_move.get((char, anim))
    if apart:
        return [m for m in t.moves if m["slug"] == apart], "（版本 2 单独算）"
    moves = moves_for(entries, phase, boss)
    pick = boss.by_previous.get(anim, {}).get(prev)
    if len(moves) > 1 and pick in {m["slug"] for m in moves}:
        return [m for m in moves if m["slug"] == pick], f"（前面是 {prev}）"
    return moves, ""


def answer(ov, e, phase):
    """The hit of one event: candidate animations, their entries, product moves and chain numbers."""
    f, sources = int(e["frame"]), (ov, *ov.partners)
    cands = [(s, c) for s in sources for c in s.striking(f)] or [(s, c) for s in sources for c in s.shooting(f)]
    out = {"hits": [], "anims": [], "entries": set(), "moves": {}, "chains": set(), "plays": [], "flags": []}
    for source, c in cands:
        entries, chain, prev = source.chain_of(c["anim"], c["occ"][2]) if c["occ"] else ([], None, None)
        out["hits"].append(f"{c['anim']} {c['how']} @{c['at']:.2f}s")
        out["anims"].append(str(c["anim"]))
        out["entries"] |= set(entries)
        out["chains"].add(chain if source is ov or chain is None else (c["char"], chain))
        if chain is not None:
            out["plays"].append(source.play(chain))
        moves, how = moves_of_hit(c["char"], c["anim"], entries, phase, prev, source.boss)
        out["hits"][-1] += how
        for m in moves:
            out["moves"][m["slug"]] = m
        if not entries and not tables(ov.boss).action:
            out["flags"].append(f"{c['anim']} 在链核对里找不到")
    if not cands:
        out["flags"].append("没有候选动画")
    elif len(cands) > 1:
        out["flags"].append("多个候选动画")
    if len(out["moves"]) > 1:
        out["flags"].append("多个产品招式")
    return out


def merge(events, boss=bosses.GENICHIRO):
    """The failures of a recording from its events (each with t, time_s, key, type, phase, and ans from answer() for a
    damage or posture break; a death with the key of the hit it is linked to), by the owner's merge rules: one row
    per failure (FIELDS), in time order."""
    groups, run, stagger = [], None, None
    for e in (e for e in events if e["type"] in ("damage", "posture_break")):
        own = bool(e["ans"]["moves"]) and set(e["ans"]["moves"]) <= boss.own_after_break
        if stagger and e["t"] <= stagger["until"] and not own:
            stagger["group"]["events"].append(e)
            continue
        last = run["events"][-1] if run else None
        same_play = last and e["ans"]["moves"] and set(last["ans"]["moves"]) == set(e["ans"]["moves"]) and \
            (last["ans"]["chains"] & e["ans"]["chains"]) - {None}
        broke = last and e["type"] == "posture_break" and e["t"] - last["t"] <= BREAK_WITH
        if same_play or broke:
            run["events"].append(e)
        else:
            run = {"events": [e], "lead": e}
            groups.append(run)
        if e["type"] == "posture_break":
            run["lead"] = e
            stagger = {"group": run, "until": e["t"] + PUNISH_WINDOW}
    by_key = {x["key"]: g for g in groups for x in g["events"]}
    for death in (e for e in events if e["type"] == "death"):
        g = by_key.get(death["linked"])
        if g is None:
            g = {"events": [], "lead": death}
            groups.append(g)
        g["events"].append(death)

    rows = []
    for g in sorted(groups, key=lambda g: min(x["t"] for x in g["events"])):
        evs = sorted(g["events"], key=lambda x: (x["t"], -SEVERITY[x["type"]]))
        lead = g["lead"]
        ans = lead.get("ans") or {"hits": [], "anims": [], "entries": set(), "moves": {}, "plays": [],
                                  "flags": ["没有被打中的事件"]}
        hits, flags = [], list(ans["flags"])
        for x in evs:
            if "ans" not in x:
                continue
            punish = lead["type"] == "posture_break" and x["t"] > lead["t"] + BREAK_WITH
            role = "打崩" if x["type"] == "posture_break" else ("追击" if punish else "扣血")
            text = "、".join(x["ans"]["hits"]) or "—"
            if x is not lead and set(x["ans"]["moves"]) != set(ans["moves"]):
                other = "、".join(m["zh"] for m in x["ans"]["moves"].values()) or "?"
                text += f"（{other}）"
                if not punish:
                    flags.append(f"{x['key']} 的招式不同")
            hits.append(f"{role} {x['time_s']}s: {text}")
        phases = {x["phase"] for x in evs}
        if len(phases) > 1:
            flags.append("跨阶段")
        moves = list(ans["moves"].values())
        rows.append({
            "key": evs[0]["key"], "time_s": evs[0]["time_s"],
            "type": max((x["type"] for x in evs), key=SEVERITY.get),
            "types": " ".join(x["type"] for x in evs), "phase": evs[0]["phase"],
            "events": " ".join(x["key"] for x in evs), "hits": " ｜ ".join(hits),
            "anims": " ".join(dict.fromkeys(ans["anims"])), "chain": " ｜ ".join(dict.fromkeys(ans["plays"])),
            "entries": " ".join(sorted(ans["entries"])),
            "move": " ".join(m["slug"] for m in moves), "move_zh": "、".join(m["zh"] for m in moves),
            "move_en": "; ".join(m["en"] for m in moves), "flags": "；".join(dict.fromkeys(flags))})
    return rows


def is_sure(row):
    """Whether a merged failure row is sure of its move (see the module docstring)."""
    flags = [x for x in row["flags"].split("；") if x] if row["flags"] else []
    return len(row["move"].split()) == 1 and set(flags) <= SURE_FLAGS
