"""The real presses for 3004 against a simulated fight in which Wolf answers the key the way the game does. No game, no
window and no real key."""
import io
import time
from types import SimpleNamespace

import pytest

import test_synthetic as syn
from research.sekiro_agent import shadow
from research.sekiro_agent.game_key import press_once as po
from research.sekiro_agent.game_key import tomoe_3004 as game
from sekiro_analysis.gamelog import responses

F, IDLE, RAISE, LOWER, DEFLECT, GUARDED, HIT, SWING = syn.F, 0, 50203000, 50203010, 50130101, 50120101, 100100, 50300000
CONTACT = {1: 0.835, 2: 1.235}


class Fight:
    """Tomoe and Wolf at 60 frames a second, sampled at 120. K goes down: two frames later Wolf raises his guard, or, in
    the first 0.3 s of a deflect, gets the layer 299060 and a guard of its own at 0.3 s."""

    def __init__(self, starts=(1.0,), wolf=(), keep=True, cut=(), front=lambda t: True, locked=lambda t: True, dist=lambda t: 2.0, owner=()):
        self.t, self.starts, self.wolf, self.keep, self.cut = 0.0, starts, list(wolf), keep, cut
        self.front, self.locked, self.dist, self.owner = front, locked, dist, sorted(owner)
        self.boss_log, self.wolf_log = syn.Log(t0=0.0), syn.Log(t0=0.0)
        self.plan, self.layers, self.done, self.sent, self.tones, self.gone = [(0.0, IDLE)], [], [], [], [], False
        self.reactions, self.began = {}, None

    def act(self, t, anim):
        self.plan = [x for x in self.plan if x[0] < t] + [(t, anim)]

    def key(self, t):
        t, last = t + 2 * F, max((r for r in self.reactions.values() if r[1] == DEFLECT), default=None)
        if last and t - last[0] < 0.3:
            self.layers.append(t)
            if self.keep:
                self.act(last[0] + 0.3, 50203002)
        elif self.now(t) in (IDLE, LOWER):
            self.act(t, RAISE)
            self.plan += [(t + 0.32, LOWER), (t + 0.6, IDLE)]

    def now(self, t):
        return [a for s, a in self.plan if s <= t + 1e-9][-1]

    def frame(self, t):
        for s, a in self.wolf:
            if t - F < s <= t:
                self.act(s, a)
        while self.owner and self.owner[0] <= t:
            self.key(self.owner.pop(0))
        for i, s in enumerate(self.starts):
            for hit, c in CONTACT.items():
                if t - F < s + c <= t and i not in self.cut:
                    guard = max((x for x, a in self.plan if x <= t and a in (RAISE, 50203002)), default=-9)
                    layer = max((x for x in self.layers if x <= t), default=-9)
                    held = self.now(t) in (RAISE, 50203002)
                    anim = DEFLECT + (hit == 2) if (held and t - guard <= 0.2) or t - layer <= 0.3 else GUARDED if held else HIT
                    self.reactions[(i, hit)] = (t, DEFLECT if anim in (DEFLECT, DEFLECT + 1) else anim)
                    self.act(t, anim)
                    self.plan.append((t + 0.6, IDLE))
        start = max((s for i, s in enumerate(self.starts) if s <= t), default=None)
        on = start is not None and t - start < (0.5 if self.starts.index(start) in self.cut else 1.8)
        fresh, self.began = on and start != self.began, start if on else self.began
        self.boss_log.frame(3004 if on else 405010, restart=(3004,) if fresh else ())
        self.wolf_log.frame(self.now(t), 790040, *([299060] if any(0 <= t - x < 0.3 for x in self.layers) else []),
                            restart=(299060,) if any(t - F < x <= t for x in self.layers) else ())

    def frames(self):
        n, end = 0, self.starts[-1] + 3.0
        while self.t < end:
            while len(self.boss_log.rows) * F <= self.t:
                self.frame(len(self.boss_log.rows) * F)
            common = dict.fromkeys(shadow.FIELDS[:-1], "")
            common.update(t_perf=f"{self.t:.4f}", locked="1" if self.locked(self.t) else "0", hp="800", hpmax="800", post="200",
                          postmax="200", x="0", y="0", z="0", fg="1" if self.front(self.t) else "0", slot=str(n))
            wolf, boss = self.wolf_log.rows[-1], self.boss_log.rows[-1]
            yield ([dict(common, who="wolf", chr="0xB", raw=wolf["raw"]), dict(common, who="boss", entity=boss["entity"], chr="0xA", raw=boss["raw"],
                    x=str(self.dist(self.t)))], SimpleNamespace(start=self.t))
            n += 1
            self.t = n / 120

    def press(self, threat, branch):
        self.sent.append((threat[-1], round(self.t, 3)))
        self.done.append(dict(threat=list(threat), branch=branch, down=[self.t, self.t, 1], up=[self.t + 0.05, self.t + 0.05, 1]))
        self.key(self.t)

    def run(self):
        plays, self.stops = game.fight(self, self, self.tones.append, io.StringIO(), lambda: False, lambda: self.t + 0.001)
        return plays


@pytest.mark.parametrize("keep", [True, False])
def test_both_hits_are_deflected_by_the_program_whether_or_not_the_game_raises_the_guard_again(keep):
    sim = Fight(starts=(1.0, 6.0), keep=keep)
    plays = sim.run()
    assert [h for h, _ in sim.sent] == [1, 2, 1, 2] and all(p["both"] for p in plays) and len(plays) == 2
    first, second = (t - 1.0 for _, t in sim.sent[:2])
    assert 0.69 <= first <= 0.72 and 0.835 + 0.10 <= second <= 0.835 + 0.246
    assert sim.tones == ["start", "both"] * 2 and "两刀都成了" in game.tell(plays) and sim.stops == {}


def test_nothing_is_pressed_while_wolf_swings_and_the_owner_is_told_why():
    sim = Fight(wolf=[(0.9, SWING), (1.9, IDLE)])
    play, = sim.run()
    assert 1 not in [h for h, _ in sim.sent] and not play["both"] and play["hits"][1]["result"] == "hit"
    assert "你在出刀" in game.tell([play])


@pytest.mark.parametrize("name, value", [("front", lambda t: False), ("locked", lambda t: False), ("dist", lambda t: 5.0)])
def test_no_press_without_the_window_the_lock_or_the_reach(name, value):
    sim = Fight(**{name: value})
    play, = sim.run()
    assert sim.sent == [] and not play["both"] and sim.tones == ([] if name in ("front", "dist") else ["start"])


def test_a_hit_from_just_over_three_metres_is_deflected_too():
    play, = Fight(dist=lambda t: 3.45).run()         # as far as a first hit has landed from in the owner's fights
    assert play["both"]


def test_losing_the_lock_ends_that_play_only():
    sim = Fight(starts=(1.0, 6.0), locked=lambda t: not 1.4 < t < 1.6)
    plays = sim.run()
    assert [t > 6 for _, t in sim.sent] == [True, True] and [p["both"] for p in plays] == [False, True] and sim.stops == {"locked": 1}


def test_the_owners_own_deflects_are_his():
    sim = Fight(owner=[1.64, 1.92])
    play, = sim.run()
    assert sim.sent == [] and [r["by"] for r in play["hits"].values()] == ["owner", "owner"] and not play["both"]
    sim = Fight(owner=[2.05])
    play, = sim.run()
    assert [h for h, _ in sim.sent] == [1, 2] and play["hits"][2]["by"] == "unclear" and not play["both"]


def test_a_guard_too_soon_after_the_press_is_not_counted_as_the_programs():
    sim = Fight(owner=[1.68])                        # the owner guards a moment before the program presses
    play, = sim.run()
    assert sim.sent[0][0] == 1 and play["hits"][1]["result"] == "deflect" and play["hits"][1]["by"] == "unclear" and not play["both"]


def test_an_attack_broken_off_early_is_not_judged_as_a_failure():
    plays = Fight(starts=(1.0, 6.0), cut=(0,)).run()
    assert [p["hits"][1]["result"] for p in plays] == ["never came", "deflect"]
    assert "起手 2 次，其中 1 次打了出来，1 次两刀" in game.tell(plays)


class Hand:
    def __init__(self, front=True, broken=False):
        self.events, self.keys, self.is_front, self.broken = [], [], front, broken

    def send(self, up, key="guard"):
        self.events.append(("up" if up else "down", time.perf_counter()))
        self.keys.append(key)
        return 1

    def tell(self, word):
        if self.broken:
            raise BrokenPipeError
        self.events.append((word, time.perf_counter()))


def order(hand, n=1, age=0.0):
    finger = game.Finger(hand, hand, lambda: hand.is_front)
    for i in range(n):
        finger.orders.put(((1, 2, 3, 3004, i + 1), "standing", time.perf_counter() - age))
    finger.start()
    finger.close()
    return finger


@pytest.fixture
def unhurried(monkeypatch):
    """The other tests may keep the computer busy: how old an order may be matters only where that is tested."""
    monkeypatch.setattr(game, "LATE_S", 9.0)


def test_the_finger_tells_first_holds_fifty_ms_and_always_releases(unhurried):
    hand = Hand()
    finger = order(hand)
    assert [e for e, _ in hand.events] == [b"D", "down", "up", b"U"]
    held = finger.done[0]["up"][0] - finger.done[0]["down"][0]
    assert po.HOLD_S <= held < po.CAP_S


def test_the_finger_presses_and_releases_the_key_it_was_asked_for(unhurried):
    hand = Hand()
    finger = game.Finger(hand, hand, lambda: True)
    finger.start()
    for which in ("step", "guard", "jump"):
        finger.press((1, 2, 3, 3080, 1), "step", which)
        time.sleep(0.08)
    finger.close()
    assert hand.keys == ["step", "step", "guard", "guard", "jump", "jump"] and [r["key"] for r in finger.done] == ["step", "guard", "jump"]


def walk(hand, seconds, finger=None, every=0.008):
    """W asked for at every sample, for so long."""
    finger = finger or game.Finger(hand, hand, lambda: hand.is_front)
    if not finger.is_alive():
        finger.start()
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        finger.walk(True)
        time.sleep(every)
    return finger


def test_w_stays_down_while_it_is_asked_for_and_the_second_process_keeps_hearing_of_it(unhurried):
    hand = Hand()
    finger = walk(hand, 0.4)
    finger.walk(False)
    time.sleep(0.05)
    finger.close()
    said = [e for e, _ in hand.events]
    assert hand.keys == ["forward"] * 2 and [e for e in said if e in ("down", "up")] == ["down", "up"]
    assert said[0] == b"D" and said[-1] == b"U" and said.count(b"D") >= 8
    beats = [t for e, t in hand.events if e == b"D"]
    assert max(b - a for a, b in zip(beats, beats[1:])) < po.CAP_S
    row, = finger.done
    assert row["key"] == "forward" and 0.3 < row["up"][0] - row["down"][0] < 0.5


def test_a_walk_asked_for_during_a_press_begins_once_and_after_it(unhurried):
    hand = Hand()
    finger = walk(hand, 0.0)
    finger.press((), "swing", "attack")
    walk(hand, 0.15, finger)
    finger.close()
    acts = [e for e, _ in hand.events if e in ("down", "up")]
    assert list(zip(hand.keys, acts)) == [("attack", "down"), ("attack", "up"), ("forward", "down"), ("forward", "up")]
    assert [("skipped" in r) for r in finger.done] == [False, False]


def test_w_comes_up_by_itself_when_nobody_asks_any_more_or_the_game_is_not_in_front(unhurried):
    for leave in (False, True):
        hand = Hand()
        finger = walk(hand, 0.15)
        asked = time.perf_counter()
        hand.is_front = not leave
        time.sleep(0.2)
        assert [e for e, _ in hand.events][-2:] == ["up", b"U"] and hand.events[-2][1] - asked < po.CAP_S and not finger.walking
        finger.close()


def test_a_press_ends_the_walk_first_and_the_walk_goes_on_when_it_is_asked_for_again(unhurried):
    hand = Hand()
    finger = walk(hand, 0.1)
    finger.press((1, 2, 3, 3000, 1), "raise")
    time.sleep(0.09)
    walk(hand, 0.1, finger)
    finger.press((1, 2, 3, 3092, 3), "back", "step back")
    time.sleep(0.12)
    finger.close()
    acts = [e for e, _ in hand.events if e in ("down", "up")]
    assert list(zip(hand.keys, acts)) == [("forward", "down"), ("forward", "up"), ("guard", "down"), ("guard", "up"), ("forward", "down"),
                                          ("forward", "up"), ("back", "down"), ("step", "down"), ("step", "up"), ("back", "up")]
    assert finger.done[1]["down"][0] - finger.done[1]["asked"] < 0.01


def test_an_order_too_old_is_refused():
    hand = Hand()
    assert order(hand, age=0.2).done[0]["skipped"] == "too late" and hand.events == []


@pytest.mark.parametrize("hand, why", [(Hand(front=False), "game not in front"), (Hand(broken=True), "second process gone")])
def test_the_finger_refuses(hand, why, unhurried):
    finger = order(hand)
    assert finger.done[0]["skipped"] == why and "down" not in [e for e, _ in hand.events]
    assert finger.gone is (why == "second process gone")


def test_a_run_has_a_budget(monkeypatch, unhurried):
    monkeypatch.setattr(game, "BUDGET", 2)
    monkeypatch.setattr(po, "HOLD_S", 0.001)
    hand = Hand()
    assert [r.get("skipped") for r in order(hand, n=3).done] == [None, None, "budget"] and [e for e, _ in hand.events].count("down") == 2


def test_the_measured_profile_and_the_classes_it_relies_on():
    assert game.MEASURED.delay_min < 0.0206 and game.MEASURED.delay_max > 0.0353
    assert [responses.wolf_class(a) for a in (DEFLECT, DEFLECT + 1, GUARDED)] == ["deflect", "deflect", "guard"]
    assert responses.wolf_class(HIT) == "hit" and responses.wolf_class(SWING) == "own_attack"
