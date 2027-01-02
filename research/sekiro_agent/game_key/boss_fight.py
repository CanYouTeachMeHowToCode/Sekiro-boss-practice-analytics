"""Fight a boss with real presses (A3-A10): the Way of Tomoe, castle Genichiro, Sword Saint Isshin or Owl (Father), whoever of foes.py is there. K
deflects his ordinary blows and his shots, L steps into his thrusts (Mikiri) and out of what no guard stops, J jumps over his sweeps and off his
head, S with L steps back out of the middle of the seven and away from his grab, W with L forward past what leaves him open behind it. K with U
is the Sakura Dance, which catches his lightning. I locks on to him, U strikes and gives the deathblows, W walks up to him.

    python boss_fight.py            started by the owner, in person; --check only looks, and presses nothing

The owner goes in and lays the controller down; reviving is theirs, and nobody drinks. Which press answers which attack, and when, is
defend.py's decision, everything else attack.py's, both made anew on every sample. Nothing is pressed unless the game is in front and
one of these bosses is there and alive, and without a lock-on nothing but what answers his blows, I, a step towards him and a deathblow.
tomoe_3004.py's thread presses the keys, and press_once.py's second process releases them if this program dies. try_keys.py must have passed.

The run ends when the owner presses Enter in this window. The recording is then read by the product's own hit analysis, which
knows nothing of the program's plans: what came of each attack, and whether one of the program's presses was behind it.
"""
from collections import Counter, defaultdict
import csv
import ctypes
from dataclasses import asdict
import functools
import json
import math
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from research.sekiro_agent import foes, replay, shadow                       # noqa: E402
from research.sekiro_agent.attack import BOUNCE, BROKEN, Attacker            # noqa: E402
from research.sekiro_agent.defend import Defender, button                    # noqa: E402
from research.sekiro_agent.game_key import press_once as po                  # noqa: E402
from research.sekiro_agent.game_key.tomoe_3004 import HZ, OURS_S, Finger     # noqa: E402
from research.sekiro_agent.game_key.tomoe_3004 import WHY as SHARED          # noqa: E402
from research.sekiro_agent.game_key.try_keys import ORDER                    # noqa: E402
from sekiro_analysis.gamelog import fights, responses                        # noqa: E402

BUDGET = 6000
LOOK_S = 0.25               # how soon a body that has just appeared is seen: castle Genichiro shoots a second after he does
SAME_S = 0.1                # two readings of one blow's window agree within this
BEFORE_S = 0.7              # a step or a jump begun this long before a window was still for that attack
MOVE_S = (0.017, 0.105)     # a step or a jump that begins this long after a press is that press's: try_keys.py's limit, seen at 120 Hz
SIDEWAYS = range(213302, 213305)                # steps back, left and right: none of them counters a thrust
STRUCK_S = 0.7                                  # a blow of Wolf's lands, or is thrown back, this long after its beginning at most
KICKED_S = 0.75                                 # a kick lands this long after its beginning at most
LOCKED_S = 0.3                                  # the lock-on shows this long after its key at most
CLASH = dict.fromkeys(range(50140000, 50160000), "clash")           # his guard or deflect throws Wolf's sword back
# The Sakura Dance (樱舞) as Wolf begins it, and the effect it keeps on him for as long as it is the combat art he has equipped (EquipParamWeapon
# 7700). The status recordings of 2026-12-18 and 19 show that effect, and that of another art after he had changed it.
DANCE, EQUIPPED = 110316700, 141000
# What Wolf begins, by its animation. The steps up from the ground are steps too; the second part of a blow is no beginning.
BEGAN = {a: "step" for a, (_, cls, _) in responses.wolf_classes().items() if cls == "step"} | \
    {a: "attack" for a, (state, cls, _) in responses.wolf_classes().items() if cls.startswith("own_attack") and "Release" not in state} | \
    CLASH | dict.fromkeys((201000, 201001, *range(201100, 201108)), "jump") | {213100: "kick", DANCE: "dance"} | dict.fromkeys(BOUNCE, "bounce")
BODIES = {str(e): f for e, f in foes.BODIES.items()}              # his own and those of who strikes beside him
HIS = {str(f.entity) for f in foes.FOES}


def has_dance(eye):
    """Whether the Sakura Dance is the combat art Wolf has equipped, by the effects on him. Reading only."""
    import game_status                          # next to the reader of the game, which open_game() has found
    wolf = eye.g.chain(eye.ss.PLAYER_CHR)
    effects = game_status.read_effects(eye.g, wolf)[0] if wolf else None
    return EQUIPPED in {e for e, _ in effects or ()}


def fight(reader, finger, log, stop, clock=time.perf_counter, dances=lambda: False):
    """The decisions, carried out, until stop(). dances(): whether the Sakura Dance is equipped. Returns every blow that was announced."""
    defender = Defender(dances)
    attacker = Attacker(defender)
    writer = csv.DictWriter(log, shadow.FIELDS)
    writer.writeheader()
    for rows, timing in reader.frames():
        if stop() or finger.gone:
            break
        blow, age = defender.step(rows, lambda: (clock() - timing.start) * 1000)
        if blow:
            finger.press(blow.key, blow.way, button(blow.answer))
        else:
            act, why = attacker.step()
            if act not in ("", "walk"):
                finger.press((), why, act)
            finger.walk(act == "walk")
        writer.writerows(dict(r, age_ms=age) for r in rows)
    finger.walk(False)
    return list(defender.blows.values())


def difficulty(log):
    """Who was there and how hard he was, by the full HP of the first body of each boss; he can have others while he appears and in later phases."""
    full = {}
    with open(log, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["entity"] in HIS and r["hpmax"]:
                full.setdefault(BODIES[r["entity"]], Counter())[int(r["hpmax"])] += 1
    out = {}
    for foe, seen in full.items():
        hp = max(seen, key=lambda x: (any(abs(x - known) <= 2 for known in foe.full_hp), seen[x]))
        out.setdefault(foe.name, next((name for known, name in zip(foe.full_hp, foes.SAVES) if abs(hp - known) <= 2), f"难度没认出来（满血量 {hp}）"))
    return "；".join(f"{name}，{hard}" for name, hard in out.items()) or "没有遇到会打的 Boss"


def moved(log):
    """What Wolf began in the recording: [(when, "step", "jump", "attack", "clash", "kick", "bounce" or "dance", the animation)]"""
    out, before = [], []
    with open(log, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["who"] == "wolf" and r["raw"]:
                now = fights.entries(r["raw"])
                out += [(float(r["t_perf"]), BEGAN[a], a) for a in fights.started(before, now) if before and a in BEGAN]
                before = now
    return out


@functools.lru_cache
def analysed(log):
    """Every fight in the recording with its boss, in order."""
    with open(log, encoding="utf-8", newline="") as f:
        here = {r["entity"] for r in csv.DictReader(f)} & HIS
    found = {BODIES[e].boss.slug: BODIES[e].boss for e in sorted(here)}
    return sorted(((boss, f) for boss in found.values() for f in fights.analyze(log, boss)), key=lambda x: x[1].start_s)


def body(boss, phase):
    """The body he fought in, in this phase."""
    char = next(c for c, first, last in boss.phases if first <= phase <= last)
    return next(f for f in foes.FOES if f.boss.slug == boss.slug and f.character == char)


def fought(log, presses):
    """One row for every fight: how long it took, whether he was beaten, each time Wolf lost HP and the attack he had begun last, and what came of
    the program's own blows, kicks and dances."""
    zero, was, hurt, broken, struck, begun = None, {}, [], [], [], []
    with open(log, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            zero = float(r["t_perf"]) if zero is None else zero
            if r["entity"] in BODIES and r["raw"]:
                t, now, left = float(r["t_perf"]), fights.entries(r["raw"]), int(r["hp"] or 0)
                before, hp = was.get(r["entity"], ([], 0))
                began = fights.started(before, now) if before else []
                broken += [t for a in began if a in BROKEN]
                begun += [(t, BODIES[r["entity"]].names[a]) for a in began if a in BODIES[r["entity"]].names]
                hurt += [t] if 0 < left < hp and r["entity"] in HIS else []
                struck += [t] if 1 < left <= hp - fights.REVERSAL_SHARE * int(r["hpmax"] or 0) else []
                was[r["entity"]] = now, left
    moves = moved(log)

    def when(what):
        return [m[0] for m in moves if m[1] == what]

    def ours(what, key):
        """Those that one of the program's presses began."""
        downs = [p["down"][0] for p in presses if p["key"] == key and "down" in p]
        return [t for t in when(what) if any(MOVE_S[0] <= t - d <= MOVE_S[1] for d in downs)]
    blows, kicks, dances, clashes, bounces = ours("attack", "attack"), ours("kick", "jump"), ours("dance", "dance"), when("clash"), when("bounce")
    out = []
    for n, (boss, f) in enumerate(analysed(log), 1):
        start, end = zero + f.start_s, zero + f.start_s + f.duration_s
        came = Counter("hurt" if any(t < x <= t + STRUCK_S for x in hurt) else "clash" if any(t < x <= t + STRUCK_S for x in clashes) else "missed"
                       for t in blows if start <= t <= end)
        lost = [[round(start - zero + s, 1), old - new, next((name for t, name in reversed(begun) if t <= start + s), "")] for s, old, new in f.hp_drops]
        out.append({"fight": n, "boss": body(boss, 1).name, "seconds": round(f.duration_s, 1), "won": f.won, "drops": len(f.hp_drops), "lost": lost,
                    "broken": sum(start <= t <= end for t in broken), "kicks": sum(start <= t <= end for t in kicks),
                    "landed": sum(start <= t <= end and any(t < x <= t + KICKED_S for x in bounces) for t in kicks),
                    "sent": sum(start <= t <= end and any(t < x <= t + fights.SENT_WITHIN for x in struck) for t in dances), **came})
    return out


def lock_key_dead(log, presses):
    """Whether the lock-on key went down again and again and never locked on at the first try. A later one can be the owner's doing: it goes
    down every .3 s until somebody does. And when Owl comes back from nowhere, he is often out of sight at first."""
    downs = [p["down"][0] for p in presses if p["key"] == "lock" and "down" in p]
    first = [d for before, d in zip([-math.inf, *downs], downs) if d - before > 2]
    with open(log, encoding="utf-8", newline="") as f:
        held = [float(r["t_perf"]) for r in csv.DictReader(f) if r["entity"] in BODIES and r["locked"] == "1"]
    return len(downs) >= 5 and not any(0 < t - d <= LOCKED_S for t in held for d in first)


CLEAR = {"jump": "jump", "dodge": "dodge", "slip": "dodge", "through": "dodge"}     # what the analysis calls an answer that let the blow pass


def results(log, presses, blows):
    """Every attack that came, blow by blow, by the product's own analysis of the recording, with what the program did."""
    with open(log, encoding="utf-8", newline="") as f:
        zero = float(next(csv.DictReader(f))["t_perf"])
    moves, out = moved(log), []
    for n, (boss, f) in enumerate(analysed(log), 1):
        for h in f.hits:
            foe = body(boss, h.phase)
            opened = zero + f.start_s + h.time_s
            contact = None if h.contact_s is None else zero + f.start_s + h.contact_s
            plan = min((b for b in blows if b.key[1] in {x.entity for x in (foe, *foe.helpers)} and b.key[3] == h.animation and abs(b.opens - opened) < SAME_S),
                       key=lambda b: abs(b.opens - opened), default=None)
            foe = foes.BODIES[plan.key[1]] if plan else foe             # the analysis does not say whose it was
            if h.animation not in foe.blows or plan is None and (h.kind == "bullet") != ((h.animation, h.number) in foe.speed):
                continue
            if h.number not in dict(foe.blows[h.animation]) and (contact is None or plan is None):
                continue                            # left out of foes.py: it costs nothing, or one answer serves for it and the blow beside it
            number = plan.key[4] if plan else h.number
            answer = foe.answers(h.animation, number) if plan is None else "back" if plan.way == "back" else plan.answer     # one step for two blows
            key = button(answer)
            if key == "guard":                      # when his guard, step or jump began, and its animation
                began, anim = None if h.press_s is None else (contact or opened) - h.press_s, h.press
            else:
                until = contact or max(opened + SAME_S, plan.hi if plan else 0)          # a shot has to fly
                last = [m for m in moves if m[1] == key.split()[0] and opened - BEFORE_S < m[0] <= until][-1:]
                began, anim = (last[0][0], last[0][2]) if last else (None, None)
            soon, late = OURS_S if key == "guard" else MOVE_S
            ours = began is not None and any(soon <= began - p["down"][0] <= late for p in presses if "down" in p and p["key"] == key)
            timed = answer == "back" or plan and plan.lo - plan.opens > 1      # his firecrackers: the analysis looks for no step so long after the throw
            clear = contact is None and (timed and began is not None or CLEAR.get(answer) == h.response) or \
                answer == "dance" and h.response in ("lightning", "combat_art") and not {"damage", "death"} & set(h.outcomes)
            what = (answer if clear else "missed him" if contact is None
                    else h.response if h.response in ("deflect", "guard", "mikiri") else "hit")
            out.append({"fight": n, "entity": str(foe.entity), "anim": h.animation, "blow": number, "at": round(opened - zero, 3), "what": what,
                        "response": h.response, "outcomes": list(h.outcomes),
                        "by": None if what not in OWN else "program" if ours else "owner",
                        "arrived": contact and round(contact - opened, 3), "began": began and round(began - opened, 3), "with": anim,
                        "pressed": bool(plan and plan.pressed), "way": plan.way if plan else "", "why": plan.why if plan else "not seen",
                        "late": plan.late if plan else ""})
    return out


WHY = {k: v.replace("你", "狼") for k, v in SHARED.items()} | {
                "staggered": "狼刚挨了打，还动不了", "far": "离得太远", "unlocked": "没有锁定", "focus": "只狼不在最前面", "releasing": "狼在收刀",
                "gap": "读取中断了一下", "late": "读得太慢", "raised": "上一次举刀还没结束", "penalty": "上一次举刀还没结束", "deflect": "离上一下太近，来不及",
                "ready": "来不及了", "": "他这一下比预计的早", "dead": "已经倒下了"}
WHAT = {"guard": "只是格挡", "hit": "挨打", "missed him": "没识破，也没碰到狼"}
OWN = {"deflect": "是你自己弹开的", "mikiri": "是你自己识破的", "jump": "是你自己跳过的", "dodge": "是你自己躲开的", "slip": "是你自己躲开的",
       "through": "是你自己躲开的", "back": "是你自己退开的", "dance": "是你自己接住的"}
KINDS = {"step": "突刺", "jump": "下段", "dodge": "不死斩"}         # his grab and the like go by their own names


def clock(s):
    return f"{int(s // 60)}:{s % 60:04.1f}"


def answered(r):
    """How this attack of his is answered: "guard", or step, jump, dodge, slip, through, back, dance, held."""
    return BODIES[r["entity"]].answers(r["anim"], r["blow"])


def shot(r):
    foe = BODIES[r["entity"]]
    return (r["anim"], r["blow"]) in foe.speed and r["anim"] not in foe.perilous


def perilous(r):
    return answered(r) != "guard" and not shot(r)


def called(r):
    return BODIES[r["entity"]].names[r["anim"]]


def which(r):
    """Which blow of its attack."""
    return f"第 {r['blow']} {BODIES[r['entity']].shots[2] if shot(r) else '下'}"


def mixed(r):
    """Whether the blows of this attack are answered in different ways."""
    foe = BODIES[r["entity"]]
    return len({foe.answers(r["anim"], n) for n, _ in foe.blows[r["anim"]]}) > 1


def reason(r):
    """Why the program's answer to this one did not come off."""
    words = WHY if button(answered(r)) == "guard" else WHY | {"deflect": "离上一下太近，狼还动不了"}
    if r["way"] == "held":
        return "没有按，等的是游戏自己举的那一次，没挡住"
    if not r["pressed"]:
        return words.get(r["why"], "没读清楚")
    if r["with"] in SIDEWAYS and answered(r) == "step":
        return "左摇杆没松开，垫步垫歪了"
    if r["late"] in ("deflect", "protected"):
        return "离上一下太近，没赶上"
    if not r["late"]:
        return "按了，但没成"
    return "按晚了" if r["late"] == "ready" else f"{words[r['late']]}，按晚了"


def tell_fights(rows):
    return "\n".join(f"第 {r['fight']} 局，{r['boss']}：{round(r['seconds']) // 60} 分 {round(r['seconds']) % 60} 秒，{'赢了' if r['won'] else '没有打完或没有赢'}，"
                     f"{'掉血 ' + str(r['drops']) + ' 次' if r['drops'] else '一次都没掉血'}。"
                     f"程序出刀 {sum(r.get(k, 0) for k in ('hurt', 'clash', 'missed'))} 次：砍中 {r.get('hurt', 0)}，被他挡开 {r.get('clash', 0)}，"
                     f"落空 {r.get('missed', 0)}。踩头 {r['kicks']} 次，踩中 {r['landed']} 次。打破架势 {r['broken']} 次。"
                     + f"把雷打回去 {r.get('sent', 0)} 次。" * (r.get("sent", 0) > 0)
                     + ("\n  掉血：" + "，".join(f"{clock(t)} {hp}（{name or '他没有出招'}）" for t, hp, name in r["lost"]) if r.get("lost") else "") for r in rows)


def tell(rows):
    """The summary for the owner: what he did, and what the program did about it."""
    met = [r for r in rows if r["what"] != "missed him" or r["pressed"] and answered(r) == "step"]
    if not met:
        return "这一场他没有碰到狼，没有可以统计的。"
    lines = []
    for name, unit, *_ in dict.fromkeys([("普通攻击", "下"), *(BODIES[r["entity"]].shots for r in met if shot(r))]):
        by = defaultdict(Counter)
        for r in met:
            if not perilous(r) and (BODIES[r["entity"]].shots[0] if shot(r) else "普通攻击") == name and r["what"] not in ("back", "slip", "through"):
                by[called(r) + which(r) * (mixed(r) and not shot(r))][r["by"] == "program"] += 1
        if by:
            ours, every = sum(c[True] for c in by.values()), sum(sum(c.values()) for c in by.values())
            lines.append(f"他的{name}有 {every} {unit}碰到了狼，程序完美弹开 {ours} {unit}（{ours / every:.0%}）。")
        if by and name == "普通攻击":
            lines.append("  " + "，".join(f"{m} {c[True]}/{sum(c.values())}" for m, c in sorted(by.items(), key=lambda kv: -sum(kv[1].values()))))
    if n := sum(r["what"] == "back" and r["by"] == "program" and not perilous(r) for r in met):
        lines.append(f"飞渡浮舟的第三、四下，程序垫步退开了 {n} 下。")
    for (attack, blow, _, unit, one), n in Counter((called(r), r["blow"], *BODIES[r["entity"]].shots) for r in met
                                                   if shot(r) and r["what"] in ("slip", "through") and r["by"] == "program").items():
        lines.append(f"{attack}的第{'一二三四五六七'[blow - 1]}{one}，程序垫步躲开了 {n} {unit}。")
    for answer, done in (("step", "识破"), ("jump", "跳过"), ("dodge", "躲开"), ("back", "躲开"), ("slip", "躲开"), ("through", "躲开")):
        came = defaultdict(list)
        for r in met:
            if perilous(r) and answered(r) == answer:
                came[r["entity"] in HIS and KINDS.get(answer) or called(r).removeprefix("危·")].append(r["by"] == "program")
        lines += [f"他的{name}来了 {len(x)} 次，程序{done} {sum(x)} 次。" for name, x in came.items()]
    if thunder := [(r["what"], r["by"]) for r in met if answered(r) == "dance"]:
        caught, out = (thunder.count((what, "program")) for what in ("dance", "slip"))
        lines.append(f"他的雷来了 {len(thunder)} 次，程序用樱舞接住 {caught} 次，垫步躲开 {out} 次。")
    lost = [r for r in met if r["by"] != "program"]
    for r in lost[:15]:
        what = OWN[r["what"]] if r["by"] == "owner" else f"{WHAT[r['what']]}（{reason(r)}）"
        lines.append(f"  {clock(r['at'])} {called(r)}{'' if perilous(r) else which(r)}，{what}")
    if len(lost) > 15:
        lines.append(f"  另外还有 {len(lost) - 15} 次，记录里都有。")
    return "\n".join(lines)


def keys_tried():
    """Whether try_keys.py has passed on this computer, with every key it tries now."""
    records = (json.loads(p.read_text(encoding="utf-8")) for p in po.home().glob("*-keys/record.json"))
    return any(r["passed"] and {x["key"] for x in r["rows"]} >= set(ORDER) for r in records)


def main(argv):
    print(f"Boss 实战：防守和进攻都由程序来。现在会打的：{'、'.join(dict.fromkeys(f.name for f in foes.FOES))}。\n")
    eye = po.open_game("--check" in argv)
    if eye is None:
        return 1
    print("战技是樱舞：苇名弦一郎和剑圣苇名一心的雷都会用它接。" if has_dance(eye) else
          "战技不是樱舞：苇名弦一郎和剑圣苇名一心的雷会改用垫步躲，那样有时躲不掉。最好先去装上樱舞，装好不用重开这个窗口。")
    if "--check" in argv:
        return 0
    if not keys_tried():
        print("请先双击桌面上的“试按键”，通过以后再来打。")
        return 1
    print("请先确认：要打的是上面这几位（不是“心中的”那几位，义父也不是天守阁上的枭）；打苇名弦一郎和剑圣苇名一心时战技装樱舞；\n"
          "键盘设置和试按键时一样，“锁定”是 I。\n"
          "  1. 按回车，切回只狼，用手柄进场，然后放下手柄，也别碰键盘和鼠标。\n"
          "     从他出现的那一刻起，锁定、走位、出刀、防御、垫步、跳跃和每一次忍杀都由程序来。换阶段时有过场的话，你可以用手柄跳过，再放下。\n"
          "  2. 要是他走到面前了还没有锁定，就是锁定键没有生效。你自己锁定一下，程序会接着打。\n"
          "  3. 不用喝药。要是狼倒下了，你来复活，再放下手柄。\n"
          "  4. 想随时停下，切回这个窗口就行，它不会再按（取消锁定停不下来，它会自己锁回去）。\n"
          "     按回车就结束，等几秒看结果。\n")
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
        blows = fight(shadow.GameReader(eye.g, eye.ss, HZ, look_s=LOOK_S), finger, log, ended.is_set, dances=lambda: has_dance(eye))
    finger.close()
    (folder / "record.json").write_text(json.dumps(
        {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "version": replay.git("describe", "--always", "--dirty"), "hz": HZ,
         "blows": [asdict(b) for b in blows], "presses": finger.done, "guard": guard.verdict()}, ensure_ascii=False), encoding="utf-8")
    print("\n正在看结果……", flush=True)
    log = folder / "session.csv"
    rows, all_fights = results(log, finger.done, blows), fought(log, finger.done)
    (folder / "results.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    (folder / "fights.json").write_text(json.dumps(all_fights), encoding="utf-8")
    print(f"难度：{difficulty(log)}\n{tell_fights(all_fights)}\n{tell(rows)}")
    if lock_key_dead(log, finger.done):
        print("程序按了很多次锁定键，几乎都没有反应。请到键盘设置里确认“锁定”是 I。")
    if finger.gone:
        print("保底进程中途退出了，所以程序提前停下，没有再按键。")
    print("回到 Claude 那边说一声“跑完了”就行。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
