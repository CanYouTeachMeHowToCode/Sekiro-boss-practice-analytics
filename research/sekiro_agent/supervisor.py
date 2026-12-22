"""A2.1 supervisor: the watchdog between the Agent and the executor. It never presses.

It forwards an approval only for the newest valid sample that no cancel has covered, inside the session's
authorization, target, lease and budget, one hit once. It renews the executor's lease on every finished read and
arbitration (a heartbeat), not on a new game frame. Any fault ends the session one way: revoke, release, lock out; a
key that may still be down also blocks every later session until the owner recovers it (protocol.StateStore). A
deadline that passed is judged before the messages that arrive after it, so a backlog cannot wash it out.

The executor runs in a kill-on-close job that only this process holds. To clean up after the executor it fences it on
the device, terminates it and waits for the death (protocol.Cleaner): a release sent while the executor might still run
is provisional, and a final one follows the confirmed death. If this process dies, the job kills the executor and the
guardian releases the key.
"""
import json
import math
import os
from pathlib import Path
import sys
import threading
import time

from .protocol import (ACK_S, EXECUTOR_SILENT_S, HOLD_SILENT_S, LEASE_S, POLL_S, SHUTDOWN_S, SKEW_S, SLOT_S,
                       Authorization, Cleaner, Journal, StateStore, Tail, approval_problem, decode, encode, finite,
                       heartbeat_problem, hold_state, integer, message)

STARTUP_S = 20.0


def start_problem(auth, store, stop_file, now):
    """"" and the store's lock taken, or why this session may not start."""
    if Path(stop_file).exists():
        return "stop_file"
    if not auth.valid_from - SKEW_S <= now <= auth.valid_until:
        return "outside_validity"
    return store.acquire(auth)


class SupervisorCore:
    def __init__(self, auth, device, journal, clock, store, *, executor, guardian, stop_requested, read_executor,
                 hold_silent_s=HOLD_SILENT_S):
        self.auth, self.device, self.j, self.clock, self.store = auth, device, journal, clock, store
        self.executor, self.guardian = executor, guardian
        self.stop_requested, self.read_executor = stop_requested, read_executor
        self.hold_silent_s = hold_silent_s
        self.cleaner = Cleaner("supervisor", auth, device, journal, clock, store, read_executor)
        self.state = "starting"
        self.gen = 0
        self.lease_until = -math.inf
        self.hb = None
        self.revoked_sample = -1
        self.used, self.approvals, self.budget = set(), set(), auth.budget
        self.in_flight = None
        self.hold_s, self.release_deadline = 0.0, math.inf
        self.exec_seen, self.exec_seq, self.exec_state, self.exec_stopped, self.exec_lost = None, 0, "idle", None, False
        self.stop = None
        self.locked_at = None
        self.end_reason = ""
        self.guardian_released = False
        self.outbox = []

    @property
    def markers(self):
        return self.cleaner.markers

    def _send(self, to, kind, **data):
        self.outbox.append((to, message(kind, session=self.auth.session, **data)))

    def arm(self, **info):
        self.state = "armed"
        self.exec_seen = self.clock()
        self.j.write("armed", **info)
        self._send("agent", "armed", **info)

    def drain(self):
        out, self.outbox = self.outbox, []
        return out

    def may_hold(self):
        return bool(self.in_flight) or self.exec_state in ("pending", "holding")

    # ---------------------------------------------------------------------------------------------------- inputs

    def on_message(self, role, m):
        now = self.clock()
        self._deadlines(now)                       # what has already expired is judged before anything new
        if role == "executor":
            self._from_executor(m, now)
        elif role == "agent":
            if m.get("session") != self.auth.session:
                self.j.write("refuse", type=str(m.get("type")), reason="session")
                return
            kind = m.get("type")
            if kind == "heartbeat":
                self._heartbeat(m, now)
            elif kind == "approve":
                self._approve(m, now)
            elif kind == "cancel":
                self._cancel(m)
            elif kind == "stop":
                self._begin_stop("agent_stop:" + str(m.get("reason")), now)
            elif kind == "bye":
                self._begin_stop("session_end", now)
            else:
                self.j.write("refuse", type=str(kind), reason="type")
        else:
            self.j.write("ignored", role=role, type=str(m.get("type")))

    def on_eof(self, role):
        now = self.clock()
        self.j.write("eof", role=role)
        if role == "agent":
            self._begin_stop("agent_lost", now)
        elif role == "executor":
            self.exec_lost = True
        elif role == "guardian":
            self._begin_stop("guardian_lost", now)

    def _heartbeat(self, m, now):
        why = heartbeat_problem(m, now, self.hb)
        self.j.write("hb", seq=m.get("seq"), sample=m.get("sample"), t_read_start=m.get("t_read_start"),
                     t_read_end=m.get("t_read_end"), t_decide=m.get("t_decide"), ok=m.get("ok"),
                     advanced=m.get("advanced"), blocked=m.get("blocked"), why=why)
        if why:
            return
        self.hb = m
        if not m["ok"]:
            blocked = m.get("blocked") or []
            if "focus" in blocked:                 # losing the foreground takes the permission away
                self._begin_stop("focus_lost", now)
            elif self.may_hold():
                self._begin_stop("agent_blocked", now)
            return
        if self.state == "armed":
            self.lease_until = m["t_read_start"] + LEASE_S
            self._send("executor", "lease", gen=self.gen, sample=m["sample"], until=self.lease_until)

    def _refusal(self, m, now):
        if self.state != "armed":
            return "not_armed"
        why = approval_problem(self.auth, m)
        if why:
            return why
        if m["approval"] in self.approvals:
            return "duplicate"
        if self.in_flight:
            return "busy"
        if self.budget <= 0:
            return "budget"
        if tuple(m["key"]) in self.used:
            return "hit_used"
        hb = self.hb
        if m["sample"] <= self.revoked_sample:
            return "revoked"
        if hb is None or m["sample"] != hb["sample"]:
            return "not_latest_sample"
        if not hb["ok"]:
            return "blocked"
        if not hb["advanced"]:
            return "not_advanced"
        if now > self.lease_until:
            return "lease"
        if m["expires"] > hb["t_read_start"] + SLOT_S + 1e-9:
            return "expiry_too_late"   # one slot past the sample at most, with no allowance
        if now > m["expires"]:
            return "expired"
        if now > self.auth.valid_until:
            return "authorization"
        if not self.guardian.alive():
            return "guardian"
        if self.exec_seen is None or now - self.exec_seen > EXECUTOR_SILENT_S or self.exec_state == "stopped":
            return "executor"
        return ""

    def _approve(self, m, now):
        why = self._refusal(m, now)
        approval = m.get("approval") if isinstance(m.get("approval"), str) else None
        if approval:
            self.approvals.add(approval)
        if why:
            self.j.write("refuse", type="approve", approval=approval, reason=why)
            self._send("agent", "refused", approval=approval, reason=why)
            return
        self.used.add(tuple(m["key"]))
        self.budget -= 1
        self.in_flight = approval
        # The latest moment its release may still come from the executor: the latest press plus the hold plus one
        # slot. A pressed receipt narrows it to the call's own start. Past it, the executor is treated as hung.
        self.hold_s, self.release_deadline = m["hold_s"], m["expires"] + m["hold_s"] + SLOT_S
        forward = {k: m[k] for k in ("approval", "key", "hit", "branch", "sample", "t_down", "expires", "hold_s")}
        self.j.write("forward", gen=self.gen, lease_until=self.lease_until, **forward)
        self._send("executor", "approve", gen=self.gen, **forward)

    def _cancel(self, m):
        self.gen += 1
        self.revoked_sample = max(self.revoked_sample, self.hb["sample"] if self.hb else -1)
        scope = "all" if m.get("scope") == "all" else "plan"
        self.j.write("revoke", gen=self.gen, scope=scope, key=m.get("key"), reason=str(m.get("reason")),
                     revoked_sample=self.revoked_sample)
        self._send("executor", "revoke", gen=self.gen, scope=scope, key=m.get("key"), reason=str(m.get("reason")))

    def _from_executor(self, m, now):
        seq, t = m.get("seq"), m.get("t")
        if m.get("session") != self.auth.session or not integer(seq) or seq <= self.exec_seq or not finite(t) \
                or t > now + SKEW_S:
            self.j.write("ignored", role="executor", type=str(m.get("type")), why="session_or_order")
            return
        self.exec_seq = seq
        self.exec_seen = min(t, now)               # the message's own time: a backlog does not look fresh
        kind = m.get("type")
        if kind == "status":
            self.exec_state = m.get("state", "unknown")
        elif kind == "receipt":
            approval = m.get("approval")
            known = approval is not None and approval == self.in_flight
            self.j.write("receipt", known=known, **{k: m.get(k) for k in ("approval", "outcome", "reason", "status",
                                                                          "why")})
            if not known:
                return
            if m.get("outcome") == "pressed" and finite(m.get("t_call")):
                self.release_deadline = min(self.release_deadline, m["t_call"] + self.hold_s + SLOT_S)
            if m.get("outcome") in ("refused", "dropped", "released", "not_pressed"):
                self.in_flight = None
            if m.get("outcome") == "released" and m.get("status") != "confirmed":
                self.cleaner.mark("release_unconfirmed", {"approval": approval, "why": m.get("why")})
        elif kind == "stopped":
            self.exec_stopped, self.exec_state = m, "stopped"
            self.j.write("executor_stopped", reason=m.get("reason"), release=m.get("release"))
            if self.state == "armed":
                self._begin_stop("executor_stopped:" + str(m.get("reason")), now)

    # ------------------------------------------------------------------------------------------------ due work

    def _deadlines(self, now):
        if self.state not in ("armed", "stopping"):
            return
        if self.in_flight and now > self.release_deadline:
            self._begin_kill("release_overdue", now)
        elif self.state == "armed" and self.may_hold() and now > self.lease_until:
            self._begin_stop("lease_expired", now)

    def poll(self):
        now = self.clock()
        if self.state in ("armed", "stopping"):
            self.read_executor()         # keep its journal read up to now, so a cleanup reads only the tail
        self._deadlines(now)
        if self.state == "armed":
            reason = ""
            if self.stop_requested():
                reason = "stop_file"
            elif now > self.auth.valid_until:
                reason = "authorization_expired"
            elif not self.guardian.alive():
                reason = "guardian_lost"
            if reason:
                self._begin_stop(reason, now)
        if self.state in ("armed", "stopping"):
            silent = self.hold_silent_s if self.may_hold() else EXECUTOR_SILENT_S
            if self.exec_lost or not self.executor.alive():
                self._begin_kill("executor_died", now)
            elif now - self.exec_seen > silent:
                self._begin_kill("executor_silent", now)
        if self.state == "stopping":
            if self.exec_stopped is not None:
                self._lock(now, self.stop["reason"])
            elif now > self.stop["deadline"]:
                self._begin_kill("executor_unresponsive", now)
        if self.state == "killing":
            status = self.cleaner.progress(now, not self.executor.alive())
            if status == "done":
                self._lock(now, "killed:" + self.cleaner.reason)
            elif status == "alarm":
                # The guardian stays: it watches the executor and releases after this process is gone.
                self._end(now, "executor_not_confirmed_dead", stand_down=False)
        if self.state == "locked":
            if not self.executor.alive():
                self._finish(now)
            elif now - self.locked_at > SHUTDOWN_S:
                self._begin_kill("executor_did_not_exit", now)

    def _begin_stop(self, reason, now):
        if self.state not in ("starting", "armed"):
            return
        self.gen += 1
        self.stop = dict(reason=reason, t=now, deadline=now + ACK_S)
        self.state = "stopping"
        self.j.write("stop", reason=reason, gen=self.gen)
        self._send("executor", "stop", reason=reason, gen=self.gen)
        self._send("agent", "stopping", reason=reason)

    def _begin_kill(self, reason, now):
        if self.state in ("killing", "ended") or self.cleaner.t0 is not None:
            return
        self.gen += 1
        self.state = "killing"
        self.j.write("kill", reason=reason, last_seen=self.exec_seen)
        self.cleaner.start(reason, now, self.executor.terminate)

    def _lock(self, now, reason):
        self.state, self.locked_at, self.end_reason = "locked", now, reason
        release = (self.exec_stopped or {}).get("release")
        if release not in (None, "confirmed"):
            self.cleaner.mark("release_unconfirmed", {"stopped": release})
        self.j.write("lockout", reason=reason, markers=list(self.markers))
        self._send("agent", "locked", reason=reason, markers=list(self.markers))
        self._send("executor", "shutdown")

    def _finish(self, now):
        """The executor has exited. Check its journal once more, then let the guardian go."""
        if self.cleaner.t0 is None:
            records, torn = self.read_executor()
            if hold_state(records, torn)["needs_release"]:
                self.cleaner.start("exited_while_held", now, self.executor.terminate)
                self.cleaner.progress(now, True)
        self._end(now, self.end_reason, stand_down=True)

    def _end(self, now, reason, stand_down):
        self.state = "ended"
        self.end_reason = reason
        if stand_down:
            self._send("guardian", "shutdown")
            self.guardian_released = True
        clean = not self.markers
        self.store.release(self.auth.session, clean)
        self.j.write("end", reason=reason, clean=clean, markers=list(self.markers))


# --------------------------------------------------------------------------------------------------- process


def accept_all(listener, roles, session, timeout):
    conns = {}

    def run():
        while len(conns) < len(roles):
            try:
                conn = listener.accept()
                hello = decode(conn.recv_bytes())
            except (OSError, EOFError, ValueError):
                continue
            role = hello.get("role")
            if hello.get("type") == "hello" and role in roles and role not in conns and hello.get("session") == session:
                conns[role] = (conn, hello)
            else:
                conn.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout)
    if len(conns) < len(roles):
        raise TimeoutError(f"missing {sorted(set(roles) - set(conns))}")
    return conns


def main():
    from multiprocessing.connection import Listener, wait
    from . import simdevice, winproc
    cfg = json.loads(sys.stdin.read())
    auth = Authorization.from_dict(cfg["auth"])
    out, stop, store = Path(cfg["out"]), Path(cfg["stop_file"]), StateStore(cfg["state_dir"])
    clock = time.perf_counter
    journal = Journal(out / "supervisor.jsonl", "supervisor", clock)
    journal.write("start", pid=os.getpid(), auth=auth.to_dict())
    refusal = start_problem(auth, store, stop, clock())
    if refusal:
        journal.write("refuse_start", reason=refusal)
        return 3
    winproc.timer_resolution()
    key = cfg["authkey"]
    tokens = cfg["device_tokens"]
    listener = Listener(cfg["address"], authkey=bytes.fromhex(key))
    common = dict(auth=auth.to_dict(), out=str(out), device_address=cfg["device_address"],
                  device_key=cfg["device_key"], address=cfg["address"], authkey=key)
    me = winproc.own_handle()
    job = winproc.Job()
    exe = winproc.spawn("research.sekiro_agent.executor",
                        dict(common, stop_file=str(stop), supervisor_handle=int(me), fault=cfg.get("executor_fault"),
                             device_token=tokens["executor"]),
                        inherit=[me], stderr_path=out / "executor.stderr")
    job.assign(exe._handle)
    if not job.contains(exe._handle):
        raise OSError("executor is not in the job")
    winproc.feed(exe)        # nothing reaches the executor before it is in the job
    for_guardian = winproc.inheritable(exe._handle, winproc.SYNCHRONIZE | winproc.PROCESS_TERMINATE)
    guard = winproc.spawn("research.sekiro_agent.guardian",
                          dict(common, state_dir=cfg["state_dir"], supervisor_handle=int(me),
                               executor_handle=int(for_guardian), device_token=tokens["guardian"]),
                          inherit=[me, for_guardian], stderr_path=out / "guardian.stderr")
    guardian_in_job = job.contains(guard._handle)
    journal.write("jobs", executor_in_job=True, guardian_in_job=guardian_in_job)
    if guardian_in_job:
        raise OSError("guardian is in the executor's job")
    winproc.feed(guard)
    winproc.close(me)
    winproc.close(for_guardian)
    conns = accept_all(listener, {"agent", "executor", "guardian"}, auth.session, STARTUP_S)
    listener.close()
    device = simdevice.DeviceClient(cfg["device_address"], bytes.fromhex(cfg["device_key"]), "supervisor",
                                    tokens["supervisor"])
    core = SupervisorCore(auth, device, journal, clock, store, executor=winproc.Proc(exe._handle),
                          guardian=winproc.Proc(guard._handle), stop_requested=stop.exists,
                          read_executor=Tail(out / "executor.jsonl").read,
                          hold_silent_s=cfg.get("hold_silent_s", HOLD_SILENT_S))
    live = {role: conn for role, (conn, _) in conns.items()}
    core.arm(executor_pid=exe.pid, guardian_pid=guard.pid, job=True, hold_silent_s=core.hold_silent_s)
    while True:
        for to, m in core.drain():
            conn = live.get(to)
            if conn is not None:
                try:
                    conn.send_bytes(encode(m))
                except OSError:
                    live.pop(to, None)
                    core.on_eof(to)
        if core.state == "ended":
            break
        if live:
            wait(list(live.values()), POLL_S)
        else:
            time.sleep(POLL_S)
        for role, conn in list(live.items()):
            try:
                while conn.poll():
                    core.on_message(role, decode(conn.recv_bytes()))
            except (EOFError, OSError):
                live.pop(role, None)
                core.on_eof(role)
        core.poll()
    if core.guardian_released:
        deadline = clock() + SHUTDOWN_S
        while winproc.alive(guard._handle) and clock() < deadline:
            time.sleep(POLL_S)
    journal.write("exit", reason=core.end_reason, markers=list(core.markers))
    for conn in live.values():
        conn.close()
    device.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
