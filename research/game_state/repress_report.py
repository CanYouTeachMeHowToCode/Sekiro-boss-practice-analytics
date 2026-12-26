"""The same-frame re-presses of a session's fights, for the owner right after each fight (special validation, owner
2026-12-26). The eye cannot tell them: the game plays a deflect's animation and sparks either way, and settles most of
them as a guard. For every deflect pressed in the very frame its hit landed (responses.pressed_in_frame) it gives how
the game settled it, by the rules of responses.repressed(): Wolf's posture loss over the attack's AtkStam on the fight's
own scale, about 1 for a deflect (a success) and about 2 for a guard; failing that, an HP loss of an attack whose damage
a deflect stops says guard; otherwise it stays to check. With it the numbers behind it, each fight's calibration (at least
responses.CALIBRATE ordinary deflects) and the deflects and guards pressed 1 to 3 frames early, which are ordinary ones.

It reads the game's numbers through the analysis and changes nothing in it (it only keeps what settle() would discard).
It prints no other response or verdict. The strikes it prints, re-presses and near misses alike, are left out of the
strikes the owner labels blind from the video: a near miss is known to be a deflect or a guard (Codex's verification of
2026-12-26). A strike is numbered as the site numbers it (Strike n, Shot n within its move occurrence, counted apart:
m7_rules.label(), utils/hits.ts), not by its place in its animation (Hit.number).

Usage: python -I repress_report.py <log or folder> [--last]     a folder: its newest fights_*.csv; --last: the last fight
"""
import argparse
import glob
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import regress_hits as rh  # noqa: E402  (content, SLUGS, REPO)

sys.path.insert(0, str(rh.REPO / "analysis"))
from sekiro_analysis.gamelog import attribution, bosses, fights, m7_rules, responses  # noqa: E402

BOSS_ZH = {"genichiro-ashina": "苇名弦一郎", "genichiro-way-of-tomoe": "巴流 苇名弦一郎",
           "isshin-sword-saint": "剑圣 苇名一心", "owl-father": "义父"}
NEAR_FRAMES = 3                 # presses up to this many frames early are shown as near misses


def newest_log(folder):
    found = sorted(glob.glob(str(Path(folder) / "fights_*.csv")), key=os.path.getmtime)
    return found[-1] if found else None


def analyze(path, slug):
    """fights.analyze() with what settle() discards: per fight, (its Fight, its scale or None, how many ordinary deflects
    calibrated it, [the posture inputs of each re-press, in time order])."""
    kept = []
    original = responses.settle

    def settle(fights_hits):
        notes = [([dict(h["_repress"], anim=h["anim"]) for h in hits if "_repress" in h],
                  sum("_unit" in h for h in hits)) for hits in fights_hits]
        scales = original(fights_hits)
        kept.append([(inputs, units, scale) for (inputs, units), scale in zip(notes, scales)])
        return scales

    responses.settle = settle
    try:
        found = fights.analyze(path, slug)
    finally:
        responses.settle = original
    notes = kept[-1] if kept else []
    assert len(notes) == len(found), (len(notes), len(found))
    out = []
    for fight, (inputs, units, scale) in zip(found, notes):
        repressed = [h for h in fight.hits if h.repress is not None]
        assert [h.animation for h in repressed] == [c["anim"] for c in inputs], "re-presses out of step"
        out.append((fight, scale, units, list(zip(repressed, inputs))))
    return out


def ratios(c, scale):
    """Wolf's posture loss over each of the attack's AtkStam values times the fight's scale (1: a deflect's, 2: a guard's)."""
    if not (c["lost"] and scale):
        return []
    return [c["lost"] / (s * scale) for s in sorted(c["stam"]) if s]


def numbers(c, scale):
    """The numbers behind a verdict: Wolf's posture loss and its multiple of a deflect's, and whether HP was lost."""
    rs = ratios(c, scale)
    posture = (f"；架势扣 {c['lost']:.0f}" + (f"，是弹刀的 {' / '.join(f'{r:.2f}' for r in rs)} 倍" if rs else "")
               if c["lost"] else "")
    return posture + ("；掉了血" if c["cost_hp"] else "；没掉血")


def verdict(h, c, scale):
    """How the game settled one re-press, in words, from its response and basis (Hit.repress)."""
    if h.repress == "posture":
        return "按弹刀结算（成功）" if h.response == "deflect" else "按格挡结算（没成功）"
    if h.repress == "hp":
        return "按格挡结算（没成功；架势分不出，但掉了血，而这一招的伤害弹刀能全部挡住）"
    if h.repress == "other":
        return f"由别的规则判定（{h.response}），不看架势"
    if scale is None:
        why = f"这场普通弹刀不到 {responses.CALIBRATE} 次，架势没法校准"
    elif not c["lost"] or c["left"] is None:
        why = "这一下没记到架势的变化"
    else:
        why = "架势的倍数不在弹刀和格挡的范围里"
    return f"待核（{why}{'；没掉血，用黑之护符时格挡也不掉血' if not c['cost_hp'] else ''}）"


def strike_numbers(fight):
    """{id(hit): its number as the site shows it}: within its move occurrence, strikes and shots counted apart, in the
    order the hits began (fight.hits is in that order, as the API lists them)."""
    by_occ, out = {}, {}
    for i, h in enumerate(fight.hits):
        by_occ.setdefault(h.occurrence, []).append((i, h))
    for hits in by_occ.values():
        for k, (_, h) in enumerate(hits):
            out[id(h)] = m7_rules.label(hits, k)[1]
    return out


def describe(slug, fight, h, names, numbers):
    occ = fight.occurrences[h.occurrence]
    move = names.get((slug, occ.moves[0]), occ.moves[0]) if len(occ.moves) == 1 else "招式不确定"
    t = h.contact_s if h.contact_s is not None else h.time_s
    return f"第 {t:.2f} 秒  {move}（第 {numbers[id(h)]} {'发' if h.kind == 'bullet' else '下'}）"


def report(path, last=False):
    digest, head, ents = rh.content(path)
    lines = [f"日志 {Path(path).name}"]
    if "t_perf" not in (head or ""):
        return lines[0] + "\n  不是辅助程序或 record_session 的日志"
    slugs = [s for s in rh.SLUGS if ents & set(bosses.get(s).characters)]
    every = []
    for slug in slugs:
        names = {(slug, m["slug"]): m["zh"] for m in attribution._tables(bosses.get(slug)).moves}
        every += [(fight.start_s, slug, names, n, fight, scale, units, pairs)
                  for n, (fight, scale, units, pairs) in enumerate(analyze(path, slug), 1)]
    every.sort(key=lambda x: x[0])
    if last:
        every = every[-1:]
    if not every:
        lines.append("  这份日志里没有战斗")
    for start, slug, names, n, fight, scale, units, pairs in every:
        numbers = strike_numbers(fight)
        lines.append(f"{BOSS_ZH.get(slug, slug)} 第 {n} 场：日志第 {start:.1f} 秒开始，打了 {fight.duration_s:.0f} 秒，"
                     f"{'赢' if fight.won else '没赢'}，到第 {fight.phase_reached} 阶段")
        cal = f"  架势校准：普通弹刀 {units} 次"
        lines.append(cal + (f"，一单位冲击扣 {scale:.2f} 架势" if scale else
                            f"，不到 {responses.CALIBRATE} 次，这场的同帧补按只能看掉血"))
        if not pairs:
            lines.append("  同帧补按：没有")
        else:
            ok = sum(h.repress == "posture" and h.response == "deflect" for h, _ in pairs)
            lines.append(f"  同帧补按 {len(pairs)} 次，按弹刀结算 {ok} 次：")
            for h, c in pairs:
                lines.append(f"    {describe(slug, fight, h, names, numbers)}  {verdict(h, c, scale)}{numbers(c, scale)}")
        near = [h for h in fight.hits if h.repress is None and h.response in ("deflect", "guard") and h.press_s is not None
                and responses.FRAME + 0.005 < h.press_s <= NEAR_FRAMES * responses.FRAME + 0.005]
        if near:
            lines.append(f"  差一点（提前 1～{NEAR_FRAMES} 帧按的，算普通弹刀或格挡）{len(near)} 次：")
            for h in near:
                lines.append(f"    {describe(slug, fight, h, names, numbers)}  提前 {round(h.press_s * 60)} 帧")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("logs", nargs="+", help="a log, or a folder (its newest fights_*.csv)")
    ap.add_argument("--last", action="store_true", help="only the last fight of each log")
    args = ap.parse_args(argv)
    for p in args.logs:
        path = newest_log(p) if Path(p).is_dir() else p
        if path is None:
            print(f"{p}：没有 fights_*.csv")
            continue
        print(report(path, args.last))
        print()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
