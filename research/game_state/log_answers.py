"""Failures and the moves behind them, from a game-state log (companion plan step 2, 2026-11-30).

Usage: python -I log_answers.py <log.csv> [<out dir>]       (default out dir: work/<log name>/)

Reads a log of sekiro_state.py: `fights` (one row per character per frame, Genichiro found by entity ID) or the older
`log` (the locked-on character only; there castle Genichiro is told by his maximum HP on the owner's save, 13183 in
phases 1-2 and 21087 in phase 3, since that log has no entity ID). Castle Genichiro only: entities 1110800 (phases
1-2, c7100) and 1110801 (phase 3, c7110). Writes, per fight, <out>/fight-<n>/plays.csv (every animation play),
chain.csv (the chain check of those plays) and failures.csv (the columns of failure_answers.csv), and prints a summary.

The rules are the overlay answers' (research/failure_attribution/scripts/failure_answers.py), which the owner reviewed:
the log takes the overlay's place. A LogOverlay answers the same questions as the overlay reader: which animations the
boss is playing at a frame and how far into each (module 2's ten newest entries), the play each belongs to, and the
chain check of the plays (chain_check.transitions()). failure_answers.answer() then names the animation and the move,
and failure_answers.merge() merges the events into failures.

The events come from Wolf's HP in the log instead of the HUD:
  - damage: Wolf's HP went down. Not right after a resurrection: for RESURRECT_QUIET the HP reads 1 for a moment
    (2026-11-30 log).
  - death: Wolf's HP reached 0; linked to the hit that took it there. Resurrected when his HP comes back while the boss
    is still loaded; otherwise the attempt ends (the boss character is gone within seconds: the game reloads).
  - posture break (the owner's rule, 2026-11-30: judge it by Wolf's break animation; a full posture bar that does not
    break is no break): Wolf starts one of BREAK_ANIMS, the animations that only his posture-break states play
    (StandDamageBreak_F 190000, StandDamageBreakDown_FaceDown 190011, StandDeflectBreak 50190100 in the logs; state
    names from his behavior graph). A break that knocks him away (BREAK_BLOW_ANIMS) shares its animation with the plain
    knock-back, so it counts only when his posture value also jumps back to its maximum (from BREAK_FROM or less)
    within BREAK_ANIM. Not a break: HardDeflectStagger (50190500-50190502, the stagger when the boss knocks Wolf's
    attack away; once in the 2026-11-28 log, posture unchanged). The posture value counts down from its maximum (420)
    to 0; on every break in the logs it jumped back to the maximum at the animation's start, and every other jump was
    a resurrection or a deathblow. On the 2026-11-28 recording this finds the HUD's three breaks and one more (video
    394.4 s, a hit that broke the posture and took HP at once; the owner confirmed it, 2026-11-30: there the bar
    turned red without the wide break line the HUD reader needs). The move: an attack that can hit at the break
    frame, as for a hit; when there is none, the hit in the BREAK_AFTER_HIT before it that took Wolf's posture to
    BREAK_FROM or less (a break while knocked down plays when he gets up: 3030 hit at 132.07 s, StandDamageBreakDown
    at 132.77 s in the 2026-11-28 log). Proposed rule, for the owner to approve.
  - lightning reversal (the owner's rule of 2026-11-13, as in analysis/sekiro_analysis/reversal.py): Wolf can take a
    little damage when he catches the lightning in the air and sends it back; that is not a failure. Judged by Wolf's
    own states (the owner's choice, 2026-11-30): an HP loss is a reversal when Wolf starts one of CHARGE_ANIMS (caught
    in the air) within CHARGE_AFTER of it and then one of SEND_ANIMS (sent back) within SEND_WITHIN, unless it killed
    him. Lightning that hits him on the ground (GroundDamageElectricShock*) or that he does not send back stays a
    failure. In the 2026-11-30 lightning log: three jump reversals, each -81 HP, the charge one frame after the loss
    and the send 0.73 s after the charge; a reversal with the Sakura Dance combat art takes no HP and has none of these
    states; a jump started too late was hit on the ground (-81 knocked back, -496 shock), one failure. Check, printed:
    the reversed lightning striking Genichiro, seen as c7110 losing REVERSAL_HP or more in one frame to more than 1 HP
    (3612-4128 in the logs; a drop to 1 is a deathblow, and the drop in the first PLACEHOLDER_S of c7110 is his
    placeholder HP being set); it came 0.95-0.97 s after each reversal's HP loss. The video version's sign, the 打雷
    glyph over Genichiro, is that strike.
Phase: c7100 is phase 1 until his first deathblow (his HP refills from 1), phase 2 after; c7110 is phase 3.

Move occurrences (the whole-fight timeline, M5), by the rules of occurrence_truth.py (M5 step 1, branch
feature/m5-whole-fight), which the owner set on 2026-11-29: an occurrence is one play of a product move under the
version-2 rules. Plays are joined by the chain check (a chain step or a visible interrupt continues a play); each
animation takes the product move failure_answers.moves_of_hit() gives it; consecutive animations of a play with the
same move are one occurrence. An animation counts only once it reached a damage window (attack, throw or projectile):
the log gives how far each animation got, so this is exact (one frame of slack); a play stopped before its first
damage window is cut, not counted. An occurrence hit Wolf when one of the fight's failures falls inside it with the
same move.
"""
import csv
import struct
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "research/failure_attribution/scripts"))
sys.path.insert(0, str(REPO / "research/ground_truth/scripts/ai"))
_argv, sys.argv = sys.argv, sys.argv[:1]
import chain_check  # noqa: E402  (its tables load on import)
import failure_answers as fa  # noqa: E402
sys.argv = _argv

CASTLE = {1110800: "c7100", 1110801: "c7110"}
OLD_HPMAX = {13183: "c7100", 21087: "c7110"}        # the older log: the owner's save (2026-11-28)
RESURRECT_QUIET = 0.5
BREAK_FROM, BREAK_ANIM = 30, 0.1
# Wolf's posture-break animations: the states his behavior graph names *DamageBreak* or *DeflectBreak* / *GuardBreak*
# (c0000.behbnd; research/ground_truth/scripts/engine/beh_states.py), the first animation of each break only (the
# Land* / FallLoop parts follow it; StandDamageBreakDamage 191000 is a hit taken while already broken). No other state
# plays these.
BREAK_ANIMS = {
    190000: "StandDamageBreak_F", 190001: "StandDamageBreak_B",
    190010: "StandDamageBreakDown_FaceUp", 190011: "StandDamageBreakDown_FaceDown",
    190050: "AirDamageBreak", 190060: "CrouchDamageBreak_F", 190061: "CrouchDamageBreak_B",
    50190100: "StandDeflectBreak", 50190150: "AirDeflectGuardBreak",
    76405400: "StandSubGuardDeflectBreak", 76421400: "AirSubGuardDeflectBreak",
}
# Breaks that knock Wolf away share their animation with the plain knock-back of the same name without "Break"
# (StandDamageLargeBlowStart_F plays 100400 too), so these count only with the posture refill. None seen yet.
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
# Lightning: Wolf's states for it (behavior graph). Genichiro's lightning used the Weak pair in the 2026-11-30 log.
CHARGE_ANIMS = {102900: "AirDamageElectroChargeStart", 102930: "AirDamageElectroChargeWeakStart"}
SEND_ANIMS = {50308900: "AirElectroReceiveAttack", 50308910: "AirWeakElectroReceiveAttack"}
CHARGE_AFTER, SEND_WITHIN = 0.1, 2.0
REVERSAL_HP, REVERSAL_WINDOW, PLACEHOLDER_S = 3000, (0.3, 3.0), 3.0   # the check: Genichiro struck by the lightning
BREAK_AFTER_HIT = 1.0  # a hit can break the posture when its hit reaction ends (2026-11-28 log 132.07 -> 132.80 s)
GONE = 3.0             # the boss not seen for this long: the fight is over
REFILL = 500           # an HP rise of more than this on c7100 is the refill after a deathblow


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


def read_frames(path):
    """[(t, wolf (hp, post, postmax, entries), {model: (chr, hp, entries)})], t in seconds from the start of the log."""
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    frames, t0 = [], float(rows[0]["t_perf"])
    if "who" in rows[0]:
        cur, key = None, None
        for r in rows:
            if r["t_perf"] != key:
                key = r["t_perf"]
                cur = [float(r["t_perf"]) - t0, None, {}]
                frames.append(cur)
            if r["who"] == "wolf":
                if r["hp"]:
                    cur[1] = (int(r["hp"]), int(r["post"]), int(r["postmax"]), entries(r["raw"]) if r["raw"] else [])
            elif int(r["entity"]) in CASTLE and r["raw"]:
                cur[2][CASTLE[int(r["entity"])]] = (r["chr"], int(r["hp"]), entries(r["raw"]))
    else:
        for r in rows:
            wolf = (int(r["wolf_hp"]), int(r["wolf_post"]), int(r["wolf_postmax"]),
                    entries(r["wolf_raw"]) if r["wolf_raw"] else []) if r["wolf_hp"] else None
            f = [float(r["t_perf"]) - t0, wolf, {}]
            model = OLD_HPMAX.get(int(r["boss_hpmax"])) if r["boss_hpmax"] else None
            if model and r["boss_raw"]:
                f[2][model] = (r["target_chr"], int(r["boss_hp"]), entries(r["boss_raw"]))
            frames.append(f)
    return frames


def split_fights(frames):
    """Fights of castle Genichiro: from a new c7100 character (or the start of the log) until the boss is gone."""
    fights, cur, last_seen, c7100 = [], None, None, None
    for k, (t, wolf, bosses) in enumerate(frames):
        if bosses:
            chr7100 = bosses.get("c7100", (None,))[0]
            if cur is None or cur["end"] is not None or (chr7100 and c7100 and chr7100 != c7100):
                if cur is not None and cur["end"] is None:
                    cur["end"] = k
                cur = {"start": k, "end": None, "from_log_start": k == 0}
                fights.append(cur)
            c7100 = chr7100 or c7100
            last_seen = t
        elif cur is not None and cur["end"] is None and t - last_seen > GONE:
            cur["end"] = k
    if cur is not None and cur["end"] is None:
        cur["end"] = len(frames)
    return fights


class LogOverlay(fa.Overlay):
    """The overlay reader's questions, answered from a game-state log (see the module docstring)."""

    def __init__(self, name, frames):
        self.name = name
        self.frames = frames
        self.fps = (len(frames) - 1) / (frames[-1][0] - frames[0][0])
        self.active, self.chars, self.phase = [], [], []
        refills, prev_hp, seen_c7110 = 0, None, False
        for t, wolf, bosses in frames:
            seen_c7110 = seen_c7110 or "c7110" in bosses
            model = "c7110" if "c7110" in bosses else ("c7100" if "c7100" in bosses and not seen_c7110 else None)
            if "c7100" in bosses:
                hp = bosses["c7100"][1]
                if prev_hp is not None and hp > prev_hp + REFILL:
                    refills += 1
                prev_hp = hp
            self.active.append(lines(bosses[model][2]) if model else {})
            self.chars.append(model or (self.chars[-1] if self.chars else "c7100"))
            self.phase.append(3 if model == "c7110" or seen_c7110 else min(2, 1 + refills))
        self.plays = self._plays()
        self.occ = defaultdict(list)
        for p in self.plays:
            self.occ[p["id"]].append((p["sf"], p["ef"], p["st"]))
        self.chain_rows = chain_check.transitions(name, [self._occ_row(p) for p in self.plays])
        self.set_chain([dict(r) for r in self.chain_rows])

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


def wolf_starts(frames, start, end, anims):
    """[(frame index, animation)] for each start of one of `anims` by Wolf: an entry with time before 0 that the
    previous frame did not have (an entry stays in module 2 for a few frames)."""
    out, prev = [], set()
    for k in range(start, end):
        wolf = frames[k][1]
        cur = set(wolf[3]) if wolf else set()
        out += [(k, a) for a, tb, ta in cur - prev if a in anims and tb == 0.0 and ta > 0]
        prev = cur
    return sorted(out)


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


DAMAGE = ("attack", "throw", "bullet")


def move_occurrences(ov, failures):
    """The fight's move occurrences and the plays cut before any damage window (see the module docstring)."""
    members = [p for p in ov.plays if str(p["id"]) in chain_check.MEMBERS.get(p["char"], ())]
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
        wins = [w for w in fa.WINDOWS.get((p["char"], p["id"]), ()) if w[0] in DAMAGE]
        reached = [w for w in wins if p["last"] + 1 / 60 >= w[2]]
        if not reached:
            if wins and (current is None or current["play"] != st["play"]):
                cut.append(p)
            continue
        moves, note = fa.moves_of_hit(p["char"], p["id"], sorted(narrowed), p["phase"], st["prev"])
        slugs = tuple(sorted(m["slug"] for m in moves))
        first = p["st"] + min(w[2] for w in reached)
        if current and current["play"] == st["play"] and current["moves"] == slugs:
            current["end"] = p["et"]
            current["anims"].append(p["id"])
            current["entries"] |= narrowed
            continue
        current = {"play": st["play"], "phase": p["phase"], "char": p["char"], "start": p["st"], "end": p["et"],
                   "first": first, "anims": [p["id"]], "entries": set(narrowed), "moves": slugs,
                   "apart": bool(note) and "版本 2" in note, "failures": []}
        out.append(current)
    for f in failures:
        t = float(f["time_s"])
        for o in out:
            if o["start"] - 0.2 <= t <= o["end"] + 0.5 and f["move"] in o["moves"]:
                o["failures"].append(f["key"])
                break
    return out, cut


def reversal_times(frames, start, end):
    """Times at which Genichiro (c7110) loses REVERSAL_HP or more in one frame, to more than 1 HP: the reversed
    lightning striking him."""
    out, prev, first = [], None, None
    for k in range(start, end):
        t, _, bosses = frames[k]
        b = bosses.get("c7110")
        if b is None:
            continue
        first = t if first is None else first
        if prev is not None and prev[0] == b[0] and prev[1] - b[1] >= REVERSAL_HP and b[1] > 1 and                 t - first > PLACEHOLDER_S:
            out.append(t)
        prev = (b[0], b[1])
    return out


def wolf_events(frames, ov, start, end):
    """Damage, death and posture-break events of one fight, with failure_answers' fields (frame = index into the
    fight's frames)."""
    events, prev, quiet_until, reversals = [], None, -1.0, []
    breaks = {k: (a, refilled) for k, a, refilled in break_starts(frames, start, end)}
    lightning = wolf_starts(frames, start, end, CHARGE_ANIMS.keys() | SEND_ANIMS.keys())
    charged = [frames[k][0] for k, a in lightning if a in CHARGE_ANIMS]
    sent = [frames[k][0] for k, a in lightning if a in SEND_ANIMS]

    def reversed_at(t):
        return any(0 <= c - t <= CHARGE_AFTER and any(0 < s - c <= SEND_WITHIN for s in sent) for c in charged)
    for k in range(start, end):
        t, wolf, bosses = frames[k]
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
                if hp > 0 and reversed_at(t):
                    reversals.append((t, prev, hp))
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
    ov.struck = reversal_times(frames, start, end)
    return events


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    log = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "work" / log.stem
    frames = read_frames(log)
    all_occ, all_cut = [], 0
    for n, f in enumerate(split_fights(frames), 1):
        sub = frames[f["start"]:f["end"]]
        if len(sub) < 60 or not any(b for _, _, b in sub):
            continue
        name = f"{log.stem}-fight-{n}"
        ov = LogOverlay(name, sub)
        events = wolf_events(frames, ov, f["start"], f["end"])
        rows = fa.merge(events)
        d = out / f"fight-{n}"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "plays.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["anim", "character", "phase", "start_s", "end_s", "t_first"],
                               lineterminator="\r\n")
            w.writeheader()
            for p in ov.plays:
                w.writerow({"anim": p["id"], "character": p["char"], "phase": p["phase"], "start_s": f"{p['st']:.3f}",
                            "end_s": f"{p['et']:.3f}", "t_first": f"{p['t_first']:.2f}"})
        with open(d / "chain.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=chain_check.FIELDS, lineterminator="\r\n")
            w.writeheader()
            w.writerows(ov.chain_rows)
        with open(d / "failures.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fa.FIELDS, lineterminator="\r\n")
            w.writeheader()
            w.writerows(rows)
        occs, cut = move_occurrences(ov, rows)
        zh = {m["slug"]: m["zh"] for m in fa.MOVES}
        with open(d / "occurrences.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["index", "phase", "character", "start_s", "end_s", "first_damage_s",
                                               "anims", "entries", "moves", "move_zh", "apart", "hit", "failures"],
                               lineterminator="\r\n")
            w.writeheader()
            for i, o in enumerate(occs, 1):
                w.writerow({"index": i, "phase": o["phase"], "character": o["char"], "start_s": f"{o['start']:.3f}",
                            "end_s": f"{o['end']:.3f}", "first_damage_s": f"{o['first']:.3f}",
                            "anims": " ".join(map(str, o["anims"])), "entries": " ".join(sorted(o["entries"])),
                            "moves": " | ".join(o["moves"]), "move_zh": " / ".join(zh.get(m, m) for m in o["moves"]),
                            "apart": int(o["apart"]), "hit": int(bool(o["failures"])), "failures": " ".join(o["failures"])})
        all_occ.extend(occs)
        all_cut += len(cut)
        t0, t1 = sub[0][0], sub[-1][0]
        verdicts = defaultdict(int)
        for r in ov.chain_rows:
            verdicts[r["verdict"]] += 1
        won = any(b.get("c7110", (None, 1))[1] == 0 for _, _, b in sub)
        print(f"fight {n}: {t0:.1f}-{t1:.1f} s{' (log started mid-fight)' if f['from_log_start'] else ''}, "
              f"{'won' if won else 'not won'}, phases reached {max(ov.phase)}; {len(ov.plays)} plays; "
              f"chain check {dict(verdicts)}")
        for r in rows:
            print(f"  {r['time_s']:>8s} s  phase {r['phase']}  {r['type']:13s} {r['move_zh'] or '—':24s} "
                  f"{r['anims']:12s} {r['flags']}")
        brk = [f"{e['time_s']}s {e['break_anim']}" for e in events if e["type"] == "posture_break"]
        if brk:
            print(f"  posture breaks: {brk}")
        if ov.reversals:
            print(f"  lightning reversals that cost HP (not failures): {[f'{t:.2f}s {a}->{b}' for t, a, b in ov.reversals]}")
        if ov.struck or ov.reversals:
            lone = [f"{t:.2f}s" for t, _, _ in ov.reversals
                    if not any(REVERSAL_WINDOW[0] <= x - t <= REVERSAL_WINDOW[1] for x in ov.struck)]
            print(f"  check: Genichiro struck by reversed lightning {len(ov.struck)} times "
                  f"({', '.join(f'{x:.2f}s' for x in ov.struck)})"
                  + (f"; WARNING, no strike after the reversal at {lone}" if lone else ""))
        print(f"  {len(occs)} move occurrences, {sum(bool(o['failures']) for o in occs)} of them hit you; "
              f"{len(cut)} plays cut before any damage window")
    zh = {m["slug"]: m["zh"] for m in fa.MOVES}
    total, hit = defaultdict(int), defaultdict(int)
    for o in all_occ:
        k = " / ".join(zh.get(m, m) for m in o["moves"]) or "（没有产品招式）"
        total[k] += 1
        hit[k] += bool(o["failures"])
    print(f"\nall castle fights in the log: {len(all_occ)} occurrences, {all_cut} cut plays")
    print(f"  {'move':40s} came  hit you")
    for k, v in sorted(total.items(), key=lambda kv: -kv[1]):
        print(f"  {k:40s} {v:4d} {hit[k]:7d}")


if __name__ == "__main__":
    main()
