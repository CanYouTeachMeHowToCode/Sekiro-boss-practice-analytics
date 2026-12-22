"""A2.1: the executor protocol, its time limits, the hold journal and the evidence for a release.

Nothing here can send input or touch the game. A2.1's only output is a simulated key (simdevice.py). Every time is a
time.perf_counter() reading, one clock that all processes on the machine share.
"""
from dataclasses import asdict, dataclass, fields
import json
import math
import os
from pathlib import Path
import sys
import time

FORMAT = "a2.1-sim-v2"

# Proposals from A2_NEXT_DESIGN.md sections 4-5, the review and the owner's decisions. None of them is calibrated.
SLOT_S = 1 / 120                     # S, one 120 Hz read
FRAME_S = 1 / 60                     # F, one game frame
LEASE_S = 3 * SLOT_S                 # a lease lasts three slots past the start of its observation
STOP_BOUND_S = 2 * FRAME_S           # stop, death or takeover signal -> release done
SILENT_BOUND_S = LEASE_S + FRAME_S   # last valid evidence -> release done, under silence
ACK_S = SLOT_S                       # an executor that has not answered a stop by then is terminated
EXECUTOR_SILENT_S = LEASE_S          # no message from an idle executor this long counts as hung
HOLD_SILENT_S = 2 * SLOT_S           # the same while a press may be pending or held (owner, 2026-12-21)
STATUS_HOLD_S = 0.002                # an executor that may hold reports at least this often
TERMINATE_WAIT_S = SLOT_S            # wait this long for a terminated executor's death, then release provisionally
DEATH_CONFIRM_S = 5.0                # no confirmed death by then: alarm, and keep waiting
SHUTDOWN_S = 1.0                     # an executor told to exit after a lockout gets this long
POLL_S = 0.002                       # how often a waiting process looks at the stop file and its peers
CLEANUP_BUDGET_S = 2 * POLL_S + TERMINATE_WAIT_S   # notice, terminate, release: kept free under the hold cap
MAX_AGE_S = 0.050                    # an observation older than this when its heartbeat arrives renews nothing (A1)
SKEW_S = 0.002                       # how far another process's time may run ahead when ordering a heartbeat
QUERY_DOWN = 0x8000                  # the high bit of a key-state reading: the key is down
assert SILENT_BOUND_S <= 3 * FRAME_S + 1e-12 and ACK_S + TERMINATE_WAIT_S + 2 * POLL_S < STOP_BOUND_S

WITNESS_MODES = ("query", "manual", "both")
BRANCHES = ("standing", "protected", "direct_repress", "guard_reverse")
APPROVAL_FIELDS = ("session", "approval", "key", "hit", "branch", "sample", "t_down", "expires", "hold_s")
# Reasons a persistent lockout gives for a key that may still be down.
STUCK_REASONS = ("release_unconfirmed", "cleanup_unconfirmed", "supervisor_died", "executor_not_confirmed_dead")


def finite(*values):
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values)


def integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class Authorization:
    """One session, given once. Nothing renews it, and any lockout ends it."""
    session: str
    nonce_sha256: str                 # the one-time token stays in memory; files keep only its digest
    valid_from: float
    valid_until: float
    budget: int = 1                   # new presses in the whole session
    hits: tuple = (1,)
    branches: tuple = ("standing",)
    entity: int = 1120830             # the authorized target: Tomoe's entity and her 3004
    anim: int = 3004
    hold_cap_s: float = 0.100         # absolute hold limit, cleanup included, shorter than the 0.2 s raise window
    release_gap_s: float = 2 * FRAME_S
    witness: str = "both"
    stage: str = "simulation"
    backend: str = "sim"
    key: str = "sim-guard"
    target: str = "sim-target"
    profile: str = "uncalibrated"

    def __post_init__(self):
        problems = []
        if self.stage != "simulation" or self.backend != "sim":
            problems.append("an A2.1 authorization is for the simulated device only")
        if not (isinstance(self.session, str) and self.session.isalnum() and 4 <= len(self.session) <= 40):
            problems.append("session must be a short alphanumeric alias")
        if not (isinstance(self.nonce_sha256, str) and len(self.nonce_sha256) == 64):
            problems.append("nonce digest")
        if not finite(self.valid_from, self.valid_until, self.hold_cap_s, self.release_gap_s) or \
                self.valid_until <= self.valid_from:
            problems.append("validity")
        if not (integer(self.budget) and 1 <= self.budget <= 2):
            problems.append("budget is one or two presses")
        if not (self.hits and set(self.hits) <= {1, 2} and len(set(self.hits)) == len(self.hits)):
            problems.append("hits")
        if not (self.branches and set(self.branches) <= set(BRANCHES)):
            problems.append("branches")
        if not (integer(self.entity) and integer(self.anim)):
            problems.append("target")
        if not SLOT_S + CLEANUP_BUDGET_S < self.hold_cap_s < 0.200:
            problems.append("hold cap")
        if not 0 <= self.release_gap_s < 1:
            problems.append("release gap")
        if self.witness not in WITNESS_MODES:
            problems.append("witness")
        if problems:
            raise ValueError("authorization: " + "; ".join(problems))

    @classmethod
    def from_dict(cls, data):
        known = {f.name for f in fields(cls)}
        if set(data) - known:
            raise ValueError(f"authorization: unknown fields {sorted(set(data) - known)}")
        return cls(**{k: tuple(v) if isinstance(v, list) else v for k, v in data.items()})

    def to_dict(self):
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()}


def message(kind, **data):
    return {"type": kind, **data}


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def decode(raw):
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict) or not isinstance(value.get("type"), str):
        raise ValueError("not a protocol message")
    return value


def heartbeat_problem(hb, received, last):
    """Why a heartbeat renews nothing, or "". It renews on a finished read and arbitration, whether or not the game
    drew a new frame: `advanced` only says whether the target play moved, which approvals need and leases do not.
    `last` is the previous valid heartbeat or None; sequence, sample and times must all move forward."""
    try:
        seq, sample = hb["seq"], hb["sample"]
        start, read, decide = hb["t_read_start"], hb["t_read_end"], hb["t_decide"]
        ok, advanced = hb["ok"], hb["advanced"]
    except (KeyError, TypeError):
        return "malformed"
    if not (integer(seq) and integer(sample) and isinstance(ok, bool) and isinstance(advanced, bool)
            and finite(start, read, decide, received)):
        return "malformed"
    if last is not None:
        if seq <= last["seq"]:
            return "old_seq"
        if sample <= last["sample"]:
            return "old_sample"
        if start <= last["t_read_start"] or decide < last["t_decide"]:
            return "clock"
    if not start <= read <= decide <= received + SKEW_S:
        return "clock"
    if received - start > MAX_AGE_S:
        return "stale"
    return ""


def approval_shape(m):
    try:
        return (all(k in m for k in APPROVAL_FIELDS) and isinstance(m["approval"], str) and 0 < len(m["approval"]) <= 64
                and isinstance(m["key"], list) and len(m["key"]) == 5 and all(integer(v) for v in m["key"])
                and integer(m["hit"]) and integer(m["sample"]) and m["branch"] in BRANCHES
                and finite(m["t_down"], m["expires"], m["hold_s"]))
    except TypeError:
        return False


def approval_problem(auth, m):
    """Static checks every holder of an approval repeats: target, hit, branch, room for the hold and its cleanup
    under the cap, and room to finish before the authorization ends."""
    if not approval_shape(m):
        return "malformed"
    fight, entity, play, anim, hit = m["key"]
    if entity != auth.entity or anim != auth.anim or hit != m["hit"]:
        return "not_target"
    if m["hit"] not in auth.hits or m["branch"] not in auth.branches:
        return "not_authorized"
    if not 0 < m["hold_s"] or m["hold_s"] + SLOT_S + CLEANUP_BUDGET_S > auth.hold_cap_s:
        return "hold"
    if not m["t_down"] <= m["expires"]:
        return "window"
    if m["expires"] + m["hold_s"] + SLOT_S > auth.valid_until:
        return "authorization"
    return ""


def witness(device, mode, role, tag, result):
    """Evidence that the key is up after a release. The target's own receipt is required (owner, 2026-12-21): the
    target window must report that its last edge is this release. A zero from the system's key-state query cannot
    prove it alone (the same zero comes back when the query is refused), and two foreground readings around it
    cannot prove the foreground stayed. In `query` and `both` mode the query must agree as well."""
    try:
        fg1 = device.foreground()
        query = device.query() if mode != "manual" and fg1 == "target" else None
        fg2 = device.foreground()
        target = device.target()
    except Exception as exc:  # no evidence either way
        return dict(ok=False, verdict="error", error=type(exc).__name__, query=None, fg=None, receiver=None,
                    result=result)
    last = target.get("last") or {}
    received = not target["down"] and last.get("op") == "up" and last.get("role") == role and last.get("tag") == tag
    if not received:
        verdict = "not_received"
    elif mode == "manual":
        verdict = "received"
    elif query is None or fg1 != "target" or fg2 != "target":
        verdict = "query_unavailable"
    elif query & QUERY_DOWN:
        verdict = "still_down"
    else:
        verdict = "up"
    ok = result == 1 and verdict in ("received", "up")
    return dict(ok=ok, verdict=verdict, query=query, fg=[fg1, fg2], receiver=dict(down=target["down"], last=last),
                result=result)


# ------------------------------------------------------------------------------------------------------------ journal


class Journal:
    """Append-only JSON lines. Each record is flushed at once, so a killed process keeps everything it wrote."""

    def __init__(self, path, who, clock):
        self.path, self.who, self.clock, self.seq = Path(path), who, clock, 0
        self.stream = self.path.open("x", encoding="utf-8", newline="\n")

    def write(self, kind, **data):
        record = {"who": self.who, "seq": self.seq, "t": self.clock(), "kind": kind, **data}
        self.seq += 1
        self.stream.write(json.dumps(record, allow_nan=False, sort_keys=True) + "\n")
        self.stream.flush()
        return record

    def close(self):
        self.stream.close()


class MemoryJournal:
    def __init__(self, who, clock):
        self.who, self.clock, self.records = who, clock, []

    def write(self, kind, **data):
        record = json.loads(json.dumps({"who": self.who, "seq": len(self.records), "t": self.clock(), "kind": kind,
                                        **data}, allow_nan=False))
        self.records.append(record)
        return record

    def __iter__(self):
        return iter(self.records)

    def close(self):
        pass


def read_journal(path):
    """Records and whether the last line was cut. A cut line is never parsed: it may have been an intent."""
    path = Path(path)
    if not path.exists():
        return [], False
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    torn = lines[-1] != ""
    return [json.loads(line) for line in lines[:-1] if line], torn


class Tail:
    """A journal read as it grows, through one open handle: a cleanup must not wait for a full reread (opening a
    file can take milliseconds on Windows). A cut last line is kept back and reported as torn."""

    def __init__(self, path):
        self.path, self.stream, self.records, self.partial = Path(path), None, [], ""

    def read(self):
        if self.stream is None:
            if not self.path.exists():
                return self.records, False
            self.stream = self.path.open("r", encoding="utf-8", newline="")
        chunk = self.stream.read()
        if chunk:
            lines = (self.partial + chunk).split("\n")
            self.partial = lines[-1]
            self.records.extend(json.loads(line) for line in lines[:-1] if line)
        return self.records, self.partial != ""


def hold_state(records, torn=False):
    """What the journals say about the one key, records in time order. Anything short of a confirmed release still
    needs one; a cut last line counts as an intent."""
    state, approval = "idle", None
    for r in records:
        kind = r["kind"]
        if kind == "intent":
            state, approval = "intent", r["approval"]
        elif kind == "abandon" and r.get("approval") == approval and state == "intent":
            state = "idle"
        elif kind == "down" and state == "intent":
            state = "down"
        elif kind == "up" and state in ("intent", "down", "released", "unconfirmed", "released_unverified"):
            state = "released_unverified"
        elif kind == "release":
            state = "released" if r["status"] == "confirmed" else "unconfirmed"
        elif kind == "cleanup_release":
            state = "released" if r["status"] == "confirmed" and not r["provisional"] else "unconfirmed"
    needs = torn or state in ("intent", "down", "released_unverified", "unconfirmed")
    return dict(state=state, approval=approval, torn=torn, needs_release=needs)


def by_time(*journals):
    return sorted((r for j in journals for r in j), key=lambda r: (r["t"], r["who"], r["seq"]))


# -------------------------------------------------------------------------------------------- per-machine state


def pid_alive(pid):
    if not integer(pid) or pid <= 0:
        return False
    if sys.platform == "win32":
        import _winapi
        try:
            handle = _winapi.OpenProcess(0x00100000, False, pid)       # SYNCHRONIZE
        except OSError:
            return False
        try:
            return _winapi.WaitForSingleObject(handle, 0) == 0x102     # still running
        finally:
            _winapi.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class StateStore:
    """Per-machine execution state. One lock file makes a start (checks, token use, the active marker) and a recovery
    exclusive. A lockout or an unfinished session blocks every later start until the owner recovers; a recovery is
    refused while the session holding the lock is alive. Nothing here is ever sent anywhere."""
    LOCK, LOCKOUT, ACTIVE, USED = "LOCK", "LOCKOUT.json", "ACTIVE.json", "authorizations.jsonl"

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _replace(self, name, value):
        tmp = self.root / (name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(value, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.root / name)

    def _take(self, holder):
        try:
            fd = os.open(self.root / self.LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(holder))
        return True

    def _holder(self):
        try:
            return json.loads((self.root / self.LOCK).read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return None

    def blocked(self):
        reasons = []
        if (self.root / self.LOCKOUT).exists():
            reasons.append("lockout")
        if (self.root / self.ACTIVE).exists():
            reasons.append("unfinished_session")
        if (self.root / self.LOCK).exists():
            reasons.append("locked")
        return reasons

    def used(self, nonce_sha256):
        path = self.root / self.USED
        return path.exists() and any(json.loads(line)["nonce_sha256"] == nonce_sha256
                                     for line in path.read_text(encoding="utf-8").splitlines() if line)

    def acquire(self, auth):
        """Start a session: "" or why not. Holds the lock until release()."""
        if not self._take(dict(pid=os.getpid(), session=auth.session)):
            holder = self._holder()
            return "locked" if holder and pid_alive(holder.get("pid")) else "blocked:stale_lock"
        reasons = [r for r in self.blocked() if r != "locked"]
        problem = ("blocked:" + ",".join(reasons)) if reasons else (
            "authorization_reused" if self.used(auth.nonce_sha256) else "")
        if problem:
            (self.root / self.LOCK).unlink()
            return problem
        with (self.root / self.USED).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"session": auth.session, "nonce_sha256": auth.nonce_sha256}) + "\n")
        self._replace(self.ACTIVE, {"session": auth.session, "pid": os.getpid()})
        return ""

    def release(self, session, clean):
        """End the session. Only a clean end removes the active marker; the lock always goes."""
        if clean:
            path = self.root / self.ACTIVE
            if path.exists() and json.loads(path.read_text(encoding="utf-8")).get("session") == session:
                path.unlink()
        holder = self._holder()
        if holder and holder.get("session") == session:
            (self.root / self.LOCK).unlink()

    def lockout(self, session, who, reason, detail=None):
        path = self.root / self.LOCKOUT
        value = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"entries": []}
        value["entries"].append(dict(session=session, who=who, reason=reason, detail=detail, t=time.perf_counter()))
        self._replace(self.LOCKOUT, value)

    def entries(self):
        path = self.root / self.LOCKOUT
        return json.loads(path.read_text(encoding="utf-8"))["entries"] if path.exists() else []

    def recover(self, note):
        """The owner has pressed and released the dedicated key with the target in front, and says what they did.
        Refused while the session holding the lock is alive."""
        if not isinstance(note, str) or not note.strip():
            raise ValueError("say what was done to recover")
        holder = self._holder()
        if holder and pid_alive(holder.get("pid")):
            raise ValueError(f"session {holder.get('session')} is still active")
        cleared = {}
        for name in (self.LOCK, self.LOCKOUT, self.ACTIVE):
            path = self.root / name
            if path.exists():
                text = path.read_text(encoding="utf-8")
                cleared[name] = json.loads(text) if text else None
        if cleared:
            history = self.root / "recovered"
            history.mkdir(exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            (history / f"{stamp}-{os.getpid()}.json").write_text(
                json.dumps({"note": note.strip(), "cleared": cleared}, indent=2) + "\n", encoding="utf-8")
            for name in cleared:
                (self.root / name).unlink()
        return sorted(cleared)


# ------------------------------------------------------------------------------------------------------- cleaner


class Cleaner:
    """Releases the key for an executor that is gone or being terminated.

    It first fences the executor on the device, so that no press of the old session can land any more, even one
    already handed to the device service; then it terminates the process. Termination is asynchronous: until the
    death is confirmed, a release is provisional, and a final one always follows the confirmed death. After an alarm
    it keeps waiting; only a confirmed death ends its responsibility."""

    def __init__(self, who, auth, device, journal, clock, store, read_records):
        self.who, self.auth, self.device, self.j, self.clock = who, auth, device, journal, clock
        self.store, self.read_records = store, read_records
        self.reason, self.t0, self.provisional, self.alarm, self.done = "", None, None, None, False
        self.sent_provisional = False
        self.records = []
        self.markers = []
        self.final_status = None

    def start(self, reason, now, terminate):
        if self.t0 is not None:
            return
        self.reason, self.t0 = reason, now
        try:
            self.device.fence()
            fenced = True
        except Exception as exc:
            fenced = "error:" + type(exc).__name__
        self.j.write("fence", reason=reason, fenced=fenced)
        error = terminate()
        self.j.write("terminate", reason=reason, error=error)

    def progress(self, now, dead):
        """One look at the executor's handle. Returns "done", "waiting" or "alarm" (once)."""
        if self.done:
            return "done"
        if dead:
            self.j.write("executor_dead", waited=now - self.t0, late=self.provisional is not None)
            self._release(final=True)
            self.done = True
            return "done"
        if self.provisional is None and now - self.t0 > TERMINATE_WAIT_S:
            self.provisional = now
            self.j.write("executor_unconfirmed", waited=now - self.t0)
            self._release(final=False)
        if self.alarm is None and now - self.t0 > DEATH_CONFIRM_S:
            self.alarm = now
            self.j.write("alarm", reason="executor_not_confirmed_dead")
            self.mark("executor_not_confirmed_dead", None)
            return "alarm"
        return "waiting"

    def _release(self, final):
        records, torn = self.read_records()
        state = hold_state(by_time(records, self.records), torn)
        need = state["needs_release"] or (final and self.sent_provisional)
        self.j.write("cleanup", final=final, state=state["state"], torn=torn, need=need)
        if not need:
            if final:
                self.final_status = "nothing_held" if state["state"] == "idle" else state["state"]
            return
        t0 = self.clock()
        try:
            result = self.device.up(tag="cleanup")
        except Exception as exc:
            result = "error:" + type(exc).__name__
        t1 = self.clock()
        ev = witness(self.device, self.auth.witness, self.who, "cleanup", result)
        status = "confirmed" if ev["ok"] else "unconfirmed"
        # A cleanup never saw the hold: its continuity is unknown, and only the target's receipt confirms.
        self.records.append(self.j.write("cleanup_release", t_call=t0, t_return=t1, provisional=not final,
                                         status=status, continuous=None, **ev))
        if final:
            self.final_status = status
            if status != "confirmed":
                self.mark("cleanup_unconfirmed", dict(verdict=ev["verdict"]))
        else:
            self.sent_provisional = True

    def mark(self, reason, detail):
        if reason in self.markers:
            return
        self.store.lockout(self.auth.session, self.who, reason, detail)
        self.markers.append(reason)
        self.j.write("persist", reason=reason)          # written after the store, so the record proves the file
