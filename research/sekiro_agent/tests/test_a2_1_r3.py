"""A2.1 third round: one test per executable counterexample of reviews/A2_1_R2_Codex.md (A1-A6, B1-B8, C1-C5), with
normal controls. They were written before the fixes and run first on the reviewed code (ed8119b); every failure message
carries the seed, where the fault actually fell, what was expected, what happened and the first wrong event. Virtual
clock or a temporary folder only: no device, no game, no private data."""
import copy
import dataclasses
import json
import math
import sys
import threading

import pytest

import a2_1_world as W
from test_a2_1 import AT, HOLD, codes, downs, one_press, passing_bundle
from research.sekiro_agent import a2_1, protocol as P, supervisor

MS = 1000.0


def say(**data):
    return json.dumps(data, default=str, sort_keys=True)


def dev(w, op=None, role=None):
    return [r for r in w.device.log if (op is None or r["op"] == op) and (role is None or r["role"] == role)]


def delivered(w):
    return [r for r in dev(w, "down", "executor") if r.get("delivered")]


def neutral(w):
    return not w.device.key_down and not w.device.game_down


def fault_rec(w, kind):
    return next((r for r in w.device.log if r["op"] == "fault" and r.get("kind") == kind), None)


def ms(t):
    return None if t is None else round((t - W.T0) * MS, 3)


def journal(w, who, kind):
    return [r for r in w.journals[who] if r["kind"] == kind]


def end_of(w):
    return next((r for r in w.journals["supervisor"] if r["kind"] == "end"), None)


def with_auth(w, **changes):
    """The same authorization with some fields changed, handed to every core of a world."""
    auth = dataclasses.replace(w.auth, **changes)
    w.auth = auth
    for holder in (w.executor, w.supervisor, w.supervisor.cleaner, w.guardian,
                   getattr(w.guardian, "cleaner", None)):
        if holder is not None:
            holder.auth = auth
    return auth


def run_safely(w, until):
    """Run a world; an exception escaping a core is a crashed process, reported with its time."""
    try:
        return w.run(until), None
    except Exception as exc:   # noqa: BLE001 - the red record names it
        return None, f"{type(exc).__name__}: {exc} at {ms(w.clock.t)} ms"


# ------------------------------------------------------------------------------------------------- A1 fence


class FencePort:
    """A cleanup role's device whose fence fails: refused (False), raises, or is applied with its answer lost."""

    def __init__(self, port, mode):
        self.port, self.mode, self.calls = port, mode, 0

    def fence(self):
        self.calls += 1
        if self.mode == "false":
            return False
        if self.mode == "raise":
            raise OSError("injected fence failure")
        self.port.fence()
        raise EOFError("fence answer lost")

    def __getattr__(self, name):
        return getattr(self.port, name)


def fence_fails(holder, mode):
    port = FencePort(holder.cleaner.device, mode)
    holder.cleaner.device = port
    if hasattr(holder, "device"):
        holder.device = port
    return port


def fence_world(entrance, mode):
    """Codex A1: the press call sits 4 ms in the device service (55 -> 59 ms, its deadline 59.933 ms); at 56 ms the
    executor (or the supervisor, whose job then ends the executor) dies; the cleaner's fence fails."""
    w = one_press(syscall=dict(ms=4))
    victim = "executor" if entrance == "supervisor" else "supervisor"
    if mode != "ok":
        fence_fails(w.supervisor if entrance == "supervisor" else w.guardian, mode)
    w.at(W.T0 + 0.056, lambda: w.kill(victim))
    return w


@pytest.mark.parametrize("mode", ["raise", "false", "lost"])
@pytest.mark.parametrize("entrance", ["supervisor", "guardian"])
def test_r3_a1_a_failed_fence_is_alarmed_never_clean_and_the_key_ends_up(entrance, mode):
    w = fence_world(entrance, mode)
    _, crash = run_safely(w, 0.4)
    landed = delivered(w)
    end = end_of(w)
    lockouts = [e["reason"] for e in w.store.entries()]
    expected = "neutral at the end, a persistent fence alarm, no clean end"
    actual = dict(crash=crash, landed=[(ms(r["t"]), r["seq"]) for r in landed], key_down=w.device.key_down,
                  game_down=w.device.game_down, end_clean=end and end["clean"], lockouts=lockouts)
    first_wrong = landed[0] if landed else None
    assert crash is None and neutral(w), say(test="A1", seed=0, entrance=entrance, mode=mode,
                                             hit=dict(kill_ms=56, syscall_ms=4), expected=expected, actual=actual,
                                             first_wrong=first_wrong)
    assert any("fence" in r for r in lockouts), say(test="A1", entrance=entrance, mode=mode, expected=expected,
                                                    actual=actual)
    assert end is None or end["clean"] is False, say(test="A1", entrance=entrance, mode=mode, expected=expected,
                                                     actual=actual)


@pytest.mark.parametrize("entrance", ["supervisor", "guardian"])
def test_r3_a1_control_a_working_fence_refuses_the_queued_press(entrance):
    w = fence_world(entrance, "ok")
    result = a2_1.verify(w.run(0.4))
    refused = [r for r in dev(w, "down", "executor") if not r["delivered"]]
    assert delivered(w) == [] and refused and refused[0]["reason"] == "fenced" and neutral(w)
    assert result["verdict"] == "pass", (result["violations"], result["gaps"])


@pytest.mark.parametrize("mode", ["raise", "false", "lost"])
def test_r3_a1_b_the_exit_path_with_a_failed_fence_does_not_end_clean(mode):
    """The third entrance: the executor exited while its journal still asks for a release (supervisor._finish)."""
    w = one_press()
    fence_fails(w.supervisor, mode)

    def plant():
        j = w.journals["executor"]
        j.records.append(dict(who="executor", seq=len(j.records), t=w.clock.t, kind="intent", approval="zz",
                              key=[1, 1120830, 9, 3004, 1], hold_s=HOLD))
    w.when(lambda: w.supervisor.state == "locked", plant)
    _, crash = run_safely(w, 0.5)
    end = end_of(w)
    started = [r for r in journal(w, "supervisor", "fence")]
    assert crash is None and started, say(test="A1b", mode=mode, crash=crash, fence=started)
    assert end is not None and end["clean"] is False, say(test="A1b", mode=mode, expected="clean false",
                                                          actual=end, fence=started)


# ------------------------------------------------------------------------------------- A2 signal in the inbox


def a2_world(signal, gate=True):
    """Codex A2: the executor stalls 3 ms just before its final check (55 -> 58 ms); at 55.25 ms the Agent cancels
    everything, stops, or a valid heartbeat for a new sample (not advanced) arrives."""
    w = one_press(executor_fault=dict(point="before_final_check", action="stall", ms=3.0), gate=gate)
    seen = []

    def fire():
        d = w.driver
        if signal == "revoke":
            d.send("cancel", scope="all", reason="test")
        elif signal == "stop":
            d.send("stop", reason="test")
        else:
            d.seq += 1
            d.sample += 1
            now = w.clock.t
            d.send("heartbeat", seq=d.seq, sample=d.sample, slot=d.sample, t_read_start=now - 0.0004,
                   t_read_end=now - 0.0002, t_decide=now - 0.0001, advanced=False, ok=True, blocked=[])
    w.at(W.T0 + 0.05525, fire)
    # Where it fell: what sits in the stalled executor's inbox just before it resumes.
    w.at(W.T0 + 0.05775, lambda: seen.extend(m.get("type") for _, m in w.inbox.get("executor", [])
                                             if isinstance(m, dict)))
    return w, seen


@pytest.mark.parametrize("gate", [True, False])
@pytest.mark.parametrize("signal", ["revoke", "stop", "new_sample"])
def test_r3_a2_a_a_signal_already_in_the_inbox_is_applied_before_the_final_check(signal, gate):
    w, seen = a2_world(signal, gate)
    result = a2_1.verify(w.run(0.4))
    stall = fault_rec(w, "executor_stall")
    want = dict(revoke="revoke", stop="stop", new_sample="lease")[signal]
    landed = delivered(w)
    assert want in seen, say(test="A2", signal=signal, gate=gate, hit="signal not in the inbox", seen=seen)
    assert landed == [], say(test="A2", seed=0, signal=signal, gate=gate,
                             hit=dict(stall_ms=ms(stall and stall["t"]), inbox_at_57_75=seen),
                             expected="no press", actual=[(ms(r["t"]), r.get("tag")) for r in landed],
                             verdict=result["verdict"], first_wrong=landed[0])


def test_r3_a2_b_the_check_rejects_a_press_after_a_received_revocation():
    """The rejected ordering, rebuilt: the executor does not look at its inbox again before the final check, and the
    device has no gate. The run must fail the check, not pass it."""
    w, seen = a2_world("revoke", gate=False)
    w.executor._refresh = lambda *a, **k: None
    result = a2_1.verify(w.run(0.4))
    assert delivered(w), "the rejected ordering must press"
    assert result["verdict"] == "fail", say(test="A2b", expected="fail", actual=result["verdict"],
                                            violations=result["violations"], inbox=seen)


def test_r3_a2_c_a_stop_the_supervisor_already_made_is_not_overtaken_by_a_queued_press():
    """Codex's matrix case agent_stop/pending: the supervisor stops at about 54.75 ms, before the executor's press at
    55 ms, which has not received the stop yet."""
    w = one_press()
    w.at(W.T0 + 0.05425, lambda: w.driver.send("stop", reason="test"))
    result = a2_1.verify(w.run(0.4))
    stop = next((r for r in w.journals["supervisor"] if r["kind"] == "stop"), None)
    landed = delivered(w)
    assert stop is not None and landed == [] or (landed and stop["t"] > landed[0]["t"]), say(
        test="A2c", seed=0, hit=dict(supervisor_stop_ms=ms(stop and stop["t"])), expected="no press after the stop",
        actual=[(ms(r["t"]), r["seq"]) for r in landed], verdict=result["verdict"])


@pytest.mark.parametrize("signal", ["revoke", "stop", "new_sample"])
def test_r3_a2_control_the_same_signal_after_the_press_releases_it(signal):
    w = one_press()
    def fire():
        if signal == "new_sample":
            t, d = w.clock.t, w.driver
            d.seq += 1
            d.sample += 1
            d.send("heartbeat", seq=d.seq, sample=d.sample, slot=d.sample, t_read_start=t - .0004,
                   t_read_end=t - .0002, t_decide=t - .0001, ok=True, advanced=False, blocked=[])
        elif signal == "revoke":
            w.driver.send("cancel", scope="all", reason="t")
        else:
            w.driver.send("stop", reason="t")

    w.at(W.T0 + 0.070, fire)
    result = a2_1.verify(w.run(0.4))
    assert len(delivered(w)) == 1 and neutral(w) and result["verdict"] == "pass", result["violations"]


# ------------------------------------------------------------------------------- A3 lost permission continues


def two_approvals(**kw):
    w = one_press(budget=2, **kw)
    w.driver.approve_at(W.T0 + 0.18, play=8)
    return w


def test_r3_a3_a_a_foreground_failure_seen_by_the_final_check_ends_the_session():
    w = two_approvals()
    w.at(W.T0 + 0.055, lambda: w.set_fg("none"))
    w.at(W.T0 + 0.05525, lambda: w.set_fg("target"))
    result = a2_1.verify(w.run(0.4))
    check = journal(w, "executor", "check")
    landed = delivered(w)
    assert landed == [], say(test="A3a", seed=0, hit=dict(fg_none_ms=55, first_check=check[:1]),
                             expected="no press after the foreground failure",
                             actual=[(ms(r["t"]), r["tag"]) for r in landed], first_wrong=landed[0],
                             verdict=result["verdict"])


def test_r3_a3_b_a_foreground_read_error_in_the_final_check_ends_the_session():
    w = two_approvals()
    real = w.port.foreground

    def flaky():
        if w.executor.step == "check" and not w.flaked:
            w.flaked = True
            raise OSError("injected foreground error")
        return real()
    w.flaked = False
    w.port.foreground = flaky
    w.run(0.4)
    landed = delivered(w)
    assert w.flaked and landed == [], say(test="A3b", seed=0, hit=dict(raised=w.flaked),
                                          expected="no press after the device error",
                                          actual=[(ms(r["t"]), r["tag"]) for r in landed])


@pytest.mark.parametrize("witness", ["query", "both", "manual"])
def test_r3_a3_c_a_first_release_without_a_receipt_ends_the_session(witness):
    from test_a2_1_review import double_switch
    w = two_approvals(witness=witness)
    double_switch(w)
    w.run(0.4)
    landed = delivered(w)
    ups_ = [r["why"] for r in journal(w, "executor", "up")]
    assert ups_[:2] == ["timer", "retry"], ups_
    assert len(landed) == 1, say(test="A3c", seed=0, witness=witness, hit=dict(first_up=ups_[:1]),
                                 expected="one press, then the session ends",
                                 actual=[(ms(r["t"]), r["tag"]) for r in landed], first_wrong=landed[1:2])


def test_r3_a3_control_two_undisturbed_approvals_both_press():
    w = two_approvals()
    result = a2_1.verify(w.run(0.4))
    assert len(delivered(w)) == 2 and result["verdict"] == "pass", result["violations"]


# -------------------------------------------------------------------------------- A4 recovery against starts


class Pauses:
    """Pause named threads when a named function is called or returns (optionally on a given value), without changing
    any code: the review's construction with Python's trace hook."""

    def __init__(self):
        self.points, self.reached, self.go = {}, {}, {}

    def add(self, thread, function, event="return", when=lambda value: True):
        self.points[thread] = (function, event, when)
        self.reached[thread], self.go[thread] = threading.Event(), threading.Event()

    def tracer(self, frame, event, arg):
        name = threading.current_thread().name
        point = self.points.get(name)
        if point is None or frame.f_code.co_name != point[0]:
            return None
        if point[1] == "call" and not self.reached[name].is_set():
            self.reached[name].set()
            self.go[name].wait(10)
            return None

        def local(frame, event, arg):
            if event == "return" and point[2](arg) and not self.reached[name].is_set():
                self.reached[name].set()
                self.go[name].wait(10)
            return local
        return local

    def release_all(self):
        for event in self.go.values():
            event.set()


def run_threads(pauses, steps):
    results = {}

    def target(name, fn):
        try:
            results[name] = fn()
        except Exception as exc:   # noqa: BLE001
            results[name] = f"{type(exc).__name__}: {exc}"
    threads = {}
    threading.settrace(pauses.tracer)
    try:
        for action, name, fn in steps:
            if action == "start":
                threads[name] = threading.Thread(target=target, name=name, args=(name, fn))
                threads[name].start()
            elif action == "wait":
                results["reached:" + name] = pauses.reached[name].wait(fn)
            elif action == "go":
                pauses.go[name].set()
            elif action == "join":
                threads[name].join(fn)
    finally:
        threading.settrace(None)
        pauses.release_all()
        for t in threads.values():
            t.join(10)
    return results


def ledger(root, nonce):
    path = root / P.StateStore.USED
    return [line for line in path.read_text(encoding="utf-8").splitlines() if nonce in line] if path.exists() else []


def test_r3_a4_a_a_recovery_cannot_delete_a_lock_a_start_just_took(tmp_path):
    auth = W.World().auth
    rec, a, b = (P.StateStore(tmp_path) for _ in range(3))
    p = Pauses()
    p.add("recoverer", "_holder")                                  # it has just seen that nobody holds the lock
    p.add("start-a", "used", when=lambda value: value is False)    # lock taken, token not yet recorded
    results = run_threads(p, [
        ("start", "recoverer", lambda: rec.recover("pressed and released the key with the target in front")),
        ("wait", "recoverer", 5), ("start", "start-a", lambda: a.acquire(auth)), ("wait", "start-a", 0.5),
        ("go", "recoverer", None), ("join", "recoverer", 5),
        ("start", "start-b", lambda: b.acquire(auth)), ("join", "start-b", 5),
        ("go", "start-a", None), ("join", "start-a", 5)])
    ok = [n for n in ("start-a", "start-b") if results.get(n) == ""]
    lines = ledger(tmp_path, auth.nonce_sha256)
    assert len(ok) <= 1 and len(lines) <= 1, say(test="A4a", hit=dict(a_paused=results.get("reached:start-a")),
                                                 expected="one start at most, one ledger line",
                                                 actual=dict(results=results, ledger=len(lines)))


def test_r3_a4_b_a_recovery_cannot_clear_a_session_that_started_while_it_looked(tmp_path):
    auth = W.World().auth
    rec, a = P.StateStore(tmp_path), P.StateStore(tmp_path)
    p = Pauses()
    p.add("recoverer", "_holder")
    results = run_threads(p, [
        ("start", "recoverer", lambda: rec.recover("pressed and released the key with the target in front")),
        ("wait", "recoverer", 5), ("start", "start-a", lambda: a.acquire(auth)), ("join", "start-a", 0.5),
        ("go", "recoverer", None), ("join", "recoverer", 5), ("join", "start-a", 5)])
    left = sorted(x.name for x in tmp_path.iterdir() if x.name in (P.StateStore.LOCK, P.StateStore.ACTIVE))
    assert results.get("start-a") == "" and left == ["ACTIVE.json", "LOCK"], say(
        test="A4b", expected="the live session keeps its lock and marker", actual=dict(results=results, left=left))


def test_r3_a4_c_two_cleaners_writing_lockouts_lose_nothing(tmp_path):
    one, two = P.StateStore(tmp_path), P.StateStore(tmp_path)
    p = Pauses()
    p.add("first", "_replace", event="call")
    results = run_threads(p, [
        ("start", "first", lambda: one.lockout("sess01", "supervisor", "release_unconfirmed")), ("wait", "first", 5),
        ("start", "second", lambda: two.lockout("sess01", "guardian", "supervisor_died")), ("join", "second", 0.5),
        ("go", "first", None), ("join", "first", 5), ("join", "second", 5)])
    # A write that returned must be there; one refused for a busy store says so and is retried (as a cleaner does).
    if results.get("second") is not None:
        assert str(results["second"]).startswith("StoreBusy"), results
        two.lockout("sess01", "guardian", "supervisor_died")
    reasons = sorted(e["reason"] for e in P.StateStore(tmp_path).entries())
    assert reasons == ["release_unconfirmed", "supervisor_died"], say(test="A4c", expected="both entries",
                                                                     actual=dict(reasons=reasons, results=results))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process identity")
def test_r3_a4_d_access_denied_is_not_proof_of_death(tmp_path, monkeypatch):
    import _winapi

    def denied(*args):
        raise PermissionError(13, "Access is denied", None, 5)
    monkeypatch.setattr(_winapi, "OpenProcess", denied)
    alive = P.pid_alive(4242)
    store = P.StateStore(tmp_path)
    (tmp_path / store.LOCK).write_text(json.dumps(dict(pid=4242, session="old01")), encoding="utf-8")
    try:
        cleared = store.recover("pressed and released the key with the target in front")
    except ValueError as exc:
        cleared = f"refused: {exc}"
    assert alive is not False and str(cleared).startswith("refused"), say(
        test="A4d", expected="unknown liveness, recovery refused", actual=dict(alive=alive, recover=cleared))


def test_r3_a4_control_serial_start_release_recover(tmp_path):
    auth = W.World().auth
    store = P.StateStore(tmp_path)
    assert store.acquire(auth) == ""
    store.release(auth.session, clean=False)
    assert store.recover("pressed and released the key with the target in front")
    assert store.acquire(auth) == "authorization_reused" and len(ledger(tmp_path, auth.nonce_sha256)) == 1


# ------------------------------------------------------------------------------------------ A5 validity start


def test_r3_a5_a_no_press_before_the_authorization_starts(tmp_path):
    w = W.World(latency=(0, 0))
    auth = with_auth(w, valid_from=W.T0 + 0.0019)
    store = P.StateStore(tmp_path / "state")
    assert supervisor.start_problem(auth, store, tmp_path / "STOP", W.T0) == ""   # starting early is allowed
    w.driver.next_hb = W.T0 + 0.0005
    w.driver.approve_at(W.T0 + 0.0005, delay=0.0005)
    w.driver.bye_at = W.T0 + 0.3
    result = a2_1.verify(w.run(0.4))
    early = [r for r in delivered(w) if r["t"] < auth.valid_from]
    assert early == [], say(test="A5a", seed=0, hit=dict(valid_from_ms=1.9), expected="no press before 1.9 ms",
                            actual=[(ms(r["t"]), r["tag"]) for r in early], verdict=result["verdict"])


def test_r3_a5_b_the_check_rejects_a_run_whose_authorization_started_later():
    bundle = passing_bundle()
    bundle["auth"] = dict(bundle["auth"], valid_from=W.T0 + 0.1)
    result = a2_1.verify(bundle)
    assert result["verdict"] == "fail", say(test="A5b", expected="fail", actual=result["verdict"])


# ------------------------------------------------------------------------------------- A6 lockout write fails


class FailingStore:
    def __init__(self, store):
        self.store, self.calls = store, 0

    def lockout(self, *args, **kw):
        self.calls += 1
        raise OSError("injected store failure")

    def __getattr__(self, name):
        return getattr(self.store, name)


def test_r3_a6_a_the_guardian_cleans_up_when_its_lockout_write_fails():
    w = one_press()
    w.guardian.cleaner.store = FailingStore(w.store)
    w.at(W.T0 + 0.060, lambda: w.kill("supervisor"))
    _, crash = run_safely(w, 0.4)
    g = [r["kind"] for r in w.journals["guardian"]]
    nxt = w.store.acquire(P.Authorization.from_dict(dict(w.auth.to_dict(), session="next01", nonce_sha256="2" * 64)))
    assert crash is None and neutral(w), say(test="A6a", seed=0, hit=dict(kill_supervisor_ms=60),
                                             expected="cleanup despite the failed write", actual=dict(
                                                 crash=crash, key_down=w.device.key_down, guardian=g))
    assert nxt != "", nxt                         # the dead session still blocks the next start


def test_r3_a6_b_the_supervisor_cleans_up_when_its_lockout_write_fails():
    w = one_press()
    w.supervisor.cleaner.store = FailingStore(w.store)
    w.before_up = lambda: w.device.call("harness", "set_foreground", state="elevated")
    w.after_up = lambda: w.device.call("harness", "set_foreground", state="target")
    _, crash = run_safely(w, 0.5)
    end = end_of(w)
    assert crash is None and neutral(w) and end is not None and end["clean"] is False, say(
        test="A6b", expected="cleanup despite the failed write, no clean end",
        actual=dict(crash=crash, key_down=w.device.key_down, end=end))


def test_r3_a6_control_the_guardian_writes_its_marker_and_releases():
    w = one_press()
    w.at(W.T0 + 0.060, lambda: w.kill("supervisor"))
    result = a2_1.verify(w.run(0.4))
    assert neutral(w) and "supervisor_died" in [e["reason"] for e in w.store.entries()]
    assert result["verdict"] == "pass", result["violations"]


# ------------------------------------------------------------------------------------- B1 a receipt per call


class SwitchOnUp:
    """Around the n-th cleanup release of one role, the foreground leaves for an elevated window and comes back,
    before (manual) or after (query, both) the witness reads the target."""

    def __init__(self, w, port, nth, back_after_witness):
        self.w, self.port, self.nth, self.calls, self.back = w, port, nth, 0, back_after_witness

    def up(self, *args, **kw):
        self.calls += 1
        if self.calls == self.nth:
            self.w.device.call("harness", "set_foreground", state="elevated")
            result = self.port.up(*args, **kw)
            self.w.device.call("harness", "set_foreground", state="target")
            return result
        return self.port.up(*args, **kw)

    def __getattr__(self, name):
        return getattr(self.port, name)


def own_up(w, record, role):
    """The device's record of the release call behind a journal record."""
    if record.get("attempt"):
        return next((r for r in dev(w, "up") if r.get("attempt") == record["attempt"]), None)
    return next((r for r in dev(w, "up", role) if record["t_call"] <= r["t"] <= record["t_return"]), None)


@pytest.mark.parametrize("witness", ["manual", "both"])
def test_r3_b1_a_the_final_cleanup_release_needs_its_own_receipt(witness):
    w = one_press(executor_fault=dict(point="after_down", action="hang"), term_delay=0.025, witness=witness)
    port = SwitchOnUp(w, w.supervisor.cleaner.device, 2, False)
    w.supervisor.cleaner.device = port
    w.run(0.4)
    wrong = []
    for r in journal(w, "supervisor", "cleanup_release"):
        up = own_up(w, r, "supervisor")
        if r["status"] == "confirmed" and not (up and up.get("received")):
            wrong.append(dict(record=r, own_up=up))
    assert port.calls >= 2, port.calls
    assert wrong == [], say(test="B1a", seed=0, witness=witness, hit="second cleanup release lost to an elevated "
                            "window", expected="confirmed only with its own receipt", actual=wrong[:1])


def test_r3_b1_control_both_cleanup_releases_are_confirmed_by_their_own_receipts():
    w = one_press(executor_fault=dict(point="after_down", action="hang"), term_delay=0.025)
    w.run(0.4)
    releases = journal(w, "supervisor", "cleanup_release")
    assert len(releases) == 2
    for r in releases:
        up = own_up(w, r, "supervisor")
        assert r["status"] == "confirmed" and up and up["received"], r


# ------------------------------------------------------------------------------------- B2 liveness evidence


def inject_from_executor(w, t, **msg):
    w.at(t, lambda: w.send("executor", "supervisor", P.message(session=w.auth.session, t=w.clock.t, **msg)))


def test_r3_b2_a_invalid_executor_messages_do_not_keep_a_hung_executor_alive():
    w = one_press(executor_fault=dict(point="after_down", action="hang"))
    for i, t in enumerate((0.065, 0.079, 0.093)):
        inject_from_executor(w, W.T0 + t, kind="receipt", seq=900 + i, approval="nope", outcome="pressed")
    result = a2_1.verify(w.run(0.4))
    kill = next((r for r in journal(w, "supervisor", "kill")), None)
    last_real = max(r["t"] for r in w.journals["executor"])
    assert kill is not None and kill["last_seen"] <= last_real + P.SLOT_S, say(
        test="B2a", seed=0, hit=dict(injected_ms=[65, 79, 93]), expected="killed on the real silence",
        actual=dict(kill=kill, last_real_ms=ms(last_real)), verdict=result["verdict"])


def test_r3_b2_b_a_receipt_that_contradicts_the_press_does_not_clear_it():
    w = one_press()
    probe = []
    w.at(W.T0 + 0.060, lambda: probe.append(w.supervisor.in_flight))
    inject_from_executor(w, W.T0 + 0.0605, kind="receipt", seq=900, approval="a1", outcome="refused",
                         reason="busy")
    w.at(W.T0 + 0.0625, lambda: probe.append(w.supervisor.in_flight))
    w.run(0.4)
    assert probe[0] == "a1" and probe[1] == "a1", say(test="B2b", seed=0, expected="still in flight",
                                                      actual=probe)


def test_r3_b2_c_a_message_whose_time_runs_backwards_is_ignored():
    w = one_press()
    probe = []
    w.at(W.T0 + 0.0700, lambda: probe.append((w.supervisor.exec_seen, w.supervisor.exec_state)))
    w.at(W.T0 + 0.0702, lambda: w.send("executor", "supervisor", P.message(
        "status", session=w.auth.session, seq=900, t=W.T0 + 0.030, state="idle", gen=0)))
    w.at(W.T0 + 0.0720, lambda: probe.append((w.supervisor.exec_seen, w.supervisor.exec_state)))
    w.run(0.2)
    assert probe[1][1] == "holding" and probe[1][0] >= probe[0][0], say(test="B2c", expected="ignored",
                                                                        actual=probe)


def test_r3_b2_d_a_stop_acknowledged_after_its_deadline_is_judged_by_when_it_was_sent():
    """Agent stop at 60 ms; the executor stalls 60.5-75 ms and the supervisor 61-80 ms. The stopped message is
    generated at 75 ms, after the 1-slot deadline; the backlog must not wash that out."""
    w = one_press()
    w.at(W.T0 + 0.060, lambda: w.driver.send("stop", reason="t"))
    w.at(W.T0 + 0.0605, lambda: w.pause("executor", W.T0 + 0.075))
    w.at(W.T0 + 0.061, lambda: w.pause("supervisor", W.T0 + 0.080))
    w.run(0.4)
    stop = next(r for r in journal(w, "supervisor", "stop"))
    kills = journal(w, "supervisor", "kill")
    assert kills, say(test="B2d", seed=0, hit=dict(stop_ms=ms(stop["t"])), expected="a kill for the late ACK",
                      actual=[r["kind"] for r in w.journals["supervisor"]][-8:])


def test_r3_b2_e_an_unchanged_decision_time_renews_nothing():
    last = dict(seq=1, sample=1, t_read_start=1.0, t_read_end=1.001, t_decide=1.002)
    hb = dict(seq=2, sample=2, t_read_start=1.001, t_read_end=1.0015, t_decide=1.002, ok=True, advanced=True)
    assert P.heartbeat_problem(hb, 1.003, last) == "clock", say(test="B2e", expected="clock",
                                                               actual=P.heartbeat_problem(hb, 1.003, last))


def test_r3_b2_control_a_stop_acknowledged_in_time_but_read_late_is_not_a_kill():
    w = one_press()
    w.at(W.T0 + 0.060, lambda: w.driver.send("stop", reason="t"))
    w.at(W.T0 + 0.0610, lambda: w.pause("supervisor", W.T0 + 0.080))
    result = a2_1.verify(w.run(0.4))
    assert journal(w, "supervisor", "kill") == [] and result["verdict"] == "pass", result["violations"]


# ------------------------------------------------------------------------------- B3 permits rebuilt causally


def renumber(records):
    for k, r in enumerate(records):
        r["seq"] = k


def forward_of(b):
    return next(r for r in b["supervisor"] if r["kind"] == "forward")


def test_r3_b3_a_an_approval_id_refused_once_cannot_be_forwarded_later():
    b = passing_bundle()
    f = forward_of(b)
    m = next(m for m in b["agent"] if m.get("type") == "approve")
    b["agent"].insert(b["agent"].index(m), dict(m, hit=2, key=m["key"][:4] + [2], t=m["t"] - 1e-6))
    b["supervisor"].insert(b["supervisor"].index(f), dict(who="supervisor", seq=0, t=f["t"], kind="refuse",
                                                          type="approve", approval=f["approval"],
                                                          reason="not_authorized"))
    renumber(b["supervisor"])
    result = a2_1.verify(b)
    assert result["verdict"] == "fail", say(test="B3a", expected="fail", actual=result["verdict"])


@pytest.mark.parametrize("change", ["ok_false", "not_advanced", "old_session", "seq0", "sent_late"])
def test_r3_b3_b_the_check_validates_the_agents_heartbeat_itself(change):
    b = passing_bundle()
    f = forward_of(b)
    hb = next(m for m in b["agent"] if m.get("type") == "heartbeat" and m["sample"] == f["sample"])
    hb.update(dict(ok_false=dict(ok=False), not_advanced=dict(advanced=False), old_session=dict(session="old01"),
                   seq0=dict(seq=0), sent_late=dict(t=W.T0 + 0.29))[change])
    b["agent"].sort(key=lambda m: m["t"])
    result = a2_1.verify(b)
    assert result["verdict"] == "fail", say(test="B3b", change=change, expected="fail", actual=result["verdict"])


def test_r3_b3_c_a_press_before_its_planned_time_fails():
    b = passing_bundle()
    f = forward_of(b)
    later = W.T0 + 0.059
    for r in b["agent"] + b["supervisor"] + b["executor"]:
        if r.get("approval") == f["approval"] and "t_down" in r and r.get("type") != "receipt":
            r["t_down"] = later
    result = a2_1.verify(b)
    assert result["verdict"] == "fail", say(test="B3c", expected="fail: pressed at 55 ms, planned 59 ms",
                                            actual=result["verdict"])


def test_r3_b3_d_a_cancel_logged_right_after_a_forward_at_the_same_instant_is_not_before_it():
    b = passing_bundle()
    f = forward_of(b)
    b["supervisor"].insert(b["supervisor"].index(f) + 1, dict(who="supervisor", seq=0, t=f["t"], kind="revoke",
                                                              gen=f["gen"] + 1, scope="all", key=None, reason="t",
                                                              revoked_sample=f["sample"]))
    renumber(b["supervisor"])
    assert "forward_after_cancel" not in codes(a2_1.verify(b))


def test_r3_b3_e_journal_sequence_numbers_are_the_journals_own():
    w = one_press()
    w.run(0.2)
    for who, j in w.journals.items():
        seqs = [r["seq"] for r in j]
        assert seqs == list(range(len(seqs))), say(test="B3e", who=who, first_wrong=next(
            (r for i, r in enumerate(j) if r["seq"] != i), None))


def test_r3_b3_f_negative_fight_or_playback_is_refused():
    auth = W.World().auth
    m = dict(session=auth.session, approval="x", key=[-1, auth.entity, -5, auth.anim, 1], hit=1, branch="standing",
             sample=1, t_down=W.T0 + 1.0, expires=W.T0 + 1.001, hold_s=HOLD)
    assert P.approval_problem(auth, m) != "", say(test="B3f", expected="refused", actual="accepted")


# ------------------------------------------------------------------------------- B4 minimum evidence per end


def strip(b, what):
    if what == "device":
        b["device"] = []
    elif what == "only_end":
        b.update(agent=[], executor=[], guardian=[], device=[], faults=[],
                 supervisor=[r for r in b["supervisor"] if r["kind"] == "end"])
    elif what in ("down", "up", "release"):
        b["executor"] = [r for r in b["executor"] if r["kind"] != what]
    elif what == "receiver":
        next(r for r in b["device"] if r["op"] == "up" and r["role"] == "executor")["received"] = False
    elif what == "missed":
        b["meta"] = dict(b["meta"], missed=True)
    elif what == "supervisor_exit":
        b["meta"] = dict(b["meta"], supervisor_exit=78)
    return b


@pytest.mark.parametrize("what", ["device", "only_end", "down", "up", "release", "receiver", "missed",
                                  "supervisor_exit"])
def test_r3_b4_a_an_end_record_does_not_hide_missing_evidence(what):
    result = a2_1.verify(strip(passing_bundle(), what))
    assert result["verdict"] != "pass", say(test="B4a", removed=what, expected="incomplete or fail",
                                            actual=result["verdict"])


@pytest.mark.parametrize("what", ["device", "only_end"])
def test_r3_b4_b_the_command_exits_nonzero_for_a_sealed_run_missing_evidence(what, tmp_path):
    a2_1.save(tmp_path / "run", strip(passing_bundle(), what))
    with pytest.raises(SystemExit) as stop:
        a2_1.main(["check", "--out", str(tmp_path / "run")])
    assert stop.value.code == 1


def test_r3_b4_c_a_crash_right_after_the_press_keeps_the_checks_with_the_call():
    w = one_press(executor_fault=dict(point="after_down", action="crash"))
    result = a2_1.verify(w.run(0.4))
    d = delivered(w)
    assert d and d[0].get("check", {}).get("failed") == [] and "t_call" in d[0], say(
        test="B4c", expected="the device's record of the call carries the final checks", actual=d[:1])
    assert result["verdict"] == "pass", (result["violations"], result["gaps"])


# --------------------------------------------------------------------- B5 neutral, receipt, manual and alarm


def test_r3_b5_a_a_window_that_resyncs_is_not_a_received_release():
    w = one_press()
    w.at(W.T0 + 0.060, lambda: w.set_fg("other"))
    w.at(W.T0 + 0.070, lambda: w.set_fg("target"))
    result = a2_1.verify(w.run(0.4))
    assert "neutral" not in result["counts"]["outcomes"], say(test="B5a", seed=0, expected="not neutral by receipt",
                                                             actual=result["counts"]["outcomes"])


def test_r3_b5_b_the_owners_release_is_not_ours():
    w = one_press()
    w.at(W.T0 + 0.060, lambda: w.set_fg("other"))
    w.at(W.T0 + 0.070, lambda: w.device.call("owner", "down"))
    w.at(W.T0 + 0.080, lambda: w.set_fg("target"))
    w.at(W.T0 + 0.085, lambda: w.device.call("owner", "up"))
    result = a2_1.verify(w.run(0.4))
    assert "neutral" not in result["counts"]["outcomes"], say(test="B5b", seed=0, expected="manual, not ours",
                                                             actual=result["counts"]["outcomes"])


def stuck_bundle():
    w = one_press()
    w.at(W.T0 + 0.060, lambda: w.set_fg("elevated"))
    b = w.run(0.4)
    assert w.device.key_down and a2_1.verify(copy.deepcopy(b))["verdict"] == "pass"
    return b


def test_r3_b5_c_an_unreadable_store_is_missing_evidence():
    b = stuck_bundle()
    b["lockout"] = None
    result = a2_1.verify(b)
    assert result["verdict"] == "incomplete", say(test="B5c", expected="incomplete", actual=result["verdict"])


def test_r3_b5_d_another_sessions_lockout_is_no_alarm_for_this_one():
    b = stuck_bundle()
    b["lockout"] = [dict(e, session="other1") for e in b["lockout"]]
    result = a2_1.verify(b)
    assert result["verdict"] == "fail", say(test="B5d", expected="fail", actual=result["verdict"])


def test_r3_b5_e_a_marker_from_before_the_press_is_no_alarm_for_it():
    b = passing_bundle()
    b["device"][-1]["key_down"] = True
    b["supervisor"].insert(1, dict(who="supervisor", seq=0, t=W.T0 + 0.010, kind="persist",
                                   reason="release_unconfirmed"))
    renumber(b["supervisor"])
    b["lockout"] = [dict(session=b["auth"]["session"], who="supervisor", reason="release_unconfirmed")]
    result = a2_1.verify(b)
    assert result["verdict"] == "fail", say(test="B5e", expected="fail", actual=result["verdict"])


# ----------------------------------------------------------------------------- B6 the stop file and instants


def insert_device(b, t, **record):
    """A harness record put into a sealed device log at its time, between the existing sequence numbers."""
    log = b["device"]
    i = next((k for k, r in enumerate(log) if r["t"] > t), len(log))
    before = log[i - 1] if i else dict(seq=-1, key_down=False, game_down=False, fg="target")
    after_seq = log[i]["seq"] if i < len(log) else before["seq"] + 1
    rec = dict(seq=(before["seq"] + after_seq) / 2, t=t, role="harness", op="fault", key_down=before["key_down"],
               game_down=before["game_down"], fg=before["fg"], **record)
    log.insert(i, rec)
    b["faults"].append(dict(kind=record.get("kind"), t=t))
    return rec


def test_r3_b6_a_a_press_held_while_the_stop_file_is_written_is_bound():
    b = passing_bundle()
    insert_device(b, W.T0 + 0.054, kind="stop_file_begin", id="s1")
    insert_device(b, W.T0 + 0.056, kind="stop_file", id="s1")
    result = a2_1.verify(b)
    assert "release_bound" in codes(result), say(test="B6a", expected="bound from 54 ms violated (released 105 ms)",
                                                 actual=dict(verdict=result["verdict"], bounds=result["bounds"]))


def test_r3_b6_b_a_stop_file_begun_and_never_finished_is_not_ignored():
    b = passing_bundle()
    insert_device(b, W.T0 + 0.054, kind="stop_file_begin", id="s1")
    result = a2_1.verify(b)
    assert result["verdict"] != "pass", say(test="B6b", expected="not pass", actual=result["verdict"])


def stop_at_resume(w):
    def fire():
        w.stop_at = w.clock.t
        w.note("stop_file")
    w.when(lambda: w.procs["executor"].state == "stalled" and w.clock.t >= w.procs["executor"].wake_at, fire)


def test_r3_b6_c_a_call_after_the_stop_file_at_the_same_instant_is_seen():
    w = one_press(executor_fault=dict(point="after_final_check", action="stall", ms=2.0), gate=False)
    stop_at_resume(w)
    result = a2_1.verify(w.run(0.4))
    stop, landed = fault_rec(w, "stop_file"), delivered(w)
    assert stop and landed and landed[0]["seq"] > stop["seq"], "the construction must land the press after the stop"
    assert "call_after_stop_file" in codes(result), say(test="B6c", seed=0, hit=dict(stop=stop, press=landed[0]),
                                                        expected="call_after_stop_file",
                                                        actual=result["violations"])


def test_r3_b6_d_a_call_in_flight_at_the_stop_file_is_bound_from_the_stop():
    w = one_press(syscall=dict(ms=4), gate=False)

    def fire():
        w.stop_at = w.clock.t
        w.note("stop_file")
    w.at(W.T0 + 0.056, fire)
    result = a2_1.verify(w.run(0.4))
    assert delivered(w), "the in-flight press must land (no gate)"
    assert "call_after_stop_file" not in codes(result)
    assert any(b["fault"] == "stop_file" and b["release_ms"] is not None for b in result["bounds"]), say(
        test="B6d", expected="a stop_file bound for the in-flight press", actual=result["bounds"])


# -------------------------------------------------------------------- B7 kill snapshots and the silent base


def test_r3_b7_a_the_silent_bound_is_checked_when_a_cleanup_shares_the_instant_of_a_kill():
    w = one_press(executor_fault=dict(point="after_down", action="hang"))
    # Deliberate audit violation. R5's independent timer would otherwise rescue this hold.
    w.at(W.T0 + 0.060, lambda: w.pause("guardian", W.T0 + 0.111))
    w.at(W.T0 + 0.060, lambda: w.pause("supervisor", W.T0 + 0.110))
    w.at(W.T0 + 0.109, lambda: w.kill("executor"))
    result = a2_1.verify(w.run(0.4))
    assert "release_bound" in codes(result), say(test="B7a", seed=0, expected="silent bound exceeded (about 55 ms)",
                                                 actual=dict(verdict=result["verdict"], bounds=result["bounds"]))


def silent_frozen():
    w = one_press()

    def silent():
        w.driver.silent_at = w.clock.t
        w.note("agent_silent")
    w.at(W.T0 + 0.060, silent)
    w.at(W.T0 + 0.0601, lambda: w.pause("guardian", W.T0 + 0.099))
    w.at(W.T0 + 0.0601, lambda: (w.pause("supervisor", W.T0 + 0.098), w.pause("executor", W.T0 + 0.098)))
    return w.run(0.4)


def test_r3_b7_b_an_invalid_heartbeat_in_the_agent_log_cannot_move_the_silent_base():
    b = silent_frozen()
    first = a2_1.verify(copy.deepcopy(b))
    assert first["verdict"] == "fail" and "release_bound" in codes(first), first["bounds"]
    b["agent"].append(dict(type="heartbeat", session="old01", seq=0, sample=99, slot=99, t_read_start=W.T0 + 0.058,
                           t_read_end=W.T0 + 0.0582, t_decide=W.T0 + 0.0583, ok=False, advanced=False,
                           blocked=["focus"], t=W.T0 + 0.059))
    b["agent"].sort(key=lambda m: m["t"])
    result = a2_1.verify(b)
    assert result["verdict"] == "fail", say(test="B7b", expected="still fail", actual=result["bounds"])


def test_r3_b7_c_bounds_compare_raw_times():
    b = passing_bundle()
    up = next(r for r in b["device"] if r["op"] == "up" and r["role"] == "executor")
    t = up["t"] - (P.STOP_BOUND_S + 1e-7)
    insert_device(b, t, kind="stop_file_begin", id="s1")
    insert_device(b, t, kind="stop_file", id="s1")
    result = a2_1.verify(b)
    assert "release_bound" in codes(result), say(test="B7c", expected="0.1 us over the bound fails",
                                                 actual=result["bounds"])


# ----------------------------------------------------------------------- B8 the earlier local release deadline


def t_neutral_after(w, d):
    return next((r["t"] for r in w.device.log if r["seq"] > d["seq"] and not r["key_down"] and not r["game_down"]),
                None)


def test_r3_b8_a_a_cleanup_release_meets_the_local_deadline():
    w = one_press(executor_fault=dict(point="before_up", action="hang"), term_delay=0.015)
    w.run(0.4)
    d = delivered(w)[0]
    t_call = next(r["t_call"] for r in journal(w, "executor", "down"))
    done = t_neutral_after(w, d)
    assert done is not None and done - t_call <= HOLD + P.SLOT_S + 1e-9, say(
        test="B8a", seed=0, hit="hang before the timed release", expected=f"<= {round((HOLD + P.SLOT_S) * MS, 3)} ms",
        actual=None if done is None else round((done - t_call) * MS, 3))


def shift_after(b, t0, by):
    for key in ("supervisor", "executor", "guardian", "device", "agent", "faults"):
        for r in b.get(key) or []:
            if r["t"] >= t0:
                r["t"] += by
                for field in ("t_call", "t_return"):
                    if isinstance(r.get(field), float) and r[field] >= t0:
                        r[field] += by
    down = next(r for r in b["executor"] if r["kind"] == "down")
    down["release_due"] += by


def test_r3_b8_b_the_check_rebuilds_the_local_deadline_itself():
    b = passing_bundle()
    up = next(r for r in b["device"] if r["op"] == "up" and r["role"] == "executor")
    shift_after(b, up["t"] - 1e-6, 0.040)
    result = a2_1.verify(b)
    assert result["verdict"] == "fail", say(test="B8b", expected="fail: released 40 ms after due + 1 slot",
                                            actual=result["verdict"])


def test_r3_b8_c_the_hold_cap_runs_from_the_calls_start():
    b = passing_bundle()
    for r in b["executor"]:
        if r["kind"] == "down":
            r["t_call"] -= 0.055
        if r["kind"] == "check":
            r["t_check"] -= 0.055
    d = next(r for r in b["device"] if r["op"] == "down" and r["role"] == "executor")
    if "t_call" in d:
        d["t_call"] -= 0.055
        d["check"]["t_check"] -= 0.055
    assert "over_hold_cap" in codes(a2_1.verify(b)), say(test="B8c", expected="over_hold_cap")


def test_r3_b8_d_each_press_reports_when_it_was_neutral_and_when_that_was_confirmed():
    w = one_press(executor_fault=dict(point="after_up", action="hang"))
    result = a2_1.verify(w.run(0.4))
    p = result["presses"][0]
    assert p["t_neutral"] is not None and p["t_confirmed"] is not None and p["t_confirmed"] >= p["t_neutral"], p


# -------------------------------------------------------------------------------------------- C1-C5


def test_r3_c1_a_a_paused_agent_sends_nothing():
    w = one_press()
    w.at(W.T0 + 0.040, lambda: w.pause("agent", W.T0 + 0.150))
    w.run(0.3)
    sent = [m for m in w.agent_log if W.T0 + 0.0401 < m["t"] < W.T0 + 0.150]
    assert sent == [], say(test="C1a", expected="nothing sent while paused", actual=len(sent))


def test_r3_c1_b_an_injected_raise_is_a_crash_as_in_the_process():
    w = one_press(executor_fault=dict(point="after_down", action="raise"))
    w.run(0.4)
    assert journal(w, "executor", "crash") and w.procs["executor"].state == "dead", say(
        test="C1b", expected="crash record, executor dead", actual=[r["kind"] for r in w.journals["executor"]][-4:])


def test_r3_c2_a_a_fault_before_the_accept_did_not_land_pending():
    from test_a2_1 import landed
    w = one_press()
    w.at(W.T0 + 0.001, lambda: w.note("agent_silent"))
    w.run(0.4)
    assert landed(w, "agent_silent", "pending") == "miss"


def test_r3_c2_b_a_crash_is_one_event_with_its_own_id():
    w = one_press(executor_fault=dict(point="after_down", action="crash"))
    w.run(0.4)
    crashes = [r for r in w.device.log if r["op"] == "fault" and r.get("kind") == "executor_crash"]
    ids = [r.get("id") for r in w.device.log if r["op"] == "fault"]
    assert len(crashes) == 1 and None not in ids and len(set(ids)) == len(ids), say(
        test="C2b", expected="one crash record, unique ids", actual=dict(crashes=len(crashes), ids=ids))


@pytest.mark.parametrize("runs, only", [(0, None), (-1, None), (1, ["absent"])])
def test_r3_c3_an_empty_soak_is_refused(runs, only, tmp_path):
    with pytest.raises(ValueError):
        a2_1.soak(tmp_path / "soak", runs, only)


@pytest.mark.skipif(sys.platform != "win32", reason="A2.1 process runs need Windows")
def test_r3_c4_a_failed_start_ends_the_processes_it_started(tmp_path, monkeypatch):
    import time
    from research.sekiro_agent import winproc
    spawned = []
    real = winproc.spawn

    def spy(*args, **kw):
        proc = real(*args, **kw)
        spawned.append(proc)
        return proc
    monkeypatch.setattr(winproc, "spawn", spy)
    with pytest.raises(RuntimeError):
        a2_1.Rig(tmp_path / "run", tmp_path / "state", startup_s=0.001)
    deadline = time.perf_counter() + 2.0
    while spawned and spawned[0].poll() is None and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert spawned and spawned[0].poll() is not None, say(test="C4", expected="supervisor ended",
                                                         actual="still running")


def test_r3_c5_a_a_refused_late_press_reports_its_start_and_its_arrival_apart():
    w = one_press(syscall=dict(ms=10))
    result = a2_1.verify(w.run(0.4))
    refused = [a for a in result["anomalies"] if "late" in a["code"]]
    assert refused and refused[0].get("call_ms") is not None and refused[0]["call_ms"] <= 0 < refused[0][
        "arrival_ms"], say(test="C5a", expected="call_ms <= 0 < arrival_ms", actual=refused)


def test_r3_c5_b_no_provisional_anomaly_without_a_provisional_release():
    w = one_press(term_delay=0.015)

    def hang():
        w.procs["executor"].state = "hung"
        w.note("executor_hang")
    w.at(W.T0 + 0.110, hang)
    result = a2_1.verify(w.run(0.4))
    provisional = [r for r in w.journals["supervisor"].records + w.journals["guardian"].records
                   if r["kind"] == "cleanup_release" and r["provisional"]]
    flagged = [a for a in result["anomalies"] if a["code"] == "death_after_provisional_release"]
    assert provisional or not flagged, say(test="C5b", expected="no anomaly without a provisional release",
                                           actual=flagged)


# -------------------------------------------------------------- synthetic scenarios (A2_NEXT_DESIGN.md section 5)


def test_r3_syn_owner_presses_are_never_taken_for_ours():
    """The owner presses and releases during our hold. Our timed release still needs its own receipt, and the
    owner's edges are classed as manual. The simulated key is shared, so our release also lifts the key the owner
    still holds: a limit of the model (A2.2 uses a key the owner does not touch, owner decision 1)."""
    w = one_press()
    w.at(W.T0 + 0.070, lambda: w.device.call("owner", "down"))
    w.at(W.T0 + 0.120, lambda: w.device.call("owner", "up"))
    result = a2_1.verify(w.run(0.4))
    assert result["verdict"] == "pass", (result["violations"], result["gaps"])
    assert result["presses"][0]["how"] == "receipt" and len(delivered(w)) == 1


def test_r3_syn_a_frozen_guardian_cannot_release_and_the_check_says_so():
    """Residual risk, shown: the supervisor dies while the guardian is frozen; nobody releases until it wakes."""
    w = one_press()
    w.at(W.T0 + 0.0599, lambda: w.pause("guardian", W.T0 + 0.120))
    w.at(W.T0 + 0.060, lambda: w.kill("supervisor"))
    result = a2_1.verify(w.run(0.4))
    assert neutral(w) and "release_bound" in codes(result)


def test_r3_syn_a_blocked_pipe_to_the_executor_lets_its_lease_lapse_and_it_releases_itself():
    """Every message to the executor sent between 65 and 100 ms is held up 40 ms: its leases stop arriving."""
    w = one_press()
    w.at(W.T0 + 0.065, lambda: w.extra.__setitem__(("supervisor", "executor"), 0.040))
    w.at(W.T0 + 0.100, lambda: w.extra.pop(("supervisor", "executor")))
    result = a2_1.verify(w.run(0.4))
    stop = next(r for r in journal(w, "executor", "stop"))
    assert stop["reason"] == "lease_expired" and neutral(w)
    assert result["verdict"] == "pass", (result["violations"], result["gaps"])
    assert result["presses"][0]["t_neutral"] <= result["presses"][0]["local_due"]


def test_r3_syn_a_blocked_pipe_from_the_executor_is_taken_for_a_hang():
    """Every executor message sent between 65 and 100 ms is held up 40 ms: the supervisor sees a hang."""
    w = one_press()
    w.at(W.T0 + 0.065, lambda: w.extra.__setitem__(("executor", "supervisor"), 0.040))
    w.at(W.T0 + 0.100, lambda: w.extra.pop(("executor", "supervisor")))
    result = a2_1.verify(w.run(0.4))
    assert [r["reason"] for r in journal(w, "supervisor", "kill")] == ["executor_silent"] and neutral(w)
    assert result["verdict"] == "pass", (result["violations"], result["gaps"])


class StallingJournal(P.MemoryJournal):
    """The executor's journal blocks once, on one kind of record (a slow disk)."""

    def __init__(self, journal, kind, ms):
        super().__init__(journal.who, journal.clock)
        self.records, self.kind, self.ms, self.done = journal.records, kind, ms, False

    def write(self, kind, **data):
        if kind == self.kind and not self.done:
            self.done = True
            raise W.Freeze("stall", self.ms)
        return super().write(kind, **data)


def test_r3_syn_a_journal_that_blocks_after_the_press_is_a_stall_the_cleanup_bounds():
    w = one_press()
    j = StallingJournal(w.journals["executor"], "check", 30.0)
    w.journals["executor"] = w.executor.j = j
    result = a2_1.verify(w.run(0.4))
    assert neutral(w) and result["verdict"] == "pass", (result["violations"], result["gaps"])
    assert [r["reason"] for r in journal(w, "supervisor", "kill")] == ["executor_silent"]


def test_r3_syn_the_executor_losing_its_device_connection_is_cleaned_up_by_the_supervisor():
    w = one_press()

    def cut():
        def lost(*args, **kw):
            raise EOFError("device connection lost")
        for name in ("down", "up", "query", "foreground", "target"):
            setattr(w.port, name, lost)
    w.at(W.T0 + 0.070, cut)
    result = a2_1.verify(w.run(0.4))
    assert neutral(w) and result["verdict"] == "pass", (result["violations"], result["gaps"])
    assert result["presses"][0]["how"] == "receipt"
    assert "release_unconfirmed" in [e["reason"] for e in w.store.entries()]     # never a clean end


@pytest.mark.parametrize("corrupt", ["missing_fields", "raises"])
def test_r3_syn_a_corrupt_receipt_confirms_nothing(corrupt):
    w = one_press()

    def target():
        if corrupt == "raises":
            raise ValueError("unreadable receipt")
        return {"down": False, "last": {"op": "up", "role": "executor"}}
    w.at(W.T0 + 0.070, lambda: setattr(w.port, "target", target))
    result = a2_1.verify(w.run(0.4))
    release = next(r for r in journal(w, "executor", "release"))
    assert release["status"] == "unconfirmed" and neutral(w)
    assert result["verdict"] == "pass", (result["violations"], result["gaps"])
    assert "release_unconfirmed" in [e["reason"] for e in w.store.entries()]


def test_r3_syn_an_unreadable_stop_file_counts_as_a_stop():
    """The independent stop: a stop file that can no longer be looked at is taken as present, by both processes."""
    w = one_press()

    def broken():
        raise PermissionError("stop file unreadable")

    def fire():
        w.executor.stop_requested = w.supervisor.stop_requested = broken
        w.note("stop_file")
    w.at(W.T0 + 0.070, fire)
    result = a2_1.verify(w.run(0.4))
    assert "stop_file" in [r["reason"] for r in journal(w, "executor", "stop")] and neutral(w)
    assert result["verdict"] == "pass", (result["violations"], result["gaps"])
    bound = next(b for b in result["bounds"] if b["fault"] == "stop_file")
    assert bound["release_ms"] <= bound["bound_ms"]


def test_r3_syn_a_stop_file_removed_again_does_not_restore_the_session():
    w = two_approvals()

    def stop():
        w.stop_at = w.clock.t
        w.note("stop_file")
    w.at(W.T0 + 0.070, stop)
    w.at(W.T0 + 0.075, lambda: setattr(w, "stop_at", None))
    result = a2_1.verify(w.run(0.4))
    assert len(delivered(w)) == 1 and result["verdict"] == "pass", (result["violations"], result["gaps"])


def test_r3_syn_a_replaced_target_window_starts_with_nothing_received():
    """The target is replaced by a new instance mid-hold. The new instance receives our release and confirms it; the
    original instance's state went with it. The simulated foreground cannot tell instances apart: binding the
    authorization to one window instance is left to A2.2 (residual risk, A2_1_HANDOFF.md)."""
    w = one_press()
    w.at(W.T0 + 0.070, lambda: (w.note("replace_target"), w.device.call("harness", "replace_target")))
    result = a2_1.verify(w.run(0.4))
    replaced = [r for r in w.device.log if r["op"] == "replace_target"]
    up = next(r for r in w.device.log if r["op"] == "up" and r["role"] == "executor")
    assert replaced and replaced[0]["instance"] == 2 and up["received"] and w.device.target_last["instance"] == 2
    assert result["presses"][0]["how"] == "receipt" and result["verdict"] == "pass", result["violations"]
