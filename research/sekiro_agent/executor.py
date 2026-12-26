"""A2.1 executor: the only role that may press, and only the simulated key.

One approval at a time, each consumed once with its hit and budget, never retried. The press registers its cleanup
responsibility (`intent`) first; then it reads the foreground, which may block, reads every message that arrived
meanwhile (a revocation, a stop or a newer lease already received is applied before the decision, A2_1_R2_Codex A2),
runs every check and calls the device right after the last one, handing it those checks; the device refuses a press
that arrives after its deadline or after the supervisor revoked its generation there. The release is fixed when the
key goes down, from the call's own start; nothing extends it. A stop, a lapsed lease, the foreground leaving the
target, a device error or the supervisor going away releases at once and ends the session; so does a foreground
failure seen by a final check and a first release without its own receipt (A3): a later release may still restore
neutral, never the permission. Messages are applied before any due work, and a lease that has already lapsed is
judged before any new message. Every invalidating message is journaled when it is received.

A thread stalled between its last check and the call cannot be stopped from inside. The supervisor revokes it on the
device, fences this executor and terminates it before cleaning up (A2_1_HANDOFF.md). The press and the release are
explicit steps so that a test can freeze this core at any boundary and resume it exactly as a stalled thread would.
"""
from collections import deque
import math
import os
from pathlib import Path
import sys
import time

from .protocol import (APPROVAL_FIELDS, LEASE_S, POLL_S, SKEW_S, SLOT_S, STATUS_HOLD_S, Authorization, Journal,
                       approval_problem, decode, encode, finite, integer, message, witness)

FAULT_POINTS = ("before_final_check", "after_final_check", "after_down", "before_up", "after_up")
FAULT_ACTIONS = ("crash", "hang", "stall", "raise")
INVALIDATING = ("revoke", "stop", "shutdown")


class ExecutorCore:
    def __init__(self, auth, device, journal, clock, *, stop_requested, supervisor_alive, fault=None,
                 receive=lambda: (), notify_accept=None):
        self.auth, self.device, self.j, self.clock = auth, device, journal, clock
        self.stop_requested, self.supervisor_alive = stop_requested, supervisor_alive
        self.notify_accept = notify_accept
        self.fault = fault or (lambda point: None)
        self.receive = receive           # messages that arrived since the last read, without waiting
        self.gen = 0
        self.lease_until = -math.inf
        self.lease_start = None      # the observation the lease came from
        self.lease_sample = -1
        self.revoked_sample = -1     # no approval for this sample or an earlier one
        self.seen = set()            # approval ids, refused ones included
        self.hits = set()            # (fight, entity, playback, anim, hit)
        self.budget = auth.budget
        self.pending = None
        self.step = None             # a press in progress: "check", "down", "journal"
        self.hold = None
        self.releasing = None        # a release in progress: "up", "witness"
        self.last_up = None          # when the last release call returned
        self.last_release = None
        self.stopped = ""
        self.stop_notice = None
        self.exit_requested = False
        self.done = False
        self.inbox = deque()
        self.outbox = []
        self.msg_seq = 0
        self.last_status = -math.inf
        self.last_fg_check = -math.inf
        self.attempts = 0
        self._t0 = self._t1 = self._result = self._check = self._deadline = None

    def busy(self):
        return bool(self.pending or self.step or self.hold or self.releasing)

    def state(self):
        if self.hold or self.releasing:
            return "holding"
        if self.pending or self.step:
            return "pending"
        return "stopped" if self.stopped else "idle"

    def next_wake(self):
        times = [self.last_status + (STATUS_HOLD_S if self.busy() else SLOT_S)]
        if not self.stopped:
            times.append(self.last_fg_check + SLOT_S)
        if self.hold:
            times += [self.hold["release_due"], self.lease_until]
        if self.pending:
            times += [self.pending["t_down"], self.pending["expires"], self.lease_until]
        return min(times)

    def tick(self, messages=()):
        """A stalled press or release finishes first, as the stalled thread would (a press still before its final
        check reads its messages first); then a lease that has already lapsed is judged; then messages; then due
        work."""
        self._take(messages)
        if self.releasing:
            self._continue_release()
        if self.step:
            self._continue_press()
        self._check_lapse(self.clock())
        while self.inbox:
            self._apply(self.inbox.popleft())
        self._poll()
        out, self.outbox = self.outbox, []
        return out

    def lost_supervisor(self):
        self._stop("supervisor_lost")

    # ------------------------------------------------------------------------------------------------- messages

    def _take(self, messages):
        """Queue messages, journaling each one that could invalidate a press when it is received: the check later
        compares these records with the final checks."""
        for m in messages:
            kind = m.get("type")
            if kind in INVALIDATING or (kind == "lease" and (self.pending or self.step)):
                self.j.write("recv", type=str(kind), gen=m.get("gen"), sample=m.get("sample"), scope=m.get("scope"),
                             key=m.get("key"), session_ok=m.get("session") == self.auth.session)
            self.inbox.append(m)

    def _refresh(self):
        """Read what arrived while a press was being prepared and apply all of it before the final checks."""
        try:
            self._take(self.receive())
        except Exception:
            # Loss of the unread suffix may hide a stop, even if the supervisor handle is still live.
            self._stop("supervisor_lost")
        while self.inbox:
            self._apply(self.inbox.popleft())

    def _send(self, kind, **data):
        self.msg_seq += 1
        m = message(kind, session=self.auth.session, seq=self.msg_seq, t=self.clock(), **data)
        self.j.write("xsend", msg=m)
        self.outbox.append(m)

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
            self._stop(str(m.get("reason") or "stop"))
        elif kind == "shutdown":
            self._stop("shutdown")
            self.exit_requested = True
        else:
            self.j.write("ignored", type=str(kind), why="type")

    def _lease(self, m):
        gen, sample, until = m.get("gen"), m.get("sample"), m.get("until")
        if not (integer(gen) and integer(sample) and finite(until)):
            self.j.write("ignored", type="lease", why="malformed")
            return
        if gen < self.gen or sample <= self.lease_sample or self.stopped:
            return
        if gen > self.gen:
            self._generation(gen)
        # A lease starts at its observation, so it can never run past now + LEASE_S; a later time is a clock fault.
        self.lease_until = min(until, self.clock() + LEASE_S + SKEW_S)
        self.lease_sample, self.lease_start = sample, self.lease_until - LEASE_S
        if self.pending and not self.step and self.pending["sample"] < sample:
            self._drop("superseded")      # an approval lives until the next update at most; a press in progress
                                          # fails its "superseded" check instead

    def _generation(self, gen):
        self.gen = gen
        self.revoked_sample = max(self.revoked_sample, self.lease_sample)
        if self.pending and not self.step:
            self._drop("revoked")

    def _refusal(self, m, now):
        if not integer(m.get("gen")):
            return "malformed"
        why = approval_problem(self.auth, m)
        if why:
            return why
        if m["approval"] in self.seen:
            return "duplicate"
        if self.stopped:
            return "stopped"
        if self.busy():
            return "busy"
        if m["gen"] != self.gen:
            return "generation"
        if m["sample"] <= self.revoked_sample:
            return "revoked"
        if tuple(m["key"]) in self.hits:
            return "hit_used"
        if self.budget <= 0:
            return "budget"
        if now > m["expires"]:
            return "expired"
        if now < self.auth.valid_from:
            return "not_yet_valid"
        if self.lease_start is None or m["expires"] > self.lease_start + SLOT_S + 1e-9:
            return "expiry_too_late"      # one slot past its sample at most, with no allowance
        if m["sample"] != self.lease_sample:
            return "sample"
        if now > self.lease_until:
            return "lease"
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
        accepted = self.j.write("accept", budget_left=self.budget, **self.pending)
        if self.notify_accept:
            self.notify_accept(approval, accepted["t"])
        self._send("receipt", approval=approval, outcome="accepted")

    def _revoke(self, m):
        gen = m.get("gen")
        if integer(gen) and gen > self.gen:
            self.gen = gen
        self.revoked_sample = max(self.revoked_sample, self.lease_sample)
        every = m.get("scope") == "all"
        if self.pending and not self.step and (every or self.pending["key"] == m.get("key")):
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

    def _foreground(self):
        try:
            return self.device.foreground()
        except Exception:
            return "error"

    def _stop_file(self):
        try:
            return bool(self.stop_requested())
        except Exception:                # a stop file that cannot be looked at counts as present
            return True

    def _check_lapse(self, now):
        """A lease that ran out while a press was pending or held ends the session; a later renewal cannot undo it."""
        if self.step or self.releasing or self.stopped or now <= self.lease_until:
            return
        if self.hold or self.pending:
            if self.hold:
                self._release("lease")
            self._stop("lease_expired")

    def _poll(self):
        now = self.clock()
        self._check_lapse(now)
        if not self.stopped:
            if self._stop_file():
                self._stop("stop_file")
            elif not self.supervisor_alive():
                self._stop("supervisor_gone")
            elif now > self.auth.valid_until:
                self._stop("authorization_expired")
        holding = self.hold and not self.releasing
        if holding or (not self.stopped and now - self.last_fg_check >= SLOT_S):
            self.last_fg_check = now
            fg = self._foreground()
            if fg != "target":   # losing the foreground, even while idle, ends the session (design: no permission)
                if self.hold and not self.releasing:
                    self.hold["fg_ok"] = False
                    self._release("foreground")
                self._stop("focus_lost" if fg != "error" else "device_error")
        if self.hold and not self.releasing and self.clock() >= self.hold["release_due"]:
            self._release("timer")
        if self.pending and not (self.step or self.hold or self.releasing or self.stopped):
            if self.clock() > self.pending["expires"]:
                self._drop("expired")
            elif self.clock() >= self.pending["t_down"]:
                self._press()
        idle = not (self.hold or self.releasing or self.step)
        if self.stop_notice and idle:
            self._send("stopped", reason=self.stop_notice, release=self.last_release)
            self.stop_notice = None
        if idle and self.stopped and (self.exit_requested or self.stopped in ("supervisor_gone", "supervisor_lost")):
            self.done = True
        now = self.clock()
        if now - self.last_status >= (STATUS_HOLD_S if self.busy() else SLOT_S):
            self.last_status = now
            self._send("status", state=self.state(), gen=self.gen)

    def _final_checks(self, fg):
        p = self.pending
        deadline = min(p["expires"], self.lease_until, self.auth.valid_until - p["hold_s"] - SLOT_S)
        now = self.clock()
        checks = (
            ("foreground", fg == "target"),
            ("generation", p["gen"] == self.gen),
            ("revoked", p["sample"] > self.revoked_sample),
            ("superseded", self.lease_sample <= p["sample"]),
            ("not_yet_valid", now >= self.auth.valid_from),
            ("expired", now <= deadline),
            ("release_gap", self.last_up is None or now >= self.last_up + self.auth.release_gap_s),
            ("stopped", not self.stopped),
            ("supervisor", self.supervisor_alive()),
            ("stop_file", not self._stop_file()),
        )
        return [name for name, ok in checks if not ok], deadline, now

    def _call_expired(self, started):
        return started > self._deadline

    def _press(self):
        p = self.pending
        # Written before any check: from here on the key counts as possibly held until abandoned or released.
        self.j.write("intent", approval=p["approval"], key=p["key"], hold_s=p["hold_s"])
        self.step, self._t0 = "check", None
        self._continue_press()

    def _continue_press(self):
        p = self.pending
        if self.step == "check":
            self.fault("before_final_check")
            fg = self._foreground()                # may block: first, and everything that arrived meanwhile next
            self._refresh()
            failed, deadline, checked = self._final_checks(fg)
            self._check = dict(t_check=checked, check_seq=self.j.seq, failed=failed, gen=self.gen,
                               lease_until=self.lease_until,
                               lease_sample=self.lease_sample, expires=p["expires"], deadline=deadline)
            if failed:
                self.j.write("check", approval=p["approval"], **self._check)
                self.j.write("abandon", approval=p["approval"], reason=failed[0])
                self.step = None
                self._drop("final_check:" + failed[0])
                if "stop_file" in failed:
                    self._stop("stop_file")
                if "supervisor" in failed:
                    self._stop("supervisor_gone")
                if "foreground" in failed:
                    self._stop("focus_lost" if fg != "error" else "device_error")
                return
            self._deadline = deadline
            self.step = "down"
        if self.step == "down":
            self.fault("after_final_check")
            if self._t0 is None:
                self._check["call_seq"] = self.j.seq
                self._t0 = self.clock()          # a call that blocks keeps its own start
                if self._call_expired(self._t0):
                    self._check.pop("call_seq")
                    self.j.write("check", approval=p["approval"], **self._check)
                    self.j.write("abandon", approval=p["approval"], reason="expired", attempted_at=self._t0)
                    self.step = None
                    self._drop("expired")
                    return
            try:                                  # the checks travel with the call: the device keeps them
                result = self.device.down(tag=p["approval"], deadline=self._deadline, gen=p["gen"], t_call=self._t0,
                                          check=self._check)
            except Exception as exc:              # unknown outcome: handled as held
                result = "error:" + type(exc).__name__
            self._t1, self._result = self.clock(), result
            self.step = "journal"
        if self.step == "journal":
            self.fault("after_down")
            t0, t1, result = self._t0, self._t1, self._result
            due = t0 + p["hold_s"]
            self.j.write("check", approval=p["approval"], **self._check)
            self.j.write("down", approval=p["approval"], t_call=t0, t_return=t1, result=result, release_due=due,
                         deadline=self._deadline)
            self.pending, self.step = None, None
            self._send("receipt", approval=p["approval"], outcome="pressed" if result == 1 else "not_pressed",
                       t_call=t0, t_return=t1, result=result)
            if result == 0:                       # the device refused it: nothing pressed, but something was late
                self._stop("call_refused")
                return
            self.hold = dict(approval=p["approval"], key=p["key"], release_due=due, fg_ok=True, t_down=t0)
            if result != 1:                       # unknown outcome: release as if held, and end the session
                self._release("down_failed")
                self._stop("device_error")

    def _release(self, why):
        self.releasing = dict(why=why, step="up", hold=self.hold)
        self._continue_release()

    def _up(self, approval, why):
        self.attempts += 1
        attempt = f"{self.auth.session}:{approval}:executor:{self.attempts}"
        t0 = self.clock()
        try:
            result = self.device.up(tag=approval, attempt=attempt)
        except Exception as exc:
            result = "error:" + type(exc).__name__
        t1 = self.clock()
        self.last_up = t1
        self.j.write("up", approval=approval, t_call=t0, t_return=t1, result=result, why=why, attempt=attempt)
        return result, attempt

    def _continue_release(self):
        r = self.releasing
        h = r["hold"]
        if r["step"] == "up":
            self.fault("before_up")
            result, attempt = self._up(h["approval"], r["why"])
            r.update(result=result, attempt=attempt, step="witness")
            self.hold = None
        if r["step"] == "witness":
            self.fault("after_up")
            errors = r["result"] != 1
            ev = witness(self.device, self.auth.witness, "executor", h["approval"], r["attempt"], r["result"])
            first = ev["verdict"]
            lost_focus = ev.get("fg") is not None and ev["fg"] != ["target", "target"]
            if not ev["ok"] and ev["verdict"] in ("not_received", "still_down") and ev["fg"] == ["target", "target"]:
                # Revoke before attempting recovery. A successful retry cannot restore permission.
                self.j.write("retry_witness", approval=h["approval"], **ev)
                self._stop("device_error" if errors else "receipt_missing")
                result, attempt = self._up(h["approval"], "retry")
                errors = errors or result != 1
                ev = witness(self.device, self.auth.witness, "executor", h["approval"], attempt, result)
            errors = errors or ev["verdict"] == "error"
            status = "confirmed" if ev["ok"] else "unconfirmed"
            self.j.write("release", approval=h["approval"], status=status, why=r["why"], fg_ok=h["fg_ok"],
                         first=first, **ev)
            self._send("receipt", approval=h["approval"], outcome="released", status=status, why=r["why"])
            self.releasing = None
            self.last_release = status
            if errors:
                self._stop("device_error")
            if lost_focus or (ev.get("fg") is not None and ev["fg"] != ["target", "target"]):
                self._stop("focus_lost")
            if status != "confirmed":
                self._stop("release_unconfirmed")
            elif first not in ("received", "up"):
                self._stop("receipt_missing")    # neutral again, but the permission is gone (owner, 2026-12-22)


# --------------------------------------------------------------------------------------------------- process


class ProcessFault:
    """Fault injection for the simulated executor only: crash, hang forever, stall or raise at one step boundary.
    Each fault is marked first, in the executor's journal and on the device, so that its moment is known in the
    device's own order (A2_1_R2_Codex C3); a fault that never fires leaves no mark."""

    def __init__(self, spec, mark=lambda kind: None):
        if spec and (spec.get("point") not in FAULT_POINTS or spec.get("action") not in FAULT_ACTIONS):
            raise ValueError(f"fault {spec}")
        self.spec, self.count, self.mark = spec or None, 0, mark

    def __call__(self, point):
        spec = self.spec
        if not spec or spec["point"] != point:
            return
        self.count += 1
        if self.count != spec.get("nth", 1):
            return
        self.mark("executor_" + spec["action"])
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
        if (not connected or not alive()) and core.stopped and not core.busy():
            break


def main():
    from multiprocessing.connection import Client
    from . import simdevice, winproc
    cfg = winproc.read_config()
    auth = Authorization.from_dict(cfg["auth"])     # refuses anything but the simulated stage and backend
    winproc.timer_resolution()
    out, stop = Path(cfg["out"]), Path(cfg["stop_file"])
    journal = Journal(out / "executor.jsonl", "executor", time.perf_counter)
    journal.write("start", pid=os.getpid(), created=cfg["spawn_identity"]["created"], fault=cfg.get("fault"))
    if stop.exists():
        journal.write("refuse_start", reason="stop_file")
        return 3
    supervisor = int(cfg["supervisor_handle"])
    device = simdevice.DeviceClient(cfg["device_address"], bytes.fromhex(cfg["device_key"]), "executor",
                                    cfg["device_token"])
    conn = Client(cfg["address"], authkey=bytes.fromhex(cfg["authkey"]))
    conn.send_bytes(encode(message("hello", role="executor", pid=os.getpid(), session=auth.session)))
    alive = lambda: winproc.alive(supervisor)  # noqa: E731

    def mark(kind):
        point = cfg["fault"]["point"]
        journal.write("fault", fault=kind, point=point)
        try:
            device.fault(kind, id="executor-" + kind, point=point)
        except Exception as exc:
            journal.write("fault_mark_failed", error=type(exc).__name__)

    def receive():
        while conn.poll():
            yield decode(conn.recv_bytes())
    core = ExecutorCore(auth, device, journal, time.perf_counter, stop_requested=stop.exists, supervisor_alive=alive,
                        fault=ProcessFault(cfg.get("fault"), mark), receive=receive,
                        notify_accept=device.accepted if cfg.get("pending_probe") else None)
    try:
        run(core, conn, alive)
    except BaseException as exc:
        journal.write("crash", error=repr(exc))
        raise
    journal.write("exit", stopped=core.stopped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
