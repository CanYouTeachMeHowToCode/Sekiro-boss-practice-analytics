"""A virtual-clock world for A2.1: the Agent, supervisor, executor and guardian cores with the simulated device, in one
process. Messages take a random latency; processes can crash, hang, stall, sit inside a slow device call, be
terminated with a delay, or die with the supervisor's job. Nothing here touches a real device or the game."""
from collections import defaultdict
import heapq
import random

from research.sekiro_agent import protocol as P
from research.sekiro_agent.executor import ExecutorCore
from research.sekiro_agent.guardian import GuardianCore
from research.sekiro_agent.simdevice import SimDevice
from research.sekiro_agent.supervisor import SupervisorCore

EOF = object()
T0 = 1000.0


class Freeze(BaseException):
    """Not an Exception: the executor's error handling around a device call must not see a frozen thread."""

    def __init__(self, action, ms=0.0):
        super().__init__(action)
        self.action, self.ms = action, ms


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


class MemoryStore:
    def __init__(self):
        self.lockouts, self.active, self.nonces = [], None, set()

    def blocked(self):
        return (["lockout"] if self.lockouts else []) + (["unfinished_session"] if self.active else [])

    def used(self, nonce):
        return nonce in self.nonces

    def begin(self, auth):
        self.nonces.add(auth.nonce_sha256)
        self.active = auth.session

    def finish(self, session):
        if self.active == session:
            self.active = None

    def lockout(self, session, who, reason, detail=None):
        self.lockouts.append(dict(session=session, who=who, reason=reason))


class WProc:
    """One process as its handle shows it. A terminating process runs no more code, but a device call it is inside
    may still complete until the death."""

    def __init__(self, world, name):
        self.world, self.name = world, name
        self.state, self.wake_at, self.death_at = "alive", None, None

    def alive(self):
        return self.state != "dead"

    def runs(self, t):
        if self.state == "stalled" and t >= self.wake_at:
            self.state = "alive"
        return self.state == "alive" and self.death_at is None

    def terminate(self, delay=None):
        if self.state != "dead" and self.death_at is None:
            self.death_at = self.world.clock.t + (self.world.term_delay if delay is None else delay)
            self.world.note("terminate_requested", who=self.name)


class AlwaysAlive:
    def alive(self):
        return True

    def terminate(self):
        pass


class ExecPort:
    """The executor's device: may keep a press inside the call (a slow system call) for `syscall_ms`."""

    def __init__(self, world, port):
        self.world, self.port = world, port
        self.inflight, self.result, self.calls = None, None, 0

    def down(self, tag=None):
        if self.result is not None:
            result, self.result = self.result, None
            return result
        self.calls += 1
        spec = self.world.syscall
        if spec and self.calls == spec.get("nth", 1):
            self.inflight = (tag, self.world.clock.t + spec["ms"] / 1000)
            raise Freeze("syscall", spec["ms"])
        return self.port.down(tag)

    def complete(self, t):
        if self.inflight and t >= self.inflight[1]:
            tag, _ = self.inflight
            self.inflight = None
            if self.world.procs["executor"].state != "dead":
                self.result = self.port.down(tag)

    def up(self, tag=None):
        hook = self.world.before_up
        if hook:
            hook()
        result = self.port.up(tag)
        if self.world.after_up:
            self.world.after_up()
        return result

    def query(self):
        return self.port.query()

    def foreground(self):
        return self.port.foreground()


class Driver:
    """The Agent: a heartbeat every slot after a finished read, approvals on the newest advanced sample."""

    def __init__(self, world):
        self.world = world
        self.seq = self.sample = 0
        self.next_hb = T0 + 0.002
        self.approvals = []
        self.silent_at = self.dead_at = self.stop_at = self.blocked_at = self.bye_at = None
        self.advanced = True
        self.dead = False
        self.inbox = []
        self.sent_stop = self.sent_bye = False

    def approve_at(self, at, *, hit=1, branch="standing", delay=0.003, hold=0.050, play=7, approval=None,
                   expires_slack=0.0, sample_offset=0):
        self.approvals.append(dict(at=at, hit=hit, branch=branch, delay=delay, hold=hold, play=play,
                                   approval=approval, expires_slack=expires_slack, sample_offset=sample_offset,
                                   sent=False))

    def send(self, kind, **data):
        self.world.send("agent", "supervisor", P.message(kind, session=self.world.auth.session, **data))

    def tick(self, t):
        if self.dead:
            return
        if self.dead_at is not None and t >= self.dead_at:
            self.dead = True
            self.world.kill("agent", note="agent_eof")
            return
        if self.stop_at is not None and t >= self.stop_at and not self.sent_stop:
            self.sent_stop = True
            self.world.note("agent_stop")
            self.send("stop", reason="test")
        if self.bye_at is not None and t >= self.bye_at and not self.sent_bye:
            self.sent_bye = True
            self.send("bye")
        silent = self.silent_at is not None and t >= self.silent_at
        if t >= self.next_hb and not silent:
            self.seq += 1
            self.sample += 1
            ok = not (self.blocked_at is not None and t >= self.blocked_at)
            hb = dict(seq=self.seq, sample=self.sample, slot=self.sample, t_read_start=t - 0.0004,
                      t_read_end=t - 0.0002, t_decide=t - 0.0001, advanced=self.advanced, ok=ok,
                      blocked=[] if ok else ["focus"])
            self.send("heartbeat", **hb)
            for a in self.approvals:
                if not a["sent"] and t >= a["at"]:
                    a["sent"] = True
                    aid = a["approval"] or f"a{len(self.world.approvals_sent) + 1}"
                    msg = dict(approval=aid, key=[1, 1120830, a["play"], 3004, a["hit"]], hit=a["hit"],
                               branch=a["branch"], sample=self.sample + a["sample_offset"], t_down=t + a["delay"],
                               expires=hb["t_read_start"] + P.SLOT_S + a["expires_slack"], hold_s=a["hold"])
                    self.world.approvals_sent.append(dict(msg, t=t))
                    self.send("approve", **msg)
            self.next_hb += P.SLOT_S


class World:
    def __init__(self, *, seed=0, budget=1, hits=(1,), branches=("standing",), witness="both", job=True,
                 guardian=True, term_delay=0.0005, job_delay=0.0005, latency=(0.00005, 0.0006), dt=0.00025,
                 executor_fault=None, syscall=None, supervisor_cls=SupervisorCore, hold_cap=0.100, valid_s=60.0):
        self.rng = random.Random(seed)
        self.clock = Clock()
        self.dt, self.latency, self.term_delay, self.job_delay, self.job = dt, latency, term_delay, job_delay, job
        self.syscall = syscall
        self.before_up = self.after_up = None
        self.device = SimDevice(self.clock)
        self.store = MemoryStore()
        self.auth = P.Authorization(session="sim01", nonce_sha256="0" * 64, valid_from=T0 - 1, valid_until=T0 + valid_s,
                                    budget=budget, hits=tuple(hits), branches=tuple(branches), witness=witness,
                                    hold_cap_s=hold_cap)
        self.store.begin(self.auth)
        self.journals = {n: P.MemoryJournal(n, self.clock) for n in ("supervisor", "executor", "guardian")}
        self.procs = {n: WProc(self, n) for n in ("agent", "supervisor", "executor", "guardian")}
        self.queue, self.seq, self.channel = [], 0, {}
        self.inbox = defaultdict(list)
        self.faults, self.approvals_sent, self.agent_log = [], [], []
        self.scheduled = []
        self.stop_at = None
        self.fault_spec, self.fault_count = executor_fault, defaultdict(int)
        self.port = ExecPort(self, self.device.port("executor"))
        self.executor = ExecutorCore(self.auth, self.port, self.journals["executor"], self.clock,
                                     stop_requested=self.stop_file, supervisor_alive=self.procs["supervisor"].alive,
                                     fault=self.fault_hook)
        self.has_guardian = guardian
        self.supervisor = supervisor_cls(
            self.auth, self.device.port("supervisor"), self.journals["supervisor"], self.clock, self.store,
            executor=self.procs["executor"], guardian=self.procs["guardian"] if guardian else AlwaysAlive(),
            stop_requested=self.stop_file, read_executor=lambda: (self.journals["executor"].records, False))
        self.guardian = GuardianCore(
            self.auth, self.device.port("guardian"), self.journals["guardian"], self.clock, self.store,
            supervisor=self.procs["supervisor"], executor=self.procs["executor"],
            read_records=lambda: (P.by_time(self.journals["executor"].records, self.journals["supervisor"].records),
                                  False)) if guardian else None
        if not guardian:
            self.procs["guardian"].state = "dead"
        self.driver = Driver(self)
        self.supervisor.arm(executor_pid=0, guardian_pid=0, job=job)

    # ------------------------------------------------------------------------------------------------ plumbing

    def note(self, kind, **data):
        self.faults.append(dict(kind=kind, t=self.clock.t, **data))

    def stop_file(self):
        return self.stop_at is not None and self.clock.t >= self.stop_at

    def fault_hook(self, point):
        spec = self.fault_spec
        if not spec or spec["point"] != point:
            return
        self.fault_count[point] += 1
        if self.fault_count[point] == spec.get("nth", 1):
            raise Freeze(spec["action"], spec.get("ms", 0.0))

    def send(self, src, dst, msg):
        """A random latency, but first in, first out on each channel, as a pipe is."""
        if src == "agent" and msg is not EOF:
            self.agent_log.append(dict(t=self.clock.t, **msg))
        self.seq += 1
        at = max(self.clock.t + self.rng.uniform(*self.latency), self.channel.get((src, dst), -1.0))
        self.channel[(src, dst)] = at
        heapq.heappush(self.queue, (at, self.seq, dst, src, msg))

    def kill(self, name, note=None):
        proc = self.procs[name]
        if proc.state == "dead":
            return
        proc.state = "dead"
        self.note(note or ("kill_" + name))
        peers = {"agent": ["supervisor"], "executor": ["supervisor"], "guardian": ["supervisor"],
                 "supervisor": ["executor", "guardian", "agent"]}[name]
        for peer in peers:
            self.send(name, peer, EOF)
        if name == "supervisor" and self.job:
            self.procs["executor"].terminate(self.job_delay)

    def at(self, t, action):
        self.scheduled.append([t, action])

    def when(self, predicate, action):
        self.scheduled.append([predicate, action])

    def set_fg(self, state):
        self.note("foreground", state=state)
        self.device.call("harness", "set_foreground", state=state)

    def first_down(self):
        return next((r for r in self.device.log if r["op"] == "down" and r["role"] == "executor"), None)

    # ---------------------------------------------------------------------------------------------------- step

    def step(self):
        t = self.clock.t
        for proc in self.procs.values():
            if proc.death_at is not None and t >= proc.death_at and proc.state != "dead":
                self.kill(proc.name, note="died_" + proc.name)
        self.port.complete(t)
        for item in list(self.scheduled):
            cond, action = item
            if (t >= cond) if isinstance(cond, float) else cond():
                self.scheduled.remove(item)
                action()
        while self.queue and self.queue[0][0] <= t:
            _, _, dst, src, msg = heapq.heappop(self.queue)
            if self.procs[dst].state != "dead":
                self.inbox[dst].append((src, msg))
        if self.procs["agent"].state != "dead":
            self.driver.inbox += self.inbox.pop("agent", [])
            self.driver.tick(t)
        sup = self.procs["supervisor"]
        if sup.runs(t) and self.supervisor.state != "ended":
            for src, msg in self.inbox.pop("supervisor", []):
                if msg is EOF:
                    self.supervisor.on_eof(src)
                else:
                    self.supervisor.on_message(src, msg)
            self.supervisor.poll()
            for to, msg in self.supervisor.drain():
                self.send("supervisor", to, msg)
        ex = self.procs["executor"]
        if ex.runs(t) and not self.executor.done:
            msgs = []
            for src, msg in self.inbox.pop("executor", []):
                if msg is EOF:
                    self.executor.lost_supervisor()
                else:
                    msgs.append(msg)
            try:
                out = self.executor.tick(msgs)
            except Freeze as f:
                self.note("executor_" + f.action, ms=f.ms)
                if f.action == "crash":
                    self.kill("executor", note="executor_crash")
                elif f.action == "hang":
                    ex.state = "hung"
                else:
                    ex.state, ex.wake_at = "stalled", t + f.ms / 1000
                out = []
            for msg in out:
                self.send("executor", "supervisor", msg)
            if self.executor.done:
                self.kill("executor", note="executor_exit")
        gu = self.procs["guardian"]
        if self.guardian and gu.runs(t) and self.guardian.state != "done":
            msgs = [m for _, m in self.inbox.pop("guardian", []) if m is not EOF]
            self.guardian.tick(msgs)
            if self.guardian.state == "done":
                gu.state = "dead"
        # The supervisor process exits once it has ended and, unless it left the guardian in charge, the guardian
        # has stood down.
        if self.supervisor.state == "ended" and sup.state != "dead":
            if not self.supervisor.guardian_released or gu.state == "dead":
                self.kill("supervisor", note="supervisor_exit")
        self.clock.t = t + self.dt

    def run(self, until=0.6):
        end = T0 + until
        while self.clock.t < end:
            self.step()
        return self.bundle()

    def bundle(self):
        return dict(auth=self.auth.to_dict(), agent=self.agent_log, faults=self.faults, device=self.device.log,
                    torn=dict(supervisor=False, executor=False, guardian=False),
                    **{n: j.records for n, j in self.journals.items()})
