"""Start one own-window run. The owner starts it in person, at the unlocked PC.

    python start.py STAGE BUILD DLL_SHA256 [--check]

STAGE is window_keyboard or window_crash, BUILD the build folder (relative to the state folder), DLL_SHA256 the program
the owner agreed to. Checks the machine, signs one ticket for that program, starts it once and says what happened.
It never retries. If the last session still holds the lock, the owner's Enter closes it, and only when that session
called no key, raised no alarm and left no process behind; anything else has to be reviewed first.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path.home() / "Documents" / "ChatGPT" / "只狼boss分析项目" / "A2_W00_20261230"     # the same folder as in Controller.cs
CONF_SHA256 = "CFB39BBACDD3ECA02CB5AA7EF942DA03453F1744100FD9F48D3721E43A31BAC0"        # .NET 8.0.34, no roll-forward
ENGLISH = 0x0409
ROLES = ("owner", "target", "control", "executor", "supervisor", "guardian", "restore")
STAGES = {
    "window_keyboard": dict(
        scope="window_keyboard|private_desktop|T:K|C:none|W00|manual|budget=1|50ms|cap=100ms|D2|no_game|no_retry",
        signer="2026-12-30 / W00 / local confirmation required", faults=False,
        title="在一个隔离的桌面上，对自己的测试窗口按下并松开一次 K。",
        step="大约 3 秒后会自动按一次 K，再自动回到原来的桌面。"),
    "window_crash": dict(
        scope="window_crash|private_desktop|T:K|C:none|S04-H|manual|budget=1|50ms|cap=100ms|D2|no_game|no_retry",
        signer="2026-12-30 / S04-H / local confirmation required", faults="executor_dies_20ms",
        title="在一个隔离的桌面上按下一次 K，按住时故意让按键程序崩溃，看 K 会不会被自动松开。",
        step="大约 3 秒后会自动按一次 K，让按键程序崩溃，再自动回到原来的桌面。不会有错误弹窗。"),
}
WHY = {11: "你点了下面的停止区，已取消。", 32: "45 秒内没有点击按钮，自动返回。", 38: "启动没有完成。",
       12: "点击时测试窗口没有拿到焦点。", 13: "点击之后测试窗口失去了焦点。", 23: "点击之后测试窗口失去了焦点。"}


def sha(data):
    return hashlib.sha256(data).hexdigest().upper()


def tasks(name):
    return subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"], capture_output=True).stdout.lower()


def layout():
    """The input method a newly started program gets: an identifier, never a key state."""
    code = ("import ctypes; f = ctypes.WinDLL('user32').GetKeyboardLayout; f.restype = ctypes.c_void_p; "
            "print((f(0) or 0) & 0xFFFF)")
    return int(subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True).stdout)


def last_session():
    """(folder, held files, None) for a session the owner may close here, or (None, [], why not)."""
    held = [n for n in ("SEALED", "LOCKOUT", "owner.json") if (ROOT / n).exists()]
    if not held:
        return None, [], None
    names = {"{stage}_{session}".format(**json.loads((ROOT / n).read_bytes())) for n in held}
    folder = ROOT / sorted(names)[0]
    if len(names) != 1 or not (folder / "session.json").is_file():
        return None, [], "上一次的记录不完整，先让 Claude 看过再跑。"
    s = json.loads((folder / "session.json").read_bytes())["state"]
    if s["down"]["enter"] or s["up"]["enter"] or s["tCount"] or s["cCount"] or s["alarm"] or not s["restored"]:
        return None, [], "上一次已经按过键，或者报过警，先让 Claude 看过再跑。"
    alive = tasks("dotnet.exe")
    if any(b'"%d"' % s[r]["pid"] in alive for r in ROLES):
        return None, [], "上一次的程序还没有完全退出，请稍后再试。"
    return folder, held, None


def problems(build, dll):
    out = []
    if b"sekiro.exe" in tasks("sekiro.exe"):
        out.append("只狼还开着，请先关掉。")
    if (ROOT / "STOP").exists():
        out.append("状态目录里有 STOP，已被停止。")
    for name, want in (("Window.dll", dll), ("Window.runtimeconfig.json", CONF_SHA256)):
        if not (build / name).is_file() or sha((build / name).read_bytes()) != want:
            out.append(f"{name} 和核对过的版本不一致。")
    why = last_session()[2]
    return out + ([why] if why else [])


def ticket(stage, dll, now):
    plan = STAGES[stage]
    return {"scope": plan["scope"], "machine": sha(os.environ["COMPUTERNAME"].encode("utf-8")), "assembly": dll,
            "runtime": CONF_SHA256, "stage": stage, "budget": 1, "owner": plan["signer"], "switch": True,
            "faults": plan["faults"], "session": uuid.uuid4().hex, "from": now, "until": now + 900}


def close(folder, held):
    for name in held:
        if (folder / name).exists():
            raise FileExistsError(folder / name)
        os.rename(ROOT / name, folder / name)
    with open(folder / "CLOSED.md", "x", encoding="utf-8") as f:
        f.write(f"# 会话关闭记录 · {folder.name}\n\n{time.strftime('%Y-%m-%d %H:%M:%S')}，负责人在启动器里按回车同意关闭。"
                f"归档：{'、'.join(held)}，内容未改动。关闭前核对：没有按下或松开调用，两个窗口都没有 K 边沿，"
                f"没有报警，已回到原桌面，登记的 7 个进程都已退出。\n")


def explain(stage, code, record, stderr):
    """What happened, in plain words, from the record alone."""
    if not record.is_file():
        if record.parent.is_dir():
            return ["程序中途退出，记录不完整，还不能确定有没有按过键。"]
        return ["程序没能启动，没有按过键：" + stderr.decode("mbcs" if os.name == "nt" else "utf-8", "replace").strip()[:300]]
    report = json.loads(record.read_bytes())
    s, down, up = report["state"], report["state"]["down"], report["state"]["up"]
    if code == 0 and stage == "window_crash":
        return [f"成功：按键程序在按住 K 时崩溃，{(s['second']['at'] - s['status']) * 1000 / report['Hz']:.1f} 毫秒后 K 被自动松开。"]
    if code == 0:
        return ["成功：测试窗口收到了一次按下和一次松开。"]
    why = s["alarmCode"] or s["stopCode"]
    out = [f"这次没有通过。{WHY.get(why, '')}（代码 {why}，按下 {down['inserted']} 次，松开 {up['inserted']} 次）", "程序已经锁住，不会再按键。"]
    if down["inserted"] and not up["inserted"]:
        out.append("K 可能还算“按着”：随便找个输入框，按一下 K 再松开就能清掉。")
    return out


def main(argv):
    stage, build, dll = argv[0], ROOT / argv[1], argv[2].upper()
    print(STAGES[stage]["title"] + "不碰游戏，只试一次。\n")
    found = problems(build, dll)
    if "--check" in argv:
        folder = last_session()[0]
        print("\n".join(found) or "文件和锁：正常" + (f"（开始时会先关闭 {folder.name}）" if folder else ""))
        print("输入法：" + ("英文" if layout() == ENGLISH else "不是英文，开始前需要切到 ENG"))
        return int(bool(found))
    if not found:
        while layout() != ENGLISH:
            input("现在不是英文输入法。请按 Win+空格 切到 ENG，然后按回车重新检查。")
        print("检查通过。开始后屏幕会变空，只剩上下两个小窗口，这是正常的。\n"
              "  1. 用鼠标点上面窗口里的按钮，然后手离开键盘和鼠标。\n"
              f"  2. {STAGES[stage]['step']}\n"
              "  想取消就点下面的窗口。什么都不点，45 秒后也会自动返回。\n")
        if last_session()[0]:
            print("上一次没有按过任何键，程序也都退出了。按回车就是同意关闭上一次，并再试一次。")
        input("准备好后按回车开始。直接关掉这个窗口就什么都不会发生。")
        found = problems(build, dll) or ([] if layout() == ENGLISH else ["输入法又变回去了，请切到 ENG 后重新双击。"])
    if found:
        print("现在不能开始：\n" + "\n".join("  - " + line for line in found))
        return 1
    folder, held, _ = last_session()
    if folder:
        close(folder, held)
    grant = ticket(stage, dll, int(time.time()))
    with open(ROOT / "owner.json", "x", encoding="utf-8") as f:
        json.dump(grant, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    done = subprocess.run([str(Path(os.environ["ProgramFiles"]) / "dotnet" / "dotnet.exe"), str(build / "Window.dll")], capture_output=True)
    print("\n" + "\n".join(explain(stage, done.returncode, ROOT / f"{stage}_{grant['session']}" / "session.json", done.stderr)))
    print("\n回到 Claude 那边说一声“跑完了”就行，剩下的由它复算。")
    return done.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
