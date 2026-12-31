"""Press the step key and the jump key five times each in Sekiro: does the game take them, and how soon does Wolf begin?

    python try_keys.py              started by the owner, in person; --check only looks, and presses nothing

Same conditions and safeguards as press_once.py, checked again before every single press: the game in front, Wolf standing
still, a second process that releases the key. Switching to another window stops it, and so do two presses of one key that
Wolf did not answer. tomoe_defend.py runs only once this has passed: it plans with the guard's latency, 28 ms, and in the
simulation a step or a jump that comes 90 ms later than that is still in time.
"""
import ctypes
import gc
import json
from pathlib import Path
import random
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from research.sekiro_agent.game_key import press_once as po                     # noqa: E402
from research.sekiro_agent.game_key.measure_delay import PATIENCE_S, PAUSE_S    # noqa: E402

ORDER = ("step", "jump") * 5
NAMES = {"step": ("垫步", "L"), "jump": ("跳跃", "J")}
BEGINS = {"step": range(213300, 213305), "jump": (201000, 201001)}      # Wolf's animations: GroundStep, GroundJumpReady
QUICK_MS = (17, 100)


def measure(eye, key, guard, clock=time.perf_counter, sleep=time.sleep, pause=random.uniform):
    """(one row per press, how it ended)"""
    rows = []
    while len(rows) < len(ORDER):
        if not po.wait_still(eye, pause(*PAUSE_S), clock() + PATIENCE_S, clock, sleep):
            return rows, "stopped"
        which = ORDER[len(rows)]
        try:
            down, up, looks = po.press_once(eye, key, guard, clock, sleep, which=which)
        except OSError:
            return rows, "the second process had to step in"
        if down is None:                # the window changed in the last moment: nothing was pressed
            continue
        acts = po.judge(down, up, looks)["acts"]
        rows.append({"key": which, "ms": acts[0][0] if acts and acts[0][1] in BEGINS[which] else None, "acts": acts[:6], "down": down, "up": up})
        if sum(r["ms"] is None for r in rows if r["key"] == which) == 2:
            return rows, "not taken"
    return rows, "done"


def passed(rows):
    return len(rows) == len(ORDER) and all(r["ms"] is not None and QUICK_MS[0] <= r["ms"] <= QUICK_MS[1] for r in rows)


def tell(rows, end):
    lines = []
    for which, (name, letter) in NAMES.items():
        mine = [r["ms"] for r in rows if r["key"] == which]
        good = sorted(ms for ms in mine if ms is not None)
        if good:
            lines.append(f"{name}（{letter}）：按了 {len(mine)} 次，狼做了 {len(good)} 次，按下后 {good[0]:.0f} 到 {good[-1]:.0f} 毫秒开始动。")
        elif mine:
            lines.append(f"{name}（{letter}）：按了 {len(mine)} 次，狼都没有{name}。请到游戏的键盘设置里把{name}改成 {letter}，再双击重来。"
                         + ("如果已经是 L，就换个能出刀的地方。" if which == "step" else ""))
    if passed(rows):
        lines.append("两个键都通过了。可以直接双击“巴流实战”去打。")
    elif end == "done":
        lines.append("按键有反应，但快慢和预计的不一样。先别去打，回到 Claude 那边说一声“试过了”。")
    elif end != "not taken":
        lines.append("中途停了：切走了窗口，或者狼一直没有站稳。可以双击重来。")
    return "\n".join(lines)


def main(argv):
    import winsound
    print("试两个键：垫步 L 和跳跃 J，各按 5 次。\n")
    eye = po.open_game("--check" in argv)
    if eye is None or "--check" in argv:
        return int(eye is None)
    print("请先在游戏的键盘设置里改好：垫步 = L，跳跃 = J，防御还是 K。\n"
          "然后站到没有敌人、周围空旷、能出刀的地方（不能出刀的地方也不能垫步）。\n"
          "  1. 按回车，然后切回只狼，手离开键盘、鼠标和手柄。\n"
          "  2. 狼站着不动 3 秒后会“嘀”一声，程序开始轮流按 L 和 J，大约半分钟。\n"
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
