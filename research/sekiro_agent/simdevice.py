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
from multiprocessing.connection import Client, Listener
import threading
import time

from .protocol import QUERY_DOWN, decode, encode

FOREGROUNDS = ("target", "other", "elevated", "secure", "none")
BLOCKED = ("elevated", "secure")
PERMITS = {
    "executor": {"down", "up", "query", "foreground", "target", "fault"},   # fault: marks its own injected fault
    "supervisor": {"up", "query", "foreground", "target", "fence", "revoke"},   # cleanup only: these never press
    "guardian": {"up", "query", "foreground", "target", "fence", "revoke"},
    "owner": {"down", "up"},                                         # the owner's own physical press, never blocked
    "harness": {"set_foreground", "snapshot", "fault", "replace_target"},
}
ARGS = ("tag", "state", "deadline", "kind", "gen", "t_call", "check", "attempt", "id")


class SimDevice:
    """The model. Thread-safe; every call is logged with the shared clock."""

    def __init__(self, clock=time.perf_counter, log_path=None, gates=True):
        self.clock = clock
        self.lock = threading.Lock()
        self.key_down = False      # the system's view of the dedicated key
        self.game_down = False     # what the target window has received
        self.target_last = None    # the target's own record of its last edge
        self.fg = "target"
        self.instance = 1          # the target window's instance; a replacement starts with nothing received
        self.fenced = False
        self.min_gen = 0           # presses of an older revocation generation are refused
        self.gates = gates         # False only in tests that show what the executor alone must prevent
        self.closed = False
        self.log = []
        self.stream = open(log_path, "x", encoding="utf-8", newline="\n") if log_path else None

    def _record(self, role, op, **data):
        record = dict(seq=len(self.log), t=self.clock(), role=role, op=op, key_down=self.key_down,
                      game_down=self.game_down, fg=self.fg, **data)
        self.log.append(record)
        if self.stream and not self.stream.closed:   # after a run is closed, calls are not part of it
            self.stream.write(json.dumps(record, allow_nan=False, sort_keys=True) + "\n")
            self.stream.flush()
        return record

    def call(self, role, op, **args):
        if op not in PERMITS.get(role, ()):
            raise PermissionError(f"{role} may not {op}")
        with self.lock:
            if self.closed:
                raise PermissionError("the device is closed")
            if op in ("down", "up"):
                tag, attempt = args.get("tag"), args.get("attempt")
                extra = {}
                if role == "executor" and op == "down":
                    deadline, gen = args.get("deadline"), args.get("gen")
                    extra = dict(deadline=deadline, gen=gen, t_call=args.get("t_call"), check=args.get("check"),
                                 gated=self.gates)
                    if self.fenced:
                        self._record(role, op, tag=tag, delivered=False, result=0, reason="fenced", **extra)
                        return 0
                    if self.gates and (deadline is None or self.clock() > deadline):
                        self._record(role, op, tag=tag, delivered=False, result=0, reason="late", **extra)
                        return 0
                    if self.gates and (not isinstance(gen, int) or gen < self.min_gen):
                        self._record(role, op, tag=tag, delivered=False, result=0, reason="revoked",
                                     min_gen=self.min_gen, **extra)
                        return 0
                if op == "up":
                    extra = dict(attempt=attempt)
                delivered = role == "owner" or self.fg not in BLOCKED
                received = delivered and self.fg == "target"
                if delivered:
                    self.key_down = op == "down"
                if received:
                    self.game_down = self.key_down
                    self.target_last = dict(op=op, role=role, tag=tag, attempt=attempt, seq=len(self.log),
                                            instance=self.instance)
                self._record(role, op, tag=tag, delivered=delivered, received=received, result=1, reason=None,
                             **extra)
                return 1
            if op == "query":
                value = QUERY_DOWN if self.key_down and self.fg not in BLOCKED else 0
                self._record(role, op, result=value)
                return value
            if op == "foreground":
                return self.fg
            if op == "target":
                return dict(down=self.game_down, last=dict(self.target_last) if self.target_last else None,
                            instance=self.instance)
            if op == "fence":
                self.fenced = True
                return dict(fenced=True, seq=self._record(role, op)["seq"])
            if op == "revoke":
                gen = args.get("gen")
                if not isinstance(gen, int):
                    raise ValueError("revoke needs a generation")
                self.min_gen = max(self.min_gen, gen)
                return dict(revoked=self.min_gen, seq=self._record(role, op, gen=gen, min_gen=self.min_gen)["seq"])
            if op == "fault":
                self._record(role, op, kind=args.get("kind"), id=args.get("id"))
                return True
            if op == "set_foreground":
                state = args["state"]
                if state not in FOREGROUNDS:
                    raise ValueError(state)
                self.fg = state
                if state == "target" and self.game_down != self.key_down:
                    self.game_down = self.key_down          # the window reads the key's state when it comes back
                    self.target_last = dict(op="sync", role="system", tag=None, seq=len(self.log))
                self._record(role, op, state=state)
                return state
            if op == "replace_target":
                # The target window is replaced by a new instance (a restart): it has received nothing. Its
                # foreground reads the same: the simulated desktop cannot tell instances apart (A2_1_HANDOFF.md).
                self.instance += 1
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
            self.closed = True
            if self.stream:
                self.stream.close()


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

    def fence(self):
        return self.device.call(self.role, "fence")

    def revoke(self, gen):
        return self.device.call(self.role, "revoke", gen=gen)

    def fault(self, kind, id=None):
        return self.device.call(self.role, "fault", kind=kind, id=id)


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
        try:
            hello = decode(conn.recv_bytes())
            role = hello.get("role")
            if role not in self.tokens or hello.get("token") != self.tokens[role]:
                return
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
            conn.close()

    def close(self, timeout=1.0):
        """Stop serving. Returns how many service threads are still alive afterwards (a run with any is incomplete)."""
        self.closed = True
        if self.acceptor.is_alive():             # a blocked accept() does not see the listener close: wake it
            try:
                Client(self.address, authkey=self.authkey).close()
            except (OSError, EOFError):
                pass
        self.acceptor.join(timeout)
        try:
            self.listener.close()
        except OSError:
            pass
        for thread in list(self.threads):
            thread.join(timeout)
        return sum(t.is_alive() for t in [self.acceptor] + self.threads)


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

    def fence(self):
        return self._call("fence")

    def revoke(self, gen):
        return self._call("revoke", gen=gen)

    def fault(self, kind, id=None):
        return self._call("fault", kind=kind, id=id)

    def close(self):
        self.conn.close()
