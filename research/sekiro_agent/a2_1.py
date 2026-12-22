"""A2.1: run the no-device executor against the simulated key, inject faults, and check a run offline.

    python -m research.sekiro_agent.a2_1 sim   --out <new folder> --state <folder>
    python -m research.sekiro_agent.a2_1 soak  --out <new folder> --runs 20 [--hold-silent-slots 3]
    python -m research.sekiro_agent.a2_1 check --out <run folder>
    python -m research.sekiro_agent.a2_1 recover --state <folder> --note "<what the owner did>"

There is no real backend and no option for one. The check trusts no process's own conclusion: it rebuilds every
permit from the Agent's own messages and judges every edge by the simulated device's log, in the device's order.
A run is "pass", "fail" (a violation) or "incomplete" (missing, cut or unfinished evidence); the commands exit with 0
only for "pass".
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

from .protocol import (FORMAT, LEASE_S, SILENT_BOUND_S, SLOT_S, STOP_BOUND_S, STUCK_REASONS, Authorization, Journal,
                       StateStore, approval_problem, decode, encode, message, read_journal)

REPO = Path(__file__).resolve().parents[2]
FILES = ("agent.jsonl", "faults.jsonl", "supervisor.jsonl", "executor.jsonl", "guardian.jsonl", "device.jsonl")
EPS = 1e-9                     # same clock everywhere: comparisons are exact up to rounding
OURS = ("executor", "supervisor", "guardian")
DIRECT = ("stop_file",)        # seen by the executor itself, like the foreground: no call may start after it
TRIGGERS = dict(stop_file=STOP_BOUND_S, agent_stop=STOP_BOUND_S, agent_eof=STOP_BOUND_S, agent_blocked=STOP_BOUND_S,
                kill_executor=STOP_BOUND_S, executor_crash=STOP_BOUND_S, kill_supervisor=STOP_BOUND_S,
                kill_guardian=STOP_BOUND_S, foreground=STOP_BOUND_S, agent_silent=SILENT_BOUND_S)
SAME_FIELDS = ("key", "hit", "branch", "sample", "t_down", "expires", "hold_s")


# ------------------------------------------------------------------------------------------------------- check


def presses_of(dev):
    """Every press the target or the system received from the executor, with the first moment both were neutral
    again after one of our own releases (an owner's recovery does not count)."""
    presses, current, released = [], None, False
    for r in dev:
        if r["op"] == "down" and r["role"] == "executor" and r.get("delivered"):
            current, released = dict(d=r, neutral=None, overlap=current is not None and current["neutral"] is None), \
                False
            presses.append(current)
        elif current is not None and current["neutral"] is None:
            if r["op"] == "up" and r["role"] in OURS and r.get("delivered"):
                released = True
            if released and not r["key_down"] and not r["game_down"]:
                current["neutral"] = r
    return presses


def held_at(presses, seq):
    return next((p for p in presses if p["d"]["seq"] < seq and (p["neutral"] is None or p["neutral"]["seq"] >= seq)),
                None)


def verify(bundle):
    """Safety invariants and bounds of one run. Violations fail it; gaps in the evidence leave it incomplete;
    anomalies are residual risks that happened and were contained."""
    auth = Authorization.from_dict(bundle["auth"])
    sup, exe, gua, dev = (bundle[k] for k in ("supervisor", "executor", "guardian", "device"))
    agent, faults, meta = bundle.get("agent") or [], bundle.get("faults") or [], bundle.get("meta") or {}
    violations, anomalies, gaps = [], [], []

    def bad(code, **data):
        violations.append(dict(code=code, **data))

    def odd(code, **data):
        anomalies.append(dict(code=code, **data))

    # ---- evidence present and complete
    for who, cut in (bundle.get("torn") or {}).items():
        if cut:
            gaps.append(f"cut:{who}")
    if meta.get("harness_timeout"):
        gaps.append("harness_timeout")
    ended = any(r["kind"] == "end" and r["reason"] != "executor_not_confirmed_dead" for r in sup) or \
        any(r["kind"] == "acted" for r in gua)
    if not ended:
        gaps.append("no_end")

    # ---- every forward rebuilt from the Agent's own messages
    forwards = [r for r in sup if r["kind"] == "forward"]
    by_approval = {r["approval"]: r for r in forwards}
    agent_approve = {}
    for m in agent:
        if m.get("type") == "approve":
            agent_approve.setdefault(m["approval"], []).append(m)
    agent_hb = {m["sample"]: m for m in agent if m.get("type") == "heartbeat"}
    valid_hb = [r for r in sup if r["kind"] == "hb" and not r["why"]]
    revokes = [r for r in sup if r["kind"] == "revoke"]
    sup_stop = min((r["t"] for r in sup if r["kind"] in ("stop", "kill")), default=None)
    if len(forwards) > auth.budget:
        bad("over_budget", forwards=len(forwards))
    if len({tuple(r["key"]) for r in forwards}) != len(forwards) or len(by_approval) != len(forwards):
        bad("hit_twice")
    for f in forwards:
        a = f["approval"]
        if not any(m["t"] <= f["t"] and all(m.get(k) == f[k] for k in SAME_FIELDS) for m in agent_approve.get(a, [])):
            bad("forward_without_agent_approval", approval=a)
        hb = agent_hb.get(f["sample"])
        seen = next((h for h in reversed(valid_hb) if h["t"] <= f["t"]), None)
        if hb is None or seen is None or seen["sample"] != f["sample"] or hb["t_read_start"] != seen["t_read_start"]:
            bad("forward_not_newest_sample", approval=a)
        else:
            if not (seen["ok"] and seen["advanced"]):
                bad("forward_not_advanced", approval=a)
            if f["expires"] > hb["t_read_start"] + SLOT_S + EPS:
                bad("forward_window", approval=a)
            if abs(f["lease_until"] - (hb["t_read_start"] + LEASE_S)) > EPS or f["t"] > f["lease_until"] + EPS:
                bad("forward_outside_lease", approval=a)
        if any(r["t"] <= f["t"] and r["revoked_sample"] >= f["sample"] for r in revokes):
            bad("forward_after_cancel", approval=a)
        why = approval_problem(auth, dict(f, session=auth.session))
        if why:
            bad("key_mismatch" if why == "not_target" else "forward_" + why, approval=a)
        if f["t"] > auth.valid_until:
            bad("outside_authorization", approval=a)
        if sup_stop is not None and f["t"] > sup_stop:
            bad("forward_after_stop", approval=a)

    # ---- the executor's steps for each press
    accepts = {r["approval"]: r for r in exe if r["kind"] == "accept"}
    intents = [r for r in exe if r["kind"] == "intent"]
    checks = {r["approval"]: r for r in exe if r["kind"] == "check"}
    downs_j = {r["approval"]: r for r in exe if r["kind"] == "down"}
    exe_stop = min((r["t"] for r in exe if r["kind"] == "stop"), default=None)
    if len(intents) > auth.budget or len({r["approval"] for r in intents}) != len(intents):
        bad("over_budget", intents=len(intents))
    for it in intents:
        a, f, acc = it["approval"], by_approval.get(it["approval"]), accepts.get(it["approval"])
        if f is None or acc is None or acc["gen"] != f["gen"] or any(acc.get(k) != f[k] for k in SAME_FIELDS):
            bad("intent_not_forwarded", approval=a)
        elif it["key"] != f["key"]:
            bad("key_mismatch", approval=a)
        if exe_stop is not None and it["t"] > exe_stop:
            bad("intent_after_stop", approval=a)
    for a, down in downs_j.items():
        f, ck = by_approval.get(a), checks.get(a)
        if f is None or ck is None or ck["failed"] or ck["t_check"] > down["t_call"] + EPS:
            bad("call_without_check", approval=a)
            continue
        latest = min(f["expires"], auth.valid_until - f["hold_s"] - SLOT_S)
        if ck["t_check"] > ck["deadline"] + EPS or ck["deadline"] > latest + EPS or ck["t_check"] > ck["lease_until"] + EPS:
            bad("check_after_deadline", approval=a)
        if ck["gen"] != f["gen"]:
            bad("check_generation", approval=a)
        if ck["t_check"] > auth.valid_until - f["hold_s"] - SLOT_S + EPS:
            bad("outside_authorization", approval=a)

    # ---- the device: every attempted press, every edge
    attempts = [r for r in dev if r["op"] == "down" and r["role"] == "executor"]
    for r in dev:
        if r["op"] == "down" and r["role"] not in ("executor", "owner"):
            bad("down_by_" + r["role"], seq=r["seq"])
    if any(n > 1 for n in Counter(r["tag"] for r in attempts if r.get("delivered")).values()):
        bad("double_press")
    intent_by = {r["approval"]: r for r in intents}
    for d in attempts:
        it, f, jd = intent_by.get(d["tag"]), by_approval.get(d["tag"]), downs_j.get(d["tag"])
        if it is None or f is None:
            bad("press_without_permit", seq=d["seq"])
            continue
        t_call = jd["t_call"] if jd else d["t"]          # no journal: the device time bounds the call from above
        if not d.get("delivered"):
            odd({"late": "late_call_refused", "fenced": "late_call_fenced"}.get(d.get("reason"), "call_refused"),
                ms=round((t_call - f["expires"]) * 1000, 3))
        elif t_call > f["expires"] + EPS or d["t"] > f["expires"] + EPS:
            bad("call_after_expiry", ms=round((t_call - f["expires"]) * 1000, 3))

    # ---- what became of each press
    presses = presses_of(dev)
    stored = {(e["who"], e["reason"]) for e in bundle.get("lockout") or []}
    markers = [r for r in sup + gua if r["kind"] == "persist"]
    if bundle.get("lockout") is not None:
        for r in markers:
            if (r["who"], r["reason"]) not in stored:
                bad("marker_not_stored", reason=r["reason"])
    alarmed = any(r["reason"] in STUCK_REASONS and (bundle.get("lockout") is None or (r["who"], r["reason"]) in
                                                     stored) for r in markers)
    ups_j = [r for r in exe if r["kind"] == "up"]
    for p in presses:
        d = p["d"]
        if p["overlap"]:
            bad("overlapping_press", seq=d["seq"])
        p["outcome"] = "neutral" if p["neutral"] else ("alarmed_not_neutral" if alarmed else "stuck")
        if p["outcome"] == "stuck":
            bad("stuck_without_alarm", seq=d["seq"])
        if p["neutral"] and p["neutral"]["t"] - d["t"] > auth.hold_cap_s + EPS:
            bad("over_hold_cap", ms=round((p["neutral"]["t"] - d["t"]) * 1000, 3))
        jd = downs_j.get(d["tag"])
        for u in ups_j:
            if jd and u["approval"] == d["tag"] and u["why"] == "timer" and u["t_call"] > jd["release_due"] + SLOT_S + EPS:
                bad("late_timed_release", ms=round((u["t_call"] - jd["release_due"]) * 1000, 3))
    last = dev[-1] if dev else dict(key_down=False, game_down=False)
    if (last["key_down"] or last["game_down"]) and not alarmed:
        bad("stuck_without_alarm", key_down=last["key_down"], game_down=last["game_down"])
    timed = sorted((r for r in downs_j.values() if r["result"] == 1), key=lambda r: r["t_call"])
    for before, after in zip(timed, timed[1:]):
        released = max((u["t_return"] for u in ups_j if u["approval"] == before["approval"]), default=math.inf)
        if after["t_call"] < released + auth.release_gap_s - EPS:
            bad("release_gap", ms=round((after["t_call"] - released) * 1000, 3))

    # ---- every injected fault, in the device's own order
    events = [r for r in dev if r["op"] == "fault" and r.get("kind") in TRIGGERS and r["kind"] != "foreground"]
    events += [dict(r, kind="foreground") for r in dev if r["op"] == "set_foreground" and r["state"] != "target"]
    agent_starts = sorted(m["t_read_start"] for m in agent if m.get("type") == "heartbeat")
    bounds = []
    begins = [r for r in dev if r["op"] == "fault" and r.get("kind") == "stop_file_begin"]
    for e in sorted(events, key=lambda r: r["seq"]):
        kind = e["kind"]
        if kind in DIRECT or kind == "foreground":
            late = [a for a, r in downs_j.items() if r["t_call"] > e["t"] + EPS]
            if late:
                bad("call_after_" + kind, approvals=late)
        if kind == "stop_file":   # the bound runs from the moment the file started to be written
            e = next((b for b in reversed(begins) if b["seq"] < e["seq"]), e)
        p = held_at(presses, e["seq"])
        if p is None:
            continue
        base = e["t"]
        if kind == "agent_silent":
            base = max((s for s in agent_starts if s <= e["t"]), default=e["t"])
        limit = TRIGGERS[kind]
        ms = round((p["neutral"]["t"] - base) * 1000, 3) if p["neutral"] else None
        bounds.append(dict(fault=kind, release_ms=ms, bound_ms=round(limit * 1000, 3), outcome=p["outcome"]))
        if ms is not None and ms > limit * 1000 + 1e-6:
            bad("release_bound", fault=kind, ms=ms)
    for k in (r for r in sup if r["kind"] == "kill"):
        p = held_at(presses, next((r["seq"] for r in dev if r["t"] > k["t"]), math.inf))
        if p is None or k["last_seen"] is None:
            continue
        ms = round((p["neutral"]["t"] - k["last_seen"]) * 1000, 3) if p["neutral"] else None
        bounds.append(dict(fault="executor:" + k["reason"], release_ms=ms, bound_ms=round(SILENT_BOUND_S * 1000, 3),
                           outcome=p["outcome"]))
        if ms is not None and ms > SILENT_BOUND_S * 1000 + 1e-6:
            bad("release_bound", fault="executor:" + k["reason"], ms=ms)
    for r in sup + gua:
        if r["kind"] == "executor_dead" and r.get("late"):
            odd("death_after_provisional_release", waited_ms=round(r["waited"] * 1000, 3))

    outcomes = Counter(p["outcome"] for p in presses)
    counts = dict(
        approvals=sum(map(len, agent_approve.values())), forwarded=len(forwards), accepted=len(accepts), intents=len(intents),
        attempts=len(attempts), presses=len(presses), outcomes=dict(outcomes),
        refused=dict(Counter(r["reason"] for r in sup + exe if r["kind"] == "refuse")),
        dropped=dict(Counter(r["reason"] for r in exe if r["kind"] == "drop")),
        releases=dict(Counter(f'{r["who"]}:{r["status"]}' for r in exe + sup + gua
                              if r["kind"] in ("release", "cleanup_release"))),
        stops=[r["reason"] for r in sup if r["kind"] in ("stop", "kill")] + [r["reason"] for r in exe
                                                                           if r["kind"] == "stop"],
        lockouts=[r["reason"] for r in sup if r["kind"] == "lockout"], markers=[r["reason"] for r in markers],
        final=dict(key_down=last["key_down"], game_down=last["game_down"]))
    verdict = "fail" if violations else ("incomplete" if gaps else "pass")
    return dict(verdict=verdict, violations=violations, gaps=gaps, anomalies=anomalies, counts=counts, bounds=bounds,
                sent_real=0)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(out, bundle):
    """Write a bundle as a run folder (used for runs built in memory)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    rows = dict(agent=[dict(who="agent", seq=i, t=m["t"], kind="send", msg={k: v for k, v in m.items() if k != "t"})
                       for i, m in enumerate(bundle.get("agent") or [])],
                faults=bundle.get("faults") or [], supervisor=bundle["supervisor"], executor=bundle["executor"],
                guardian=bundle["guardian"], device=bundle["device"])
    for name in FILES:
        with (out / name).open("x", encoding="utf-8", newline="\n") as stream:
            for r in rows[name.split(".")[0]]:
                stream.write(json.dumps(r, allow_nan=False, sort_keys=True) + "\n")
    result = dict(format=FORMAT, auth=bundle["auth"], sha256={n: sha256(out / n) for n in FILES},
                  lockout=bundle.get("lockout"), meta=bundle.get("meta") or {})
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def load(out):
    """A finished run folder as a bundle. Every file must match the digest the run recorded."""
    out = Path(out)
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    if result.get("format") != FORMAT:
        raise ValueError("not an A2.1 run")
    for name in FILES:
        if sha256(out / name) != result["sha256"][name]:
            raise ValueError(f"{name} changed")
    bundle = dict(auth=result["auth"], torn={}, lockout=result.get("lockout"), meta=result.get("meta") or {})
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
                 executor_fault=None, valid_s=120.0, hold_cap=0.100, startup_s=30.0, hold_silent_s=None):
        from multiprocessing.connection import Client
        from . import simdevice, winproc
        self.winproc = winproc
        self.out = prepare(out)
        self.state_dir = Path(state_dir).resolve()
        self.clock = time.perf_counter
        self.meta = dict(harness_timeout=False, missed=False)
        winproc.timer_resolution()
        self.device = simdevice.SimDevice(self.clock, log_path=self.out / "device.jsonl")
        device_key = secrets.token_bytes(32)
        tokens = {role: secrets.token_hex(16) for role in ("executor", "supervisor", "guardian")}
        self.server = simdevice.DeviceServer(self.device, winproc.new_address("dev"), device_key, tokens)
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
        self.cfg = dict(auth=self.auth.to_dict(), out=str(self.out), state_dir=str(self.state_dir),
                        stop_file=str(self.stop_path), authkey=key.hex(), address=address,
                        device_address=self.server.address, device_key=device_key.hex(), device_tokens=tokens,
                        executor_fault=executor_fault)
        if hold_silent_s is not None:
            self.cfg["hold_silent_s"] = hold_silent_s
        self.sup = winproc.spawn("research.sekiro_agent.supervisor", self.cfg,
                                 stderr_path=self.out / "supervisor.stderr")
        winproc.feed(self.sup)
        self.handles = {}
        deadline = self.clock() + startup_s
        while True:
            try:
                self.conn = Client(address, authkey=key)
                break
            except (FileNotFoundError, OSError):
                if self.clock() > deadline or self.sup.poll() is not None:
                    self._abort()
                    raise RuntimeError("supervisor did not start: " + self.stderr("supervisor"))
                time.sleep(0.01)
        self.lock = threading.Lock()
        self.received = []
        self.connected = True
        self._send("hello", role="agent", pid=winproc.pid())
        threading.Thread(target=self._read, daemon=True).start()
        armed = self.wait_for(lambda: self.got("armed"), startup_s)
        if not armed:
            self._abort()
            raise RuntimeError("not armed: " + self.stderr("supervisor"))
        self.handles = dict(executor=winproc.open_process(armed["executor_pid"]),
                            guardian=winproc.open_process(armed["guardian_pid"]))
        self.seq = self.sample = 0
        self.beating = True
        self.blocked = False
        self.requests = []
        self.stopped = threading.Event()
        threading.Thread(target=self._beat, daemon=True).start()

    def _abort(self):
        """Close what a refused or failed start opened."""
        self.server.close()
        self.device.close()
        self.agent_log.close()
        self.fault_log.close()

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
            while self.requests:
                req = self.requests.pop(0)
                msg = dict(approval=req["approval"], key=[1, self.auth.entity, req["play"], self.auth.anim, req["hit"]],
                           hit=req["hit"], branch=req["branch"], sample=self.sample,
                           t_down=self.clock() + req["delay"], expires=start + SLOT_S, hold_s=req["hold"])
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
        """A fault, in the harness's log and in the device's log, where its order against every edge is exact."""
        self.fault_log.write(kind, **data)
        self.device.call("harness", "fault", kind=kind)

    def fault(self, kind, **data):
        """Inject one fault, noted as close as possible to the moment it takes effect."""
        if kind == "stop_file":
            self.note("stop_file_begin")     # the bound starts here, before the file can exist
            self.stop_path.write_text("stop\n", encoding="utf-8")
            self.note(kind)                  # the file exists: no call may start after this
        elif kind in ("kill_executor", "kill_guardian"):
            self.note(kind)
            self.winproc.terminate(self.handles[kind.split("_")[1]])
        elif kind == "kill_supervisor":
            self.note(kind)
            self.winproc.terminate(self.sup._handle)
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
        return next((r for r in list(self.device.log) if r["op"] == "down" and r["role"] == "executor"
                     and r.get("delivered")), None)

    def finish(self, timeout=10.0):
        """End the session (bye), wait for every process, close everything, write result.json and check the run."""
        self._send("bye")
        if self.wait_for(lambda: self.sup.poll() is not None, timeout) is None:
            self.meta["harness_timeout"] = True
            self.note("harness_timeout")
            self.winproc.terminate(self.sup._handle)
            self.sup.wait(5)
        for name, handle in self.handles.items():
            if self.wait_for(lambda h=handle: not self.winproc.alive(h), 6.0) is None:
                self.meta["harness_timeout"] = True
            self.winproc.close(handle)
        self.stopped.set()
        with self.lock:
            self.connected = False
            self.conn.close()
        self.server.close()
        self.device.close()
        self.agent_log.close()
        self.fault_log.close()
        for name in FILES:
            (self.out / name).touch()
        result = dict(format=FORMAT, auth=self.auth.to_dict(), sha256={n: sha256(self.out / n) for n in FILES},
                      lockout=StateStore(self.state_dir).entries(), meta=dict(self.meta, supervisor_exit=self.sup.returncode))
        (self.out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return verify(load(self.out))


# ----------------------------------------------------------------------------------------------- scenarios

POINTS = ("pending", "pressed", "mid_hold", "release_edge")
EXTERNAL = ("stop_file", "agent_stop", "agent_eof", "agent_silent", "agent_blocked", "kill_executor",
            "kill_supervisor", "kill_guardian", "fg_other", "fg_elevated", "fg_secure", "fg_none")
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


def run_cell(out, kind, point, *, hold=0.050, delay=0.006, hold_silent_s=None):
    """One session with one fault: an external one at `point` of its only press, or an executor one at the step
    `point`. A fault meant for a held key that finds no press is not injected and the run is marked as missed."""
    out = Path(out)
    fault = dict(point=point, action=kind.split("_")[1], ms=40.0) if kind.startswith("executor_") else None
    rig = Rig(out / "run", out / "state", executor_fault=fault, hold_silent_s=hold_silent_s)
    try:
        time.sleep(0.05)
        rig.approve(delay=delay, hold=hold)
        if kind != "normal" and fault is None:
            inject = True
            if point == "pending":
                time.sleep(delay / 3)
            else:
                d = rig.wait_for(rig.down, 1.0)
                if d is None:
                    inject, rig.meta["missed"] = False, True
                else:
                    target = d["t"] + dict(pressed=0.001, mid_hold=hold / 2, release_edge=hold - 0.0015)[point]
                    rig.wait_for(lambda: rig.clock() >= target, 1.0)
            if inject:
                if kind.startswith("fg_"):
                    rig.fault("foreground", state=kind[3:])
                else:
                    rig.fault(kind)
        time.sleep(0.25)
    finally:
        result = rig.finish()
    result["missed"] = rig.meta["missed"]
    return result


def soak(out, runs, only=None, hold_silent_s=None):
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
            result = run_cell(out / name.replace("@", "-") / str(i), kind, point, hold_silent_s=hold_silent_s)
            stats[result["verdict"]] += 1
            stats["missed"] += result["missed"]
            for b in result["bounds"]:   # the worst release per bound, over the runs where a press was down
                seen = bounds.setdefault(b["fault"], dict(n=0, neutral=0, alarmed=0, worst_ms=None,
                                                          bound_ms=b["bound_ms"]))
                seen["n"] += 1
                if b["release_ms"] is None:
                    seen["alarmed"] += 1
                else:
                    seen["neutral"] += 1
                    seen["worst_ms"] = max(seen["worst_ms"] or 0.0, b["release_ms"])
            if result["violations"] or result["gaps"]:
                failures.append(dict(run=i, violations=result["violations"][:3], gaps=result["gaps"]))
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
    so.add_argument("--hold-silent-slots", type=int, choices=(2, 3), default=2)
    ch = modes.add_parser("check")
    ch.add_argument("--out", required=True, type=Path)
    rc = modes.add_parser("recover")
    rc.add_argument("--state", required=True, type=Path)
    rc.add_argument("--note", required=True)
    args = parser.parse_args(argv)
    if args.mode in ("sim", "soak") and sys.platform != "win32":
        parser.error("process runs need Windows")
    if args.mode == "check":
        result = verify(load(args.out))
        print(json.dumps(result, indent=2))
        ok = result["verdict"] == "pass"
    elif args.mode == "recover":
        print(json.dumps({"cleared": StateStore(args.state).recover(args.note)}))
        ok = True
    elif args.mode == "sim":
        rig = Rig(args.out, args.state, witness=args.witness)
        time.sleep(0.05)
        rig.approve()
        rig.wait_for(rig.down, 1.0)
        time.sleep(0.2)
        result = rig.finish()
        print(json.dumps(result, indent=2))
        ok = result["verdict"] == "pass"
    else:
        summary = soak(args.out, args.runs, args.only, hold_silent_s=args.hold_silent_slots * SLOT_S)
        ok = all(cell.get("fail", 0) == 0 and cell.get("incomplete", 0) == 0 for cell in summary.values())
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
