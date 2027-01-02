"""What the program would do in a recorded fight: his attack, the answer, the key. Without the game, and without sending a key.

    python -m research.sekiro_agent.demo            150 s of a fight a person played against Isshin, the Sword Saint (in the repository)
    python -m research.sekiro_agent.demo --zh       the same in Chinese
    python -m research.sekiro_agent.demo RECORDING  another one; for the folder of a live run also whether its keys come out again

The code that fights (defend.py, attack.py) gets the recording one sample at a time, as it gets the game. Run it from the repository root
with Python 3.10 or newer; it needs nothing else.
"""
import argparse
import csv
from itertools import groupby
import json
from pathlib import Path
import sys
from unicodedata import east_asian_width

from . import attack, defend, foes
from sekiro_analysis.gamelog import attribution, fights

SAMPLE = Path(__file__).resolve().parents[2] / "backend/tests/data/isshin_phases_lightning.csv.gz"
ANSWERS = {                     # a Blow's answer -> in English, in Chinese, the keys
    "guard": ("deflect", "弹开", "K"), "step": ("step into it (Mikiri Counter)", "迎着垫步，识破", "L"), "dodge": ("step out of it", "垫步躲开", "L"),
    "slip": ("step out of it", "垫步躲开", "L"), "through": ("step forward, past it", "往前垫步，穿过去", "W+L"), "back": ("step back", "后撤步", "S+L"),
    "jump": ("jump over it", "跳起来躲开", "J"), "dance": ("catch it with the Sakura Dance", "用樱舞接住", "K+U")}
ENGLISH = {m["zh"].split("（")[0]: m["en"].split(" (")[0] for f in foes.FOES for m in attribution.tables(f.boss).moves}
BOSS = {foes.TOMOE: ("Genichiro, Way of Tomoe", "巴流弦一郎"), foes.CASTLE: ("Genichiro Ashina", "苇名城弦一郎"), foes.CASTLE_3: ("Genichiro Ashina", "苇名城弦一郎"),
        foes.ISSHIN: ("Isshin, the Sword Saint", "剑圣苇名一心")}
TEXTS = [
    ("{}, {:.0f} s {}. The program reads it sample by sample,\nas it reads the game, and prints what it would press. No game is needed, and no key is sent.\n",
     "{}，{:.0f} 秒，{}。程序像读游戏一样逐帧读它，\n打印自己会按什么键。不需要游戏，也不会真的按键。\n"),
    ("of a fight that a person played", "这一局是人打的"), ("of its own fight", "这一局是程序自己打的"),
    ("time", "时间"), ("his attack", "他的招"), ("the answer", "怎么应对"), ("key", "按键"), ("blow {} of {}", "第 {} 下，共 {} 下"),
    ("\n{} blows answered. Of the other {}, he broke off {} before they came. During the rest Wolf was already guarding,\nbusy with what the person did, or out of reach.",
     "\n应对了 {} 下。另外 {} 下里，{} 下是他自己收了招；其余的来时，狼已经举着刀，\n或者正在做打的人按出的动作，或者离得太远。"),
    ("\nIn that fight the program (version {}) pressed {} keys, walking aside. Read again by this version, {} come out at the same\nmoment (within {:.1f} ms) for the same reason; {} do not, and {} are new.",
     "\n这一局程序（版本 {}）按了 {} 次键，走路不算。用现在的版本重新读一遍，{} 次在同一时刻（相差不到 {:.1f} 毫秒）\n因为同样的原因按下；{} 次没有出现，多出 {} 次。")]


def decide(log):
    """(the Defender, the recording's first and last moment, every key the program would press: (when, key, the blow or what it is for, the foe))."""
    d = defend.Defender(lambda: True)
    a, keys, first, t = attack.Attacker(d), [], None, 0.0
    with fights.open_log(log) as f:
        for t, rows in groupby(csv.DictReader(f), key=lambda r: r["t_perf"]):
            rows, t = [{"fg": "1", **r} for r in rows], float(t)            # older recordings do not say whether the game was in front: it was
            first, age = t if first is None else first, float(rows[0].get("age_ms") or .5)
            blow, _ = d.step(rows, lambda: age)
            if blow:
                keys.append((t, defend.button(blow.answer), blow, d.foe))
            else:
                key, why = a.step()
                if key not in ("", "walk"):
                    keys.append((t, key, why, d.foe))
    return d, first, t, keys


def compare(keys, presses):
    """(keys of a live run, those that come out again, the furthest two of a pair are apart in s, how many are new)."""
    left, apart = [(t, k, list(b.key[1:]) if isinstance(b, defend.Blow) else b) for t, k, b, _ in keys], []
    live = [(p["asked"], p["key"], p["threat"][1:] or p["branch"]) for p in presses if p["key"] != "forward"]
    for t, key, what in live:
        same = next((x for x in left if x[1:] == (key, what) and abs(x[0] - t) < .020), None)
        if same:
            left.remove(same)
            apart.append(abs(same[0] - t))
    return len(live), len(apart), max(apart, default=0.0), len(left)


def main(argv=None):
    p = argparse.ArgumentParser(description="What the program would do in a recorded fight.")
    p.add_argument("recording", nargs="?", type=Path, default=SAMPLE)
    p.add_argument("--zh", action="store_true", help="in Chinese")
    args = p.parse_args(argv)
    say, run = [pair[args.zh] for pair in TEXTS], args.recording if args.recording.is_dir() else None
    d, first, last, keys = decide(run / "session.csv" if run else args.recording)

    def row(*cells):
        print("  ".join(c + " " * (w - sum(1 + (east_asian_width(x) in "WF") for x in c)) for c, w in zip(cells, (7, 32, 16, 31, 3))).rstrip())
    print(say[0].format((", ", "、")[args.zh].join(dict.fromkeys(BOSS[k[3]][args.zh] for k in keys)), last - first, say[2 if run else 1]))
    row(say[3], say[4], "", say[5], say[6])
    for t, _, blow, foe in keys:
        if isinstance(blow, defend.Blow):
            anim, n = blow.key[3:]
            name, blows = foe.names[anim], [n for n, _ in foe.blows[anim]]
            row(f"{t - first:5.1f} s", name if args.zh else ENGLISH[name], say[7].format(blows.index(n) + 1, len(blows)) if len(blows) > 1 else "", ANSWERS[blow.answer][args.zh], ANSWERS[blow.answer][2])
    if run:
        then = json.loads((run / "record.json").read_text(encoding="utf-8"))
        n, again, apart, new = compare(keys, then["presses"])
        print(say[9].format(then["version"], n, again, max(apart * 1000, .1), n - again, new))
    else:
        rest = [b for b in d.blows.values() if b.pressed is None]
        print(say[8].format(len(d.blows) - len(rest), len(rest), sum(b.off for b in rest)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
