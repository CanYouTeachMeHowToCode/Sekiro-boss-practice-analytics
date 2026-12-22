"""A2.1's only output: a simulated dedicated key on a simulated desktop. Tests and simulations only.

It models what the design must survive (A2_NEXT_DESIGN.md section 1, reviews P0-2 and A2_1_Codex P0-1, P0-4):
- an injected edge is dropped while a higher-integrity window or another desktop is in front, yet the call still
  reports one event, as the system call does;
- a key-state query returns 0 when it is refused (same cases), the same value as a key that is up;
- the target window receives an edge only while it is in front and reports its own last edge (`target`), which is the
  receiving side's evidence; coming back to the front it sees the key's current state;
- a cleanup role can fence the executor: from then on, under the same lock that applies every edge, no press of the
  executor lands, including one already handed to a service thread;
- a press that reaches the device after its deadline is refused. This stands for a receiver that rejects stale
  requests; a real system input queue has no such gate, so A2.2 measures that window instead.
Its log is the independent witness of every edge and every injected fault, in one order.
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
    "executor": {"down", "up", "query", "foreground", "target"},
    "supervisor": {"up", "query", "foreground", "target", "fence"},   # cleanup only: these roles can never press
    "guardian": {"up", "query", "foreground", "target", "fence"},
    "owner": {"down", "up"},                                         # the owner's own physical press, never blocked
    "harness": {"set_foreground", "snapshot", "fault"},
}


class SimDevice:
    """The model. Thread-safe; every call is logged with the shared clock."""

    def __init__(self, clock=time.perf_counter, log_path=None):
        self.clock = clock
        self.lock = threading.Lock()
        self.key_down = False      # the system's view of the dedicated key
        self.game_down = False     # what the target window has received
        self.target_last = None    # the target's own record of its last edge
        self.fg = "target"
        self.fenced = False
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
            if op in ("down", "up"):
                tag = args.get("tag")
                if role == "executor" and op == "down":
                    deadline = args.get("deadline")
                    if self.fenced:
                        self._record(role, op, tag=tag, delivered=False, result=0, reason="fenced")
                        return 0
                    if deadline is None or self.clock() > deadline:
                        self._record(role, op, tag=tag, delivered=False, result=0, reason="late",
                                     deadline=deadline)
                        return 0
                delivered = role == "owner" or self.fg not in BLOCKED
                received = delivered and self.fg == "target"
                if delivered:
                    self.key_down = op == "down"
                if received:
                    self.game_down = self.key_down
                    self.target_last = dict(op=op, role=role, tag=tag, seq=len(self.log))
                self._record(role, op, tag=tag, delivered=delivered, received=received, result=1, reason=None)
                return 1
            if op == "query":
                value = QUERY_DOWN if self.key_down and self.fg not in BLOCKED else 0
                self._record(role, op, result=value)
                return value
            if op == "foreground":
                return self.fg
            if op == "target":
                return dict(down=self.game_down, last=dict(self.target_last) if self.target_last else None)
            if op == "fence":
                self.fenced = True
                self._record(role, op)
                return True
            if op == "fault":
                self._record(role, op, kind=args.get("kind"))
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
            if op == "snapshot":
                return dict(key_down=self.key_down, game_down=self.game_down, fg=self.fg, n=len(self.log))
        raise ValueError(op)

    def port(self, role):
        return Port(self, role)

    def close(self):
        if self.stream:
            self.stream.close()


@dataclass
class Port:
    """One role's handle on an in-process device."""
    device: SimDevice
    role: str

    def down(self, tag=None, deadline=None):
        return self.device.call(self.role, "down", tag=tag, deadline=deadline)

    def up(self, tag=None):
        return self.device.call(self.role, "up", tag=tag)

    def query(self):
        return self.device.call(self.role, "query")

    def foreground(self):
        return self.device.call(self.role, "foreground")

    def target(self):
        return self.device.call(self.role, "target")

    def fence(self):
        return self.device.call(self.role, "fence")


class DeviceServer:
    """Serves one SimDevice to the other processes over an authenticated local pipe. A client declares its role in
    its first message with that role's own token, so a process can use only the role it was given."""

    def __init__(self, device, address, authkey, tokens):
        self.device, self.tokens = device, dict(tokens)
        self.listener = Listener(address, authkey=authkey)
        self.address = self.listener.address
        self.closed = False
        self.threads = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.closed:
            try:
                conn = self.listener.accept()
            except (OSError, EOFError):
                if self.closed:
                    return
                continue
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
                    args = {k: v for k, v in request.items() if k in ("tag", "state", "deadline", "kind")}
                    reply = dict(type="reply", ok=True, result=self.device.call(role, request["op"], **args))
                except (PermissionError, ValueError, KeyError) as exc:
                    reply = dict(type="reply", ok=False, error=f"{type(exc).__name__}: {exc}")
                conn.send_bytes(encode(reply))
        except (EOFError, OSError, ValueError):
            pass
        finally:
            conn.close()

    def close(self, timeout=1.0):
        self.closed = True
        try:
            self.listener.close()
        except OSError:
            pass
        for thread in self.threads:
            thread.join(timeout)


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

    def down(self, tag=None, deadline=None):
        return self._call("down", tag=tag, deadline=deadline)

    def up(self, tag=None):
        return self._call("up", tag=tag)

    def query(self):
        return self._call("query")

    def foreground(self):
        return self._call("foreground")

    def target(self):
        return self._call("target")

    def fence(self):
        return self._call("fence")

    def close(self):
        self.conn.close()
