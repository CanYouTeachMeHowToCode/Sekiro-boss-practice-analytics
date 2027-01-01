"""Press K once in Sekiro, to learn whether the game accepts a key this program sends.

    python press_once.py            started by the owner, in person; --check only looks, and presses nothing

Before: the keyboard guard is bound to K, Wolf stands where there is no enemy, the input method is English.
The running game is read through research/game_state/sekiro_state.py, which opens it for reading only. The program first
waits for the owner to raise the guard once by hand: that shows that the binding and the reading work. Once the game has
stayed in front and Wolf has stood still for three seconds, it presses K for 50 ms, once, and watches two more seconds.

It presses once, and only while the game's window is in front. A second process is told before the key goes down and
releases it if this one dies or takes too long. The game gives no receipt; the evidence is Wolf: raising his guard shows
that the press arrived, lowering it that the release did.

The other programs here use its parts. Together they know seven keys, each by the owner's leave: K for the guard, since
2026-12-30 J for the jump and L for the step, since 2026-12-31 U for the attack, W forward, S back and I for the lock-on.
"""
import ctypes
import gc
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

REPO = Path(__file__).resolve().parents[3]
KEYS = {"guard": 0x25, "jump": 0x24, "step": 0x26,      # K, J, L: scan codes, their positions on the keyboard
        "attack": 0x16, "forward": 0x11, "back": 0x1F, "lock": 0x17}    # U, W, S, I
# Two keys at once: the first goes down LEAD_S before the second, and both come up together. K with U is the combat art he has equipped.
TOGETHER = {"step back": ("back", "step"), "step forward": ("forward", "step"), "dance": ("guard", "attack")}
LEAD_S = 0.020
SCANCODE, KEYUP = 0x8, 0x2
HOLD_S = 0.050              # as in the own-window tests
CAP_S = 0.100               # the second process releases at the latest this long after it was last told
STILL_S = 3.0
WATCH_S = 2.0
WAIT_S = 180.0
RAISES = frozenset({50203000, 50203001, 50203002, 50203005, 50203006, 50203007, 50203100})     # ...ToDeflectGuard
LOWERS = frozenset({50203010, 50203011, 50203012})                                             # DeflectGuardToStand...
IDLE = 0


class _Key(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_uint16), ("scan", ctypes.c_uint16), ("flags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                ("extra", ctypes.c_size_t)]


class _Any(ctypes.Union):
    _fields_ = [("key", _Key), ("size", ctypes.c_byte * 32)]        # as large as the mouse event, the largest one


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _Any)]


class Keyboard:
    """The seven KEYS and nothing else, by their position on the keyboard, the way games read them."""

    def __init__(self, user32=None):
        self.user32 = user32 or ctypes.WinDLL("user32")

    def send(self, up, key="guard"):
        event = _Input(1, _Any(key=_Key(0, KEYS[key], SCANCODE | (KEYUP if up else 0), 0, 0)))
        return self.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event))


def go_down(key, which, clock, sleep):
    """The key goes down, or the two of TOGETHER. Returns (start, end, events accepted by Windows) of the last one's call."""
    *first, last = TOGETHER.get(which, (which,))
    for k in first:
        key.send(up=False, key=k)
        until = clock() + LEAD_S
        while (left := until - clock()) > 0:
            sleep(min(left, 0.002))
    start = clock()
    sent = key.send(up=False, key=last)
    return start, clock(), sent


def come_up(key, which, clock):
    """The same for the release, the last one first."""
    start = clock()
    sent = min(key.send(up=True, key=k) for k in reversed(TOGETHER.get(which, (which,))))
    return start, clock(), sent


# ---------------------------------------------------------------------------------------------------- second process


class Guard:
    """The second process, seen from this one."""

    def __init__(self, folder, command=None):
        command = command or [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--guard", str(folder)]
        self.p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if self.p.stdout.readline().strip() != b"ready":
            raise RuntimeError("the second process did not start")

    def tell(self, word):
        self.p.stdin.write(word)

    def verdict(self):
        self.p.stdin.close()
        self.p.wait(5)
        return self.p.stdout.read().decode().strip()


def guard_main(folder, key, stream, out, clock=time.perf_counter):
    """Told b"D" before a key goes down, again at least every CAP_S while one is held, and b"U" once all are up. Anything
    else in between ends with the release of all of them, and then with this process."""
    words = queue.Queue()

    def listen():
        while True:
            word = stream.read(1)
            words.put(word)
            if not word:
                return
    threading.Thread(target=listen, daemon=True).start()
    out.write("ready\n")
    out.flush()
    note, times = {"result": "nothing was pressed"}, 0
    while words.get() == b"D":
        word = b"D"
        while word == b"D":
            told = clock()
            try:
                word = words.get(timeout=CAP_S)
            except queue.Empty:
                word = None
        if word != b"U":
            sent = [key.send(up=True, key=k) for k in KEYS]
            note = {"result": "released here", "why": "it took too long" if word is None else "the first process was gone",
                    "sent": sent, "after_ms": round((clock() - told) * 1000, 3), "in_time_before": times}
            break
        times += 1
        note = {"result": "released in time", "times": times}
    (Path(folder) / "guard.json").write_text(json.dumps(note), encoding="utf-8")
    out.write(note["result"] + "\n")
    out.flush()


# ------------------------------------------------------------------------------------------------------------ reading


class Eye:
    """Wolf's animation record, his place, and whether the game is in front. Reading only."""

    def __init__(self, game, ss, clock=time.perf_counter):
        self.g, self.ss, self.clock = game, ss, clock
        self.chr = self.addr = None
        self.checked = -1.0

    def look(self):
        """(time, character, animation record as hex, game in front)"""
        from research.sekiro_agent import shadow
        now = self.clock()
        if self.addr is None or now - self.checked > 0.2:
            self.chr = self.g.chain(self.ss.PLAYER_CHR)
            self.addr = dict(self.ss.module_regions(self.g, self.chr)).get(self.ss.RAW_SLOT) if self.chr else None
            self.checked = now
        b = self.g.read(self.addr, self.ss.RAW_LEN) if self.addr else None
        return self.clock(), self.chr, b.hex() if b else "", shadow.foreground_pid() == self.g.pid

    def place(self):
        p = self.g.player() or {}
        return p.get("hp") or 0, p.get("pos")


def step(tracker, look):
    t, char, raw, _ = look
    return tracker.step([{"who": "wolf", "chr": f"{char:#x}" if char else "", "raw": raw, "t_perf": t}])


# ------------------------------------------------------------------------------------------------------------ the test


def wait_for_hand(eye, end, clock=time.perf_counter, sleep=time.sleep):
    """The time of the first guard raise with the game in front, or None at `end`."""
    from research.sekiro_agent.wolf_state import WolfTracker
    tracker = WolfTracker()
    while clock() < end:
        look = eye.look()
        if RAISES.intersection(step(tracker, look).starts) and look[3]:
            return look[0]
        sleep(0.004)
    return None


def wait_still(eye, seconds, end, clock=time.perf_counter, sleep=time.sleep):
    """True once Wolf has stood still for `seconds` with the game in front, False at `end`."""
    from research.sekiro_agent.wolf_state import WolfTracker
    tracker, since, home = WolfTracker(), None, None
    while clock() < end:
        look = eye.look()
        w, (hp, pos) = step(tracker, look), eye.place()
        still = (look[3] and hp > 0 and pos and w.state == "ready" and w.anim == IDLE and not w.issue
                 and (home is None or max(abs(a - b) for a, b in zip(pos, home)) < 0.05))
        if not still:
            since = home = None
        elif since is None:
            since, home = look[0], pos
        elif look[0] - since >= seconds:
            return True
        sleep(0.004)
    return False


def wait_until_ready(eye, signal, clock=time.perf_counter, sleep=time.sleep):
    """Wait for one guard raise by hand, then for STILL_S of Wolf standing still with the game in front. Returns the time
    of the raise, or None (and how far it got) when WAIT_S runs out."""
    end = clock() + WAIT_S
    hand = wait_for_hand(eye, end, clock, sleep)
    if hand is None:
        return None, "no guard raise by hand"
    signal("hand")
    return (hand, "ready") if wait_still(eye, STILL_S, end, clock, sleep) else (None, "never stood still")


def press_once(eye, key, guard, clock=time.perf_counter, sleep=time.sleep, settled=None, which="guard", hold=HOLD_S):
    """One press, released whatever happens. Returns (down call, up call, looks); the calls are (start, end, events
    accepted by Windows), or None if the game was not in front. Watches for WATCH_S, or until settled(look) is true."""
    looks, down, up, pressed = [], None, None, False
    guard.tell(b"D")
    try:
        looks.append(eye.look())
        if looks[0][3]:
            pressed = True
            down = go_down(key, which, clock, sleep)
            told = down[0]
            while clock() < down[0] + hold:
                if clock() - told > CAP_S / 2:          # a key held that long: the second process wants to hear of it
                    guard.tell(b"D")
                    told = clock()
                looks.append(eye.look())
    finally:
        if pressed:
            up = come_up(key, which, clock)
        try:
            guard.tell(b"U")
        except OSError:          # it is gone, but the key is already up
            pass
    end = clock() + (WATCH_S if pressed else 0)
    while clock() < end:
        looks.append(eye.look())
        if settled and settled(looks[-1]):
            break
        sleep(0.0005)
    return down, up, looks


def judge(down, up, looks):
    """What Wolf did, from the looks alone. Times in ms after the call that should have caused them."""
    from research.sekiro_agent.wolf_state import WolfTracker
    if down is None:
        return {"result": "not in front"}
    tracker, starts, w = WolfTracker(), [], None
    for look in looks:
        w = step(tracker, look)
        starts += [(look[0], a) for a in w.starts]
    acts = [(t, a) for t, a in starts if t > down[0] and a != IDLE]
    out = {"acts": [[round((t - down[0]) * 1000, 1), a] for t, a in acts], "front_throughout": all(x[3] for x in looks)}
    if not acts:
        return dict(out, result="no reaction")
    t, a = acts[0]
    if a not in RAISES or t - down[0] > 0.5:
        return dict(out, result="something else came first")
    out["raise_ms"] = round((t - down[0]) * 1000, 1)
    lower = next((s for s, b in starts if s > t and (b in LOWERS or b == IDLE)), None)
    if lower is None or w.state != "ready":
        return dict(out, result="raised, not seen to lower")
    out["lower_ms"] = round((lower - up[0]) * 1000, 1)
    return dict(out, result="accepted")


SAY = {"no reaction": "狼没有反应：程序按的 K 没有让他举刀。请确认刚才那一下是用键盘的 K 举的刀，不是手柄。",
       "something else came first": "按键之后狼先做了别的动作，这次不能算，可能是碰到了手柄或键盘。",
       "raised, not seen to lower": "狼举刀了，但没有看到他收刀。如果他还举着，按一下 K 就能放下。",
       "not in front": "按键前只狼不在最前面，所以没有按。"}


def explain(verdict, sent):
    if verdict["result"] == "accepted":
        return (f"成功：游戏接受了程序按的 K。按下后约 {verdict['raise_ms']:.0f} 毫秒狼开始举刀，"
                f"松开后约 {verdict['lower_ms']:.0f} 毫秒开始收刀。")
    if sent != (1, 1) and verdict["result"] != "not in front":
        return "Windows 没有接受这次按键，可能是只狼以管理员身份运行。"
    return SAY[verdict["result"]]


def open_game(only_look=False):
    """The running game, ready to be read, with an English input method; None (and why, in plain words) otherwise."""
    sys.path[:0] = [str(REPO), str(REPO / "research/game_state")]
    import sekiro_state as ss
    from research.sekiro_agent.own_window.start import ENGLISH, layout
    try:
        game = ss.Game()
    except SystemExit:
        print("只狼没有运行，或者读不到它。请先进游戏，站到没有敌人的地方。")
        return None
    eye = Eye(game, ss)
    if not game.version_ok():
        print("这个只狼不是 1.06 版，读取器不认识，不能继续。")
        return None
    if not eye.look()[2]:
        print("读不到狼。请先读档进入游戏，再重新双击。")
        return None
    if only_look:
        print("只狼 1.06，能读到狼。输入法：" + ("英文" if layout() == ENGLISH else "不是英文，开始前需要切到 ENG"))
        return eye
    while layout() != ENGLISH:
        input("现在不是英文输入法。请按 Win+空格 切到 ENG，然后按回车重新检查。")
    return eye


def home():
    return Path(os.environ["LOCALAPPDATA"]) / "A2-game"


def new_folder(name=""):
    folder = home() / (time.strftime("%Y%m%d-%H%M%S") + name)
    folder.mkdir(parents=True)
    return folder


def main(argv):
    if argv[:1] == ["--guard"]:
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
        return guard_main(argv[1], Keyboard(), sys.stdin.buffer, sys.stdout)
    import winsound
    print("进游戏按 1 次 K，看狼举不举刀。\n")
    eye = open_game("--check" in argv)
    if eye is None or "--check" in argv:
        return int(eye is None)
    print("请先确认：键盘的防御键已经改成 K，狼站在没有敌人的地方。\n"
          "  1. 按回车，然后切回只狼。\n"
          "  2. 自己用键盘按一下 K，让狼举一次刀。听到“嘀”一声后，手离开键盘、鼠标和手柄。\n"
          "  3. 狼站着不动 3 秒后，程序会按 1 次 K。\n"
          "     两声高音：狼举刀了。一声低音：没成功。然后切回这里看结果。\n"
          "3 分钟内没有完成会自动退出，不会按键。直接关掉这个窗口也不会按键。\n")
    input("准备好后按回车。")
    print("等你在游戏里按一下 K ……", flush=True)
    folder = new_folder()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    guard = Guard(folder)
    hand, progress = wait_until_ready(eye, lambda _: winsound.Beep(1000, 120))
    if hand is None:
        guard.verdict()
        winsound.Beep(400, 400)
        print("没有按键：" + ("没有看到你手动举刀。请检查防御键是不是 K，只狼是不是在最前面。" if progress.startswith("no")
                          else "狼一直没有站稳 3 秒。") + "可以重新双击再来。")
        return 1
    gc.disable()
    down, up, looks = press_once(eye, Keyboard(), guard)
    gc.enable()
    verdict = judge(down, up, looks)
    good = verdict["result"] == "accepted"
    for tone in ((1200, 1600) if good else (400,)):
        winsound.Beep(tone, 180)
    record = {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "hold_s": HOLD_S, "down": down, "up": up, "verdict": verdict,
              "guard": guard.verdict(), "hand_s_before": down and round(down[0] - hand, 3),
              "looks": [x for i, x in enumerate(looks) if i == 0 or x[1:] != looks[i - 1][1:]], "looks_n": len(looks)}
    (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")
    print("\n" + explain(verdict, (down and down[2], up and up[2])))
    print("回到 Claude 那边说一声“跑完了”就行。")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
