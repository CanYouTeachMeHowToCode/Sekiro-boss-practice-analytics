"""A2.1 guardian: releases the key when the supervisor dies. It cannot press.

When the supervisor dies, however it dies, its kill-on-close job ends the executor, possibly in the middle of a hold,
and nobody else is left to release. The guardian is outside that job and does nothing while the supervisor lives. Once
the supervisor's handle signals, or its pipe closes without a shutdown, it queues the lockout that blocks
later sessions (the supervisor's death is never a normal end) after cleanup. It fences the executor,
terminates it too, in case the job did not, and releases. Then
it waits for the executor's death, through any alarm, and releases once more. Its device role has no press
(simdevice.PERMITS, checked by the role's own token), and this module never asks for one.
"""
import json
import os
from pathlib import Path
import sys
import time

from .protocol import POLL_S, STOP_BOUND_S, Authorization, Cleaner, Journal, StateStore, Tail, by_time, decode, encode, message


class GuardianCore:
    def __init__(self, auth, device, journal, clock, store, *, supervisor, executor, read_records):
        self.auth, self.j, self.clock = auth, journal, clock
        self.supervisor, self.executor = supervisor, executor
        self.read_records = read_records
        self.cleaner = Cleaner("guardian", auth, device, journal, clock, store, read_records)
        self.state = "watching"
        self.lost = False
        self.read_failed = False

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
                self.j.write("supervisor_dead", by="handle" if not self.supervisor.alive() else "pipe")
                self.state = "acting"
                self.cleaner.mark("supervisor_died", None)
                self.cleaner.start("supervisor_died", now, self.executor.terminate)
            else:
                try:
                    self.read_records()  # keep the journals current, so acting needs only their tails
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    if not self.read_failed:
                        self.j.write("cleanup_read_failed", error=type(exc).__name__)
                    self.read_failed = True
        if self.state == "acting":
            # An alarm does not end it: only the executor's confirmed death and the final release do.
            if self.cleaner.progress(now, not self.executor.alive()) == "done":
                if self.cleaner.unsaved:
                    self.cleaner.retry_marks()
                    if self.cleaner.unsaved and now < self.cleaner.dead_at + STOP_BOUND_S:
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


def main():
    from multiprocessing.connection import Client, wait
    from . import simdevice, winproc
    cfg = json.loads(sys.stdin.read())
    auth = Authorization.from_dict(cfg["auth"])
    winproc.timer_resolution()
    out = Path(cfg["out"])
    journal = Journal(out / "guardian.jsonl", "guardian", time.perf_counter)
    journal.write("start", pid=os.getpid())
    device = simdevice.DeviceClient(cfg["device_address"], bytes.fromhex(cfg["device_key"]), "guardian",
                                    cfg["device_token"])
    core = GuardianCore(auth, device, journal, time.perf_counter, StateStore(cfg["state_dir"]),
                        supervisor=winproc.Proc(cfg["supervisor_handle"]),
                        executor=winproc.Proc(cfg["executor_handle"]), read_records=records_of(out))
    conn = Client(cfg["address"], authkey=bytes.fromhex(cfg["authkey"]))
    conn.send_bytes(encode(message("hello", role="guardian", pid=os.getpid(), session=auth.session)))
    connected = True
    while core.state != "done":
        if connected:
            wait([conn], POLL_S)
        else:
            time.sleep(POLL_S)
        messages = []
        if connected:
            try:
                while conn.poll():
                    messages.append(decode(conn.recv_bytes()))
            except (EOFError, OSError):
                connected = False
                core.lost_supervisor()       # a shutdown read before the end of the pipe still wins in tick()
        try:
            core.tick(messages)
        except Exception as exc:             # keep watching: the cleanup is resumed on the next tick
            journal.write("error", error=repr(exc)[:200])
    journal.write("exit", markers=list(core.cleaner.markers))
    return 0


if __name__ == "__main__":
    sys.exit(main())
