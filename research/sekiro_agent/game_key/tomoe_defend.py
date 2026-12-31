"""Deflect the Way of Tomoe's ordinary attacks and arrows with real presses of K, in a fight the owner fights (A3, A4).

    python tomoe_defend.py          started by the owner, in person; --check only looks, and presses nothing

The owner fights with the controller, locked on, and does everything except guarding: moving, attacking, healing, and what
the program leaves to them: perilous attacks and the Mortal Blade. Which press answers which blow or arrow, and when, is
defend.py's decision, made anew on every sample. Nothing is pressed unless the game is in front and the Way of Tomoe is locked
on, alive and near. tomoe_3004.py's thread presses the key, and press_once.py's second process releases it if this program dies.

The run ends when the owner presses Enter in this window. The recording is then read by the product's own hit analysis, which
knows nothing of the program's plans: what came of each blow, and whether one of the program's presses raised that guard.
"""
from collections import Counter, defaultdict
import csv
import ctypes
from dataclasses import asdict
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from research.sekiro_agent import replay, shadow                             # noqa: E402
from research.sekiro_agent.defend import ACTIONS, ARROWS, ENTITY, ORDINARY, Defender  # noqa: E402
from research.sekiro_agent.game_key import press_once as po                  # noqa: E402
from research.sekiro_agent.game_key.tomoe_3004 import HZ, OURS_S, Finger     # noqa: E402
from research.sekiro_agent.game_key.tomoe_3004 import WHY as SHARED          # noqa: E402
from sekiro_analysis.gamelog import fights                                   # noqa: E402

BUDGET = 3000
SAME_S = 0.1                # two readings of one blow's window agree within this
# His full HP tells the difficulty: 2,556 times the game's two factors for the save's state (SpEffect 7986-7993). The first was read
# from the game itself in A2's fight; the other three are computed.
SAVES = {22141: "双难（护符交还，钟鬼敲响）", 18211: "护符交还，没有敲钟", 17923: "护符在身，钟鬼敲响", 14377: "普通（护符在身，没有敲钟）"}


def fight(reader, finger, log, stop, clock=time.perf_counter):
    """The decisions, carried out, until stop(). Returns every blow that was announced."""
    defender = Defender()
    writer = csv.DictWriter(log, shadow.FIELDS)
    writer.writeheader()
    for rows, timing in reader.frames():
        if stop() or finger.gone:
            break
        blow, age = defender.step(rows, lambda: (clock() - timing.start) * 1000)
        if blow:
            finger.press(blow.key, blow.way)
        writer.writerows(dict(r, age_ms=age) for r in rows)
    return list(defender.blows.values())


def difficulty(log):
    """By his full HP in the recording; while he appears he has others for a moment."""
    with open(log, encoding="utf-8", newline="") as f:
        full = Counter(int(r["hpmax"]) for r in csv.DictReader(f) if r["entity"] == str(ENTITY) and r["hpmax"])
    if not full:
        return "没有遇到巴流"
    hp = full.most_common(1)[0][0]
    return next((name for known, name in SAVES.items() if abs(hp - known) <= 2), f"没认出来（巴流满血量 {hp}）")


def results(log, presses, blows):
    """Every ordinary blow and arrow that came, by the product's own analysis of the recording, with what the program did."""
    with open(log, encoding="utf-8", newline="") as f:
        zero = float(next(csv.DictReader(f))["t_perf"])
    downs = [p["down"][0] for p in presses if "down" in p]
    out = []
    for n, f in enumerate(fights.analyze(log, replay.BOSS), 1):
        for h in f.hits:
            if h.animation not in (ARROWS if h.kind == "bullet" else ORDINARY):
                continue
            opened = zero + f.start_s + h.time_s
            contact = None if h.contact_s is None else zero + f.start_s + h.contact_s
            raised = None if h.press_s is None else (contact or opened) - h.press_s
            ours = raised is not None and any(OURS_S[0] <= raised - d <= OURS_S[1] for d in downs)
            plan = next((b for b in blows if b.key[3:] == (h.animation, h.number) and abs(b.opens - opened) < SAME_S), None)
            what = ("missed him" if contact is None else "deflect" if h.response == "deflect" else "guard" if h.response == "guard" else "hit")
            out.append({"fight": n, "anim": h.animation, "blow": h.number, "at": round(opened - zero, 3), "what": what,
                        "response": h.response, "outcomes": list(h.outcomes), "by": ("program" if ours else "owner") if what == "deflect" else None,
                        "arrived": contact and round(contact - opened, 3), "raised": raised and round(raised - opened, 3), "guard": h.press,
                        "pressed": bool(plan and plan.pressed), "way": plan.way if plan else "", "why": plan.why if plan else "not seen"})
    return out


TOO_CLOSE = "离上一下太近，游戏还不让弹"
WHY = SHARED | {"staggered": "狼刚挨了打，还动不了", "far": "离得太远", "unlocked": "没有锁定", "focus": "只狼不在最前面", "releasing": "狼在收刀",
                "gap": "读取中断了一下", "late": "读得太慢", "raised": "上一次举刀还没结束", "penalty": "上一次举刀还没结束", "deflect": TOO_CLOSE,
                "ready": "来不及了", "": "他这一下比预计的早", "dead": "已经倒下了"}
WHAT = {"guard": "只是格挡", "hit": "挨打"}
NAMES = {anim: r["move_zh"].split("（")[0] for (_, anim), r in ACTIONS.items()}


def tell(rows):
    """The summary for the owner."""
    met = [r for r in rows if r["what"] != "missed him"]
    if not met:
        return "这一场没有普通攻击或箭碰到狼，没有可以统计的。"
    lines = []
    for name, unit, group in (("普通攻击", "下", ORDINARY), ("箭", "支", ARROWS)):
        by = defaultdict(Counter)
        for r in met:
            if r["anim"] in group:
                by[NAMES[r["anim"]]][r["by"] == "program"] += 1
        if by:
            ours, every = sum(c[True] for c in by.values()), sum(sum(c.values()) for c in by.values())
            lines.append(f"他的{name}有 {every} {unit}碰到了狼，程序完美弹开 {ours} {unit}（{ours / every:.0%}）。")
        if by and group is ORDINARY:
            lines.append("  " + "，".join(f"{m} {c[True]}/{sum(c.values())}" for m, c in sorted(by.items(), key=lambda kv: -sum(kv[1].values()))))
    lost = [r for r in met if r["by"] != "program"]
    for r in lost[:15]:
        why = WHY.get(r["why"], "没读清楚") if not r["pressed"] else TOO_CLOSE if r["way"] == "after_protection" else "按了，但没成"
        what = "是你自己弹开的" if r["by"] == "owner" else f"{WHAT[r['what']]}（{why}）"
        lines.append(f"  {int(r['at'] // 60)}:{r['at'] % 60:04.1f} {NAMES[r['anim']]}第 {r['blow']} {'箭' if r['anim'] in ARROWS else '下'}，{what}")
    if len(lost) > 15:
        lines.append(f"  另外还有 {len(lost) - 15} 次，记录里都有。")
    return "\n".join(lines)


def main(argv):
    print("巴流弦一郎实战：他的普通攻击和箭都由程序来弹。\n")
    eye = po.open_game("--check" in argv)
    if eye is None or "--check" in argv:
        return int(eye is None)
    print("请先确认：键盘的防御键是 K，要打的是巴流弦一郎，开打后全程锁定他。\n"
          "如果装了战技，建议先卸下：程序按防御的那一瞬间你正好出刀，会变成放战技。\n"
          "  1. 按回车，然后切回只狼，用手柄打。\n"
          "  2. 你不要按防御，其余都归你：走位、出刀、喝药，还有识破突刺、跳下段，躲开投技和不死斩。\n"
          "  3. 他拉弓时你不用躲，站着或走着就行，先别出刀、喝药或用义手。射完可能接不死斩，那一下归你躲。\n"
          "  4. 想结束就切回这个窗口按回车，等几秒看结果。\n")
    input("准备好后按回车开始。")
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    folder = po.new_folder("-defend")
    guard = po.Guard(folder)
    finger = Finger(po.Keyboard(), guard, lambda: shadow.foreground_pid() == eye.g.pid, budget=BUDGET)
    finger.start()
    ended = threading.Event()
    threading.Thread(target=lambda: (input(), ended.set()), daemon=True).start()
    print("已经开始。去打吧，打完切回来按回车。", flush=True)
    with open(folder / "session.csv", "x", encoding="utf-8", newline="") as log:
        blows = fight(shadow.GameReader(eye.g, eye.ss, HZ), finger, log, ended.is_set)
    finger.close()
    (folder / "record.json").write_text(json.dumps(
        {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "version": replay.git("describe", "--always", "--dirty"), "hz": HZ,
         "blows": [asdict(b) for b in blows], "presses": finger.done, "guard": guard.verdict()}, ensure_ascii=False), encoding="utf-8")
    print("\n正在看结果……", flush=True)
    rows = results(folder / "session.csv", finger.done, blows)
    (folder / "results.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    print(f"难度：{difficulty(folder / 'session.csv')}\n{tell(rows)}")
    if finger.gone:
        print("保底进程中途退出了，所以程序提前停下，没有再按键。")
    print("回到 Claude 那边说一声“跑完了”就行。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
