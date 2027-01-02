"""Press the keys of the fight program three times each in Sekiro: does the game take them, and how soon does Wolf begin? All but the
lock-on, which shows only with an enemy there. K with U has to give the Sakura Dance, and U right after K an ordinary blow.

    python try_keys.py              started by the owner, in person; --check only looks, and presses nothing

Same conditions and safeguards as press_once.py, checked again before every single press: the game in front, Wolf standing
still, a second process that releases the keys. Switching to another window stops it, and so do two presses of one kind that
Wolf did not answer. boss_fight.py runs only once this has passed: it plans with the guard's latency, 28 ms. In the
simulation a step or a jump that comes 90 ms later than that is still in time; a swing later than SLOWEST_MS could cost a guard.
"""
import ctypes
import gc
import json
from pathlib import Path
import random
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from research.sekiro_agent.defend import FREE_S, ON_FOOT                        # noqa: E402
from research.sekiro_agent.game_key import press_once as po                     # noqa: E402
from research.sekiro_agent.game_key.measure_delay import PATIENCE_S, PAUSE_S    # noqa: E402

ORDER = ("step back", "forward", "attack", "jump", "guard", "dance", "apart") * 3
IN_MENU = "到游戏的键盘设置里确认"
NAMES = {"step back": ("往后垫步", "S 加 L", IN_MENU + "后退是 S、垫步是 L"), "forward": ("往前走", "W", IN_MENU + "前进是 W"), "attack": ("出刀", "U", IN_MENU + "攻击是 U"),
         "jump": ("跳跃", "J", IN_MENU + "跳跃是 J"), "guard": ("防御", "K", IN_MENU + "防御是 K"), "dance": ("放樱舞", "K 加 U", "先把战技换成樱舞"),
         "apart": ("出普通的一刀", "松开 K 马上按 U", "先别去打，回到 Claude 那边说一声“试过了”")}
# Wolf's animations. With nobody locked on he turns and steps to where S points: any step but the one of a stick at rest, 213300.
BEGINS = {"step back": range(213301, 213305), "forward": ON_FOOT - {po.IDLE}, "attack": (50300000, 50300001), "jump": (201000, 201001),
          "guard": po.RAISES, "dance": (110316700,), "apart": (50300000, 50300001)}
HOLD_S = {"forward": 0.4}
QUICKEST_MS, SLOWEST_MS = 17, {"step back": 100, "forward": 200, "attack": 60, "jump": 100, "guard": 60, "dance": 100, "apart": 60}


def measure(eye, key, guard, clock=time.perf_counter, sleep=time.sleep, pause=random.uniform):
    """(one row per press, how it ended)"""
    rows = []
    while len(rows) < len(ORDER):
        if not po.wait_still(eye, pause(*PAUSE_S), clock() + PATIENCE_S, clock, sleep):
            return rows, "stopped"
        which = ORDER[len(rows)]
        try:
            if which == "apart":        # K, and U as soon after it as the fight program ever presses it
                before, _, _ = po.press_once(eye, key, guard, clock, sleep, settled=lambda _: True)
                while before and (left := before[0] + FREE_S - clock()) > 0:
                    sleep(min(left, 0.002))
            down, up, looks = po.press_once(eye, key, guard, clock, sleep, which="attack" if which == "apart" else which, hold=HOLD_S.get(which, po.HOLD_S))
        except OSError:
            return rows, "the second process had to step in"
        if down is None:                # the window changed in the last moment: nothing was pressed
            continue
        acts = po.judge(down, up, looks)["acts"]
        rows.append({"key": which, "ms": next((ms for ms, a in acts if a in BEGINS[which]), None), "acts": acts[:6], "down": down, "up": up})
        if sum(r["ms"] is None for r in rows if r["key"] == which) == 2:
            return rows, "not taken"
    return rows, "done"


def passed(rows):
    return len(rows) == len(ORDER) and all(r["ms"] is not None and QUICKEST_MS <= r["ms"] <= SLOWEST_MS[r["key"]] for r in rows)


def tell(rows, end):
    lines, dead = [], {r["key"] for r in rows if r["ms"] is None}
    for which, (name, letter, setting) in NAMES.items():
        mine = [r["ms"] for r in rows if r["key"] == which and not (which in ("dance", "apart") and dead & {"guard", "attack"})]   # made of those two
        good = sorted(ms for ms in mine if ms is not None)
        if good:
            lines.append(f"{name}（{letter}）：按了 {len(mine)} 次，狼做了 {len(good)} 次，按下后 {good[0]:.0f} 到 {good[-1]:.0f} 毫秒开始动。")
        elif mine:
            lines.append(f"{name}（{letter}）：按了 {len(mine)} 次，狼都没有{name}。请{setting}" + ("，再双击重来。" if which != "apart" else "。")
                         + ("如果已经是了，就换个能出刀的地方。" if which in ("step back", "attack") else ""))
    if passed(rows):
        lines.append("所有按键都通过了。可以直接双击“Boss实战”去打。")
    elif end == "done":
        lines.append("按键有反应，但快慢和预计的不一样，或者漏了一次。先别去打，回到 Claude 那边说一声“试过了”。")
    elif end != "not taken":
        lines.append("中途停了：切走了窗口，或者狼一直没有站稳。可以双击重来。")
    return "\n".join(lines)


def main(argv):
    import winsound
    print("试按键：往后垫步、往前走、出刀、跳跃、防御、放樱舞，还有松开防御马上出刀，各 3 次。\n")
    eye = po.open_game("--check" in argv)
    if eye is None or "--check" in argv:
        return int(eye is None)
    print("请先把战技装上樱舞。键盘设置和之前一样：攻击 U，防御 K，跳跃 J，垫步 L，前进 W，后退 S。\n"
          "然后站到没有敌人、前后都空旷、能出刀的地方（不能出刀的地方也不能垫步）。\n"
          "  1. 按回车，然后切回只狼，手离开键盘、鼠标和手柄。\n"
          "  2. 狼站着不动 3 秒后会“嘀”一声，程序开始按键，大约 1 分钟。\n"
          "     两声高音：通过了。一声低音：没通过。然后切回这里看结果。\n"
          "想中途停下，切到别的窗口就行，它不会再按。\n")
    input("准备好后按回车。")
    print("等狼站稳 3 秒 ……", flush=True)
    folder = po.new_folder("-keys")
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    guard = po.Guard(folder)
    rows, end = [], "stopped"
    if po.wait_still(eye, po.STILL_S, time.perf_counter() + po.WAIT_S):
        winsound.Beep(1000, 120)
        gc.disable()
        rows, end = measure(eye, po.Keyboard(), guard)
        gc.enable()
    for tone in ((1200, 1600) if passed(rows) else (400,)):
        winsound.Beep(tone, 180)
    (folder / "record.json").write_text(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M:%S"), "passed": passed(rows), "end": end,
                                                    "guard": guard.verdict(), "rows": rows}), encoding="utf-8")
    print("\n" + tell(rows, end))
    return int(not passed(rows))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
