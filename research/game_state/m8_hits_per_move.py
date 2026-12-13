"""What counts as one hit (一下) of each move of the four bosses, for M8 (research/failure_attribution/plan_m8.md, step 3):
every product move of a boss, the animations of its AI chains, and each animation's hits as the analysis counts them
(analysis/sekiro_analysis/gamelog/responses.py: hit_windows), with how often each hit was reached in the local logs.

Usage: python -I m8_hits_per_move.py <out.md> [<hits.csv> ...]

    hits.csv   rows with boss, phase, move, anim, no (the M8 research tool's per-hit output) to count the hits reached;
               optional

Read-only; everything comes from the package tables (copies of the owner-approved research files).
"""
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "analysis"))
from sekiro_analysis.gamelog import attribution as fa, bosses, chains, responses  # noqa: E402

BOSSES = [(bosses.GENICHIRO, "天守阁弦一郎"), (bosses.ISSHIN, "剑圣 苇名一心"), (bosses.TOMOE, "巴流 苇名弦一郎"),
          (bosses.OWL_FATHER, "义父（连同他的鸟）")]
CHARACTER = {"c5070": "鸟"}
KIND = {"attack": "刀", "bullet": "射击"}


def anims_of(node, phase, boss):
    first, last, _, steps = chains.walk(node, phase, boss)
    return first | last | {x for st in steps for x in st}


def name(anim):
    return f"a100_{anim % 100_000_000:06d}" if anim >= 100_000_000 else str(anim)


def main():
    out = sys.argv[1]
    reached = Counter()
    for path in sys.argv[2:]:
        for r in csv.DictReader(open(path, encoding="utf-8")):
            for slug in r["move"].split():
                reached[(r["boss"], slug, r["phase"], int(r["anim"]), int(r["no"]))] += 1
    md = ["# M8：每一招分几下", "",
          "由 `research/game_state/m8_hits_per_move.py` 从分析包的表生成（招式目录、AI 连段、判定窗口），和程序认\"一下\"的规则完全一致。",
          "", "**怎么算一下**", "",
          "- 一个动画里，同一段号的判定窗口算一下（比如 3080 的两个判定 400、940 同时生效，算一下；3007 拆成五小段的判定也算一下）。",
          "- 射击：同一帧射出的几发算一下（比如一心 3047 一次散射六发，算一下）；分开射的每一发各算一下（四连火铳是四下）。",
          "- 一招由连段里的几个动画组成时，按动画依次数。比如天守阁的飞渡浮舟 3040 → 3041 是 4 + 3 下。",
          "- 只数实际到达的判定：出招中途被打断、取消，没播到的那几下不算。",
          "- 抓住之后的投技动画（4100、4110）不单独算一下，它的伤害算在\"抓住\"那一下上。",
          "- \"判定时间\"是从这个动画开始算起的秒数；带 危 的动画开头会闪危字（危字出现的时刻也列出）。",
          "- 义父的鸟（c5070）和义父算同一场，它的动画后面注\"（鸟）\"。",
          "- \"日志里\"是本机 10 份不重复的辅助程序日志里，这一招在这几个阶段里这一下实际到达的次数。一下只算进它所在的那一次出招的招式；同一个动画在不同招式里分开数。", ""]
    for boss, title in BOSSES:
        c = chains.chains_of(boss)
        t = fa.tables(boss)
        zh = {m["slug"]: m["zh"] for m in t.moves}
        order = [m["slug"] for m in t.moves]
        by_move = defaultdict(lambda: defaultdict(set))           # slug -> (char, anim) -> phases
        for r in c.catalog:
            node = chains.parse_chain(r["chain"])
            for ph in r["phases"].split("、"):
                for a in anims_of(node, ph, boss):
                    a = int(a)
                    slugs = set()
                    for prev in [None, *boss.by_previous.get(a, {})]:      # the animation before it can pick the move
                        moves, _ = fa.moves_of_hit(r["character"], a, [r["entry"]], ph, prev, boss)
                        slugs |= {m["slug"] for m in moves}
                    for s in slugs:
                        by_move[s][(r["character"], a)].add(ph)
        md += [f"## {title}", ""]
        total = 0
        for slug in order + sorted(set(by_move) - set(order)):
            if slug not in by_move:
                continue
            rows = []
            for (ch, a), phs in sorted(by_move[slug].items(), key=lambda x: (min(x[1]), x[0][1])):
                wins = t.windows.get((ch, a), ())
                hits = responses.hit_windows(wins)
                peril = [w for w in wins if w[0] == "peril"]
                mark = f"危（{peril[0][2]:.2f} 秒）" if peril else ""
                ph = "、".join(sorted(phs))
                if any(k == "throw" for k, _, _ in hits):
                    rows.append(f"| {ph} | {name(a)} | — | 抓住后的投技 | — | 不单独算，伤害算在抓住那一下 | |")
                    continue
                if not hits:
                    rows.append(f"| {ph} | {name(a)} | — | 没有攻击判定 | — | {mark} | |")
                    continue
                for n, (k, s, e) in enumerate(hits, 1):
                    seen = sum(reached.get((boss.slug, slug, q, a, n), 0) for q in phs)
                    total += seen
                    who = f"（{CHARACTER[ch]}）" if ch in CHARACTER else ""
                    rows.append(f"| {ph} | {name(a)}{who} | 第 {n} 下 | {KIND[k]} | {s:.2f}–{e:.2f} 秒 | {mark if n == 1 else ''} | {seen} |")
            md += [f"### {zh.get(slug, slug)}（`{slug}`）", "", "| 阶段 | 动画 | 第几下 | 类型 | 判定时间 | 危 | 日志里 |",
                   "|---|---|---|---|---|---|---|", *rows, ""]
        md += [f"（{title}合计：日志里 {total} 下）", ""]
    Path(out).write_text("\n".join(md), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
