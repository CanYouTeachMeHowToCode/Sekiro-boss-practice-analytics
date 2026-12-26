"""A2.1's only output: a simulated dedicated key on a simulated desktop. Tests and simulations only.

It models what the design must survive (A2_NEXT_DESIGN.md section 1, reviews P0-2 and A2_1_Codex P0-1, P0-4):
- an injected edge is dropped while a higher-integrity window or another desktop is in front, yet the call still
  reports one event, as the system call does;
- a key-state query returns 0 when it is refused (same cases), the same value as a key that is up;
- the target window receives an edge only while it is in front and reports its own last edge (`target`), which is the
  receiving side's evidence; coming back to the front it sees the key's current state;
- a cleanup role can fence the executor: from then on, under the same lock that applies every edge, no press of the
  executor lands, including one already handed to a service thread; the fence answers with its own log entry, the
  only proof a cleaner accepts;
- a press that reaches the device after its deadline, or whose revocation generation the supervisor has already
  revoked here, is refused (A2_1_R2_Codex A2). Both stand for a receiver that rejects stale requests; a real system
  input queue has neither gate, so A2.2 must measure or replace them (A2_1_HANDOFF.md, residual risks);
- every release names its attempt, and the target's receipt names the attempt it received, so that one receipt can
  never confirm another call (A2_1_R2_Codex B1);
- the executor's press carries its final checks and its own call time, so the device log keeps them even if the
  executor dies right after the call (A2_1_R2_Codex B4).
Its log is the independent witness of every edge, every revocation and every injected fault, in one order. A closed
device refuses every call.
"""
from dataclasses import dataclass
import json
from queue import SimpleQueue
from multiprocessing.connection import Client, Listener
import threading
import time

from .protocol import QUERY_DOWN, decode, encode, finite, heartbeat_problem, integer

FOREGROUNDS = ("target", "other", "elevated", "secure", "none")
BLOCKED = ("elevated", "secure")
PERMITS = {
    "executor": {"accepted", "down", "up", "query", "foreground", "target", "fault"},   # fault: marks its own injected fault
    "supervisor": {"up", "progress", "query", "foreground", "target", "fence", "revoke", "proof"},   # cleanup only: these never press
    "guardian": {"up", "rescue", "query", "foreground", "target", "fence", "revoke", "proof"},
    "owner": {"down", "up"},                                         # the owner's own physical press, never blocked
    "harness": {"set_foreground", "snapshot", "fault", "replace_target"},
}
ARGS = ("accepted_at", "tag", "state", "deadline", "kind", "gen", "t_call", "check", "attempt", "id", "point", "seq", "seen")


class SimDevice:
    """The model. Thread-safe; every call is logged with the shared clock."""

    def __init__(self, clock=time.perf_counter, log_path=None, gates=True, session=None):
        self.clock = clock
        self.lock = threading.Lock()
        self.key_down = False      # the system's view of the dedicated key
        self.game_down = False     # what the target window has received
        self.target_last = None    # the target's own record of its last edge
        self.fg = "target"
        self.instance = 1          # the target window's instance; a replacement starts with nothing received
        self.fenced = False
        self.session = session
        self.press = None          # receiver's copy, never taken from the later pressed acknowledgement
        self.progress = {}
        self.active_seq = None    # the executor's still-active system edge, distinct from target_last
        self.latest = None
        self.approvals = {}
        self.consumed = set()
        self.cancelled = -1
        self.stopped = False
        self.min_gen = 0           # presses of an older revocation generation are refused
        self.gates = gates         # False only in tests that show what the executor alone must prevent
        self.closed = False
        self.log = []
        self.stream = open(log_path, "x", encoding="utf-8", newline="\n") if log_path else None

        # FIFO snapshots remain available for proof under the device lock. No file
        # operation, including flush of a fence record, may hold that lock.
        if self.stream:
            self.write_error = None
            self.rows = SimpleQueue()
            self.writer = threading.Thread(target=self._write_rows, daemon=True)
            self.writer.start()

    def _write_rows(self):
        try:
            for row in iter(self.rows.get, None):
                self.stream.write(json.dumps(row, allow_nan=False, sort_keys=True) + "\n")
                self.stream.flush()
        except Exception as exc:
            self.write_error = exc

    def publish(self, msg):
        """The simulated Agent shares the receiver with the harness. Publish real decisions here before IPC.
        Fault annotations never grant or revoke permission. This is a simulation-only interlock."""
        with self.lock:
            if self.closed or msg.get("session") != self.session or self.stopped:
                return
            kind = msg.get("type")
            if kind == "heartbeat":
                if heartbeat_problem(msg, self.clock(), self.latest):
                    return
                self.latest = dict(msg)
                if not msg["ok"] and "focus" in (msg.get("blocked") or []):
                    self.stopped = True
            elif kind == "approve":
                # Keep the grant separate from the executor's copy of its final checks.
                tag = msg.get("approval")
                if isinstance(tag, str) and integer(msg.get("sample")) and finite(msg.get("expires")):
                    self.approvals.setdefault(tag, (msg["sample"], msg["expires"], msg.get("hold_s"),
                                                    msg.get("t_down")))
                return
            elif kind == "cancel":
                if self.latest:
                    self.cancelled = self.latest["sample"]
            elif kind in ("stop", "bye", "eof"):
                self.stopped = True
            else:
                return
            self._record("harness", "notice", signal=kind, stopped=self.stopped,
                         sample=self.latest["sample"] if self.latest else None, cancelled=self.cancelled)

    def _refusal(self, args, now):
        if self.fenced:
            return "fenced"
        if not self.gates:
            return None
        if not finite(args.get("deadline")) or now > args["deadline"]:
            return "late"
        if not integer(args.get("gen")) or args["gen"] < self.min_gen:
            return "revoked"
        if self.fg != "target" or self.instance != 1:
            return "foreground"
        if self.stopped:
            return "stopped"
        if self.latest:
            sample = (args.get("check") or {}).get("lease_sample")
            if args.get("tag") in self.consumed:
                return "duplicate"
            grant = self.approvals.get(args.get("tag"))
            if (not grant or grant[0] != sample or args["deadline"] > grant[1] or
                    not integer(sample) or sample != self.latest["sample"] or sample <= self.cancelled or not (
                        self.latest["ok"] and self.latest["advanced"])):
                return "superseded"
        return None

    def _record(self, role, op, *, at=None, **data):
        record = dict(seq=len(self.log), t=self.clock() if at is None else at, role=role, op=op, key_down=self.key_down,
                      game_down=self.game_down, fg=self.fg, **data)
        self.log.append(record)
        if self.stream and not self.closed:
            self.rows.put(record)
        return record

    def call(self, role, op, **args):
        if op not in PERMITS.get(role, ()):
            raise PermissionError(f"{role} may not {op}")
        with self.lock:
            if self.closed:
                raise PermissionError("the device is closed")
            rescue = None
            if op == "rescue":
                # No gap for an old timer to fence a later press, or to touch an owner's new hold.
                # An existing fence alone cannot disarm a timer: a cleaner may stall after fencing.
                if not (self.press and self.active_seq == self.press["seq"] == args.get("seq") and self.key_down):
                    return None
                if args.get("seen") is not None and self.progress.get(self.press["tag"]) != args["seen"]:
                    return None
                self.fenced = True
                rescue = self._record(role, "fence", may_hold=True, timer_for=self.press["seq"])
                op, args = "up", dict(tag="cleanup", attempt=args["attempt"])
            if op in ("down", "up"):
                tag, attempt = args.get("tag"), args.get("attempt")
                now = self.clock()
                extra = {}
                if role == "executor" and op == "down":
                    deadline, gen = args.get("deadline"), args.get("gen")
                    extra = dict(deadline=deadline, gen=gen, t_call=args.get("t_call"), check=args.get("check"),
                                 gated=self.gates)
                    reason = self._refusal(args, now)
                    if reason:
                        self._record(role, op, at=now, tag=tag, delivered=False, result=0, reason=reason,
                                     min_gen=self.min_gen, instance=self.instance, **extra)
                        return 0
                    self.consumed.add(tag)
                    grant = self.approvals.get(tag)
                    self.press = dict(seq=len(self.log), instance=self.instance, session=self.session,
                                      hold_s=grant[2] if grant else None, planned=grant[3] if grant else None,
                                      expires=grant[1] if grant else None,
                                      tag=tag, t_call=args.get("t_call"), t_device=now)
                if op == "up":
                    extra = dict(attempt=attempt)
                delivered = role == "owner" or self.fg not in BLOCKED
                received = delivered and self.fg == "target"
                if delivered:
                    self.key_down = op == "down"
                    self.active_seq = len(self.log) if self.key_down and role == "executor" else None
                if received:
                    self.game_down = self.key_down
                    self.target_last = dict(op=op, role=role, tag=tag, attempt=attempt, seq=len(self.log),
                                            instance=self.instance)
                self._record(role, op, at=now, instance=self.instance, tag=tag, delivered=delivered,
                             received=received, result=1, reason=None,
                             **extra)
                if rescue is not None:
                    return dict(fenced=True, seq=rescue["seq"], result=1)
                return 1
            if op == "query":
                value = QUERY_DOWN if self.key_down and self.fg not in BLOCKED else 0
                self._record(role, op, result=value)
                return value
            if op == "foreground":
                return self.fg
            if op == "progress":
                tag, seen = args["tag"], args["seen"]
                if tag not in self.approvals or not finite(seen) or seen > self.clock():
                    return False
                self.progress[tag] = seen
                self._record(role, op, tag=tag, seen=seen)
                return True
            if op == "target":
                answer = dict(down=self.game_down, last=dict(self.target_last) if self.target_last else None,
                              instance=self.instance, press=dict(self.press) if self.press else None)
                if role == "guardian":
                    answer.update(active_seq=self.active_seq, seen=self.progress.get((self.press or {}).get("tag")))
                return answer
            if op == "proof":
                seq = args.get("seq")
                if not integer(seq) or not 0 <= seq < len(self.log):
                    return None
                row = self.log[seq]
                if row["op"] == "up" and row["role"] == "executor":
                    return dict(row, session=self.session)
                if row["op"] not in ("fence", "revoke") or row["role"] != role:
                    return None
                return dict(row, session=self.session)
            if op == "fence":
                self.fenced = True
                # A reader can lose the intent journal. Retain the receiver's independent hold state.
                active = bool(self.press and (self.key_down or self.game_down)
                              and (self.target_last or {}).get("role") != "owner")
                row = self._record(role, op, may_hold=active, press_tag=(self.press or {}).get("tag"))
                return dict(fenced=True, seq=row["seq"])
            if op == "revoke":
                gen = args.get("gen")
                if not isinstance(gen, int):
                    raise ValueError("revoke needs a generation")
                self.min_gen = max(self.min_gen, gen)
                return dict(revoked=self.min_gen, seq=self._record(role, op, gen=gen, min_gen=self.min_gen)["seq"])
            if op == "accepted":
                # Observation only. This does not authorize a press or prove a hit.
                self._record(role, op, tag=args["tag"], accepted_at=args["accepted_at"])
                return True
            if op == "fault":
                self._record(role, op, kind=args.get("kind"), id=args.get("id"), point=args.get("point"))
                return True
            if op == "set_foreground":
                state = args["state"]
                if state not in FOREGROUNDS:
                    raise ValueError(state)
                self.fg = state
                if state != "target":
                    self.stopped = True
                if state == "target" and self.game_down != self.key_down:
                    self.game_down = self.key_down          # the window reads the key's state when it comes back
                    self.target_last = dict(op="sync", role="system", tag=None, seq=len(self.log))
                self._record(role, op, state=state)
                return state
            if op == "replace_target":
                # The target window is replaced by a new instance (a restart): it has received nothing. Its
                # foreground reads the same: the simulated desktop cannot tell instances apart (A2_1_HANDOFF.md).
                self.instance += 1
                self.stopped = True
                self.game_down, self.target_last, self.fg = False, None, "target"
                self._record(role, op, instance=self.instance)
                return self.instance
            if op == "snapshot":
                return dict(key_down=self.key_down, game_down=self.game_down, fg=self.fg, n=len(self.log))
        raise ValueError(op)

    def port(self, role):
        return Port(self, role)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            if self.stream:
                self.rows.put(None)
        if self.stream:
            self.writer.join()
            self.stream.close()
            if self.write_error:
                raise self.write_error


@dataclass
class Port:
    """One role's handle on an in-process device."""
    device: SimDevice
    role: str

    def down(self, tag=None, deadline=None, gen=None, t_call=None, check=None):
        return self.device.call(self.role, "down", tag=tag, deadline=deadline, gen=gen, t_call=t_call, check=check)

    def up(self, tag=None, attempt=None):
        return self.device.call(self.role, "up", tag=tag, attempt=attempt)

    def query(self):
        return self.device.call(self.role, "query")

    def foreground(self):
        return self.device.call(self.role, "foreground")

    def target(self):
        return self.device.call(self.role, "target")

    def progress(self, tag, seen):
        return self.device.call(self.role, "progress", tag=tag, seen=seen)

    def rescue(self, seq, attempt, seen=None):
        return self.device.call(self.role, "rescue", seq=seq, attempt=attempt, seen=seen)

    def fence(self):
        return self.device.call(self.role, "fence")

    def revoke(self, gen):
        return self.device.call(self.role, "revoke", gen=gen)

    def proof(self, seq):
        return self.device.call(self.role, "proof", seq=seq)

    def fault(self, kind, id=None, point=None):
        return self.device.call(self.role, "fault", kind=kind, id=id, point=point)


class DeviceServer:
    """Serves one SimDevice to the other processes over an authenticated local pipe. A client declares its role in
    its first message with that role's own token, so a process can use only the role it was given."""

    def __init__(self, device, address, authkey, tokens):
        self.device, self.tokens = device, dict(tokens)
        self.listener = Listener(address, authkey=authkey)
        self.address, self.authkey = self.listener.address, authkey
        self.closed = False
        self.threads = []
        self.acceptor = threading.Thread(target=self._accept, daemon=True)
        self.acceptor.start()

    def _accept(self):
        while True:
            try:
                conn = self.listener.accept()
            except (OSError, EOFError):
                if self.closed:
                    return
                continue
            if self.closed:                      # the wake-up connection from close()
                conn.close()
                return
            thread = threading.Thread(target=self._serve, args=(conn,), daemon=True)
            thread.start()
            self.threads.append(thread)

    def _serve(self, conn):
        authenticated = None
        try:
            hello = decode(conn.recv_bytes())
            role = hello.get("role")
            if role not in self.tokens or hello.get("token") != self.tokens[role]:
                return
            authenticated = role
            while True:
                request = decode(conn.recv_bytes())
                try:
                    args = {k: v for k, v in request.items() if k in ARGS}
                    reply = dict(type="reply", ok=True, result=self.device.call(role, request["op"], **args))
                except (PermissionError, ValueError, KeyError) as exc:
                    reply = dict(type="reply", ok=False, error=f"{type(exc).__name__}: {exc}")
                conn.send_bytes(encode(reply))
        except (EOFError, OSError, ValueError):
            pass
        finally:
            observed = self.device.clock()  # before close, log flushing, or contention on the device mutex
            conn.close()
            if authenticated:
                with self.device.lock:
                    if not self.device.closed:
                        self.device._record(authenticated, "disconnect", eof_at=observed)

    def close(self, timeout=1.0):
        """Stop serving. Returns how many service threads are still alive afterwards (a run with any is incomplete)."""
        self.closed = True
        end = time.perf_counter() + timeout
        threads = [self.acceptor]

        def wake():
            try:
                Client(self.address, authkey=self.authkey).close()
            except (OSError, EOFError):
                pass

        if self.acceptor.is_alive():
            # Connecting to a blocked listener can itself block. Include this worker in the total deadline.
            helper = threading.Thread(target=wake, daemon=True)
            helper.start()
            threads.append(helper)
        self.acceptor.join(max(0., end - time.perf_counter()))
        try:
            self.listener.close()
        except OSError:
            pass
        threads.extend(self.threads)
        for thread in threads[1:]:
            thread.join(max(0., end - time.perf_counter()))
        return sum(t.is_alive() for t in threads)


class DeviceClient:
    """Another process's handle on the served device, as one role."""

    def __init__(self, address, authkey, role, token):
        self.conn = Client(address, authkey=authkey)
        self.conn.send_bytes(encode(dict(type="hello", role=role, token=token)))

    def _call(self, op, **args):
        self.conn.send_bytes(encode(dict(type="call", op=op, **args)))
        reply = decode(self.conn.recv_bytes())
        if not reply["ok"]:
            raise PermissionError(reply["error"])
        return reply["result"]

    def down(self, tag=None, deadline=None, gen=None, t_call=None, check=None):
        return self._call("down", tag=tag, deadline=deadline, gen=gen, t_call=t_call, check=check)

    def up(self, tag=None, attempt=None):
        return self._call("up", tag=tag, attempt=attempt)

    def query(self):
        return self._call("query")

    def foreground(self):
        return self._call("foreground")

    def target(self):
        return self._call("target")

    def progress(self, tag, seen):
        return self._call("progress", tag=tag, seen=seen)

    def rescue(self, seq, attempt, seen=None):
        return self._call("rescue", seq=seq, attempt=attempt, seen=seen)

    def fence(self):
        return self._call("fence")

    def revoke(self, gen):
        return self._call("revoke", gen=gen)

    def proof(self, seq):
        return self._call("proof", seq=seq)

    def accepted(self, tag, accepted_at):
        return self._call("accepted", tag=tag, accepted_at=accepted_at)

    def fault(self, kind, id=None, point=None):
        return self._call("fault", kind=kind, id=id, point=point)

    def close(self):
        self.conn.close()
