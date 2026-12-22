"""A2.1 executor: the only role that may press, and only the simulated key.

One approval at a time, each consumed once with its hit and budget, never retried. The release is scheduled when the
key goes down, from the call's own start; nothing (game feedback, a heartbeat) extends it. A stop, a lapsed lease,
the foreground leaving the target or the supervisor going away releases at once. Messages are applied before any
due work, so a revocation in the same batch beats an approval.

A press that has passed its final check goes to the device call without looking again. A thread stalled there
cannot be stopped from inside, so the supervisor terminates this process before cleaning up and releases again once
the death is confirmed (A2_1_HANDOFF.md, P0-1). The press and the release are explicit steps so that a test can
freeze this core at any boundary and resume it exactly as a stalled thread would.
"""
from collections import deque
import json
import math
import os
from pathlib import Path
import sys
import time

from .protocol import (APPROVAL_FIELDS, LEASE_S, POLL_S, SKEW_S, SLOT_S, Authorization, Journal, approval_shape,
                       decode, encode, finite, message, witness)

FAULT_POINTS = ("before_final_check", "after_final_check", "after_down", "before_up", "after_up")


class ExecutorCore:
    def __init__(self, auth, device, journal, clock, *, stop_requested, supervisor_alive, fault=None):
        self.auth, self.device, self.j, self.clock = auth, device, journal, clock
        self.stop_requested, self.supervisor_alive = stop_requested, supervisor_alive
        self.fault = fault or (lambda point: None)
        self.gen = 0
        self.lease_until = -math.inf
        self.lease_sample = -1
        self.seen = set()          # approval ids, refused ones included
        self.hits = set()          # (fight, entity, playback, anim, hit)
        self.budget = auth.budget
        self.pending = None        # an accepted approval waiting for its moment
        self.step = None           # a press in progress: "check", "down", "journal"
        self.hold = None
        self.releasing = None      # a release in progress: "up", "witness"
        self.last_up = None        # when the last release call returned
        self.last_release = None   # its status
        self.stopped = ""
        self.stop_notice = None
        self.exit_requested = False
        self.done = False
        self.inbox = deque()
        self.outbox = []
        self.last_status = -math.inf
        self._down = None
        self._hard = None

    def state(self):
        if self.hold or self.releasing:
            return "holding"
        if self.pending or self.step:
            return "pending"
        return "stopped" if self.stopped else "idle"

    def next_wake(self):
        times = [self.last_status + SLOT_S]
        if self.hold:
            times += [self.hold["release_due"], self.lease_until]
        if self.pending:
            times += [self.pending["t_down"], self.pending["expires"]]
        return min(times)

    def tick(self, messages=()):
        """A stalled press or release finishes first, as the stalled thread would; then messages, then due work."""
        self.inbox.extend(messages)
        if self.releasing:
            self._continue_release()
        if self.step:
            self._continue_press()
        while self.inbox:
            self._apply(self.inbox.popleft())
        self._poll()
        out, self.outbox = self.outbox, []
        return out

    def lost_supervisor(self):
        self._stop("supervisor_lost")

    # ------------------------------------------------------------------------------------------------- messages

    def _send(self, kind, **data):
        self.outbox.append(message(kind, session=self.auth.session, **data))

    def _apply(self, m):
        kind = m.get("type")
        if m.get("session") != self.auth.session:
            self.j.write("ignored", type=str(kind), why="session")
        elif kind == "lease":
            self._lease(m)
        elif kind == "approve":
            self._approve(m)
        elif kind == "revoke":
            self._revoke(m)
        elif kind == "stop":
            self._stop(str(m.get("reason", "stop")))
        elif kind == "shutdown":
            self._stop("shutdown")
            self.exit_requested = True
        else:
            self.j.write("ignored", type=str(kind), why="type")

    def _lease(self, m):
        gen, sample, until = m.get("gen"), m.get("sample"), m.get("until")
        if not (isinstance(gen, int) and isinstance(sample, int) and finite(until)):
            self.j.write("ignored", type="lease", why="malformed")
            return
        if gen < self.gen or sample <= self.lease_sample:
            return
        if gen > self.gen:
            self._generation(gen)
        # A lease starts at its observation, so it can never run past now + LEASE_S; a later time is a clock fault.
        self.lease_sample, self.lease_until = sample, min(until, self.clock() + LEASE_S + SKEW_S)
        if self.pending and self.pending["sample"] < sample:
            self._drop("superseded")      # an approval lives until the next update at most

    def _generation(self, gen):
        self.gen = gen
        if self.pending:
            self._drop("revoked")

    def _refusal(self, m, now):
        if not approval_shape(m) or not isinstance(m.get("gen"), int):
            return "malformed"
        if m["approval"] in self.seen:
            return "duplicate"
        if self.stopped:
            return "stopped"
        if self.pending or self.step or self.hold or self.releasing:
            return "busy"
        if m["gen"] != self.gen:
            return "generation"
        if tuple(m["key"]) in self.hits:
            return "hit_used"
        if self.budget <= 0:
            return "budget"
        if m["hit"] not in self.auth.hits or m["branch"] not in self.auth.branches or m["key"][-1] != m["hit"]:
            return "not_authorized"
        if not 0 < m["hold_s"] <= self.auth.hold_cap_s:
            return "hold"
        if not m["t_down"] <= m["expires"]:
            return "window"
        if now > m["expires"]:
            return "expired"
        if m["expires"] > now + SLOT_S + SKEW_S:
            return "expiry_too_late"      # one slot past its sample at most, whatever another clock says"
        if m["sample"] != self.lease_sample:
            return "sample"
        if now > self.lease_until:
            return "lease"
        if now > self.auth.valid_until:
            return "authorization"
        return ""

    def _approve(self, m):
        now = self.clock()
        why = self._refusal(m, now)
        approval = m.get("approval") if isinstance(m.get("approval"), str) else None
        if approval:
            self.seen.add(approval)
        if why:
            self.j.write("refuse", approval=approval, reason=why)
            self._send("receipt", approval=approval, outcome="refused", reason=why)
            return
        # The hit and the budget are spent before the attempt and never refunded: no retry, even without a receipt.
        self.hits.add(tuple(m["key"]))
        self.budget -= 1
        self.pending = {k: m[k] for k in APPROVAL_FIELDS} | {"gen": m["gen"]}
        self.j.write("accept", budget_left=self.budget, **self.pending)
        self._send("receipt", approval=approval, outcome="accepted")

    def _revoke(self, m):
        gen = m.get("gen")
        if isinstance(gen, int) and gen > self.gen:
            self.gen = gen
        every = m.get("scope") == "all"
        if self.pending and (every or self.pending["key"] == m.get("key")):
            self._drop("revoked")
        if self.hold and not self.releasing and (every or self.hold["key"] == m.get("key")):
            self._release("revoked")

    def _drop(self, reason):
        p, self.pending = self.pending, None
        self.j.write("drop", approval=p["approval"], reason=reason)
        self._send("receipt", approval=p["approval"], outcome="dropped", reason=reason)

    def _stop(self, reason):
        if self.stopped:
            return
        self.stopped = reason
        self.stop_notice = reason
        self.j.write("stop", reason=reason)
        if self.pending and not self.step:
            self._drop("stopped")
        if self.hold and not self.releasing:
            self._release(reason)

    # ----------------------------------------------------------------------------------------------- due work

    def _poll(self):
        now = self.clock()
        if not self.stopped:
            if self.stop_requested():
                self._stop("stop_file")
            elif not self.supervisor_alive():
                self._stop("supervisor_gone")
            elif now > self.auth.valid_until:
                self._stop("authorization_expired")
        if self.hold and not self.releasing:
            if self.device.foreground() != "target":
                self.hold["fg_ok"] = False
                self._release("foreground")
            elif now > self.lease_until:
                self._release("lease")
            elif now >= self.hold["release_due"]:
                self._release("timer")
        if self.pending and not (self.step or self.hold or self.releasing or self.stopped):
            if now > self.pending["expires"]:
                self._drop("expired")
            elif now >= self.pending["t_down"]:
                self.step = "check"
                self._continue_press()
        idle = not (self.hold or self.releasing or self.step)
        if self.stop_notice and idle:
            self._send("stopped", reason=self.stop_notice, release=self.last_release)
            self.stop_notice = None
        if idle and self.stopped and (self.exit_requested or self.stopped in ("supervisor_gone", "supervisor_lost")):
            self.done = True
        now = self.clock()
        if now - self.last_status >= SLOT_S:
            self.last_status = now
            self._send("status", state=self.state(), gen=self.gen, t=now)

    def _final_checks(self):
        """The slow one (the foreground) first, so the stop file and the supervisor are read last, right before the
        intent and the call."""
        p = self.pending
        foreground = self.device.foreground() == "target"
        now = self.clock()
        checks = (
            ("foreground", foreground),
            ("generation", p["gen"] == self.gen),
            ("expired", now <= p["expires"]),
            ("lease", now <= self.lease_until),
            ("authorization", now <= self.auth.valid_until),
            ("release_gap", self.last_up is None or now >= self.last_up + self.auth.release_gap_s),
            ("stopped", not self.stopped),
            ("supervisor", self.supervisor_alive()),
            ("stop_file", not self.stop_requested()),
        )
        return [name for name, ok in checks if not ok]

    def _continue_press(self):
        p = self.pending
        if self.step == "check":
            self.fault("before_final_check")
            failed = self._final_checks()
            self.j.write("check", approval=p["approval"], failed=failed, gen=self.gen, lease_until=self.lease_until,
                         expires=p["expires"])
            if failed:
                self.step = None
                self._drop("final_check:" + failed[0])
                return
            self._hard = self.clock() + min(p["hold_s"] + SLOT_S, self.auth.hold_cap_s)
            # Written before the call: from here on the key counts as possibly held.
            self.j.write("intent", approval=p["approval"], key=p["key"], hold_s=p["hold_s"],
                         hard_release_at=self._hard)
            self.step = "down"
        if self.step == "down":
            self.fault("after_final_check")
            t0 = self.clock()
            try:
                result = self.device.down(tag=p["approval"])
            except Exception as exc:  # unknown outcome: handled as held
                result = "error:" + type(exc).__name__
            self._down = (t0, self.clock(), result)
            self.step = "journal"
        if self.step == "journal":
            self.fault("after_down")
            t0, t1, result = self._down
            due = min(t0 + p["hold_s"], self._hard)
            self.j.write("down", approval=p["approval"], t_call=t0, t_return=t1, result=result, release_due=due)
            self.hold = dict(approval=p["approval"], key=p["key"], release_due=due, fg_ok=True, t_down=t0)
            self.pending, self.step = None, None
            self._send("receipt", approval=p["approval"], outcome="pressed", t_call=t0, t_return=t1, result=result)
            if result != 1:   # unknown outcome: release as if held, and end the session whatever the evidence says
                self._release("down_failed")
                self._stop("device_error")

    def _release(self, why):
        self.releasing = dict(why=why, step="up", hold=self.hold)
        self._continue_release()

    def _continue_release(self):
        r = self.releasing
        h = r["hold"]
        if r["step"] == "up":
            self.fault("before_up")
            fg = self.device.foreground()
            t0 = self.clock()
            try:
                result = self.device.up(tag=h["approval"])
            except Exception as exc:
                result = "error:" + type(exc).__name__
            t1 = self.clock()
            self.last_up = t1
            self.hold = None
            self.j.write("up", approval=h["approval"], t_call=t0, t_return=t1, result=result, why=r["why"], fg=fg)
            r.update(step="witness", fg=fg, result=result)
        if r["step"] == "witness":
            self.fault("after_up")
            continuous = h["fg_ok"] and r["fg"] == "target"
            ev = witness(self.device, self.auth.witness, r["fg"], r["result"], continuous)
            if ev["verdict"] == "still_down" and r["fg"] == "target":
                # The system still reports the key down after our release. One more release, never a press.
                fg = self.device.foreground()
                t0 = self.clock()
                result = self.device.up(tag=h["approval"])
                self.last_up = self.clock()
                self.j.write("up", approval=h["approval"], t_call=t0, t_return=self.last_up, result=result,
                             why="retry", fg=fg)
                ev = witness(self.device, self.auth.witness, fg, result, continuous and fg == "target")
            status = "confirmed" if ev["ok"] else "unconfirmed"
            self.j.write("release", approval=h["approval"], status=status, why=r["why"], **ev)
            self._send("receipt", approval=h["approval"], outcome="released", status=status, why=r["why"])
            self.releasing = None
            self.last_release = status
            if status != "confirmed":
                self._stop("release_unconfirmed")


# --------------------------------------------------------------------------------------------------- process


class ProcessFault:
    """Fault injection for the simulated executor only: crash, hang forever, stall or raise at one step boundary."""

    def __init__(self, spec):
        if spec and (spec.get("point") not in FAULT_POINTS or spec.get("action") not in ("crash", "hang", "stall",
                                                                                         "raise")):
            raise ValueError(f"fault {spec}")
        self.spec, self.count = spec or None, 0

    def __call__(self, point):
        spec = self.spec
        if not spec or spec["point"] != point:
            return
        self.count += 1
        if self.count != spec.get("nth", 1):
            return
        if spec["action"] == "crash":
            os._exit(70)
        if spec["action"] == "hang":
            while True:
                time.sleep(60)
        if spec["action"] == "stall":
            time.sleep(float(spec["ms"]) / 1000)
            return
        raise RuntimeError("injected fault at " + point)


def run(core, conn, alive):
    from multiprocessing.connection import wait
    connected = True
    while not core.done:
        timeout = max(0.0, min(core.next_wake() - time.perf_counter(), POLL_S))
        if connected:
            wait([conn], timeout)
        else:
            time.sleep(timeout)
        messages = []
        if connected:
            try:
                while conn.poll():
                    messages.append(decode(conn.recv_bytes()))
            except (EOFError, OSError):
                connected = False
        if not connected:
            core.lost_supervisor()
        out = core.tick(messages)
        if connected:
            try:
                for m in out:
                    conn.send_bytes(encode(m))
            except OSError:
                connected = False
        if not connected and core.stopped and not (core.hold or core.releasing or core.step):
            break
        if not alive() and core.stopped and not (core.hold or core.releasing or core.step):
            break


def main():
    from multiprocessing.connection import Client
    from . import simdevice, winproc
    cfg = json.loads(sys.stdin.read())
    auth = Authorization.from_dict(cfg["auth"])     # refuses anything but the simulated stage and backend
    winproc.timer_resolution()
    out, stop = Path(cfg["out"]), Path(cfg["stop_file"])
    journal = Journal(out / "executor.jsonl", "executor", time.perf_counter)
    journal.write("start", pid=os.getpid(), fault=cfg.get("fault"))
    if stop.exists():
        journal.write("refuse_start", reason="stop_file")
        return 3
    supervisor = int(cfg["supervisor_handle"])
    device = simdevice.DeviceClient(cfg["device_address"], bytes.fromhex(cfg["device_key"]), "executor")
    conn = Client(cfg["address"], authkey=bytes.fromhex(cfg["authkey"]))
    conn.send_bytes(encode(message("hello", role="executor", pid=os.getpid(), session=auth.session)))
    alive = lambda: winproc.alive(supervisor)  # noqa: E731
    core = ExecutorCore(auth, device, journal, time.perf_counter, stop_requested=stop.exists, supervisor_alive=alive,
                        fault=ProcessFault(cfg.get("fault")))
    try:
        run(core, conn, alive)
    except BaseException as exc:
        journal.write("crash", error=repr(exc))
        raise
    journal.write("exit", stopped=core.stopped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
