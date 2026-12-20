"""Failures and the moves behind them, from a game-state log (companion plan step 2, 2026-11-30).

Usage: python -I log_answers.py <log.csv> [<out dir>]       (default out dir: work/<log name>/)

The analysis is analysis/sekiro_analysis/gamelog/fights.py (moved there in companion plan step 4, outputs unchanged);
this script runs it on a log and writes the research files below.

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
    within BREAK_ANIM. Not a break: HardDeflectStagger (50190500-50190502, Wolf's perfect deflect emptied the
    boss's posture, plan_m8.md item 17; once in the 2026-11-28 log, posture unchanged). The posture value counts down from its maximum (420)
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
    the reversed lightning striking Genichiro, seen as c7110 losing a share of his HP after a send (fights.reversal_strikes)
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
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "analysis"))
# the analysis itself is in the package the worker runs (companion plan step 4); this script writes the research
# outputs. Everything is re-exported for the step 3 tools (review_export.py, tick_page.py, compare_video.py).
from sekiro_analysis.gamelog import attribution as fa  # noqa: E402
from sekiro_analysis.gamelog import chains as chain_check  # noqa: E402
from sekiro_analysis.gamelog.fights import *  # noqa: E402,F401,F403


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
