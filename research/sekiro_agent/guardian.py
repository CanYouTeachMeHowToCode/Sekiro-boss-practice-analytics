"""Release-only guardian outside the executor Job.

Watch the simulated receiver directly, even while the supervisor is alive. The receiver provides
the original grant and the call start. The guardian does not depend on a pressed acknowledgement,
progress in the supervisor loop, or either peer's filesystem writes to arm its own timer.
Loss of the supervisor always triggers cleanup and a persistent lockout.
"""
import os
from pathlib import Path
import sys
import time

from .protocol import (ALARM_RETRY_S, GUARD_LEAD_S, POLL_S, SILENT_BOUND_S, SLOT_S, STOP_BOUND_S,
                       Authorization, Cleaner, Journal,
                       StateStore, Tail, by_time, decode, defer_flush, encode, finite, message)


class GuardianCore:
    def __init__(self, auth, device, journal, clock, store, *, supervisor, executor, read_records):
        self.auth, self.j, self.clock = auth, journal, clock
        self.supervisor, self.executor = supervisor, executor
        self.device = device
        self.cleaner = Cleaner("guardian", auth, device, journal, clock, store, read_records)
        self.state = "watching"
        self.lost = False
        self.timer = None
        self.rescued_seq = None
        self.retry_at = self.retry_until = None
        self.backoff = POLL_S

    def timeout(self):
        if self.timer:
            return min(POLL_S, max(0., self.timer[1] - self.clock()))
        return POLL_S

    def _watch(self):
        target = self.device.target()
        p = target["press"]
        if not p or p["seq"] != target["active_seq"] or p["seq"] == self.rescued_seq:
            self.timer = None
            return
        planned, call, end, held = p["planned"], p["t_call"], p["expires"], p["hold_s"]
        if (p["session"] == self.auth.session and finite(planned, call, end, held, p["t_device"])
                and planned <= call <= p["t_device"] <= end and held > 0):
            due = min(call + held + SLOT_S, call + self.auth.hold_cap_s, self.auth.valid_until)
        else:
            due = self.clock()  # unknown clock or grant: do not extend the hold
        seen = target["seen"]
        budget = SILENT_BOUND_S if self.executor.alive() else STOP_BOUND_S
        bound = min(due, seen + budget) if finite(seen) else self.clock()
        seq, wake = p["seq"], bound - GUARD_LEAD_S
        self.timer = (seq, wake)
        now = self.clock()
        if now >= wake:
            # Refreshing the watermark can cancel a silence timer, never a local deadline.
            acted = self.cleaner.rescue(seq, self.executor.terminate, seen if now < due - GUARD_LEAD_S else None)
            self.timer = None
            if acted:
                self.rescued_seq = seq  # no repeated timer ups into a blocked foreground
                self.state = "acting"
            self.j.write("deadline", press_seq=seq, wake=wake, woke=now, local_due=due, seen=seen,
                         budget=budget, intervened=acted)

    def _flush_alarm(self, now):
        # progress() already attempted the first nonblocking write after the final release.
        if not self.cleaner.unsaved:
            return True
        if self.retry_until is None:
            self.retry_at, self.retry_until = now, now + ALARM_RETRY_S
            return False
        if now >= self.retry_at or now >= self.retry_until:
            self.cleaner.retry_marks()
            self.retry_at = now + self.backoff
            self.backoff = min(.1, self.backoff * 2)
        return not self.cleaner.unsaved or now >= self.retry_until

    def lost_supervisor(self):
        """The supervisor's end of the pipe closed without a shutdown: it is dying, whatever its handle says yet."""
        self.lost = True

    def tick(self, messages=()):
        for m in messages:
            if m.get("type") == "shutdown" and m.get("session") == self.auth.session and self.state == "watching":
                self.j.write("stand_down")
                self.state = "done"
        now = self.clock()
        if self.state == "watching":
            if self.lost or not self.supervisor.alive():
                # A pipe that closed without a shutdown is taken as a death even if the handle has not signalled yet:
                # at worst a living supervisor sees one more cleanup and a lockout.
                with defer_flush(self.j):
                    self.j.write("supervisor_dead", by="handle" if not self.supervisor.alive() else "pipe")
                    self.state = "acting"
                    self.cleaner.mark("supervisor_died", None)
                    self.cleaner.start("supervisor_died", now, self.executor.terminate)
            else:
                self._watch()
        if self.state == "acting":
            # The first up normally disarms the timer at the receiver. An
            # unsuccessful up or a late edge after a failed fence must not.
            dead = not self.executor.alive()
            if not self.cleaner.done and not (dead and self.cleaner.fenced):
                try:
                    self._watch()
                except (EOFError, OSError, KeyError, TypeError, ValueError) as exc:
                    # Never let a failed observation starve the death alarm or
                    # the final up. A failed final witness has its own lockout.
                    self.cleaner.mark("cleanup_watch_failed", type(exc).__name__)
            # An alarm does not end it: only the executor's confirmed death and the final release do.
            if self.cleaner.progress(self.clock(), dead) == "done":
                if not self._flush_alarm(self.clock()):
                    return
                self.j.write("acted", final=self.cleaner.final_status, unsaved=list(self.cleaner.unsaved))
                self.state = "done"


def records_of(out):
    executor, supervisor = Tail(out / "executor.jsonl"), Tail(out / "supervisor.jsonl")

    def read():
        records, torn = executor.read()
        cleanups = [r for r in supervisor.read()[0] if r["kind"] == "cleanup_release"]   # a cut line there is no intent
        return by_time(records, cleanups), torn
    return read


def trace_guardian(core, trace):
    """Inclusive stage times. Operations nested in watch/progress must not be added to them."""
    core.j.write = trace.wrap("journal", core.j.write)
    if isinstance(core.j, Journal):
        core.j.emit = trace.wrap("journal_emit", core.j.emit)
    core._watch = trace.wrap("watch", core._watch)
    core.device.target = trace.wrap("target", core.device.target)
    core.device.rescue = trace.wrap("rescue", core.device.rescue)
    core.cleaner.start = trace.wrap("cleanup_start", core.cleaner.start)
    core.cleaner.progress = trace.wrap("cleanup_progress", core.cleaner.progress)


def guardian_cycle(core, trace, conn):
    from multiprocessing.connection import wait
    timeout = core.timeout()
    before = core.clock()
    if conn is not None:
        trace.call("wait", wait, [conn], timeout)
    else:
        trace.call("wait", time.sleep, timeout)
    woke = core.clock()
    messages = []
    if conn is not None:
        try:
            while trace.call("poll", conn.poll):
                messages.append(decode(trace.call("recv", conn.recv_bytes)))
        except (EOFError, OSError):
            conn = None
            core.lost_supervisor()  # a shutdown received before the EOF still wins
    try:
        core.tick(messages)
        trace.finish(core.state, before, timeout, woke, armed=core.timer is not None)
    except Exception as exc:
        core.j.write("error", error=repr(exc)[:200])
    return conn


def main():
    from multiprocessing.connection import Client
    from .supervisor import LoopTrace
    from . import simdevice, winproc
    cfg = winproc.read_config()
    auth = Authorization.from_dict(cfg["auth"])
    winproc.timer_resolution()
    out = Path(cfg["out"])
    journal = Journal(out / "guardian.jsonl", "guardian", time.perf_counter)
    journal.write("start", pid=os.getpid(), created=cfg["spawn_identity"]["created"])
    device = simdevice.DeviceClient(cfg["device_address"], bytes.fromhex(cfg["device_key"]), "guardian",
                                    cfg["device_token"])
    core = GuardianCore(auth, device, journal, time.perf_counter, StateStore(cfg["state_dir"]),
                        supervisor=winproc.Proc(cfg["supervisor_handle"]),
                        executor=winproc.Proc(cfg["executor_handle"]), read_records=records_of(out))
    conn = Client(cfg["address"], authkey=bytes.fromhex(cfg["authkey"]))
    conn.send_bytes(encode(message("hello", role="guardian", pid=os.getpid(), session=auth.session)))
    trace = LoopTrace(journal, time.perf_counter)
    trace_guardian(core, trace)
    while core.state != "done":
        conn = guardian_cycle(core, trace, conn)
    journal.write("exit", markers=list(core.cleaner.markers))
    return 0


if __name__ == "__main__":
    sys.exit(main())
