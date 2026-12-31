"""The one-press program for the game, against a simulated Wolf. No game, no window and no real key."""
import ctypes
import io
import json
import os
import threading
import time

import pytest

import test_synthetic as syn
from research.sekiro_agent import defend
from research.sekiro_agent.game_key import press_once as po

RAISE, LOWER, LAYER = 50203000, 50203010, 790040


class Sim:
    """Wolf at 60 frames a second, read as often as the program likes. A key down makes him act two frames later."""

    def __init__(self, *plan, act=RAISE, lowers=True):
        self.t = self.frame = 0.0
        self.plan, self.act, self.lowers = list(plan) or [(0.0, po.IDLE)], act, lowers
        self.log, self.front, self.pos, self.sent, self.said = syn.Log(t0=0.0), (lambda t: True), (lambda t: (1.0, 2.0, 3.0)), [], []

    def clock(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds

    def look(self):
        self.t += 0.0002
        while not self.log.rows or self.frame + syn.F <= self.t:
            self.frame += syn.F
            self.log.frame([a for t, a in self.plan if t <= self.frame][-1], LAYER)
        return self.t, 0xB, self.log.rows[-1]["raw"], self.front(self.t)

    def place(self):
        return 800, self.pos(self.t)

    def send(self, up, key="guard"):
        self.sent.append("up" if up else "down")
        if not up and self.act is not None:
            s = self.t + 2 * syn.F
            self.plan += [(s, self.act)] + ([(s + 0.25, LOWER), (s + 0.55, po.IDLE)] if self.lowers else [])
        return 1

    def tell(self, word):
        self.said.append((word, list(self.sent)))


def press(sim):
    sim.look()
    return po.press_once(sim, sim, sim, sim.clock, sim.sleep)


def test_a_raised_and_lowered_guard_means_the_key_was_accepted():
    sim = Sim()
    down, up, looks = press(sim)
    v = po.judge(down, up, looks)
    assert v["result"] == "accepted" and sim.sent == ["down", "up"] and v["front_throughout"]
    assert 33 <= v["raise_ms"] <= 52 and up[0] - down[0] == pytest.approx(po.HOLD_S, abs=0.001)
    assert v["lower_ms"] == pytest.approx(v["raise_ms"] + 250 - 50, abs=20)
    assert "成功" in po.explain(v, (1, 1))


@pytest.mark.parametrize("sim, result", [(Sim(act=None), "no reaction"), (Sim(act=100), "something else came first"),
                                         (Sim(lowers=False), "raised, not seen to lower")])
def test_anything_less_is_not_called_a_success(sim, result):
    v = po.judge(*press(sim))
    assert v["result"] == result and "成功" not in po.explain(v, (1, 1))
    assert "管理员" in po.explain(v, (0, 1))


def test_the_second_process_is_told_first_and_nothing_is_pressed_when_the_game_is_not_in_front():
    sim = Sim()
    press(sim)
    assert sim.said == [(b"D", []), (b"U", ["down", "up"])]
    sim = Sim()
    sim.front = lambda t: False
    down, up, looks = press(sim)
    assert sim.sent == [] and po.judge(down, up, looks)["result"] == "not in front"


def test_the_key_is_released_when_reading_fails_in_the_middle_of_the_hold():
    sim = Sim()
    look = sim.look
    sim.look = lambda: look() if len(sim.sent) == 0 or sim.t < 0.02 else 1 / 0
    with pytest.raises(ZeroDivisionError):
        press(sim)
    assert sim.sent == ["down", "up"] and sim.said[-1][0] == b"U"


HAND = [(0.0, 0), (1.0, RAISE), (1.4, LOWER), (1.7, 0)]


def test_it_waits_for_the_hand_then_for_three_still_seconds():
    sim, tones = Sim(*HAND), []
    hand, progress = po.wait_until_ready(sim, tones.append, sim.clock, sim.sleep)
    assert progress == "ready" and hand == pytest.approx(1.0, abs=0.04) and tones == ["hand"] and sim.sent == []
    assert sim.t >= 1.7 + po.STILL_S


@pytest.mark.parametrize("disturb", ["window", "walk", "moved"])
def test_any_disturbance_starts_the_three_seconds_again(disturb):
    sim = Sim(*HAND, *([(3.0, 100), (3.5, 0)] if disturb == "walk" else []))
    if disturb == "window":
        sim.front = lambda t: not 3.0 <= t < 3.5
    if disturb == "moved":
        sim.pos = lambda t: (1.0 + (min(max(t, 3.0), 3.5) - 3.0), 2.0, 3.0)
    assert po.wait_until_ready(sim, lambda _: None, sim.clock, sim.sleep)[1] == "ready"
    assert sim.t >= 3.5 + po.STILL_S - 0.06


@pytest.mark.parametrize("plan, progress", [([(0.0, 0)], "no guard raise by hand"), ([*HAND[:3]], "never stood still")])
def test_without_the_hand_or_without_rest_it_gives_up(monkeypatch, plan, progress):
    monkeypatch.setattr(po, "WAIT_S", 12.0)
    sim = Sim(*plan)
    assert po.wait_until_ready(sim, lambda _: None, sim.clock, sim.sleep) == (None, progress) and sim.sent == []


@pytest.mark.parametrize("words, ends, result, sent", [
    (b"DU", True, "released in time", []), (b"DUDU", True, "released in time", []), (b"DDDUDU", True, "released in time", []),
    (b"D", True, "released here", ["up"] * 7), (b"DUD", True, "released here", ["up"] * 7),
    (b"D", False, "released here", ["up"] * 7), (b"DDD", False, "released here", ["up"] * 7), (b"", True, "nothing was pressed", [])])
def test_the_second_process_releases_when_the_first_dies_or_stalls(tmp_path, words, ends, result, sent):
    r, w = os.pipe()
    os.write(w, words)
    if ends:
        os.close(w)
    key = Sim()
    po.guard_main(tmp_path, key, os.fdopen(r, "rb", buffering=0), io.StringIO())
    note = json.loads((tmp_path / "guard.json").read_text())
    assert note["result"] == result and key.sent == sent
    if not ends:
        assert note["why"] == "it took too long" and note["after_ms"] >= po.CAP_S * 1000 - 1
        os.close(w)


def test_a_key_held_longer_stays_down_only_while_the_second_process_hears_of_it(tmp_path):
    r, w = os.pipe()
    key, start = Sim(), time.perf_counter()
    second = threading.Thread(target=po.guard_main, args=(tmp_path, key, os.fdopen(r, "rb", buffering=0), io.StringIO()))
    second.start()
    while time.perf_counter() - start < 3 * po.CAP_S:
        os.write(w, b"D")
        time.sleep(0.02)
    assert key.sent == [] and second.is_alive()
    second.join(5)                                          # nothing more is said: it steps in by itself
    assert key.sent == ["up"] * 7 and not second.is_alive()
    os.close(w)


@pytest.mark.parametrize("which", ["back", "forward"])
def test_a_step_back_or_forward_is_two_keys_the_first_one_first(which):
    sim, sent = Sim(), []
    sim.send = lambda up, key: sent.append((key, "up" if up else "down", round(sim.t, 3))) or 1
    down, up, looks = po.press_once(sim, sim, sim, sim.clock, sim.sleep, which=f"step {which}")
    assert [x[:2] for x in sent] == [(which, "down"), ("step", "down"), ("step", "up"), (which, "up")]
    assert sent[1][2] - sent[0][2] == pytest.approx(po.LEAD_S, abs=.002) and up[0] - down[0] == pytest.approx(po.HOLD_S, abs=.001)
    assert po.LEAD_S == defend.LEAD_S and po.LEAD_S + po.HOLD_S < po.CAP_S


def test_only_the_seven_keys_by_their_position_can_be_sent():
    events = []

    class User32:
        def SendInput(self, n, event, size):
            e = event._obj
            events.append((n, size, e.type, e.u.key.vk, e.u.key.scan, e.u.key.flags))
            return n
    key = po.Keyboard(User32())
    assert key.send(up=False) == key.send(up=True) == 1
    assert events == [(1, 40, 1, 0, 0x25, 0x8), (1, 40, 1, 0, 0x25, 0xA)] and ctypes.sizeof(po._Input) == 40
    for which in ("jump", "step", "attack", "forward", "back", "lock"):
        key.send(up=False, key=which)
    assert [e[4] for e in events[2:]] == [0x24, 0x26, 0x16, 0x11, 0x1F, 0x17] and len(po.KEYS) == 7     # J, L, U, W, S, I
    with pytest.raises(KeyError):
        key.send(up=False, key="heal")
