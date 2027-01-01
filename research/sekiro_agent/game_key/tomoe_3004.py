"""Deflect both hits of the Way of Tomoe's 3004 with real presses of K, in a fight the owner fights (A2).

    python tomoe_3004.py            started by the owner, in person; --check only looks, and presses nothing

The owner fights with the controller, locked on. When 3004 starts within reach, a short tone says: let go of everything.
The decisions are the dry run's (dry_run.py, deflect.py), made anew on every sample, with the latency measured on
2026-12-30; what it calls a simulated press is a real one here. Nothing is pressed unless the game is in front, the Way of
Tomoe is locked on and alive, and Wolf can raise his guard at once. Each hit gets one press at most and never a second
try. press_once.py's second process releases the key if this program dies.

The run ends when the owner presses Enter in this window. Then it says, for each 3004, what came of both hits and whose
presses they were, from the animations alone.
"""
from collections import Counter
import csv
import ctypes
import json
from pathlib import Path
import queue
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from research.sekiro_agent import shadow                                    # noqa: E402
from research.sekiro_agent.deflect import FRAME, Profile                     # noqa: E402
from research.sekiro_agent.dry_run import ATTACK, ENTITY, WINDOWS, DryRun    # noqa: E402
from research.sekiro_agent.game_key import press_once as po                 # noqa: E402
from sekiro_analysis.gamelog import fights, responses                       # noqa: E402

# Latency: 30 presses in the game, 20.6-35.3 ms (measure_delay.py). Contact: in the owner's 11 complete 3004, Wolf reacted
# 33-84 ms after a window opened. repress_window: the 0.3 s of AddHardDeflectGuard. Distance: he steps forward as he
# strikes; from 3.14 and 3.45 m at the time of the press the first hit still landed (the default 3.0 cost the only miss of
# the first live session).
MEASURED = Profile(delay_min=0.019, delay_max=0.037, contact_max=4 * FRAME, repress_window=0.3, max_distance=4.0)
HZ = 120
REACH_M = 4.0
BUDGET = 40
LATE_S = 0.030              # an order this old is not carried out any more
WALK_S, BEAT_S = 0.050, 0.020       # W stays down this long after it was last asked for; the second process hears of it this often
OURS_S = (0.017, 0.055)     # a guard that begins this long after a press is that press's: the latency, seen at 120 Hz
PLAY_S = 1.7                # both hits and Wolf's reaction to the second are over by then
REACTIONS = {"deflect": "deflect", "guard": "guard", "hit": "hit", "posture_break": "hit", "death": "hit", "grabbed": "hit"}


class Finger(threading.Thread):
    """Presses a key for HOLD_S when asked, in a thread of its own: reading the game must never delay a release. walk() keeps W down
    for as long as it is asked for again and again, and any other press ends it first. One order at a time, so never two keys but
    those of a step back."""

    def __init__(self, key, guard, front, clock=time.perf_counter, sleep=time.sleep, budget=None):
        super().__init__(daemon=True)
        self.key, self.guard, self.front, self.clock, self.sleep, self.budget = key, guard, front, clock, sleep, budget or BUDGET
        self.orders, self.done, self.gone, self.walking, self.until = queue.Queue(), [], False, False, 0.0

    def press(self, threat, branch, which="guard"):
        self.orders.put((threat, branch, self.clock(), which))

    def walk(self, on):
        """Asked at every sample: W down from now on, or up."""
        self.until = self.clock() + WALK_S if on else 0.0
        if on != self.walking and self.orders.empty():
            self.orders.put(((), "", self.clock(), "forward") if on else "stand")

    def run(self):
        order = self.orders.get()
        while order != "close":
            order = (self.carry_out(*order) if order != "stand" else None) or self.orders.get()

    def close(self):
        self.orders.put("close")
        self.join(2)

    def carry_out(self, threat, branch, asked, which="guard"):
        """Returns the order that ended a walk, if one did."""
        asked = self.until - WALK_S if which == "forward" else asked        # a walk: when it was last asked for
        row, order = {"threat": list(threat), "branch": branch, "key": which, "asked": asked}, None
        self.done.append(row)
        if self.gone or not self.front() or self.clock() - asked > LATE_S or sum("down" in r for r in self.done) >= self.budget:
            row["skipped"] = ("second process gone" if self.gone else "game not in front" if not self.front()
                              else "too late" if self.clock() - asked > LATE_S else "budget")
            return None
        try:
            self.guard.tell(b"D")
        except OSError:
            self.gone, row["skipped"] = True, "second process gone"
            return None
        try:
            row["down"] = list(po.go_down(self.key, which, self.clock, self.sleep))
            if which == "forward":
                order = self.hold()
            while which != "forward" and (left := row["down"][0] + po.HOLD_S - self.clock()) > 0:
                self.sleep(min(left, 0.002))
        finally:
            row["up"], self.walking = list(po.come_up(self.key, which, self.clock)), False
            try:
                self.guard.tell(b"U")
            except OSError:
                self.gone = True
        return order

    def hold(self):
        """W is down: wait for the next order, or until nobody asks for it any more or the game is not in front."""
        self.walking = True
        while self.clock() < self.until and self.front() and not self.gone:
            try:
                return self.orders.get(timeout=BEAT_S)
            except queue.Empty:
                try:
                    self.guard.tell(b"D")
                except OSError:
                    self.gone = True
        return None


class Watcher:
    """Every 3004 from its start, with everything Wolf began meanwhile. It takes no part in the decisions."""

    def __init__(self):
        self.boss, self.wolf, self.play = [], [], None

    def step(self, t, rows):
        """A play that is over, or None."""
        over = None
        boss = next((r for r in rows if r.get("entity") == str(ENTITY) and r.get("raw")), None)
        wolf = next((r for r in rows if r.get("who") == "wolf" and r.get("raw")), None)
        if boss:
            now = fights.entries(boss["raw"])
            entry = next((e for e in now if e[0] == ATTACK), None)
            if self.boss and ATTACK in fights.started(self.boss, now):
                over, self.play = self.play, {"start": t - entry[2], "far": 0.0, "acts": [], "hp": [wolf and wolf["hp"]]}
            if self.play and entry:
                self.play["far"] = max(self.play["far"], entry[2])
            self.boss = now
        if wolf:
            now = fights.entries(wolf["raw"])
            if self.play and self.wolf:
                self.play["acts"] += [[round(t - self.play["start"], 4), a, responses.wolf_class(a)]
                                      for a in fights.started(self.wolf, now)]
            self.wolf = now
        if self.play and t - self.play["start"] > PLAY_S:
            self.play["hp"].append(wolf and wolf["hp"])
            over, self.play = self.play, None
        return over


def judge(play, presses):
    """What came of each hit, and whose guard it was. A guard counts as the program's only if one of its presses explains
    every guard Wolf raised for that hit; the raise the game adds by itself 0.3 s after a deflect belongs to the press
    that was kept for it."""
    mine = {p["threat"][-1]: p["down"][0] - play["start"] for p in presses
            if "down" in p and 0 <= p["down"][0] - play["start"] < PLAY_S}
    out, before = {"hits": {}, "start": play["start"], "far": round(play["far"], 3), "acts": play["acts"], "hp": play["hp"]}, None
    for hit, (window, _) in WINDOWS.items():
        row = out["hits"][hit] = {"pressed": round(mine[hit], 3) if hit in mine else None}
        if play["far"] < window:
            row["result"] = "never came"
            continue
        reaction = next(((t, REACTIONS[c]) for t, _, c in play["acts"] if c in REACTIONS and window - 0.02 <= t <= window + 0.2), None)
        since, until = before[0] if before else window - 0.4, reaction[0] if reaction else window + 0.2
        guards = [(t, a) for t, a, _ in play["acts"] if a in responses.PRESSES and since < t < until]
        if before and before[1] == "deflect" and any(a == responses.REPRESS for _, a in guards):
            guards = [(t, a) for t, a in guards if a == responses.REPRESS or abs(t - before[0] - responses.REPRESS_KEPT) > 0.05]
        explained = [hit in mine and OURS_S[0] <= t - mine[hit] <= OURS_S[1] for t, _ in guards]
        row.update(result=reaction[1] if reaction else "no contact", at=reaction and round(reaction[0], 3),
                   guards=[[round(t, 3), a] for t, a in guards])
        if row["result"] == "deflect":
            row["by"] = "program" if explained and all(explained) else "owner" if hit not in mine else "unclear"
        before = reaction
    out["both"] = all(r["result"] == "deflect" and r.get("by") == "program" for r in out["hits"].values())
    return out


def fight(reader, finger, signal, log, stop, clock=time.perf_counter):
    """The dry run's decisions, carried out, until stop(). Returns (judged plays, what stopped a play and how often)."""
    run, watcher, plays, stops, why = DryRun(MEASURED), Watcher(), [], Counter(), {}
    writer = csv.DictWriter(log, shadow.FIELDS)
    writer.writeheader()
    for rows, timing in reader.frames():
        if stop() or finger.gone:
            break
        events, age = run.step(rows, lambda: (clock() - timing.start) * 1000)
        for e in events:
            hit = e["key"][-1] if e.get("key") else None
            if e["kind"] == "sim_down":
                finger.press(e["key"], e["reason"])
            elif e["kind"] == "candidate" and hit == 1:
                if rows[0].get("fg") == "1" and e["distance"] is not None and e["distance"] <= REACH_M:
                    signal("start")
            elif e["kind"] == "decision" and not e["plan"] and e["reason"] not in ("await_first", "already_simulated"):
                why[hit] = e["reason"]
            elif e["kind"] == "stop":
                stops[e["reason"]] += 1
        writer.writerows(dict(r, age_ms=age) for r in rows)
        play = watcher.step(timing.start, rows)
        if play:
            plays.append(dict(judge(play, finger.done), why={h: w for h, w in why.items() if h}))
            why.clear()
            if plays[-1]["both"]:
                signal("both")
        # A play that lost the target, the window or a sample ends the dry run for good. The next play starts a new one.
        if run.arbiter.stopped and not run.progress and run.arbiter.executor.held is None:
            run = DryRun(MEASURED)
    return plays, stops


WHY = {"own_attack": "你在出刀", "own_attack_deflected": "你的刀被弹开了", "busy": "狼在做别的动作", "prosthetic": "你在用义手",
       "item": "你在用道具", "step": "你在垫步", "raised": "你已经举刀了", "protected": "你已经举刀了", "guard": "狼在格挡",
       "staggered": "狼在受击", "out_of_range": "离得太远", "observed_repress": "你自己先按了防御", "deflect": "狼还在上一次弹开里",
       "releasing": "狼在收刀", "guard_ended": "狼已经不在格挡里了", "no_feasible_window": "来不及了"}
WHAT = {("deflect", "program"): "程序弹开", ("deflect", "owner"): "你弹开", ("deflect", "unclear"): "弹开了，但分不清是谁",
        ("guard", None): "只是格挡", ("hit", None): "挨打", ("no contact", None): "没有碰到", ("never came", None): "没有打出来"}


def tell(plays):
    """The summary for the owner, one line per 3004 that got as far as its first hit."""
    seen = [p for p in plays if p["hits"][1]["result"] != "never came"]
    lines = [f"3004 起手 {len(plays)} 次，其中 {len(seen)} 次打了出来，{sum(p['both'] for p in plays)} 次两刀都由程序完美弹开。"]
    for i, p in enumerate(seen, 1):
        parts = []
        for hit, r in p["hits"].items():
            text = WHAT[r["result"], r.get("by")]
            if r["pressed"] is None and r["result"] != "never came":
                text += f"（程序没按：{WHY.get(p['why'].get(hit, ''), '条件不满足')}）"
            parts.append(f"第{'一二'[hit - 1]}刀{text}")
        lines.append(f"  {i}. " + "，".join(parts) + ("。  两刀都成了！" if p["both"] else "。"))
    return "\n".join(lines)


class Speaker(threading.Thread):
    """Tones in a thread of their own: a sound must not hold up the reading."""
    TONES = {"start": [(1500, 120)], "both": [(1200, 150), (1700, 250)]}

    def __init__(self, beep):
        super().__init__(daemon=True)
        self.beep, self.q = beep, queue.Queue()

    def __call__(self, name):
        self.q.put(name)

    def run(self):
        while True:
            for tone in self.TONES[self.q.get()]:
                self.beep(*tone)


def main(argv):
    import winsound
    print("巴流弦一郎实战：由程序来弹 3004 的两刀。\n")
    eye = po.open_game("--check" in argv)
    if eye is None or "--check" in argv:
        return int(eye is None)
    print("请先确认：键盘的防御键是 K，要打的是巴流弦一郎，开打后全程锁定他。\n"
          "  1. 按回车，然后切回只狼，正常用手柄打。\n"
          "  2. 听到“嘀”一声，就是 3004 起手。马上松开所有按键，不出刀、不防御、不闪避，等大约 1.5 秒。\n"
          "  3. 随后如果听到“嘀——嘟”两声，说明这两刀都由程序完美弹开了。\n"
          "  4. 可以连着打几局，死了直接再来。想结束就切回这个窗口按回车。\n"
          "没锁定、离得太远，或者狼正在出刀、喝药时，程序不会按，那一次要靠你自己。\n")
    speaker = Speaker(winsound.Beep)
    speaker.start()
    speaker("start")
    input("刚才那一声就是提示音。准备好后按回车开始。")
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    folder = po.new_folder("-3004")
    guard = po.Guard(folder)
    finger = Finger(po.Keyboard(), guard, lambda: shadow.foreground_pid() == eye.g.pid)
    finger.start()
    ended = threading.Event()
    threading.Thread(target=lambda: (input(), ended.set()), daemon=True).start()
    print("已经开始。去打吧，打完切回来按回车。", flush=True)
    with open(folder / "session.csv", "x", encoding="utf-8", newline="") as log:
        plays, stops = fight(shadow.GameReader(eye.g, eye.ss, HZ), finger, speaker, log, ended.is_set)
    finger.close()
    (folder / "record.json").write_text(json.dumps(
        {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "profile": vars(MEASURED), "plays": plays, "presses": finger.done,
         "stops": stops, "guard": guard.verdict()}, ensure_ascii=False), encoding="utf-8")
    print("\n" + tell(plays))
    if finger.gone:
        print("保底进程中途退出了，所以程序提前停下，没有再按键。")
    print("回到 Claude 那边说一声“跑完了”就行。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
