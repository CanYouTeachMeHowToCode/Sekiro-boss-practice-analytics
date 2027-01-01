"""The README's figure: Isshin's spear draw in the three live fights, and how the rule for it came about.

    python -m research.sekiro_agent.figures.spear                       draws spear.en.svg and spear.zh-CN.svg from spear.csv
    python -m research.sekiro_agent.figures.spear RUN1 RUN2 RUN3        takes spear.csv anew from the three recordings first

spear.csv holds, every 0.05 s after he begins (animation 3015): how far apart they are, whether Wolf stands, lies or is getting up, and what
happened then. The recordings themselves are not in the repository.
"""
import csv
import math
from pathlib import Path
import sys

from .. import defend, foes
from sekiro_analysis.gamelog import fights, responses

HERE, ANIM, STEP, LAST = Path(__file__).parent, 3015, .05, 7.0
FLOORED = {a // 100 for a in defend.DOWNED}                                 # thrown down and lying, in the air too
OPENS, CLOSES = (foes.ISSHIN.blows[ANIM][0][1] + x for x in (0, foes.ISSHIN.contact(ANIM, 2)[1]))          # his second strike: 3.37 to 3.80 s


def extract(run):
    """The rows of spear.csv for one recording, from the first spear draw in it."""
    began, before, at, hp, state, rises, samples, events = None, {}, {}, {}, "stands", -1.0, [], []
    with fights.open_log(Path(run) / "session.csv") as f:
        for r in csv.DictReader(f):
            who = "wolf" if r["who"] == "wolf" else "boss" if r["entity"] == str(foes.ISSHIN.entity) else None
            if who is None or not r["raw"]:
                continue
            now = fights.entries(r["raw"])
            t, new = float(r["t_perf"]), [(a, y) for a, x, y in now if x < 1e-4 and y > 0 and (a, x, y) not in before.get(who, now)[:10]]
            before[who], at[who] = now, tuple(float(r[k]) for k in "xyz")
            if who == "boss" and began is None:
                began = next((t - y for a, y in new if a == ANIM), None)
            for a, y in new if who == "wolf" else ():
                cls = responses.wolf_class(a)
                if a // 100 in FLOORED:
                    state = "lies"
                elif state == "lies" and cls == "step":
                    state, rises = "rises", t - y
                elif a < 200_000_000 and cls != "non_combat" and state != "rises" or a == 0:
                    state = "stands"
            if state == "rises" and t > rises + defend.UP[1]:
                state = "stands"
            lost, hp[who] = hp.get(who, 0) - int(r["hp"]), int(r["hp"])
            if began is None:
                continue
            if t - began > LAST:
                break
            if lost > 0 and t > began + 1.2:                                # what Wolf struck before he was thrown down is not the point here
                events.append((t - began, f"{'hit' if who == 'wolf' else 'strikes'} {lost}"))
            if who == "wolf" and len(at) == 2:
                samples.append((t - began, math.dist(*at.values()), state))
    for k in range(round(LAST / STEP) + 1):
        t, far, state = min(samples, key=lambda s: abs(s[0] - k * STEP))
        yield f"{k * STEP:.2f}", f"{far:.2f}", state, "; ".join(e for u, e in events if round(u / STEP) == k)


W, LEFT, RIGHT, TOP, HIGH, BAR, GAP = 860, 62, 24, 142, 92, 18, 74
BG, TEXT, MUTED, LINE, RED, BLUE, GREY, GREEN = "#0f1218", "#e8e3d6", "#9aa3b2", "#2a3140", "#e76624", "#338ced", "#6b7385", "#00a888"
FONT = {"en": "Segoe UI, Noto Sans, Helvetica, Arial, sans-serif", "zh-CN": "Noto Sans SC, Microsoft YaHei, PingFang SC, Hiragino Sans GB, sans-serif"}
WORDS = {
    "en": ("One attack, three fights: how the rule was found",
           "Isshin, the Sword Saint, throws Wolf to the ground, then sweeps his spear round in a full circle.",
           "the spear sweeps round", {"lies": "on the ground", "rises": "getting up: cannot be hit", "stands": "on his feet"}, "getting up",
           (("Fight 1", "no rule yet: Wolf stays down", "Not hit, by luck: he had landed 6 m away."),
            ("Fight 2", "rule: get up at once", "Hit for 652 of 1,120 HP: on his feet, 2 m in front of the spear."),
            ("Fight 3", "rule: get up when the sweep begins", "Not hit: it passes while he gets up. He is close, and strikes three times.")),
           "hit", "three strikes", "distance between them", "seconds since Isshin began the attack", " m"),
    "zh-CN": ("同一招，三局：这条规则是怎么来的",
              "剑圣苇名一心先把狼打倒，再把长矛抡一整圈。",
              "长矛扫过", {"lies": "倒在地上", "rises": "起身，打不中", "stands": "站着"}, "起身",
              (("第一局", "还没有规则：狼一直躺着", "没被打中，靠运气：正好被打到 6 米外。"),
               ("第二局", "规则：马上起身", "被打中，1120 血掉了 652：狼站在矛前 2 米。"),
               ("第三局", "规则：等矛扫出来再起身", "没被打中：矛扫过时正在起身。人也到了他面前，连砍三刀。")),
              "被打中", "连砍三刀", "两人的距离", "他出这一招后的秒数", " 米")}


def draw(rows, lang):
    title, about, sweep, states, rising, panels, hit, strikes, far, seconds, metre = WORDS[lang]
    height = TOP + 3 * (HIGH + BAR + GAP) + 6
    x = lambda t: LEFT + (W - LEFT - RIGHT) * t / LAST
    colour = {"lies": GREY, "rises": BLUE, "stands": LINE}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" width="{W}" height="{height}" font-family="{FONT[lang]}" role="img" aria-label="{title}">',
           f'<rect width="{W}" height="{height}" rx="10" fill="{BG}"/>']

    def text(px, py, s, size=14, fill=TEXT, bold=False, anchor="start"):
        weight = ' font-weight="600"' if bold else ""
        out.append(f'<text x="{px:.1f}" y="{py:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"{weight}>{s}</text>')
    text(24, 36, title, 20, bold=True)
    text(24, 60, about, 14, MUTED)
    px = 24
    for fill, label in ((RED, sweep), (GREY, states["lies"]), (BLUE, states["rises"]), (LINE, states["stands"])):
        look = {RED: ' fill-opacity=".55"', LINE: f' stroke="{GREY}"'}.get(fill, "")
        out.append(f'<rect x="{px:.0f}" y="78" width="14" height="14" rx="3" fill="{fill}"{look}/>')
        text(px + 21, 90, label, 13, MUTED)
        px += 46 + sum(13 if ord(c) > 255 else 6.9 for c in label)
    for i, (name, rule, result) in enumerate(panels):
        mine, top = [r for r in rows if r[0] == str(i + 1)], TOP + i * (HIGH + BAR + GAP)
        y = lambda d: top + HIGH * (1 - d / 8)
        text(LEFT, top - 12, f'<tspan font-weight="600">{name}</tspan><tspan dx="10" fill="{MUTED}">{rule}</tspan>')
        for d in (0, 4, 8):
            out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{y(d):.1f}" y2="{y(d):.1f}" stroke="{LINE}"/>')
            text(LEFT - 8, y(d) + 4, f"{d}{metre}", 12, MUTED, anchor="end")
        out.append(f'<rect x="{x(OPENS):.1f}" y="{top}" width="{x(CLOSES) - x(OPENS):.1f}" height="{HIGH + 6 + BAR}" fill="{RED}" fill-opacity=".32"/>')
        out.append(f'<polyline points="{" ".join(f"{x(float(t)):.1f},{y(float(d)):.1f}" for _, t, d, *_ in mine)}" fill="none" stroke="{TEXT}" stroke-width="2" stroke-linejoin="round"/>')
        start = 0
        for k in range(1, len(mine) + 1):                                   # what Wolf is doing, as a bar
            if k == len(mine) or mine[k][3] != mine[start][3]:
                a, b, state = x(start * STEP), x(min(k * STEP, LAST)), mine[start][3]
                out.append(f'<rect x="{a + 1:.1f}" y="{top + HIGH + 6}" width="{b - a - 2:.1f}" height="{BAR}" rx="3" fill="{colour[state]}"/>')
                if b - a > 50:
                    text((a + b) / 2, top + HIGH + 19.5, rising if state == "rises" else states[state], 12, BG if state != "stands" else MUTED, anchor="middle")
                start = k
        landed = [(x(float(t)), y(float(d)), e) for _, t, d, _, e in mine if e]
        for px, py, e in landed:
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="{RED}" stroke="{BG}" stroke-width="2"/>' if e.startswith("hit") else
                       f'<path d="M{px:.1f} {py - 7:.1f}l7 7l-7 7l-7 -7z" fill="{GREEN}" stroke="{BG}" stroke-width="2"/>')
        if landed:                                                          # beside the hit, under the line; over the middle one of the strikes
            px, py, e = landed[len(landed) // 2]
            text(px + 12, py + 15, hit, 13) if e.startswith("hit") else text(px, py - 14, strikes, 13, anchor="middle")
        text(LEFT, top + HIGH + BAR + 27, result, 14)
        if i == 0:
            text(x(LAST), top - 12, far, 12, MUTED, anchor="end")
    for t in range(8):
        text(x(t), height - 24, t, 12, MUTED, anchor="middle")
    text(x(LAST), height - 8, seconds, 12, MUTED, anchor="end")
    return "\n".join([*out, "</svg>", ""])


def main(runs):
    table = HERE / "spear.csv"
    if runs:
        with open(table, "w", encoding="utf-8", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(("fight", "t", "distance_m", "wolf", "event"))
            out.writerows((i, *row) for i, run in enumerate(runs, 1) for row in extract(run))
    with open(table, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))[1:]
    for lang in WORDS:
        (HERE / f"spear.{lang}.svg").write_text(draw(rows, lang), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(sys.argv[1:])
