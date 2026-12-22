"""A2.1's only output: a simulated dedicated key on a simulated desktop. Tests and simulations only.

It models what the design must survive (A2_NEXT_DESIGN.md section 1, review P0-2):
- an injected edge is dropped while a higher-integrity window or another desktop is in front, yet the call still
  reports one event, as the system call does (no error says it was blocked);
- a key-state query returns 0 when it is refused (same cases), the same value as a key that is up;
- the target window sees an edge only while it is in front, and the key's current state when it comes back.
Its log is the independent witness of every edge, kept apart from the processes' own journals.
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
    "executor": {"down", "up", "query", "foreground"},
    "supervisor": {"up", "query", "foreground"},   # cleanup only: these roles can never press
    "guardian": {"up", "query", "foreground"},
    "owner": {"down", "up"},                      # the owner's own physical press, never blocked
    "harness": {"set_foreground", "snapshot"},
}


class SimDevice:
    """The model. Thread-safe; every call is logged with the shared clock."""

    def __init__(self, clock=time.perf_counter, log_path=None):
        self.clock = clock
        self.lock = threading.Lock()
        self.key_down = False      # the system's view of the dedicated key
        self.game_down = False     # what the target window has received
        self.fg = "target"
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
                physical = role == "owner"
                delivered = physical or self.fg not in BLOCKED
                if delivered:
                    self.key_down = op == "down"
                    if self.fg == "target":
                        self.game_down = self.key_down
                self._record(role, op, tag=args.get("tag"), delivered=delivered, result=1)
                return 1
            if op == "query":
                value = QUERY_DOWN if self.key_down and self.fg not in BLOCKED else 0
                self._record(role, op, result=value)
                return value
            if op == "foreground":
                return self.fg
            if op == "set_foreground":
                state = args["state"]
                if state not in FOREGROUNDS:
                    raise ValueError(state)
                self.fg = state
                if state == "target":
                    self.game_down = self.key_down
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

    def down(self, tag=None):
        return self.device.call(self.role, "down", tag=tag)

    def up(self, tag=None):
        return self.device.call(self.role, "up", tag=tag)

    def query(self):
        return self.device.call(self.role, "query")

    def foreground(self):
        return self.device.call(self.role, "foreground")


class DeviceServer:
    """Serves one SimDevice to the other processes over an authenticated local pipe."""

    def __init__(self, device, address, authkey):
        self.device = device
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
            role = decode(conn.recv_bytes())["role"]
            while True:
                request = decode(conn.recv_bytes())
                try:
                    args = {k: v for k, v in request.items() if k in ("tag", "state")}
                    reply = dict(type="reply", ok=True, result=self.device.call(role, request["op"], **args))
                except (PermissionError, ValueError, KeyError) as exc:
                    reply = dict(type="reply", ok=False, error=f"{type(exc).__name__}: {exc}")
                conn.send_bytes(encode(reply))
        except (EOFError, OSError):
            pass
        finally:
            conn.close()

    def close(self):
        self.closed = True
        try:
            self.listener.close()
        except OSError:
            pass


class DeviceClient:
    """Another process's handle on the served device. The role is declared once, when connecting."""

    def __init__(self, address, authkey, role):
        self.conn = Client(address, authkey=authkey)
        self.conn.send_bytes(encode(dict(type="hello", role=role)))

    def _call(self, op, **args):
        self.conn.send_bytes(encode(dict(type="call", op=op, **args)))
        reply = decode(self.conn.recv_bytes())
        if not reply["ok"]:
            raise PermissionError(reply["error"])
        return reply["result"]

    def down(self, tag=None):
        return self._call("down", tag=tag)

    def up(self, tag=None):
        return self._call("up", tag=tag)

    def query(self):
        return self._call("query")

    def foreground(self):
        return self._call("foreground")

    def set_foreground(self, state):
        return self._call("set_foreground", state=state)

    def close(self):
        self.conn.close()
