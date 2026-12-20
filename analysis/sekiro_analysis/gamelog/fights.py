"""Failures and move occurrences of a boss fight from a game-state log (companion plan steps 2-3; moved here from
research/game_state/log_answers.py, which now writes its research outputs with this). analyze() is what the worker
calls. What differs between bosses (who the boss is, attempts, phases, the win, the tables, a boss's own rules) is in
bosses.py; castle Genichiro is the default and the only boss so far.

A log is what the companion app (and research/game_state/sekiro_state.py `fights`) records 60 times a second: one row
per character per frame, Wolf and every Genichiro placement found by entity ID, with the raw bytes of the animation
record (character module slot 2). The older `log` format of the feasibility test (the locked-on character only;
castle Genichiro told by his maximum HP on the owner's save) is read too. Only the boss's own characters are analysed
(Boss.characters); castle Genichiro: entities 1110800 (phases 1-2, c7100) and 1110801 (phase 3, c7110).

The rules are the overlay answers' (attribution.py), which the owner reviewed: the log takes the overlay's place. A
LogOverlay answers the same questions as the overlay reader: which animations the boss is playing at a frame and how
far into each (the record's ten newest entries), the play each belongs to, and the chain check of the plays
(chains.transitions()). attribution.answer() names the animation and the move, attribution.merge() merges the events
into failures.

The events come from Wolf's state in the log (the owner approved these rules, 2026-11-30):
  - damage: Wolf's HP went down. Not right after a resurrection: for RESURRECT_QUIET the HP reads 1 for a moment.
  - death: Wolf's HP reached 0; linked to the hit that took it there. Resurrected when his HP comes back while the boss
    is still loaded; otherwise the attempt ends.
  - posture break: Wolf starts one of BREAK_ANIMS, the animations only his posture-break states play (state names from
    his behavior graph, research/ground_truth/scripts/engine/beh_states.py). A break that knocks him away
    (BREAK_BLOW_ANIMS) shares its animation with the plain knock-back, so it counts only when his posture value also
    jumps back to its maximum (from BREAK_FROM or less) within BREAK_ANIM. HardDeflectStagger (NOT_A_BREAK) is no
    break: Wolf's perfect deflect emptied the boss's posture (responses.py). The move: an attack that can hit at the break frame, as for a hit; when there is none, the hit in the
    BREAK_AFTER_HIT before it that took Wolf's posture to BREAK_FROM or less (a break while knocked down plays when he
    gets up).
  - lightning reversal (the owner's rule of 2026-11-13; castle Genichiro, Boss.reversal): an HP loss is a reversal, not a failure, when Wolf starts one
    of CHARGE_ANIMS (caught in the air) within CHARGE_AFTER of it and then one of SEND_ANIMS (sent back) within
    SEND_WITHIN, unless it killed him. Check: the reversed lightning striking Genichiro (reversal_strikes()).
Phase (Boss.phases): a character's phase goes up by one each time its HP refills after a deathblow, and a later
character takes over once seen. Castle Genichiro: c7100 is phase 1 until his first deathblow (his HP refills from 1),
phase 2 after; c7110 is phase 3. A fight runs from a new instance of Boss.attempt (c7100; or the start of the log)
until no boss is seen for GONE.

Move occurrences (the whole-fight timeline, M5), by the rules the owner set on 2026-11-29: an occurrence is one play
of a product move under the version-2 rules. Plays are joined by the chain check (a chain step or a visible interrupt
continues a play); each animation takes the product move attribution.moves_of_hit() gives it; consecutive animations
of a play with the same move are one occurrence. An animation counts only once it reached a damage window (attack,
throw or projectile), to one frame: a play stopped before its first damage window is cut, not counted. An occurrence
hit Wolf when one of the fight's failures falls inside it with the same move.

Hits (V4 M8, responses.py): every damage window an occurrence reached, with what Wolf did (his response) and what came
of it, and each failure traced to its hits.

Measured (companion plan step 3, frozen at cbb688c, owner confirmed 2026-11-30): on 4 new fights all 28 failures found
with no false ones, the move right on every one after the owner's recheck, and 40 of 40 sampled occurrences right.
"""
import csv
import gzip
import struct
from collections import Counter, defaultdict
from dataclasses import dataclass

from . import attribution as fa
from . import bosses, chains

CASTLE = bosses.GENICHIRO.characters                # castle Genichiro's, under the names the research scripts import
OLD_HPMAX = bosses.GENICHIRO.old_hpmax              # the older log: the owner's save (2026-11-28)
RESURRECT_QUIET = 0.5
# Wolf's own items that cost him HP or posture (owner, 2026-12-17): the cost is no failure and no hit. Animation ->
# (earliest, latest) seconds after it began that the cost lands. ItemCandyAttackBuffSacrifice, Yashariku's Sugar and
# Spiritfall: they halve his HP and posture (the ones above half); its TAE consumes the item at 1.2-1.3 s, and in the
# 2026-12-17 log the cost came 1.28-1.32 s after the start, four times. ItemSuicide, Bite Down and Hidden Tooth: they
# take his life; its TAE's effect (SpEffect 113011) at 2.07-2.1 s, not seen in a log yet.
# A real blow can land in the same frame (plan item 30, 2026-12-19; the 12-18 test log at 1300.43: the sugar taken again
# while it was on, a blow of 288 HP that the frozen version took for its cost): the sugar costs only where Wolf's posture
# maximum falls in that frame (HALVES_MAXIMUM; every one of its 12 costs in the logs), and no drop is his own cost when a
# hit, death, grab or posture-break animation of his (a layer too) begins within BLOW_AFTER_S of it.
SELF_COST = {250900: (1.2, 1.4), 250400: (2.0, 2.3)}
HALVES_MAXIMUM = {250900}
BLOW_CLASSES, BLOW_AFTER_S = ("hit", "death", "grabbed", "posture_break"), 0.05
BREAK_FROM, BREAK_ANIM = 30, 0.1
# Wolf's posture-break animations: the states his behavior graph names *DamageBreak* or *DeflectBreak* / *GuardBreak*
# (c0000.behbnd), the first animation of each break only (the Land* / FallLoop parts follow it;
# StandDamageBreakDamage 191000 is a hit taken while already broken). No other state plays these.
BREAK_ANIMS = {
    190000: "StandDamageBreak_F", 190001: "StandDamageBreak_B",
    190010: "StandDamageBreakDown_FaceUp", 190011: "StandDamageBreakDown_FaceDown",
    190050: "AirDamageBreak", 190060: "CrouchDamageBreak_F", 190061: "CrouchDamageBreak_B",
    50190100: "StandDeflectBreak", 50190150: "AirDeflectGuardBreak",
    76405400: "StandSubGuardDeflectBreak", 76421400: "AirSubGuardDeflectBreak",
}
# Breaks that knock Wolf away share their animation with the plain knock-back of the same name without "Break"
# (StandDamageLargeBlowStart_F plays 100400 too), so these count only with the posture refill.
BREAK_BLOW_ANIMS = {
    100400: "StandDamageBreakLargeBlowStart_F", 100401: "StandDamageBreakLargeBlowStart_B",
    100500: "StandDamageBreakLargePound", 100600: "StandDamageBreakLargeUpperStart",
    100700: "StandDamageBreakExLargeBlowStart_F", 100701: "StandDamageBreakExLargeBlowStart_B",
    100800: "StandDamageBreakSmallBlow_F", 100801: "StandDamageBreakSmallBlow_B",
    100900: "StandDamageBreakSpecialLargeBlowStart_F", 100901: "StandDamageBreakSpecialLargeBlowStart_B",
    102400: "AirDamageBreakLargeBlowStart_F", 102401: "AirDamageBreakLargeBlowStart_B",
    102500: "AirDamageBreakLargePoundStart", 102600: "AirDamageBreakLargeUpperStart",
    102700: "AirDamageBreakExLargeBlowStart_F", 102701: "AirDamageBreakExLargeBlowStart_B",
    102800: "AirDamageBreakSpecialLargeBlowStart_F", 102801: "AirDamageBreakSpecialLargeBlowStart_B",
}
NOT_A_BREAK = {50190500: "HardDeflectStagger_F", 50190501: "HardDeflectStagger_L", 50190502: "HardDeflectStagger_R"}
# Wolf getting up from a death: the animations that give him SpEffect 110015 (their TAE, or the TAE they import: LandRevival
# after a death in the air plays GroundRevival's), after which the common AI steps back once (chains.transitions: 回生后后跳)
REVIVALS = {110030: "GroundRevival_F", 110031: "GroundRevival_B", 111030: "CrouchRevival_F", 111031: "CrouchRevival_B",
            112050: "LandRevival_F", 112051: "LandRevival_B", 113030: "SwimRevival_F", 114030: "DiveRevival_F"}
# Lightning: Wolf's states for it (behavior graph). Genichiro's lightning used the Weak pair in the 2026-11-30 log.
CHARGE_ANIMS = {102900: "AirDamageElectroChargeStart", 102930: "AirDamageElectroChargeWeakStart"}
SEND_ANIMS = {50308900: "AirElectroReceiveAttack", 50308910: "AirWeakElectroReceiveAttack"}
CHARGE_AFTER, SEND_WITHIN = 0.1, 2.0
REVERSAL_SHARE, REVERSAL_WINDOW, PLACEHOLDER_S = 0.10, (0.3, 3.0), 3.0   # the boss struck by the lightning sent back
SENT_WITHIN = 3.0       # the strike comes this long after Wolf sent the lightning back at most (0.22-1.42 s in the logs)
BREAK_AFTER_HIT = 1.0  # a hit can break the posture when its hit reaction ends (2026-11-28 log 132.07 -> 132.80 s)
GONE = 3.0             # the boss not seen for this long: the fight is over
REFILL = 500           # an HP rise of more than this is the refill after a deathblow
DAMAGE = ("attack", "throw", "bullet")
MIN_FRAMES = 60        # a stretch with the boss shorter than this is no fight


def entries(raw):
    """Module 2's ten entries, newest first: (animation ID, time into it before and after that frame's update)."""
    b = bytes.fromhex(raw)
    pos = struct.unpack_from("<i", b, 0xE8)[0]
    out = []
    for d in range(1, 11):
        a, tb, ta = struct.unpack_from("<iff", b, 0x20 + 0x14 * ((pos - d) % 10))
        if a != -1:
            out.append((a, tb, ta))
    return out


def lines(ents):
    """The animations in the entries with the latest time of each (an animation stays for a few frames after it ends)."""
    out = {}
    for a, _, t in ents:
        out.setdefault(a, t)
    return out


def open_log(path):
    """A log as text: plain CSV, or gzip-compressed (.gz, as the companion app uploads it)."""
    path = str(path)
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return open(path, encoding="utf-8")


class Frames(list):
    """The frames read_frames() gives, and `places`: per frame (Wolf's (x, y, z) or None, {model: (x, y, z)}), in the
    frames' order. Logs of the old format and frames made up in a test have none (an empty list)."""
    places = ()


def _place(r):
    return (float(r["x"]), float(r["y"]), float(r["z"])) if r.get("x") else None


def read_frames(path, boss=bosses.GENICHIRO):
    """[(t, wolf (hp, post, postmax, entries), {model: (chr, hp, entries)})], t in seconds from the start of the log;
    only the boss's characters. A Frames: their places too (M8: how far a shot flew, 2026-12-19)."""
    with open_log(path) as fh:
        rows = list(csv.DictReader(fh))
    frames, t0 = Frames(), float(rows[0]["t_perf"])
    if "who" in rows[0]:
        cur, key, places = None, None, []
        for r in rows:
            if r["t_perf"] != key:
                key = r["t_perf"]
                cur = [float(r["t_perf"]) - t0, None, {}]
                frames.append(cur)
                places.append([None, {}])
            if r["who"] == "wolf":
                places[-1][0] = _place(r)
                if r["hp"]:
                    cur[1] = (int(r["hp"]), int(r["post"]), int(r["postmax"]), entries(r["raw"]) if r["raw"] else [])
            elif int(r["entity"]) in boss.characters and r["raw"]:
                cur[2][boss.characters[int(r["entity"])]] = (r["chr"], int(r["hp"]), entries(r["raw"]))
                if _place(r):
                    places[-1][1][boss.characters[int(r["entity"])]] = _place(r)
        frames.places = places
    else:
        for r in rows:
            wolf = (int(r["wolf_hp"]), int(r["wolf_post"]), int(r["wolf_postmax"]),
                    entries(r["wolf_raw"]) if r["wolf_raw"] else []) if r["wolf_hp"] else None
            f = [float(r["t_perf"]) - t0, wolf, {}]
            model = boss.old_hpmax.get(int(r["boss_hpmax"])) if r["boss_hpmax"] else None
            if model and r["boss_raw"]:
                f[2][model] = (r["target_chr"], int(r["boss_hp"]), entries(r["boss_raw"]))
            frames.append(f)
    return frames


def split_fights(frames, boss=bosses.GENICHIRO):
    """Fights of a boss: from a new instance of Boss.attempt (castle Genichiro: a new c7100 character; or the start
    of the log) until the boss is gone."""
    fights, cur, last_seen, attempt = [], None, None, None
    for k, (t, wolf, present) in enumerate(frames):
        if present:
            now = present.get(boss.attempt, (None,))[0]
            if cur is None or cur["end"] is not None or (now and attempt and now != attempt):
                if cur is not None and cur["end"] is None:
                    cur["end"] = k
                cur = {"start": k, "end": None, "from_log_start": k == 0}
                fights.append(cur)
            attempt = now or attempt
            last_seen = t
        elif cur is not None and cur["end"] is None and t - last_seen > GONE:
            cur["end"] = k
    if cur is not None and cur["end"] is None:
        cur["end"] = len(frames)
    return fights


class LogOverlay(fa.Animations):
    """The overlay reader's questions, answered from a game-state log (see the module docstring)."""

    def __init__(self, name, frames, boss=bosses.GENICHIRO):
        self.name = name
        self.frames = frames
        self.boss = boss
        self.fps = (len(frames) - 1) / (frames[-1][0] - frames[0][0])
        self.active, self.chars, self.phase = [], [], []
        order = {ch: i for i, (ch, _, _) in enumerate(boss.phases)}
        refills, prev_hp, latest = defaultdict(int), {}, None
        for t, wolf, present in frames:
            here = [order[ch] for ch in present if ch in order]
            if here:
                latest = max(here + ([latest] if latest is not None else []))
            model = boss.phases[latest][0] if latest is not None and boss.phases[latest][0] in present else None
            for ch in present:
                if ch in order:
                    hp = present[ch][1]
                    if ch in prev_hp and hp > prev_hp[ch] + REFILL:
                        refills[ch] += 1
                    prev_hp[ch] = hp
            self.active.append(lines(present[model][2]) if model else {})
            self.chars.append(model or (self.chars[-1] if self.chars else boss.phases[0][0]))
            ch, first, last = boss.phases[latest if latest is not None else 0]
            self.phase.append(min(last, first + refills[ch]))
        self.plays = self._plays()
        self.occ = defaultdict(list)
        for p in self.plays:
            self.occ[p["id"]].append((p["sf"], p["ef"], p["st"]))
        self.revivals = [frames[k][0] for k, _ in wolf_starts(frames, 0, len(frames), REVIVALS)]
        self.chain_rows = chains.transitions(name, [self._occ_row(p) for p in self.plays], boss=boss,
                                             revivals=self.revivals)
        self.set_chain([dict(r) for r in self.chain_rows])
        self.partners = tuple(LogOverlay(f"{name}-{b.attempt}", frames, b) for b in boss.companions)

    def _plays(self):
        """Every play of an animation: it starts when the animation appears (or its time goes back) and lasts while
        its time keeps advancing."""
        plays, open_ = [], {}
        for k, cur in enumerate(self.active):
            t = self.frames[k][0]
            for a, at in cur.items():
                p = open_.get(a)
                if p and p["char"] == self.chars[k] and at >= p["last"] - 0.02:
                    if at > p["last"]:
                        p["ef"], p["et"], p["last"] = k, t, at
                    continue
                p = {"id": a, "char": self.chars[k], "phase": self.phase[k], "sf": k, "ef": k, "st": t - at, "et": t,
                     "t_first": at, "last": at}
                open_[a] = p
                plays.append(p)
            for a in [a for a in open_ if a not in cur]:
                del open_[a]
        plays.sort(key=lambda p: (p["sf"], p["ef"]))
        return plays

    @staticmethod
    def _occ_row(p):
        return {"anim": f"a{p['id'] // 1_000_000:03d}_{p['id'] % 1_000_000:06d}", "phase": str(p["phase"]),
                "character": f"{p['char']}_0000", "start_frame": str(p["sf"]), "end_frame": str(p["ef"]),
                "start_time": f"{p['st']:.3f}", "end_time": f"{p['et']:.3f}", "t_first": f"{p['t_first']:.2f}"}

    def lines(self, k):
        yield from self.active[k].items()


def started(prev, cur):
    """The animations a character started between two frames, from their animation records (entries(), each entry
    (animation, time before, time after)): the entries of `cur` with time before 0 that `prev` did not hold. Module 2 is
    a ring of the last ten updates, so an entry stays a few frames; the newest entry alone would miss a start that an
    additive layer (Wolf's AddBlendFace_*) covers, and count a play twice when the layer moves away. Compared as
    multisets, so a restart that repeats an entry still in the ring counts too. Sorted: several animations can start in
    one frame (an input layer with the jump kick it triggers), and their order is not in the record. Shared by the
    analysis and the research tools (research/game_state/wolf_animations.py)."""
    new = Counter(cur) - Counter(prev)
    return sorted(a for (a, tb, ta), n in new.items() if tb == 0.0 and ta > 0 for _ in range(n))


def wolf_starts(frames, start, end, anims):
    """[(frame index, animation)] for each start of one of `anims` by Wolf (started())."""
    out, prev = [], []
    for k in range(start, end):
        wolf = frames[k][1]
        cur = wolf[3] if wolf else []
        out += [(k, a) for a in started(prev, cur) if a in anims]
        prev = cur
    return sorted(out)


def own_costs(frames, start, end):
    """[(frame index, the item's animation)] at which Wolf's HP or posture fell to a cost of his own item (SELF_COST): in
    its window after the item's animation began, with no other animation of his begun since (a layer aside; a blow that
    lands then plays a hit reaction, and the cost of the sugar comes at one moment); the sugar's with his posture maximum
    falling then (HALVES_MAXIMUM); and none with a blow's animation beginning within BLOW_AFTER_S after it."""
    from . import responses             # it builds on this module
    out, prev, item, blows = [], None, None, []
    for k in range(start, end):
        t, wolf, _ = frames[k]
        if wolf is None:
            continue
        for a in started(prev[3] if prev else [], wolf[3]):
            if responses.wolf_class(a) in BLOW_CLASSES:
                blows.append(t)
            if a in SELF_COST:
                item = (t, a)
            elif not responses.is_layer(a):
                item = None
        if prev is not None and item and (wolf[0] < prev[0] or wolf[1] < prev[1]):
            lo, hi = SELF_COST[item[1]]
            if lo - 1 / 60 <= t - item[0] <= hi + 1 / 60 and (item[1] not in HALVES_MAXIMUM or wolf[2] < prev[2]):
                out.append((k, item[1]))
        prev = wolf
    return [(k, a) for k, a in out if not any(0 <= b - frames[k][0] <= BLOW_AFTER_S + 0.005 for b in blows)]


def refill_times(frames, start, end):
    """Times at which Wolf's posture value jumps from BREAK_FROM or less back to its maximum in one frame."""
    out, prev = [], None
    for k in range(start, end):
        wolf = frames[k][1]
        if wolf is None:
            continue
        if prev is not None and prev <= BREAK_FROM and wolf[1] == wolf[2]:
            out.append(frames[k][0])
        prev = wolf[1]
    return out


def break_starts(frames, start, end):
    """[(frame index, animation, refilled)] of Wolf's posture breaks: a BREAK_ANIMS start, or a BREAK_BLOW_ANIMS start
    with the posture refill within BREAK_ANIM. `refilled` says whether the refill came with it (a check: it did on
    every break in the logs)."""
    refills = refill_times(frames, start, end)
    out = []
    for k, a in wolf_starts(frames, start, end, BREAK_ANIMS.keys() | BREAK_BLOW_ANIMS.keys()):
        refilled = any(abs(x - frames[k][0]) <= BREAK_ANIM for x in refills)
        if a in BREAK_BLOW_ANIMS and not refilled:
            continue
        out.append((k, a, refilled))
    return out


def move_occurrences(ov, failures):
    """The fight's move occurrences and the plays cut before any damage window (see the module docstring), of every
    character that fights at the same time."""
    out, cut = own_occurrences(ov)
    for partner in ov.partners:
        more, cut_too = own_occurrences(partner)
        out, cut = sorted(out + more, key=lambda o: o["start"]), cut + cut_too
    for f in failures:
        t = float(f["time_s"])
        for o in out:
            if o["start"] - 0.2 <= t <= o["end"] + 0.5 and f["move"] in o["moves"]:
                o["failures"].append(f["key"])
                break
    return out, cut


def own_occurrences(ov):
    members = [p for p in ov.plays if str(p["id"]) in chains.chains_of(ov.boss).members.get(p["char"], ())]
    rows = ov.chain_rows
    assert len(members) == len(rows), (len(members), len(rows))
    out, cut, current, n, seg = [], [], None, 0, 0
    steps = []
    for r, p in zip(rows, members):
        assert int(r["anim"]) == p["id"]
        if r["verdict"] not in fa.CONTINUES:
            n += 1
        if r["verdict"] != "链内衔接":
            seg += 1
        steps.append({"p": p, "entries": set(r["entries"].split()), "play": n, "seg": seg,
                      "prev": int(r["prev"]) if r["prev"] else None})
    by_seg = defaultdict(list)
    for st in steps:
        by_seg[st["seg"]].append(st["entries"])
    for st in steps:
        p = st["p"]
        narrowed = set.intersection(*by_seg[st["seg"]]) & st["entries"] or st["entries"]
        wins = [w for w in fa.tables(ov.boss).windows.get((p["char"], p["id"]), ()) if w[0] in DAMAGE]
        reached = [w for w in wins if p["last"] + 1 / 60 >= w[2]]
        if not reached:
            if wins and (current is None or current["play"] != st["play"]):
                cut.append(p)
            continue
        moves, note = fa.moves_of_hit(p["char"], p["id"], sorted(narrowed), p["phase"], st["prev"], ov.boss)
        slugs = tuple(sorted(m["slug"] for m in moves))
        first = p["st"] + min(w[2] for w in reached)
        if current and current["play"] == st["play"] and current["moves"] == slugs:
            current["end"] = p["et"]
            current["anims"].append(p["id"])
            current["plays"].append(p)
            current["entries"] |= narrowed
            continue
        current = {"play": st["play"], "phase": p["phase"], "char": p["char"], "start": p["st"], "end": p["et"],
                   "first": first, "anims": [p["id"]], "entries": set(narrowed), "moves": slugs,
                   "apart": bool(note) and "版本 2" in note, "failures": [], "plays": [p], "source": ov}
        out.append(current)
    return out, cut


def sending():
    """Wolf's animations that send a lightning back, whatever the way (owner, 2026-12-16): the attacks of his while
    charged (ElectroReceiveAttack, in the air or landing) and every combat art (the Sakura Dance, 1103, sends it back
    with no charge animation of his)."""
    from . import responses             # it builds on this module
    return set(SEND_ANIMS) | {a for a, (state, cls, _) in responses.wolf_classes().items()
                              if cls == "combat_art" or "ElectroReceiveAttack" in state}


def reversal_strikes(frames, start, end, boss=bosses.GENICHIRO):
    """[(time, HP lost)] at which Boss.reversal (the boss whose lightning Wolf can send back) is struck by it (owner,
    2026-12-16): Wolf sent a lightning back, whatever the way (sending()), at most SENT_WITHIN before, and that boss
    character lost REVERSAL_SHARE or more of its full HP in one frame, to more than 1 HP. Its full HP is the most that
    instance had once PLACEHOLDER_S had passed since it appeared, and no strike counts before then: a spawning boss holds
    a placeholder HP for 1.1-1.6 s (castle Genichiro's phase 3: 23371 before 21087, 23310 before 16869, 4473 before 15815
    in the 2026-12-18 test log), which must not set the share (plan item 30; the frozen version took it in). A share, not
    an amount: the strike costs the same share of the boss's HP on any save (castle Genichiro 17.1% and 17.3% of his
    phase-3 HP on two saves, 3612 of 21087 and 2327 of 13419; Isshin 14.3%), Wolf's other blows 6.1% at most; Isshin's HP
    set at a phase change (34%) comes with no lightning sent. The strike came 0.22-0.25 s after a sending
    ElectroReceiveAttack began, 1.37-1.42 s after a Sakura Dance. None for a boss without the rule."""
    out, prev, seen, full = [], None, {}, {}
    if not boss.reversal:
        return out
    sent = [frames[k][0] for k, _ in wolf_starts(frames, start, end, sending())]
    for k in range(start, end):
        t, _, present = frames[k]
        b = present.get(boss.reversal)
        if b is None:
            continue
        since = t - seen.setdefault(b[0], t)
        if since > PLACEHOLDER_S:
            full[b[0]] = max(full.get(b[0], 0), b[1])
            if prev is not None and prev[0] == b[0] and prev[2] > PLACEHOLDER_S and \
                    prev[1] - b[1] >= REVERSAL_SHARE * full[b[0]] and b[1] > 1 and any(0 <= t - s <= SENT_WITHIN for s in sent):
                out.append((t, prev[1] - b[1]))
        prev = (b[0], b[1], since)
    return out


def reversal_times(frames, start, end, boss=bosses.GENICHIRO):
    """The times of reversal_strikes()."""
    return [t for t, _ in reversal_strikes(frames, start, end, boss)]


def wolf_events(frames, ov, start, end):
    """Damage, death and posture-break events of one fight, with attribution's fields (frame = index into the
    fight's frames)."""
    events, prev, quiet_until, reversals, own_hp = [], None, -1.0, [], []
    breaks = {k: (a, refilled) for k, a, refilled in break_starts(frames, start, end)}
    own = dict(own_costs(frames, start, end))
    lightning = wolf_starts(frames, start, end, CHARGE_ANIMS.keys() | SEND_ANIMS.keys())
    charged = [frames[k][0] for k, a in lightning if a in CHARGE_ANIMS]
    sent = [frames[k][0] for k, a in lightning if a in SEND_ANIMS]

    def reversed_at(t):
        return any(0 <= c - t <= CHARGE_AFTER and any(0 < s - c <= SEND_WITHIN for s in sent) for c in charged)
    for k in range(start, end):
        t, wolf, _ = frames[k]
        if wolf is None:
            continue
        hp, post = wolf[0], wolf[1]
        if k in breaks:
            i = k - start
            a, refilled = breaks[k]
            name = BREAK_ANIMS.get(a) or BREAK_BLOW_ANIMS[a]
            b = {"key": f"e{len(events):03d}", "type": "posture_break", "frame": i, "t": t, "time_s": f"{t:.2f}",
                 "phase": ov.phase[i], "break_anim": f"{a} {name}" + ("" if refilled else " (posture did not refill)")}
            b["ans"] = fa.answer(ov, b, b["phase"])
            if not b["ans"]["anims"]:
                hit = next((e for e in events[::-1] if e["type"] == "damage" and t - e["t"] <= BREAK_AFTER_HIT
                            and e["post_after"] <= BREAK_FROM), None)
                if hit is not None:
                    b["ans"] = dict(hit["ans"], hits=[h + f"（{hit['time_s']}s 这一击把架势打满）" for h in hit["ans"]["hits"]],
                                    flags=list(hit["ans"]["flags"]))
            events.append(b)
        if prev is not None:
            if prev == 0 and hp > 0:
                quiet_until = t + RESURRECT_QUIET
                for e in events[::-1]:
                    if e["type"] == "death":
                        e["note"] = "resurrected"
                        break
            elif hp < prev and t > quiet_until:
                i = k - start
                if hp > 0 and ov.boss.reversal and reversed_at(t):
                    reversals.append((t, prev, hp))
                    prev = hp
                    continue
                if k in own:                    # his own item's cost (SELF_COST): no failure
                    own_hp.append((t, prev, hp))
                    prev = hp
                    continue
                d = {"key": f"e{len(events):03d}", "type": "damage", "frame": i, "t": t, "time_s": f"{t:.2f}",
                     "phase": ov.phase[i], "hp_before": prev, "hp_after": hp, "post_after": post}
                d["ans"] = fa.answer(ov, d, d["phase"])
                events.append(d)
                if hp == 0:
                    events.append({"key": f"e{len(events):03d}", "type": "death", "frame": i, "t": t,
                                   "time_s": f"{t:.2f}", "phase": ov.phase[i], "linked": d["key"],
                                   "note": "not resurrected"})
        prev = hp
    ov.reversals = reversals
    ov.own_hp = own_hp                  # (t, HP before, HP after) his own items cost
    ov.own_costs = [(frames[k][0], a) for k, a in sorted(own.items())]
    ov.struck = reversal_times(frames, start, end, ov.boss)
    return events


# ---------------------------------------------------------------------------------------------- the worker's entry


@dataclass(frozen=True)
class Failure:
    time_s: float                                   # seconds into the fight
    type: str                                       # damage, posture_break or death
    phase: int
    sure: bool
    move: str | None                                # the move's slug when sure
    candidates: tuple[tuple[str, float], ...]       # (slug, score): every move the failure names, score 1
    events: tuple[tuple[str, float], ...]           # (type, seconds into the fight) of the events merged into it
    hits: tuple[int, ...] = ()                      # indexes into Fight.hits of the hits its events fall to (M8)
    # the events that fall to no hit: (type, seconds into the fight, why)
    unmatched: tuple[tuple[str, float, str], ...] = ()


@dataclass(frozen=True)
class Occurrence:
    start_s: float                                  # seconds into the fight
    end_s: float
    first_damage_s: float                           # when its first damage window began
    phase: int
    moves: tuple[str, ...]                          # one slug when sure; several when the chain leaves a choice
    animations: tuple[int, ...]
    hit: bool                                       # one of the fight's failures fell inside it with the same move


@dataclass(frozen=True)
class Hit:
    """One damage window an occurrence reached, with Wolf's response and its outcomes (M8, responses.py)."""
    time_s: float                                   # when its window opened (a shot: when it was fired), into the fight
    end_s: float                                    # when its window closed
    phase: int
    occurrence: int                                 # index into Fight.occurrences
    animation: int
    kind: str                                       # attack or bullet
    number: int                                     # its place among the hits of its animation, from 1
    response: str                                   # deflect, guard, mikiri, lightning, dodge, jump, prosthetic,
                                                    # combat_art, attack, guard_up, none, unclear
    tool: int | None                                # the prosthetic tool or the combat art (its ID range: 704 =
                                                    # shuriken; 1103, a combat art) when one of those
    outcomes: tuple[str, ...]                       # damage, posture_break, death, both_recoil; or contact; or no_contact
    contact_s: float | None                         # when it met Wolf, into the fight
    wolf: tuple[tuple[int, float], ...]             # the Wolf animations it was read from: (animation, seconds after time_s)
    events: tuple[tuple[str, float], ...]           # Wolf's events that fall to it: (type, seconds into the fight)
    failure: int | None                             # index into Fight.failures
    # Wolf's guard behind it (responses.press_before): the guard-raise animation of his latest press (50203000 the first,
    # 50203005-50203007 pressed again soon after, 299060 pressed within 0.3 s of a deflect or a guard), seconds from that
    # press to the contact (or the window's opening), and whether a perfect-deflect window it opened was open then (the
    # guard raised from a 299060 opens a second one); None when he was not guarding
    press: int | None = None
    press_s: float | None = None
    press_window: bool | None = None
    # a deflect pressed in the frame of the hit (responses.pressed_in_frame): how it was settled (responses.REPRESS_BASIS:
    # posture, hp, unsettled, other); None for every other hit. Kept whether or not it was made a guard (plan item 30)
    repress: str | None = None
    # repress: a deflect's animation, a guard's cost (responses.repressed); died: his death hid his deflect or guard; art: a
    # lightning sent back by a combat art (the Sakura Dance); broke: his deflect emptied the boss's posture; unknown: an animation of his the class table does not know
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Fight:
    start_s: float                                  # seconds from the start of the log
    duration_s: float
    from_log_start: bool                            # the boss was already there when the log began
    won: bool                                       # Boss.winner's HP reached 0 in the last phase (its last deathblow is used up)
    phase_reached: int
    failures: tuple[Failure, ...]
    occurrences: tuple[Occurrence, ...]
    cut_plays: int                                  # plays stopped before their first damage window (not counted)
    chain_mismatches: int                           # 对不上 in the chain check: a sign something was misread
    reversals: int                                  # lightning reversals that cost HP (not failures)
    # every time Wolf's HP went down, as the HP bar shows it (hits, the HP lightning reversals cost and his own items'):
    # (seconds into the fight, HP before, HP after); align.py matches a recording of the fight against them
    hp_drops: tuple[tuple[float, int, int], ...] = ()
    hits: tuple[Hit, ...] = ()                      # every hit of the occurrences, in time order (M8)
    # Wolf's verdicts (deflect, guard, Mikiri, lightning catch) that fell to no hit: (seconds into the fight, animation,
    # class); a sign of a hit the occurrences missed
    unmatched_responses: tuple[tuple[float, int, str], ...] = ()
    # the HP or posture Wolf's own items cost him (SELF_COST; owner, 2026-12-17): (seconds into the fight, the item's
    # animation); no failure and no hit
    own_costs: tuple[tuple[float, int], ...] = ()


def is_won(frames, ov):
    """Whether the fight was won: Boss.winner's HP reached 0 in the last phase, when no deathblow is left (owner,
    2026-12-03). For a boss whose last deathblow may leave him at 1 HP (Boss.win_at_one: the Way of Tomoe in the final
    fight), also when his HP fell to 1 in the last phase and never rose above 1 again, with Wolf alive when the log ends
    (owner, 2026-12-09: won once the red deathblow marker is gone)."""
    last = ov.boss.phases[-1][2]
    hp = [(b[ov.boss.winner][1], ph) for (_, _, b), ph in zip(frames, ov.phase) if ov.boss.winner in b]
    if any(h == 0 and ph == last for h, ph in hp):
        return True
    if not ov.boss.win_at_one:
        return False
    k = next((i for i, (h, ph) in enumerate(hp) if h <= 1 and ph == last), None)
    wolf = [w[0] for _, w, _ in frames if w is not None]
    return k is not None and all(h <= 1 for h, _ in hp[k:]) and bool(wolf) and wolf[-1] > 0


def analyze(path, boss="genichiro-ashina"):
    """The fights of a boss (its product slug, bosses.BOSSES, or a Boss) in a log, in order."""
    from . import responses             # it builds on this module
    boss = bosses.get(boss) if isinstance(boss, str) else boss
    frames = read_frames(path, boss)
    read = []
    for n, f in enumerate(split_fights(frames, boss), 1):
        sub = frames[f["start"]:f["end"]]
        if len(sub) < MIN_FRAMES or not any(b for _, _, b in sub):
            continue
        ov = LogOverlay(f"fight-{n}", sub, boss)
        events = wolf_events(frames, ov, f["start"], f["end"])
        rows = fa.merge(events, boss)
        occs, cut = move_occurrences(ov, rows)
        read.append((f, sub, ov, events, rows, occs, cut,
                     responses.read_hits(frames, ov, f["start"], f["end"], occs, events, rows)))
    responses.settle([found for *_, (found, _, _) in read])     # what Wolf's posture says, on each fight's own scale
    out = []
    for f, sub, ov, events, rows, occs, cut, (found, links, stray) in read:
        t0 = sub[0][0]
        by_key = {e["key"]: e for e in events}
        failures = []
        for i, r in enumerate(rows):
            sure = fa.is_sure(r)
            failures.append(Failure(
                time_s=round(float(r["time_s"]) - t0, 3), type=r["type"], phase=int(r["phase"]), sure=sure,
                move=r["move"] if sure else None, candidates=tuple((m, 1.0) for m in r["move"].split()),
                events=tuple((by_key[k]["type"], round(by_key[k]["t"] - t0, 3)) for k in r["events"].split()),
                hits=tuple(links[i][0]), unmatched=tuple((ty, round(t - t0, 3), why) for ty, t, why in links[i][1])))
        hits = tuple(Hit(
            time_s=round(h["t0"] - t0, 3), end_s=round(h["t1"] - t0, 3), phase=h["phase"], occurrence=h["occ"],
            animation=h["anim"], kind=h["kind"], number=h["number"], response=h["response"], tool=h["tool"],
            outcomes=h["outcomes"],
            contact_s=round(h["contact_s"] - t0, 3) if h["contact_s"] is not None else None,
            wolf=tuple(sorted({(c["anim"], round(c["t"] - h["t0"], 3)) for c in h["contacts"] if c.get("anim")}
                              | ({(h["state"][0], round(h["state"][1] - h["t0"], 3))} if h["state"] else set())
                              | {(a, round(t - h["t0"], 3)) for a, t in h.get("unknown", ())},
                              key=lambda x: (x[1], x[0]))),
            events=tuple((e["type"], round(e["t"] - t0, 3)) for e in sorted(h["events"], key=lambda e: e["t"])),
            failure=h.get("failure"),
            press=h["press"][0] if h["press"] else None,
            press_s=round(h["press"][1], 3) if h["press"] else None,
            press_window=h["press"][2] if h["press"] else None,
            repress=h.get("repress"),
            flags=tuple(h["flags"])) for h in found)
        occurrences = tuple(Occurrence(
            start_s=round(o["start"] - t0, 3), end_s=round(o["end"] - t0, 3), first_damage_s=round(o["first"] - t0, 3),
            phase=o["phase"], moves=tuple(o["moves"]), animations=tuple(o["anims"]), hit=bool(o["failures"]))
            for o in occs)
        out.append(Fight(
            start_s=round(t0, 3), duration_s=round(sub[-1][0] - t0, 3), from_log_start=f["from_log_start"],
            won=is_won(sub, ov),
            phase_reached=max(ov.phase),
            failures=tuple(failures), occurrences=occurrences, cut_plays=len(cut),
            chain_mismatches=sum(r["verdict"] == "对不上" for r in ov.chain_rows), reversals=len(ov.reversals),
            hp_drops=tuple(sorted([(round(e["t"] - t0, 3), e["hp_before"], e["hp_after"])
                                   for e in events if e["type"] == "damage"]
                                  + [(round(t - t0, 3), a, b) for t, a, b in ov.reversals + ov.own_hp])),
            hits=hits, unmatched_responses=tuple((round(t - t0, 3), a, k) for t, a, k in stray),
            own_costs=tuple((round(t - t0, 3), a) for t, a in ov.own_costs)))
    return out
