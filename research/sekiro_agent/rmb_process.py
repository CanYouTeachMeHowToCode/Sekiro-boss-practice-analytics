"""Native zero-output experiment. No OS button messages, device queries or hooks.

The harness is the synthetic receiver. Each producer has its own private pipe.
GUI shells, when requested on Windows, are withdrawn throughout. Event handling
and fault injection use only Python objects. Never run with the game.
"""
import argparse
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import json
import multiprocessing as mp
from multiprocessing.connection import wait
import os
import sys
from threading import Event, Thread
from time import perf_counter as clock, sleep

from . import protocol as P
from .a2_2 import fixture, outside, proposal, summarize
from .rmb import CLEANERS, FORMAT, Outcome, Receiver, Route, Watch
from .rmb_audit import encode, inspect, seal


CASES = ("normal", "query_113", "query_200", "query_hung", "double_fault",
         "lost_reply", "unknown_up", "two_cleaners", "stop_file", "lost_focus",
         "executor_silent", "agent_silent", "lost_guardian", "lost_supervisor",
         "lost_executor", "late_commit", "control_window", "blocked_output")
ROLES = ("agent", "executor", *CLEANERS)


def _worker(pipe, role, case):
    """Each process only produces its own message types. Timers never poll the diagnostic thread."""
    pipe.send(("ready", clock()))
    if pipe.recv() != "sync":
        return
    pipe.send(("waiting", role))
    init = pipe.recv()
    if init is None:
        return
    grant, a = init
    watch = Watch.arm(role, grant, a) if role in CLEANERS else None
    if watch:
        pipe.send(("armed", watch))
    if role == "executor":
        if pipe.recv() != "begin":
            return
        pipe.send(("check", a))
        if pipe.recv() != "commit":
            return
        if case == "late_commit":
            sleep(.020)
        pipe.send(("down", a))
    if role == "agent" or role == "executor":
        start = pipe.recv()
        if start is None:
            return
        period = .006 if role == "agent" else .002
        next_beat = start + period
    else:
        start = a.planned
        # Static local deadline. Earlier stops are signalled independently.
        wake = watch.wake()
    while clock() < grant.end:
        if pipe.poll():
            msg = pipe.recv()
            if msg is None:
                return
            if watch and msg == "clean":
                pipe.send(("clean", watch))
        now = clock()
        if role == "executor" and case == "lost_executor" and now >= start + .010:
            pipe.send(("exit", now))
            return
        if watch:
            if now >= start + .020 and (case == "lost_" + role or
                                         (role == "supervisor" and case == "double_fault")):
                pipe.send(("exit", now))
                return
            if now >= wake and not (case.startswith("query_") and role == "supervisor"):
                pipe.send(("timer", watch))
                wake = float("inf")
        elif now >= next_beat:
            next_beat = now + period
            if case != role + "_silent":
                pipe.send(("beat", now))
        if role == "executor" and now >= start + a.hold_s:
            if not case.startswith("query_"):
                pipe.send(("up", now))
                return
        sleep(0)    # yield without a coarse sleep through a deadline


def _load(done):
    # Only the bounded, opt-in review harness uses these child processes.
    limit = clock() + 900
    while clock() < limit and not done.wait(.001):
        until = clock() + .015
        while clock() < until:
            pass


@contextmanager
def _windows(enabled):
    if not enabled:
        yield ()
        return
    if sys.platform != "win32":
        raise ValueError("native Windows lab only")
    import tkinter as tk
    target = tk.Tk()
    target.withdraw()
    try:
        control = tk.Toplevel(target)
        control.withdraw()
        target.update_idletasks()
        yield (target.winfo_id(), control.winfo_id())
    finally:
        target.destroy()


class Diagnostics:
    """A real blocking or permanently failing primary observer, with no output authority."""
    def __init__(self, case):
        self.case = case
        self.end = Event()
        self.started = Event()
        self.errors = 0
        self.last_error = None
        self.returned = None
        self.thread = Thread(target=self._run, daemon=True)

    def query(self):
        if self.case == "double_fault":
            raise OSError("primary observation lost")
        delay = {"query_113": .1132, "query_200": .200}.get(self.case)
        self.end.wait(delay)
        self.returned = clock()

    def _run(self):
        self.begin = clock()
        self.started.set()
        while not self.end.is_set():
            try:
                self.query()
                return
            except OSError:
                self.errors += 1
                self.last_error = clock()
                self.end.wait(.001)


class _StoreGrant:
    def __init__(self, session):
        self.session = session
        self.nonce_sha256 = sha256(session.encode()).hexdigest()


class StopLatch:
    """A synthetic stop writer and an independent reader. No file I/O on the actor."""
    def __init__(self, path):
        self.request, self.fired, self.end = Event(), Event(), Event()
        self.origin = self.written = None
        self.path = path
        self.thread = Thread(target=self._run, daemon=True)
        self.reader = Thread(target=self._observe, daemon=True)

    def _observe(self):
        while not self.end.is_set():
            if self.path.exists():
                self.fired.set()
                return
            sleep(0)

    def _run(self):
        self.request.wait()
        if self.end.is_set():
            return
        self.origin = clock()
        self.path.touch(exist_ok=False)
        self.written = clock()


def _exercise(case, seed, grant, channels, diag, stop_signal, control):
    """Main actor admits commands in receipt order, without synchronous target queries."""
    d = Receiver(grant)
    t = clock()
    a = proposal(grant, t + .0035)
    d.observe(t, Route(grant.target, t))
    d.heartbeat(t, grant.session, 1, t)
    d.prepare(t, a)
    for c in channels.values():
        c.send((grant, a))
    active = {c: role for role, c in channels.items()}
    alive = set(channels)
    launched = signalled = False
    reason = None
    wakes = []

    def signal(why, origin=None):
        nonlocal signalled, reason
        d.stop(clock(), why, origin)
        if not signalled:
            signalled, reason = True, why
            for name in CLEANERS:
                if name in alive:
                    channels[name].send("clean")

    def clean(who, w):
        token = d.reserve(clock(), who, d.snapshot(), w)
        if token is None:
            return
        outcome = Outcome.RECEIVED
        if case == "unknown_up":
            outcome = Outcome.UNKNOWN
        if case == "blocked_output":
            outcome = Outcome.BLOCKED
        if case == "lost_reply":
            outcome = Outcome.LOST_REPLY
        if case == "double_fault" and token.index == 1:
            d.pre_submit_failure(clock(), token)
        else:
            d.complete(clock(), token, outcome)
        if d.retryable:
            channels[who].send("clean")

    while clock() < grant.end:
        now = clock()
        if d.down_at is not None and (not d.owner or d.manual):
            break
        d.tick(now)
        if d.locked and d.down_at is None:
            break
        if d.locked and not signalled:
            signal(d.locked)
        if not launched and len(d.ready) == 2 and now >= a.planned:
            launched = True
            channels["executor"].send("begin")
        if d.down_at is not None and not signalled:
            if stop_signal.fired.is_set():
                signal("stop_file", stop_signal.origin)
            elif now >= d.down_at + .020 and case in ("lost_focus", "two_cleaners"):
                if case == "lost_focus":
                    d.observe(now, Route(grant.target, now, foreground=False))
                signal(case)
        if d.owner and now > d.down_at + .140:
            break
        readable = wait(list(active), timeout=0)
        if not readable:
            sleep(0)
        for c in readable:
            who = active[c]
            try:
                op, data = c.recv()
            except EOFError:
                del active[c]
                alive.discard(who)
                if not signalled:
                    signal("eof_" + who)
                continue
            t = clock()
            # Synthetic target push, no call to the blocked diagnostic path.
            if not d.manual:
                d.observe(t, Route(grant.target, t))
            if who in CLEANERS and op == "armed" and data.role == who:
                d.arm(t, data)
            elif op == "check" and who == "executor":
                if d.begin(t, data, d.snapshot()):
                    c.send("commit")
            elif op == "down" and who == "executor":
                if case == "control_window":
                    d.observe(t, Route(replace(grant.target, window=control), t))
                if d.down(t, data, d.snapshot()):
                    channels["agent"].send(t)
                    c.send(t)
                    if case == "stop_file":
                        stop_signal.request.set()
            elif op == "beat" and who == "agent":
                d.heartbeat(t, grant.session, d.sample + 1, data)
            elif op == "beat" and who == "executor":
                d.status(t, data)
            elif op == "up" and who == "executor":
                clean(who, None)
            elif op in ("clean", "timer") and who in CLEANERS and data.role == who:
                wakes.append([who, op, t])
                clean(who, data)
            elif op == "exit" and who in (*CLEANERS, "executor"):
                alive.discard(who)
                signal("lost_" + who, data)
            else:
                raise ValueError("unexpected role or command")
            if d.down_at is not None and (not d.owner or d.manual):
                break
    end = clock()
    evidence = d.finish(end)
    return dict(format=FORMAT, sent=0, seed=seed, case=case, events=evidence,
                target_receipts=d.receipts, control_receipts=d.control_receipts,
                diagnostic=dict(wakes=wakes, trigger=reason, errors=diag.errors,
                                begin=diag.begin, returned=diag.returned, finish=end))


def _reap(children):
    for p in children:
        p.join(2)
        if p.is_alive():
            p.terminate()
            p.join(2)
        if p.is_alive():
            raise RuntimeError("test process did not exit")


def trial(case, seed, state, windows=()):
    """One isolated fixture. Reopening its store never clears a stop or reuses a ticket."""
    if case not in CASES or not P.integer(seed) or seed < 0:
        raise ValueError("invalid case")
    store = P.StateStore(outside(state))
    if (store.root / "STOP").exists():
        raise ValueError("stop file present")
    session = f"trial{seed}{case.replace('_', '')}"
    reason = store.acquire(_StoreGrant(session))
    if reason:
        raise ValueError(reason)
    ctx = mp.get_context("spawn")
    children, channels = {}, {}
    stop = StopLatch(store.root / "STOP")
    diag = Diagnostics(case)
    raw = None
    try:
        for role in ROLES:
            parent, peer = ctx.Pipe()
            p = ctx.Process(target=_worker, args=(peer, role, case), daemon=True)
            p.start()
            children[role], channels[role] = p, parent
            peer.close()
            if role in ("executor", "guardian"):
                store.register(session, role, p.pid)
        for c in channels.values():
            if not c.poll(20) or c.recv()[0] != "ready":
                raise RuntimeError("missing startup confirmation")
        for c in channels.values():
            c.send("sync")
        for role, c in channels.items():
            if not c.poll(10) or c.recv() != ("waiting", role):
                raise RuntimeError("worker not waiting for fixture")
        if case == "stop_file":
            stop.thread.start()
            stop.reader.start()
        diag.thread.start()
        if not diag.started.wait(2):
            raise RuntimeError("observer did not start")
        target, control = windows or (11, 12)
        if target == control:
            raise ValueError("windows must differ")
        g = fixture(seed, clock())
        g = replace(g, session=session, target=replace(g.target, window=target, pid=os.getpid()))
        raw = _exercise(case, seed, g, channels, diag, stop, control)
        if case == "double_fault":
            # Only after sealing the mailbox. Show continued primary failures after recovery.
            end = clock() + .100
            while (diag.last_error is None or diag.last_error <= raw["diagnostic"]["finish"]) and clock() < end:
                sleep(.001)
    finally:
        # Seal the mailbox before shutdown. No queued requests are admitted during reap.
        diag.end.set()
        stop.end.set()
        stop.request.set()
        for c in channels.values():
            try:
                c.send(None)
            except (BrokenPipeError, EOFError, OSError):
                pass
        for thread in (diag.thread, stop.thread, stop.reader):
            if thread.ident is not None:
                thread.join(2)
        _reap(children.values())
        for c in channels.values():
            c.close()
        intact = (raw is not None and all(p.exitcode == 0 for p in children.values())
                  and not (stop.thread.is_alive() or diag.thread.is_alive() or stop.reader.is_alive())
                  and (case != "stop_file" or (stop.fired.is_set() and stop.written and stop.path.exists())))
        if not intact or raw["events"][-1]["locked"] or inspect(seal(raw))["status"] != "pass":
            store.lockout(session, "supervisor", "closed_by_lab")
        store.release(session, clean=bool(intact))
    raw["diagnostic"].update(reaped=clock(), intact=bool(intact), control=control, last_error=diag.last_error,
                             store=store.blocked(), stop_start=stop.origin, stop_written=stop.written,
                             exits={r: p.exitcode for r, p in children.items()})
    return seal(raw)


def hit(raw):
    """Do not count an unrelated fail-closed stop as a requested fault."""
    case, info, rows = raw["case"], raw["diagnostic"], raw["events"]
    claims = [r for r in rows if r["kind"] == "claim"]
    reasons = [r["reason"] for r in rows if r["kind"] == "locked"]
    down = next((r for r in rows if r["kind"] == "received" and r["edge"] == "down"), None)
    if (not info["intact"] or info["reaped"] < info["finish"] or info["finish"] != rows[-1]["t"]
            or info["control"] == rows[0]["grant"]["target"]["window"]
            or info["exits"] != dict.fromkeys(ROLES, 0)
            or info["store"] != (["lockout"] if reasons else [])):
        return False
    if case == "control_window":
        return reasons == ["route"] and not down and any(x["kind"] == "down_check" for x in rows)
    if case == "late_commit":
        return reasons in (["expired"], ["commit_denied"]) and not down and any(
            x["kind"] == "down_check" for x in rows)
    if not down:
        return False
    if case.startswith("query_"):
        return (reasons == ["watchdog"] and info["begin"] < down["t"] and info["returned"] is None
                and len(claims) == 1 and claims[0]["role"] == "guardian")
    if case == "double_fault":
        return (info["errors"] > 0 and info["trigger"] == "lost_supervisor"
                and info["last_error"] is not None and info["finish"] < info["last_error"] <= info["reaped"]
                and [c["role"] for c in claims] == ["guardian", "guardian"]
                and any(x["kind"] == "not_submitted" for x in rows))
    if case == "stop_file":
        return (info["trigger"] == case and info["stop_written"] is not None
                and down["t"] <= info["stop_start"] <= info["stop_written"] <= info["reaped"]
                and any(r["kind"] == "stop" and r["origin"] == info["stop_start"] for r in rows))
    if case in ("unknown_up", "blocked_output", "lost_focus"):
        expected = {"unknown_up": "submission_unknown", "blocked_output": "in_flight", "lost_focus": "route"}
        return any(r["kind"] == "alarm" and r["reason"] == expected[case] for r in rows)
    if case == "lost_reply":
        return len(claims) == 1 and [r["index"] for r in rows if r["kind"] == "ack"] == [0]
    if case == "two_cleaners":
        return info["trigger"] == case and len(claims) == 1 and claims[0]["role"] in CLEANERS
    wanted = {"normal": None, "agent_silent": "lease"}
    name = wanted.get(case, case)
    return reasons == ([] if name is None else [name])


def check(out):
    out = outside(out)
    manifest = json.loads((out / "native.json").read_bytes())
    runs = manifest["runs"]
    if (manifest["format"] != FORMAT or not P.integer(runs) or not 1 <= runs <= 100
            or type(manifest["windows"]) is not bool or not P.integer(manifest["workers"])
            or manifest["workers"] < 0):
        raise ValueError("invalid manifest")
    digest = sha256()
    missed = []
    stop_written_ms = []
    def records():
        with (out / "native.jsonl").open("rb") as stream:
            for case in CASES:
                for seed in range(runs):
                    line = stream.readline()
                    digest.update(line)
                    item = json.loads(line)
                    raw = item["record"]
                    session = f"trial{seed}{case.replace('_', '')}"
                    if ((raw["case"], raw["seed"]) != (case, seed)
                            or raw["events"][0]["grant"]["session"] != session
                            or raw["environment"] != dict(windows=manifest["windows"], workers=manifest["workers"])):
                        raise ValueError("missing or reordered run")
                    if not hit(raw):
                        missed.append((case, seed))
                    if case == "stop_file" and raw["diagnostic"]["stop_written"] is not None:
                        for row in raw["events"]:
                            if row["kind"] == "received" and row["edge"] == "up":
                                stop_written_ms.append((row["t"] - raw["diagnostic"]["stop_written"]) * 1000)
                    yield item
            if stream.read(1) or digest.hexdigest() != manifest["sha256"]:
                raise ValueError("unsealed evidence")
    summary = summarize(records(), hit)
    summary.update(missed=len(missed), first_missed=missed[:1], workers=manifest["workers"],
                   windows=manifest["windows"], up_after_file_max_ms=max(stop_written_ms, default=None))
    return summary


def run(out, state, runs, windows=False, workers=0):
    if not 1 <= runs <= 100 or not 0 <= workers <= (os.cpu_count() or 1):
        raise ValueError("invalid run count or load")
    out = outside(out)
    state = outside(state)
    if state.is_relative_to(out) or out.is_relative_to(state):
        raise ValueError("keep fixture state independent of output")
    out.mkdir(parents=True)
    ctx = mp.get_context("spawn")
    done = ctx.Event()
    children = []
    digest = sha256()
    try:
        for _ in range(workers):
            p = ctx.Process(target=_load, args=(done,), daemon=True)
            p.start()
            children.append(p)
        with _windows(windows) as ids, (out / "native.jsonl").open("xb") as stream:
            for case in CASES:
                for seed in range(runs):
                    item = trial(case, seed, state / case / str(seed), ids)
                    item = seal(dict(item["record"], environment=dict(windows=windows, workers=workers)))
                    line = encode(item) + b"\n"
                    stream.write(line)
                    digest.update(line)
                    if any(not p.is_alive() for p in children):
                        raise RuntimeError("load ended before measurement")
    finally:
        done.set()
        _reap(children)
    (out / "native.json").write_bytes(encode(dict(format=FORMAT, runs=runs, windows=windows,
                                                    workers=workers, sha256=digest.hexdigest())))
    return check(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(required=True, dest="cmd")
    run_parser = sub.add_parser("run", allow_abbrev=False)
    run_parser.add_argument("--out", required=True)
    run_parser.add_argument("--state", required=True)
    run_parser.add_argument("--windows", action="store_true")
    run_parser.add_argument("--workers", type=int, default=0)
    run_parser.add_argument("--runs", type=int, default=1)
    sub.add_parser("check", allow_abbrev=False).add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        summary = check(args.out) if args.cmd == "check" else run(
            args.out, args.state, args.runs, args.windows, args.workers)
    except (OSError, EOFError, KeyError, IndexError, TypeError, ValueError, RuntimeError) as exc:
        print(f"unverified: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, sort_keys=True))
    return int(bool(summary["unexpected"] or summary["missed"]))


if __name__ == "__main__":
    raise SystemExit(main())
