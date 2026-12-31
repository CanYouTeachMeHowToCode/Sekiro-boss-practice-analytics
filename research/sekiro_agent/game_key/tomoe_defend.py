"""Answer the Way of Tomoe's attacks with real presses, in a fight the owner fights (A3, A4): K deflects his ordinary blows and
arrows, L steps into his thrusts (Mikiri) and out of his Mortal Blade, J jumps over his sweeps.

    python tomoe_defend.py          started by the owner, in person; --check only looks, and presses nothing

The owner fights with the controller, locked on, and does everything else: moving, attacking, healing, and what the program
leaves to them, his grab. Which press answers which attack, and when, is defend.py's decision, made anew on every sample. Nothing
is pressed unless the game is in front and the Way of Tomoe is locked on, alive and near. tomoe_3004.py's thread presses the keys,
and press_once.py's second process releases them if this program dies. try_keys.py must have passed.

The run ends when the owner presses Enter in this window. The recording is then read by the product's own hit analysis, which
knows nothing of the program's plans: what came of each attack, and whether one of the program's presses was behind it.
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
from research.sekiro_agent.defend import ACTIONS, ANSWER, ARROWS, ENTITY, ORDINARY, Defender, button  # noqa: E402
from research.sekiro_agent.game_key import press_once as po                  # noqa: E402
from research.sekiro_agent.game_key.tomoe_3004 import HZ, OURS_S, Finger     # noqa: E402
from research.sekiro_agent.game_key.tomoe_3004 import WHY as SHARED          # noqa: E402
from sekiro_analysis.gamelog import fights, responses                        # noqa: E402

BUDGET = 3000
SAME_S = 0.1                # two readings of one blow's window agree within this
BEFORE_S = 0.7              # a step or a jump begun this long before a window was still for that attack
MOVE_S = (0.017, 0.105)     # a step or a jump that begins this long after a press is that press's: try_keys.py's limit, seen at 120 Hz
SIDEWAYS = range(213302, 213305)                # steps back, left and right: none of them counters a thrust
BEGAN = {a: "step" for a, (_, cls, _) in responses.wolf_classes().items() if cls == "step"} | \
    dict.fromkeys((201000, 201001, *range(201100, 201108)), "jump")             # the steps up from the ground are steps too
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
            finger.press(blow.key, blow.way, button(blow.answer))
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


def moved(log):
    """Every step and jump Wolf began in the recording: [(when, "step" or "jump", the animation)]"""
    out, before = [], []
    with open(log, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["who"] == "wolf" and r["raw"]:
                now = fights.entries(r["raw"])
                out += [(float(r["t_perf"]), BEGAN[a], a) for a in fights.started(before, now) if before and a in BEGAN]
                before = now
    return out


def results(log, presses, blows):
    """Every attack that came, blow by blow, by the product's own analysis of the recording, with what the program did."""
    with open(log, encoding="utf-8", newline="") as f:
        zero = float(next(csv.DictReader(f))["t_perf"])
    moves, out = moved(log), []
    for n, f in enumerate(fights.analyze(log, replay.BOSS), 1):
        for h in f.hits:
            if h.animation not in (ARROWS if h.kind == "bullet" else ORDINARY | ANSWER):
                continue
            opened = zero + f.start_s + h.time_s
            contact = None if h.contact_s is None else zero + f.start_s + h.contact_s
            answer = ANSWER.get(h.animation, "guard")
            key = button(answer)
            if key == "guard":                      # when his guard, step or jump began, and its animation
                began, anim = None if h.press_s is None else (contact or opened) - h.press_s, h.press
            else:
                last = [m for m in moves if m[1] == key and opened - BEFORE_S < m[0] <= (contact or opened + SAME_S)][-1:]
                began, anim = (last[0][0], last[0][2]) if last else (None, None)
            soon, late = OURS_S if key == "guard" else MOVE_S
            ours = began is not None and any(soon <= began - p["down"][0] <= late for p in presses if "down" in p and p["key"] == key)
            plan = next((b for b in blows if b.key[3:] == (h.animation, h.number) and abs(b.opens - opened) < SAME_S), None)
            what = (answer if contact is None and answer in ("jump", "dodge") and answer == h.response else "missed him" if contact is None
                    else h.response if h.response in ("deflect", "guard", "mikiri") else "hit")
            out.append({"fight": n, "anim": h.animation, "blow": h.number, "at": round(opened - zero, 3), "what": what,
                        "response": h.response, "outcomes": list(h.outcomes),
                        "by": None if what not in OWN else "program" if ours else "owner",
                        "arrived": contact and round(contact - opened, 3), "began": began and round(began - opened, 3), "with": anim,
                        "pressed": bool(plan and plan.pressed), "way": plan.way if plan else "", "why": plan.why if plan else "not seen",
                        "late": plan.late if plan else ""})
    return out


WHY = SHARED | {"staggered": "狼刚挨了打，还动不了", "far": "离得太远", "unlocked": "没有锁定", "focus": "只狼不在最前面", "releasing": "狼在收刀",
                "gap": "读取中断了一下", "late": "读得太慢", "raised": "上一次举刀还没结束", "penalty": "上一次举刀还没结束", "deflect": "离上一下太近，来不及",
                "ready": "来不及了", "": "他这一下比预计的早", "dead": "已经倒下了"}
WHAT = {"guard": "只是格挡", "hit": "挨打", "missed him": "没识破，也没碰到狼"}
OWN = {"deflect": "是你自己弹开的", "mikiri": "是你自己识破的", "jump": "是你自己跳过的", "dodge": "是你自己躲开的"}
NAMES = {anim: r["move_zh"].split("（")[0] for (_, anim), r in ACTIONS.items()}


def reason(r):
    """Why the program's answer to this one did not come off."""
    words = WHY | {"deflect": "离上一下太近，狼还动不了"} if r["anim"] in ANSWER else WHY
    if not r["pressed"]:
        return words.get(r["why"], "没读清楚")
    if r["with"] in SIDEWAYS and ANSWER.get(r["anim"]) == "step":
        return "左摇杆没松开，垫步垫歪了"
    if r["late"] in ("deflect", "protected"):
        return "离上一下太近，没赶上"
    if not r["late"]:
        return "按了，但没成"
    return "按晚了" if r["late"] == "ready" else f"{words[r['late']]}，按晚了"


def tell(rows):
    """The summary for the owner."""
    met = [r for r in rows if r["what"] != "missed him" or r["pressed"] and ANSWER.get(r["anim"]) == "step"]
    if not met:
        return "这一场他没有碰到狼，没有可以统计的。"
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
    for name, done, answer in (("突刺", "识破", "step"), ("下段", "跳过", "jump"), ("不死斩", "躲开", "dodge")):
        came = [r["by"] == "program" for r in met if ANSWER.get(r["anim"]) == answer]
        if came:
            lines.append(f"他的{name}来了 {len(came)} 次，程序{done} {sum(came)} 次。")
    lost = [r for r in met if r["by"] != "program"]
    for r in lost[:15]:
        what = OWN[r["what"]] if r["by"] == "owner" else f"{WHAT[r['what']]}（{reason(r)}）"
        which = "" if r["anim"] in ANSWER else f"第 {r['blow']} {'箭' if r['anim'] in ARROWS else '下'}"
        lines.append(f"  {int(r['at'] // 60)}:{r['at'] % 60:04.1f} {NAMES[r['anim']]}{which}，{what}")
    if len(lost) > 15:
        lines.append(f"  另外还有 {len(lost) - 15} 次，记录里都有。")
    return "\n".join(lines)


def keys_tried():
    """Whether try_keys.py has passed on this computer."""
    return any(json.loads(p.read_text(encoding="utf-8"))["passed"] for p in po.home().glob("*-keys/record.json"))


def main(argv):
    print("巴流弦一郎实战：他的普通攻击、箭、突刺、下段和不死斩都由程序来应付。\n")
    eye = po.open_game("--check" in argv)
    if eye is None or "--check" in argv:
        return int(eye is None)
    if not keys_tried():
        print("请先双击桌面上的“试垫步和跳跃”，通过以后再来打。")
        return 1
    print("请先确认：要打的是巴流弦一郎，开打后全程锁定他。键盘上防御是 K，跳跃是 J，垫步是 L。\n"
          "如果装了战技，建议先卸下：程序按防御的那一瞬间你正好出刀，会变成放战技。\n"
          "  1. 按回车，然后切回只狼，用手柄打。走位、出刀、喝药归你，你不要按防御。\n"
          "     喝药时离他 5 米以上：他看到你喝药，多半马上跃起突刺，离得近会来不及垫步。\n"
          "  2. 看到红色的“危”，或者他用不死斩：松开左摇杆，不出刀，不冲刺，也不按垫步和跳跃。\n"
          "     突刺由程序识破，下段由程序跳过，不死斩由程序垫步躲开。跳起来以后，你可以自己再按一次跳跃去踩他。\n"
          "     不死斩常常连着两刀，隔约 2 秒。躲开第一刀后想出刀，就马上出一刀，不要连砍。\n"
          "  3. 他的投技（也会亮“危”）还是归你，自己躲。\n"
          "  4. 他拉弓时你不用躲，站着或走着就行，先别出刀、喝药或用义手。\n"
          "  5. 想结束就切回这个窗口按回车，等几秒看结果。\n")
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
