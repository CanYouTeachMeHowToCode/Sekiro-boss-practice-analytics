"""A2.1: run the no-device executor against the simulated key, inject faults, and check a run offline.

    python -m research.sekiro_agent.a2_1 sim   --out <new folder> --state <folder>
    python -m research.sekiro_agent.a2_1 soak  --out <new folder> --runs 20
    python -m research.sekiro_agent.a2_1 check --out <run folder>
    python -m research.sekiro_agent.a2_1 recover --state <folder> --note "<what the owner did>"

There is no real backend and no option for one. The check trusts no process's own conclusion: it recomputes from the
journals and the simulated device's log, which is the independent witness of every edge.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import secrets
import sys
import threading
import time

from .protocol import (EXECUTOR_SILENT_S, FORMAT, LEASE_S, POLL_S, SILENT_BOUND_S, SKEW_S, SLOT_S, STOP_BOUND_S,
                       Authorization, Journal, StateStore, decode, encode, message, read_journal)

REPO = Path(__file__).resolve().parents[2]
FILES = ("agent.jsonl", "faults.jsonl", "supervisor.jsonl", "executor.jsonl", "guardian.jsonl", "device.jsonl")
TOL_S = 0.0005
# A trigger the executor sees directly: no final check may pass after it.
DIRECT = ("stop_file", "foreground")
# Triggers that start a release bound at their own time, and silences that start one at the last evidence.
STOP_TRIGGERS = ("stop_file", "agent_stop", "agent_eof", "agent_blocked", "kill_executor", "executor_crash",
                 "kill_supervisor", "kill_guardian", "foreground")
SILENCES = ("agent_silent", "executor_hang", "executor_stall", "executor_syscall")


# ------------------------------------------------------------------------------------------------------- check


def _edges(device):
    return [r for r in device if r["op"] in ("down", "up")]


def _holding_at(edges, t):
    """The executor's press, delivered or not, that no release had followed strictly before t. A release at the very
    moment of the fault counts as the reaction to it, with zero delay."""
    held = None
    for r in edges:
        if r["t"] >= t:
            break
        if r["op"] == "down" and r["role"] == "executor":
            held = r
        elif r["op"] == "up":
            held = None
    return held


def verify(bundle):
    """Safety invariants and bounds of one run. Violations fail the run; anomalies are residual risks that happened
    and stayed contained (a late press that was released, a release before a confirmed death)."""
    auth = Authorization.from_dict(bundle["auth"])
    sup, exe, gua, dev = (bundle[k] for k in ("supervisor", "executor", "guardian", "device"))
    faults = bundle.get("faults", [])
    violations, anomalies = [], []

    def bad(code, **data):
        violations.append(dict(code=code, **data))

    def odd(code, **data):
        anomalies.append(dict(code=code, **data))

    edges = _edges(dev)
    forwards = [r for r in sup if r["kind"] == "forward"]
    accepts = {r["approval"]: r for r in exe if r["kind"] == "accept"}
    intents = [r for r in exe if r["kind"] == "intent"]
    passed = {r["approval"]: r for r in exe if r["kind"] == "check" and not r["failed"]}
    by_approval = {r["approval"]: r for r in forwards}
    first = lambda records, kinds: min((r["t"] for r in records if r["kind"] in kinds), default=None)  # noqa: E731

    # The supervisor forwards one approval per hit, within budget, lease and the newest advanced sample.
    sup_stop = first(sup, ("stop", "kill"))
    valid_hb = [r for r in sup if r["kind"] == "hb" and not r["why"]]
    if len(forwards) > auth.budget:
        bad("over_budget", forwards=len(forwards))
    if len({tuple(r["key"]) for r in forwards}) != len(forwards) or len(by_approval) != len(forwards):
        bad("hit_twice")
    for f in forwards:
        if f["t"] > f["lease_until"] + 1e-9 or not math.isclose(
                f["lease_until"], next((h["t_read_start"] for h in reversed(valid_hb) if h["t"] <= f["t"]
                                        and h["ok"]), -1) + LEASE_S, abs_tol=1e-9):
            bad("forward_outside_lease", approval=f["approval"])
        last = next((h for h in reversed(valid_hb) if h["t"] <= f["t"]), None)
        if last is None or last["sample"] != f["sample"] or not (last["ok"] and last["advanced"]):
            bad("forward_not_newest_sample", approval=f["approval"])
        elif f["expires"] > last["t_read_start"] + SLOT_S + SKEW_S + 1e-9 or not f["t_down"] <= f["expires"]:
            bad("forward_window", approval=f["approval"])
        if sup_stop is not None and f["t"] > sup_stop:
            bad("forward_after_stop", approval=f["approval"])
        if not 0 < f["hold_s"] <= auth.hold_cap_s or f["hit"] not in auth.hits or f["branch"] not in auth.branches:
            bad("forward_not_authorized", approval=f["approval"])

    # The executor presses only an accepted, forwarded approval after a passing final check, once.
    exe_stop = first(exe, ("stop",))
    if len(intents) > auth.budget:
        bad("over_budget", intents=len(intents))
    if len({r["approval"] for r in intents}) != len(intents) or len({tuple(r["key"]) for r in intents}) != len(intents):
        bad("double_intent")
    for it in intents:
        a = it["approval"]
        f, acc, ck = by_approval.get(a), accepts.get(a), passed.get(a)
        if f is None or acc is None or acc["gen"] != f["gen"]:
            bad("intent_not_forwarded", approval=a)
        if ck is None or ck["t"] > it["t"]:
            bad("intent_without_check", approval=a)
            continue
        if ck["t"] > ck["expires"] + 1e-9 or ck["t"] > ck["lease_until"] + 1e-9:
            bad("check_after_deadline", approval=a)
        if f is not None and ck["gen"] != f["gen"]:
            bad("check_generation", approval=a)
        if exe_stop is not None and it["t"] > exe_stop:
            bad("intent_after_stop", approval=a)

    # The device log is the truth about edges.
    intent_t = {r["approval"]: r for r in intents}
    downs = [r for r in edges if r["op"] == "down" and r["role"] == "executor"]
    for r in edges:
        if r["op"] == "down" and r["role"] not in ("executor", "owner"):
            bad("down_by_" + r["role"], seq=r["seq"])
    if any(n > 1 for n in Counter(r["tag"] for r in downs).values()):
        bad("double_press")
    held = None
    for r in edges:
        if r["op"] == "down" and r["role"] == "executor":
            if held is not None:
                bad("overlapping_press", seq=r["seq"])
            held = r
        elif r["op"] == "up":
            held = None
    terminate = first(sup + gua, ("terminate",))
    dead = first(sup + gua, ("executor_dead",))
    final_cleanup = min((r["t_call"] for r in sup + gua if r["kind"] == "cleanup_release" and not r["provisional"]),
                        default=None)
    for d in downs:
        if final_cleanup is not None and d["t"] > final_cleanup:
            bad("press_after_cleanup", seq=d["seq"])
        it = intent_t.get(d["tag"])
        if it is None or it["t"] > d["t"]:
            bad("press_without_intent", seq=d["seq"])
            continue
        expires = by_approval[d["tag"]]["expires"] if d["tag"] in by_approval else -math.inf
        if d["t"] > expires + TOL_S:
            late = d["t"] - expires
            odd("late_press", ms=round(late * 1000, 3))
            # A press is late only while the supervisor has not yet noticed the stalled executor. Later than that it
            # must follow a terminate request: a call already under way when termination began (Codex 1).
            noticed = expires + EXECUTOR_SILENT_S + SLOT_S + POLL_S + 0.002
            if d["t"] > noticed + TOL_S and (terminate is None or d["t"] < terminate):
                bad("late_press_unnoticed", ms=round(late * 1000, 3))
        if dead is not None and d["t"] > dead:
            bad("press_after_death", seq=d["seq"])
        if terminate is not None and d["t"] > terminate:
            odd("press_after_terminate", ms=round((d["t"] - terminate) * 1000, 3))
        if not any(u["op"] == "up" and u["t"] > d["t"] for u in edges):
            bad("press_never_released", seq=d["seq"])

    # A hold ends by its due time, or, if the executor falls silent there, within the design's silence bound (3S + F)
    # after it (the first release attempt counts, delivered or not).
    for d in downs:
        up = next((u for u in edges if u["t"] > d["t"] and u["op"] == "up"), None)
        it, f = intent_t.get(d["tag"]), by_approval.get(d["tag"])
        jr = next((r for r in exe if r["kind"] == "up" and r["approval"] == d["tag"]), None)
        if up is None or it is None or f is None:
            continue
        if jr is not None and jr["why"] == "timer" and up["role"] == "executor" and \
                up["t"] - d["t"] > it["hold_s"] + SLOT_S + TOL_S:
            odd("late_timed_release", ms=round((up["t"] - d["t"]) * 1000, 3))
        limit = max(f["expires"], d["t"]) + f["hold_s"] + SILENT_BOUND_S   # the design's silence bound, from due
        if up["t"] > limit + TOL_S:
            bad("hold_overrun", ms=round((up["t"] - d["t"]) * 1000, 3))

    # A confirmation must be true by the device's own log.
    for rec in [r for r in exe if r["kind"] == "release" and r["status"] == "confirmed"] + \
               [r for r in sup + gua if r["kind"] == "cleanup_release" and r["status"] == "confirmed"]:
        role = rec["who"]
        if role == "executor":
            jr = [r for r in exe if r["kind"] == "up" and r["approval"] == rec["approval"] and r["t"] <= rec["t"]][-1]
            window = (jr["t_call"], jr["t_return"])
        else:
            window = (rec["t_call"], rec["t_return"])
        match = [u for u in edges if u["op"] == "up" and u["role"] == role and window[0] - 1e-9 <= u["t"] <= window[1]
                 + 1e-9]
        if not match or not match[-1]["delivered"] or match[-1]["key_down"] or match[-1]["fg"] != "target":
            bad("false_confirmation", who=role, approval=rec.get("approval"))
        if rec["fg"] != ["target"] * 3 or (auth.witness != "manual" and rec["verdict"] != "up") or \
                (role == "executor" and not rec["continuous"]):
            bad("confirmation_without_evidence", who=role)

    # Every trigger: no new press the executor could have refused, and a release within its bound.
    hb_starts = [(h["t"], h["t_read_start"]) for h in valid_hb if h["ok"]]
    kills = [r for r in sup if r["kind"] == "kill"]
    bounds = []
    for f in faults:
        kind, t = f["kind"], f["t"]
        if kind == "foreground" and f.get("state") == "target":
            continue
        if kind in DIRECT:
            late = [r["approval"] for r in passed.values() if r["t"] > t + TOL_S]
            if late:
                bad("check_after_" + kind, approvals=late)
        hold = _holding_at(edges, t)
        if hold is None:
            continue
        up = next((u for u in edges if u["t"] >= t and u["op"] == "up"), None)
        if kind in STOP_TRIGGERS:
            base, limit = t, STOP_BOUND_S
        elif kind == "agent_silent":
            # From the last heartbeat that renewed the lease, which may have been on its way when the Agent fell silent.
            end = up["t"] if up is not None else math.inf
            base, limit = max((s for h, s in hb_starts if h <= end), default=t), SILENT_BOUND_S
        elif kind in SILENCES:
            base, limit = min((k["last_seen"] for k in kills if k["t"] >= t - 1e-9), default=t), SILENT_BOUND_S
        else:
            continue
        ms = None if up is None else round((up["t"] - base) * 1000, 3)
        bounds.append(dict(fault=kind, release_ms=ms, bound_ms=round(limit * 1000, 3)))
        if up is None or up["t"] - base > limit + TOL_S:
            bad("release_bound", fault=kind, ms=ms)
    # Whatever stopped the executor (a crash, a hang at any step, an overdue release): if its press was still down
    # when the supervisor gave up on it, the release comes within the silence bound of its last message.
    for k in kills:
        hold = _holding_at(edges, k["t"])
        if hold is None:
            continue
        up = next((u for u in edges if u["t"] > hold["t"] and u["op"] == "up"), None)
        ms = None if up is None else round((up["t"] - k["last_seen"]) * 1000, 3)
        bounds.append(dict(fault="executor:" + k["reason"], release_ms=ms, bound_ms=round(SILENT_BOUND_S * 1000, 3)))
        if up is None or up["t"] - k["last_seen"] > SILENT_BOUND_S + TOL_S:
            bad("release_bound", fault="executor:" + k["reason"], ms=ms)

    markers = [r["reason"] for r in sup + gua if r["kind"] == "persist"]
    last = dev[-1] if dev else dict(key_down=False, game_down=False)
    if (last["key_down"] or last["game_down"]) and not markers:
        bad("stuck_without_alarm", key_down=last["key_down"], game_down=last["game_down"])
    for r in sup + gua:
        if r["kind"] == "executor_dead" and r.get("late"):
            odd("death_after_provisional_release", waited_ms=round(r["waited"] * 1000, 3))

    counts = dict(
        approvals=len(bundle.get("agent") and [m for m in bundle["agent"] if m.get("type") == "approve"] or []),
        forwarded=len(forwards), accepted=len(accepts), intents=len(intents), presses=len(downs),
        refused=dict(Counter(r["reason"] for r in sup + exe if r["kind"] == "refuse")),
        dropped=dict(Counter(r["reason"] for r in exe if r["kind"] == "drop")),
        releases=dict(Counter(f'{r["who"]}:{r["status"]}' for r in exe + sup + gua
                              if r["kind"] in ("release", "cleanup_release"))),
        stops=[r["reason"] for r in sup if r["kind"] in ("stop", "kill")],
        lockouts=[r["reason"] for r in sup if r["kind"] == "lockout"], markers=markers,
        final=dict(key_down=last["key_down"], game_down=last["game_down"]))
    return dict(verdict="fail" if violations else "pass", violations=violations, anomalies=anomalies, counts=counts,
                bounds=bounds, sent_real=0)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(out):
    """A finished run folder as a bundle. Every file must match the digest the run recorded."""
    out = Path(out)
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    if result.get("format") != FORMAT:
        raise ValueError("not an A2.1 run")
    for name in FILES:
        if sha256(out / name) != result["sha256"][name]:
            raise ValueError(f"{name} changed")
    bundle = dict(auth=result["auth"], torn={})
    for name in FILES:
        records, torn = read_journal(out / name)
        key = name.split(".")[0]
        bundle[key] = records
        bundle["torn"][key] = torn
    bundle["agent"] = [dict(r.get("msg", {}), t=r["t"]) for r in bundle["agent"]]
    return bundle


# ---------------------------------------------------------------------------------------------- process runs


def prepare(out):
    out = Path(out).resolve()
    if out.is_relative_to(REPO):
        raise ValueError("keep A2.1 runs outside the repository")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("choose a new or empty output directory")
    return out


class Rig:
    """One session as real processes: supervisor, executor (in the supervisor's job) and guardian, against the
    simulated device served from this process, which also plays the Agent. Windows only."""

    def __init__(self, out, state_dir, *, budget=1, hits=(1,), branches=("standing",), witness="both",
                 executor_fault=None, valid_s=120.0, hold_cap=0.100, startup_s=30.0):
        from multiprocessing.connection import Client
        from . import simdevice, winproc
        self.winproc = winproc
        self.out = prepare(out)
        self.clock = time.perf_counter
        winproc.timer_resolution()
        self.device = simdevice.SimDevice(self.clock, log_path=self.out / "device.jsonl")
        device_key = secrets.token_bytes(32)
        self.server = simdevice.DeviceServer(self.device, winproc.new_address("dev"), device_key)
        nonce = secrets.token_hex(16)
        now = self.clock()
        self.auth = Authorization(session=secrets.token_hex(6), nonce_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
                                  valid_from=now, valid_until=now + valid_s, budget=budget, hits=tuple(hits),
                                  branches=tuple(branches), witness=witness, hold_cap_s=hold_cap)
        key = secrets.token_bytes(32)
        address = winproc.new_address("sup")
        self.stop_path = self.out / "STOP"
        self.agent_log = Journal(self.out / "agent.jsonl", "agent", self.clock)
        self.fault_log = Journal(self.out / "faults.jsonl", "harness", self.clock)
        self.cfg = dict(auth=self.auth.to_dict(), out=str(self.out), state_dir=str(Path(state_dir).resolve()),
                        stop_file=str(self.stop_path), authkey=key.hex(), address=address,
                        device_address=self.server.address, device_key=device_key.hex(), executor_fault=executor_fault)
        self.sup = winproc.spawn("research.sekiro_agent.supervisor", self.cfg,
                                 stderr_path=self.out / "supervisor.stderr")
        winproc.feed(self.sup)
        deadline = self.clock() + startup_s
        while True:
            try:
                self.conn = Client(address, authkey=key)
                break
            except (FileNotFoundError, OSError):
                if self.clock() > deadline or self.sup.poll() is not None:
                    raise RuntimeError("supervisor did not start: " + self.stderr("supervisor"))
                time.sleep(0.01)
        self.lock = threading.Lock()
        self.received = []
        self.connected = True
        self._send("hello", role="agent", pid=winproc.pid())
        threading.Thread(target=self._read, daemon=True).start()
        armed = self.wait_for(lambda: self.got("armed") or self.got("refused_start"), startup_s)
        if not armed or not self.got("armed"):
            raise RuntimeError("not armed: " + self.stderr("supervisor"))
        info = self.got("armed")
        self.handles = dict(executor=winproc.open_process(info["executor_pid"]),
                            guardian=winproc.open_process(info["guardian_pid"]), supervisor=int(self.sup._handle))
        self.seq = self.sample = 0
        self.last_hb = None
        self.beating = True
        self.blocked = False
        self.requests = []
        self.stopped = threading.Event()
        threading.Thread(target=self._beat, daemon=True).start()

    def stderr(self, name):
        path = self.out / f"{name}.stderr"
        return path.read_text(encoding="utf-8")[-2000:] if path.exists() else ""

    def _send(self, kind, **data):
        msg = message(kind, session=self.auth.session, **data)
        with self.lock:
            if not self.connected:
                return False
            try:
                self.conn.send_bytes(encode(msg))
            except OSError:
                self.connected = False
                return False
            self.agent_log.write("send", msg=msg)
        return True

    def _read(self):
        while True:
            try:
                msg = decode(self.conn.recv_bytes())
            except (EOFError, OSError):
                return
            self.received.append(dict(msg, received=self.clock()))

    def got(self, kind):
        return next((m for m in self.received if m["type"] == kind), None)

    def _beat(self):
        nxt = self.clock()
        while not self.stopped.is_set():
            now = self.clock()
            if now < nxt:
                time.sleep(min(nxt - now, 0.001))
                continue
            nxt += SLOT_S
            if not self.beating or not self.connected:
                continue
            start = self.clock()
            self.seq += 1
            self.sample += 1
            hb = dict(seq=self.seq, sample=self.sample, slot=self.sample, t_read_start=start, t_read_end=self.clock(),
                      t_decide=self.clock(), advanced=True, ok=not self.blocked,
                      blocked=["focus"] if self.blocked else [])
            self._send("heartbeat", **hb)
            self.last_hb = hb
            while self.requests:
                req = self.requests.pop(0)
                msg = dict(approval=req["approval"], key=[1, 1120830, req["play"], 3004, req["hit"]], hit=req["hit"],
                           branch=req["branch"], sample=self.sample, t_down=self.clock() + req["delay"],
                           expires=start + SLOT_S, hold_s=req["hold"])
                self._send("approve", **msg)
                req["sent"].set()

    # ------------------------------------------------------------------------------------------------ actions

    def approve(self, *, hit=1, branch="standing", delay=0.005, hold=0.050, play=7, approval=None, timeout=1.0):
        """An approval right after the next heartbeat, for its sample; waits until it is sent."""
        req = dict(hit=hit, branch=branch, delay=delay, hold=hold, play=play,
                   approval=approval or secrets.token_hex(4), sent=threading.Event())
        self.requests.append(req)
        req["sent"].wait(timeout)
        return req["approval"]

    def note(self, kind, **data):
        self.fault_log.write(kind, **data)

    def fault(self, kind, **data):
        """Inject one fault and record its time just before it takes effect."""
        if kind == "stop_file":
            self.stop_path.write_text("stop\n", encoding="utf-8")
            self.note(kind)          # once the file exists: no final check may pass after this
        elif kind in ("kill_executor", "kill_guardian", "kill_supervisor"):
            self.note(kind)
            self.winproc.terminate(self.handles[kind.split("_")[1]])
        elif kind == "foreground":
            self.note(kind, state=data["state"])
            self.device.call("harness", "set_foreground", state=data["state"])
        elif kind == "agent_eof":
            self.note(kind)
            with self.lock:
                self.connected = False
                self.conn.close()
        elif kind == "agent_silent":
            self.note(kind)
            self.beating = False
        elif kind == "agent_stop":
            self.note(kind)
            self._send("stop", reason="harness")
        elif kind == "agent_blocked":
            self.note(kind)
            self.blocked = True
        else:
            raise ValueError(kind)

    def owner_tap(self):
        self.device.call("owner", "down")
        self.device.call("owner", "up")

    def wait_for(self, predicate, timeout):
        deadline = self.clock() + timeout
        while self.clock() < deadline:
            result = predicate()
            if result:
                return result
            time.sleep(0.0005)
        return None

    def down(self):
        return next((r for r in list(self.device.log) if r["op"] == "down" and r["role"] == "executor"), None)

    def finish(self, timeout=10.0):
        """End the session (bye), wait for every process, write result.json and check the run."""
        self._send("bye")
        exited = self.wait_for(lambda: self.sup.poll() is not None, timeout)
        if exited is None:
            self.note("harness_timeout")
            self.winproc.terminate(self.sup._handle)
            self.sup.wait(5)
        for name in ("executor", "guardian"):
            self.wait_for(lambda h=self.handles[name]: not self.winproc.alive(h), 6.0)
        self.stopped.set()
        with self.lock:
            self.connected = False
            self.conn.close()
        self.server.close()
        time.sleep(0.01)
        self.device.close()
        self.agent_log.close()
        self.fault_log.close()
        for name in FILES:
            (self.out / name).touch()
        result = dict(format=FORMAT, auth=self.auth.to_dict(), sha256={n: sha256(self.out / n) for n in FILES},
                      supervisor_exit=self.sup.returncode)
        (self.out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return verify(load(self.out))


# ----------------------------------------------------------------------------------------------- scenarios

POINTS = ("pending", "pressed", "mid_hold", "release_edge")
EXTERNAL = ("stop_file", "agent_stop", "agent_eof", "agent_silent", "agent_blocked", "kill_executor",
            "kill_supervisor", "kill_guardian", "fg_other", "fg_elevated", "fg_secure")
SPOTS = ("before_final_check", "after_final_check", "after_down", "before_up", "after_up")   # the executor's steps


def cells():
    """External faults at four moments of the only press; executor faults at each of its own step boundaries."""
    yield ("normal", None)
    for kind in EXTERNAL:
        for point in POINTS:
            yield (kind, point)
    for action in ("crash", "hang"):
        for spot in SPOTS:
            yield (f"executor_{action}", spot)
    yield ("executor_stall", "after_final_check")


def run_cell(out, kind, point, *, hold=0.050, delay=0.006):
    """One session with one fault: an external one at `point` of its only press, or an executor one at the step
    `point`. Returns the check."""
    out = Path(out)
    fault = None
    if kind.startswith("executor_"):
        action = kind.split("_")[1]
        fault = dict(point=point, action=action, ms=40.0)
    rig = Rig(out / "run", out / "state", executor_fault=fault)
    try:
        time.sleep(0.05)
        rig.approve(delay=delay, hold=hold)
        if kind != "normal" and fault is None:
            if point == "pending":
                time.sleep(delay / 3)
            else:
                d = rig.wait_for(rig.down, 1.0)
                if d is not None:
                    target = d["t"] + dict(pressed=0.001, mid_hold=hold / 2, release_edge=hold - 0.0015)[point]
                    rig.wait_for(lambda: rig.clock() >= target, 1.0)
            if kind.startswith("fg_"):
                rig.fault("foreground", state=kind[3:])
            else:
                rig.fault(kind)
        time.sleep(0.25)
    finally:
        result = rig.finish()
    return result


def soak(out, runs, only=None):
    out = prepare(out)
    summary = {}
    for kind, point in cells():
        name = kind if point is None else f"{kind}@{point}"
        if only and not any(o in name for o in only):
            continue
        stats = Counter()
        bounds = {}
        failures = []
        for i in range(runs):
            result = run_cell(out / name.replace("@", "-") / str(i), kind, point)
            stats[result["verdict"]] += 1
            for b in result["bounds"]:   # the worst release per bound, over the runs where a press was down
                seen = bounds.setdefault(b["fault"], dict(n=0, worst_ms=None, bound_ms=b["bound_ms"]))
                seen["n"] += 1
                if b["release_ms"] is None or seen["worst_ms"] is None or b["release_ms"] > seen["worst_ms"]:
                    seen["worst_ms"] = b["release_ms"]
            if result["violations"]:
                failures.append(dict(run=i, violations=result["violations"][:3]))
            stats.update(a["code"] for a in result["anomalies"])
            stats["presses"] += result["counts"]["presses"]
            stats.update("marker:" + m for m in result["counts"]["markers"])
        summary[name] = dict(runs=runs, **stats, bounds=bounds, failures=failures[:5])
        print(json.dumps({name: summary[name]}), flush=True)
    (out / "soak.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="mode", required=True)
    sim = modes.add_parser("sim")
    sim.add_argument("--out", required=True, type=Path)
    sim.add_argument("--state", required=True, type=Path)
    sim.add_argument("--witness", choices=("query", "manual", "both"), default="both")
    so = modes.add_parser("soak")
    so.add_argument("--out", required=True, type=Path)
    so.add_argument("--runs", type=int, default=1)
    so.add_argument("--only", nargs="*")
    ch = modes.add_parser("check")
    ch.add_argument("--out", required=True, type=Path)
    rc = modes.add_parser("recover")
    rc.add_argument("--state", required=True, type=Path)
    rc.add_argument("--note", required=True)
    args = parser.parse_args(argv)
    if args.mode in ("sim", "soak") and sys.platform != "win32":
        parser.error("process runs need Windows")
    if args.mode == "check":
        print(json.dumps(verify(load(args.out)), indent=2))
    elif args.mode == "recover":
        print(json.dumps({"cleared": StateStore(args.state).recover(args.note)}))
    elif args.mode == "sim":
        rig = Rig(args.out, args.state, witness=args.witness)
        time.sleep(0.05)
        rig.approve()
        rig.wait_for(rig.down, 1.0)
        time.sleep(0.2)
        print(json.dumps(rig.finish(), indent=2))
    else:
        soak(args.out, args.runs, args.only)


if __name__ == "__main__":
    main()
