"""Press K thirty times in Sekiro and measure how long Wolf takes to raise his guard.

    python measure_delay.py         started by the owner, in person; --check only looks, and presses nothing

Same conditions and safeguards as press_once.py, checked again before every single press: the game in front, Wolf
standing still, a second process that releases the key. The pauses are random, so that the presses fall anywhere between
two frames of the game. Switching to another window stops it, and so do three presses in a row without a guard.
"""
import ctypes
import gc
import json
from pathlib import Path
import random
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from research.sekiro_agent.game_key import press_once as po     # noqa: E402

PRESSES = 30
PAUSE_S = (0.4, 0.9)
PATIENCE_S = 15.0           # Wolf not standing still, or the game not in front, for this long: the owner wants to stop


class Settled:
    """True once Wolf, having raised his guard, stands again."""

    def __init__(self):
        from research.sekiro_agent.wolf_state import WolfTracker
        self.tracker, self.raised = WolfTracker(), False

    def __call__(self, look):
        w = po.step(self.tracker, look)
        self.raised = self.raised or w.state == "raised"
        return self.raised and w.state == "ready" and w.anim == po.IDLE


def frames_after(start, looks):
    """When the game wrote Wolf's record, in ms after `start`: once per frame of the game. Writes less than 6 ms apart
    belong to one frame (a frame takes 16.7)."""
    out, prev = [], looks[0][2]
    for t, _, raw, _ in looks[1:]:
        if raw != prev and t > start:
            ms = (t - start) * 1000
            if not out or ms - out[-1] > 6:
                out.append(round(ms, 2))
        prev = raw
    return out


def measure(eye, key, guard, clock=time.perf_counter, sleep=time.sleep, pause=random.uniform, progress=lambda n: None):
    """(one row per press, how it ended)"""
    rows = []
    while len(rows) < PRESSES:
        if not po.wait_still(eye, pause(*PAUSE_S), clock() + PATIENCE_S, clock, sleep):
            return rows, "stopped"
        try:
            down, up, looks = po.press_once(eye, key, guard, clock, sleep, Settled())
        except OSError:
            return rows, "the second process had to step in"
        if down is None:                # the window changed in the last moment: nothing was pressed
            continue
        row = dict(po.judge(down, up, looks), down=down, up=up, frames=frames_after(down[0], looks)[:8],
                   looks=[x for i, x in enumerate(looks) if i == 0 or x[1:] != looks[i - 1][1:]])
        if "raise_ms" in row:
            row["raise_frame"] = sum(f <= row["raise_ms"] + 0.1 for f in row["frames"])
        rows.append(row)
        progress(len(rows))
        if len(rows) >= 3 and all(r["result"] != "accepted" for r in rows[-3:]):
            return rows, "three presses in a row without a guard"
    return rows, "done"


def summary(rows):
    good = [r for r in rows if r["result"] == "accepted"]
    out = {"presses": len(rows), "accepted": len(good), "other": sorted(r["result"] for r in rows if r["result"] != "accepted")}
    if good:
        raises = sorted(r["raise_ms"] for r in good)
        gaps = [b - a for r in good for a, b in zip(r["frames"], r["frames"][1:])]
        out.update(raise_min=raises[0], raise_median=round(statistics.median(raises), 1), raise_max=raises[-1],
                   raise_frames={str(k): sum(r["raise_frame"] == k for r in good) for k in sorted({r["raise_frame"] for r in good})},
                   lower_min=min(r["lower_ms"] for r in good), lower_max=max(r["lower_ms"] for r in good),
                   hold_max=round(max((r["up"][0] - r["down"][0]) * 1000 for r in good), 2), frame_ms=round(statistics.median(gaps), 2))
    return out


def main(argv):
    import winsound
    print(f"连按 {PRESSES} 次 K，测出狼从按下到举刀要多久。\n")
    eye = po.open_game("--check" in argv)
    if eye is None or "--check" in argv:
        return int(eye is None)
    print("请先确认：键盘的防御键是 K，狼站在没有敌人的地方。\n"
          "  1. 按回车，然后切回只狼。\n"
          "  2. 自己用键盘按一下 K。听到“嘀”一声后，手离开键盘、鼠标和手柄。\n"
          f"  3. 3 秒后程序开始按 K，间隔不固定，一共 {PRESSES} 次，约 1 分钟。\n"
          "     两声高音：测完了。一声低音：提前停了。然后切回这里看结果。\n"
          "想中途停下，切到别的窗口就行，它不会再按。\n")
    input("准备好后按回车。")
    print("等你在游戏里按一下 K ……", flush=True)
    folder = po.new_folder("-delay")
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    guard = po.Guard(folder)
    hand, _ = po.wait_until_ready(eye, lambda _: winsound.Beep(1000, 120))
    if hand is None:
        guard.verdict()
        winsound.Beep(400, 400)
        print("没有按键：没有看到你手动举刀，或者狼一直没有站稳 3 秒。可以重新双击再来。")
        return 1
    gc.disable()
    rows, end = measure(eye, po.Keyboard(), guard)
    gc.enable()
    for tone in ((1200, 1600) if end == "done" else (400,)):
        winsound.Beep(tone, 180)
    s = summary(rows)
    (folder / "record.json").write_text(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M:%S"), "end": end, "summary": s,
                                                    "guard": guard.verdict(), "hold_s": po.HOLD_S, "rows": rows}), encoding="utf-8")
    print(f"\n按了 {s['presses']} 次，狼举刀并收刀 {s['accepted']} 次。" + ("" if end == "done" else "没有按满就停了。"))
    if s["accepted"]:
        print(f"从按下到举刀：最快 {s['raise_min']:.0f} 毫秒，一般 {s['raise_median']:.0f} 毫秒，最慢 {s['raise_max']:.0f} 毫秒。")
    print("回到 Claude 那边说一声“跑完了”就行。")
    return 0 if end == "done" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
