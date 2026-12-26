"""A2.1: the executor protocol, its time limits, the hold journal and the evidence for a release.

Nothing here can send input or touch the game. A2.1's only output is a simulated key (simdevice.py). Every time is a
time.perf_counter() reading, one clock that all processes on the machine share.
"""
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
import json
import math
import os
from pathlib import Path
import secrets
import sys
import time

FORMAT = "a2.1-sim-v6"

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
# A held key must be up one slot after its timed release, whoever releases it (owner, 2026-12-22). The supervisor
# and the independent guardian use different leads. R4 consumed 5.099 ms on a short loaded miss.
# Round up, leave the normal executor a chance to release, and measure both paths again (R5 handoff).
GUARD_LEAD_S = .006
TAKEOVER_S = GUARD_LEAD_S + .0005
ALARM_RETRY_S = 2.0
STORE_WAIT_S = 2.0                   # a start, release or recovery waits this long for the store's mutex
MARK_WAIT_S = 0.050                  # a cleaner's lockout write waits at most this long; a failure never stops it
assert SILENT_BOUND_S <= 3 * FRAME_S + 1e-12 and ACK_S + TERMINATE_WAIT_S + 2 * POLL_S < STOP_BOUND_S
assert POLL_S < GUARD_LEAD_S < TAKEOVER_S < SLOT_S

WITNESS_MODES = ("query", "manual", "both")
BRANCHES = ("standing", "protected", "direct_repress", "guard_reverse")
APPROVAL_FIELDS = ("session", "approval", "key", "hit", "branch", "sample", "t_down", "expires", "hold_s")
EXECUTOR_STATES = ("idle", "pending", "holding", "stopped")
# Reasons a persistent lockout gives for a key that may still be down.
STUCK_REASONS = ("release_unconfirmed", "cleanup_unconfirmed", "supervisor_died", "executor_not_confirmed_dead",
                 "fence_failed")
RESERVED = ("who", "seq", "t", "kind")   # a journal's own fields: no record may overwrite them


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
        if start <= last["t_read_start"] or decide <= last["t_decide"]:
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
    if entity != auth.entity or anim != auth.anim or hit != m["hit"] or fight < 0 or play < 0:
        return "not_target"
    if m["hit"] not in auth.hits or m["branch"] not in auth.branches:
        return "not_authorized"
    if not 0 < m["hold_s"] or m["hold_s"] + SLOT_S + CLEANUP_BUDGET_S > auth.hold_cap_s:
        return "hold"
    if not m["t_down"] <= m["expires"]:
        return "window"
    if m["t_down"] < auth.valid_from:
        return "not_yet_valid"            # starting early is allowed; acting is not (A2_1_R2_Codex A5)
    if m["expires"] + m["hold_s"] + SLOT_S > auth.valid_until:
        return "authorization"
    return ""


def witness(device, mode, role, tag, attempt, result):
    """Evidence that the key is up after one release call. The target's own receipt is required (owner, 2026-12-21):
    the target window must report that its last edge is this very call, named by its attempt id, which is used once
    (owner, 2026-12-22: every release needs its own receipt; a receipt from an earlier call proves nothing). A zero
    from the system's key-state query cannot prove it alone (the same zero comes back when the query is refused), and
    two foreground readings around it cannot prove the foreground stayed. In `query` and `both` mode the query must
    agree as well."""
    try:
        fg1 = device.foreground()
        query = device.query() if mode != "manual" and fg1 == "target" else None
        fg2 = device.foreground()
        target = device.target()
        if not isinstance(target, dict) or not isinstance(target.get("down"), bool) or not (
                target.get("last") is None or isinstance(target["last"], dict)):
            raise ValueError("malformed target response")
        if query is not None and not integer(query):
            raise ValueError("malformed query response")
    except Exception as exc:  # no evidence either way
        return dict(ok=False, verdict="error", error=type(exc).__name__, query=None, fg=None, receiver=None,
                    result=result, attempt=attempt)
    last = target.get("last") or {}
    received = (not target["down"] and last.get("op") == "up" and last.get("role") == role
                and last.get("tag") == tag and attempt is not None and last.get("attempt") == attempt
                and integer(last.get("seq")) and last["seq"] >= 0 and integer(target.get("instance"))
                and last.get("instance") == target["instance"])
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
    return dict(ok=ok, verdict=verdict, query=query, fg=[fg1, fg2], receiver=target,
                result=result, attempt=attempt)


# ------------------------------------------------------------------------------------------------------------ journal


@contextmanager
def defer_flush(journal):
    """Keep event times and sequence numbers, but never wait for a trace write to send an emergency up."""
    if not isinstance(journal, Journal) or journal.pending is not None:
        yield
        return
    journal.pending = []
    try:
        yield
    finally:
        batch, journal.pending = journal.pending, None
        for row in batch:
            journal.emit(row)


class Journal:
    """Append-only JSON lines. Only an emergency section can defer its own flush."""

    def __init__(self, path, who, clock):
        self.path, self.who, self.clock, self.seq = Path(path), who, clock, 0
        self.pending = None
        self.stream = self.path.open("x", encoding="utf-8", newline="\n")

    def write(self, kind, **data):
        if set(data) & set(RESERVED):
            raise ValueError(f"journal fields {sorted(set(data) & set(RESERVED))} are the journal's own")
        record = {"who": self.who, "seq": self.seq, "t": self.clock(), "kind": kind, **data}
        self.seq += 1
        if self.pending is None:
            self.emit(record)
        else:
            self.pending.append(record)
        return record

    def emit(self, record):
        self.stream.write(json.dumps(record, allow_nan=False, sort_keys=True) + "\n")
        self.stream.flush()

    def close(self):
        self.stream.close()


class MemoryJournal:
    def __init__(self, who, clock):
        self.who, self.clock, self.records = who, clock, []

    def write(self, kind, **data):
        if set(data) & set(RESERVED):
            raise ValueError(f"journal fields {sorted(set(data) & set(RESERVED))} are the journal's own")
        record = json.loads(json.dumps({"who": self.who, "seq": len(self.records), "t": self.clock(), "kind": kind,
                                        **data}, allow_nan=False))
        self.records.append(record)
        return record

    @property
    def seq(self):
        return len(self.records)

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
    """True (running), False (proved gone) or None (the system will not say: never taken as a death)."""
    if not integer(pid) or not 0 < pid <= 0x7fffffff:
        return None
    if sys.platform == "win32":
        import _winapi
        try:
            handle = _winapi.OpenProcess(0x00100000, False, pid)       # SYNCHRONIZE
        except OSError as exc:
            return False if getattr(exc, "winerror", None) == 87 else None   # 87: no such process
        try:
            result = _winapi.WaitForSingleObject(handle, 0)
            return {0: False, 0x102: True}.get(result)
        finally:
            _winapi.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None


def identity(pid=None):
    """A process as the store records it: its id and, where the system gives it, its creation time, so that a later
    process reusing the id is not taken for it."""
    pid = os.getpid() if pid is None else pid
    created = None
    if sys.platform == "win32":
        from . import winproc
        created = winproc.created(pid)
    return dict(pid=pid, created=created)


def process_state(who):
    """True, False or None for a recorded identity. A record that cannot be read is unknown, never dead."""
    if not isinstance(who, dict):
        return None
    created = who.get("created")
    if created is not None and not (integer(created) and created > 0):
        return None
    alive = pid_alive(who.get("pid"))
    if alive is not True:
        return alive
    if who.get("created") is not None:
        now = identity(who["pid"])["created"]
        if now is not None and now != who["created"]:
            return False                   # the id belongs to a later process
    return True


class StoreBusy(TimeoutError):
    pass


class StateStore:
    """Per-machine execution state. One mutex (an operating-system lock on the MUTEX file, which is never deleted and
    which the system frees when its holder dies) makes every start, end, lockout write and recovery exclusive, so a
    recovery cannot delete a lock a start has just taken (A2_1_R2_Codex A4). A lockout or an unfinished session blocks
    every later start until the owner recovers; a recovery is refused while any process of the session holding the
    lock is alive or cannot be shown dead. Nothing here is ever sent anywhere."""
    LOCK, LOCKOUT, ACTIVE, USED, MUTEX = "LOCK", "LOCKOUT.json", "ACTIVE.json", "authorizations.jsonl", "MUTEX"

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _mutex(self, wait):
        fd = os.open(self.root / self.MUTEX, os.O_RDWR | os.O_CREAT)
        deadline = time.perf_counter() + wait
        try:
            while True:
                try:
                    if sys.platform == "win32":
                        import msvcrt
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.perf_counter() >= deadline:
                        raise StoreBusy("the state store is busy") from None
                    time.sleep(0.001)
            try:
                yield
            finally:
                if sys.platform == "win32":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _replace(self, name, value):
        tmp = self.root / (name + f".{os.getpid()}.{secrets.token_hex(4)}.tmp")
        tmp.write_text(json.dumps(value, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.root / name)

    def _read(self, name):
        path = self.root / name
        if not path.exists():
            return None
        text = path.read_text(encoding="utf-8")
        try:
            return json.loads(text) if text.strip() else {"unreadable": text}
        except ValueError:
            return {"unreadable": text}

    def _holder(self):
        value = self._read(self.LOCK)
        return value if isinstance(value, dict) and "unreadable" not in value else None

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

    def _session_state(self):
        """Whether any recorded process of the last session (the lock's holder and every process the active marker
        names) may still act: True, False (all shown gone, or none recorded) or None (cannot tell)."""
        holder = self._holder()
        procs = []
        if (self.root / self.LOCK).exists():
            if not holder or not isinstance(holder.get("session"), str) or not holder["session"]:
                return None
            procs.append(holder)
        active = self._read(self.ACTIVE)
        if (self.root / self.ACTIVE).exists():
            if not isinstance(active, dict) or not isinstance(active.get("procs"), dict):
                return None
            members = active["procs"]
            if not isinstance(active.get("session"), str) or not active["session"] or not (
                    integer(active.get("pid")) and active["pid"] > 0):
                return None
            if holder and holder["session"] != active["session"]:
                return None
            if "supervisor" not in members:
                if active.get("supervisor_released") is not True:
                    return None
            elif not isinstance(members["supervisor"], dict) or members["supervisor"].get("pid") != active["pid"]:
                return None
            procs.extend(members.values())
        states = [process_state(p) for p in procs]
        if any(s is True for s in states):
            return True
        return None if any(s is None for s in states) else False

    def acquire(self, auth, wait=STORE_WAIT_S):
        """Start a session: "" or why not. Holds the lock until release()."""
        try:
            with self._mutex(wait):
                if (self.root / self.LOCK).exists():
                    holder = self._holder()
                    return "locked" if holder and process_state(holder) is not False else "blocked:stale_lock"
                reasons = [r for r in self.blocked() if r != "locked"]
                if reasons:
                    return "blocked:" + ",".join(reasons)
                if self.used(auth.nonce_sha256):
                    return "authorization_reused"
                me = dict(identity(), session=auth.session)
                self._replace(self.LOCK, me)
                with (self.root / self.USED).open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps({"session": auth.session, "nonce_sha256": auth.nonce_sha256}) + "\n")
                self._replace(self.ACTIVE, {"session": auth.session, "pid": me["pid"], "procs": {"supervisor": me}})
                return ""
        except StoreBusy:
            return "blocked:store_busy"

    def register(self, session, role, pid, wait=STORE_WAIT_S):
        """Record another process of the session, so that no recovery runs while it may still act."""
        with self._mutex(wait):
            active = self._read(self.ACTIVE)
            if not (isinstance(active, dict) and active.get("session") == session):
                raise ValueError("no active session " + session)
            if role not in ("executor", "guardian") or role in active["procs"] or not integer(pid) or pid <= 0:
                raise ValueError("invalid process registration")
            active["procs"][role] = identity(pid)
            self._replace(self.ACTIVE, active)

    def release(self, session, clean, wait=STORE_WAIT_S):
        """End the session. Only a clean end removes the active marker; otherwise the marker keeps the session's
        other processes, which may still act, and drops the ending supervisor. The lock always goes."""
        with self._mutex(wait):
            active = self._read(self.ACTIVE)
            if isinstance(active, dict) and active.get("session") == session:
                members = active.get("procs")
                holder = self._holder()
                if not (isinstance(members, dict) and active.get("pid") == os.getpid()
                        and holder and holder.get("session") == session and holder.get("pid") == os.getpid()
                        and members.get("supervisor") == holder):
                    raise ValueError("cannot establish session ownership")
                if clean:
                    if any(process_state(p) is not False for role, p in members.items() if role != "supervisor"):
                        raise ValueError("a registered process may still be active")
                    (self.root / self.ACTIVE).unlink()
                elif isinstance(active.get("procs"), dict) and "supervisor" in active["procs"]:
                    del active["procs"]["supervisor"]
                    active["supervisor_released"] = True
                    self._replace(self.ACTIVE, active)
            holder = self._holder()
            if holder and holder.get("session") == session:
                (self.root / self.LOCK).unlink()

    def lockout(self, session, who, reason, detail=None, wait=MARK_WAIT_S):
        with self._mutex(wait):
            value = self._read(self.LOCKOUT)
            if not (isinstance(value, dict) and isinstance(value.get("entries"), list)):
                value = {"entries": [], "unreadable": value} if value else {"entries": []}
            value["entries"].append(dict(session=session, who=who, reason=reason, detail=detail,
                                         t=time.perf_counter()))
            self._replace(self.LOCKOUT, value)

    def entries(self, wait=STORE_WAIT_S):
        with self._mutex(wait):
            value = self._read(self.LOCKOUT)
        if value is None:
            return []
        if not isinstance(value.get("entries"), list):
            raise ValueError("lockout file unreadable")
        return value["entries"]

    def recover(self, note, wait=STORE_WAIT_S):
        """The owner has pressed and released the dedicated key with the target in front, and says what they did.
        Refused while any recorded process of the session holding the lock is alive or of unknown state."""
        if not isinstance(note, str) or not note.strip():
            raise ValueError("say what was done to recover")
        with self._mutex(wait):
            state = self._session_state()
            if state is not False:
                record = self._holder() or self._read(self.ACTIVE)
                who = record.get("session") if isinstance(record, dict) else None
                raise ValueError(f"session {who} is still active" if state else
                                 f"session {who}: cannot show that its processes are gone (inspect the folder)")
            cleared = {}
            for name in (self.LOCK, self.LOCKOUT, self.ACTIVE):
                if (self.root / name).exists():
                    cleared[name] = self._read(name)
            if cleared:
                history = self.root / "recovered"
                history.mkdir(exist_ok=True)
                stamp = time.strftime("%Y%m%d-%H%M%S")
                (history / f"{stamp}-{os.getpid()}-{secrets.token_hex(4)}.json").write_text(
                    json.dumps({"note": note.strip(), "cleared": cleared}, indent=2) + "\n", encoding="utf-8")
                for name in cleared:
                    (self.root / name).unlink()
            return sorted(cleared)


# ------------------------------------------------------------------------------------------------------- cleaner


def gate_proof(device, answer, session, role, op, gen=None):
    """Return the matching device row. A bare acknowledgement cannot prove an operation."""
    if not isinstance(answer, dict) or not integer(answer.get("seq")) or answer["seq"] < 0:
        return False
    row = device.proof(answer["seq"])
    if not isinstance(row, dict) or any(row.get(k) != v for k, v in (
            ("session", session), ("role", role), ("op", op), ("seq", answer["seq"]))):
        return False
    if op == "fence":
        return row if answer.get("fenced") is True else False
    if integer(answer.get("revoked")) and answer["revoked"] == row.get("min_gen") == row.get("gen") == gen:
        return row
    return False


class Cleaner:
    """Releases the key for an executor that is gone or being terminated.

    It first fences the executor on the device, so that no press of the old session can land any more, even one
    already handed to the device service, and takes only the device's own answer as proof. The provisional up precedes
    termination, all file work and death confirmation. A proven fence prevents a later down. A release sent while
    the executor might still run is provisional; a final one follows the confirmed death. If the fence was not
    confirmed, the run is alarmed for good and the final release waits until every press the executor was given is
    past its deadline, after which the device refuses it. After an alarm the cleaner keeps waiting; only a confirmed
    death ends its responsibility. A failed lockout write never stops a cleanup: it is retried and the session can
    no longer end clean."""

    def __init__(self, who, auth, device, journal, clock, store, read_records):
        self.who, self.auth, self.device, self.j, self.clock = who, auth, device, journal, clock
        self.store, self.read_records = store, read_records
        self.reason, self.t0, self.alarm, self.done = "", None, None, False
        self.fenced = None
        self.receiver_held = False
        self.pending_approval = None
        self.dead_at = None
        self.sent_provisional = False
        self.records = []
        self.markers = []
        self.unsaved = []
        self.final_status = None
        self.attempts = 0

    @property
    def provisional(self):
        return self.sent_provisional or None

    def rescue(self, press_seq, terminate, seen=None):
        """Guardian timer. Compare, fence and send the provisional up in one receiver transaction.
        No process wait, tail read or local journal flush on the critical path to the first up.
        An already-neutral or different press is a no-op, even if we woke late.
        """
        now = self.clock()
        attempt = f"{self.auth.session}:{self.who}:provisional:timer-{press_seq}"
        answer = self.device.rescue(press_seq, attempt, seen)
        if answer is None:
            return False
        self._witness(False, attempt, now, self.clock(), answer["result"])
        self.start("guardian_deadline", now, terminate, rescue=answer)
        return True

    def start(self, reason, now, terminate, *, rescue=None):
        if self.t0 is not None:
            return
        self.reason, self.t0 = reason, now
        with defer_flush(self.j):
            self._intervene(reason, terminate, rescue)

    def _intervene(self, reason, terminate, rescue):
        answer = None
        proof = None
        try:
            answer = self.device.fence() if rescue is None else rescue
            proof = gate_proof(self.device, answer, self.auth.session, self.who, "fence")
            self.fenced = bool(proof)
            self.receiver_held = bool(proof and proof.get("may_hold"))
            error = None if self.fenced else f"answer:{answer!r}"[:80]
        except Exception as exc:          # refused, broken pipe or lost answer: never proof of a fence
            self.fenced, error = False, "error:" + type(exc).__name__
        self.j.write("fence", reason=reason, fenced=self.fenced, error=error,
                     device_seq=answer.get("seq") if self.fenced else None)
        if not self.fenced:
            self.mark("fence_failed", dict(error=error))
        # Once fenced the receiver's snapshot is sufficient. Even a call not yet
        # acknowledged by the executor is visible there. Cover unlanded in-flight
        # intents too, without opening either peer's journal.
        pending = self.pending_approval and proof and proof.get("press_tag") != self.pending_approval
        need = not self.fenced or (rescue is None and (self.receiver_held or bool(pending)))
        early = self._send_up(False) if need else None
        try:
            error = terminate()
        except Exception as exc:
            error = "error:" + type(exc).__name__
        self.j.write("terminate", reason=reason, error=error)
        if rescue is None or early:
            self.j.write("cleanup", final=False, state="receiver", torn=None, need=need)
        if early:
            self._witness(False, *early)

    def progress(self, now, dead):
        """One look at the executor's handle. Returns "done", "waiting" or "alarm" (once)."""
        if self.done:
            return "done"
        if dead:
            if self.dead_at is None:
                self.dead_at = now
                self.j.write("executor_dead", waited=now - self.t0, late=self.sent_provisional)
            latest = None if self.fenced else self._latest_deadline()
            if latest is None or now > latest:
                self._release(final=True)
                self.done = True
                self.retry_marks()
                return "done"
        if self.alarm is None and now - self.t0 > DEATH_CONFIRM_S:
            self.alarm = now
            self.j.write("alarm", reason="executor_not_confirmed_dead")
            self.mark("executor_not_confirmed_dead", None)
            self.retry_marks()
            return "alarm"
        return "waiting"

    def _latest_deadline(self):
        # No untrusted tail (including a complete-looking empty one) can shorten this bound.
        # At death no more requests can originate. A valid observation can lead its receiver
        # by at most SKEW_S and authorizes no more than one slot. The device checks expiry.
        return self.dead_at + SKEW_S + SLOT_S

    def _release(self, final):
        # If we already owe a final up, do not let even the forensic read delay it.
        early = final and (self.sent_provisional or not self.fenced)
        if early:
            self._witness(True, *self._send_up(True))
        try:
            records, torn = self.read_records()
            state = hold_state(by_time(records, self.records), torn)
        except Exception as exc:
            records, torn = [], True
            self.j.write("cleanup_read_failed", error=type(exc).__name__)
            self.mark("cleanup_read_failed", None)
            state = hold_state([], True)
        need = state["needs_release"] or self.receiver_held or not self.fenced or (final and self.sent_provisional)
        self.j.write("cleanup", final=final, state=state["state"], torn=torn, need=need)
        if not need:
            if final:
                self.final_status = "nothing_held" if state["state"] == "idle" else state["state"]
            return
        if not early:
            self._witness(final, *self._send_up(final))

    def _send_up(self, final):
        self.attempts += 1
        attempt = f"{self.auth.session}:{self.who}:{'final' if final else 'provisional'}:{self.attempts}"
        t0 = self.clock()
        try:
            result = self.device.up(tag="cleanup", attempt=attempt)
        except Exception as exc:
            result = "error:" + type(exc).__name__
        return attempt, t0, self.clock(), result

    def _witness(self, final, attempt, t0, t1, result):
        ev = witness(self.device, self.auth.witness, self.who, "cleanup", attempt, result)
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
        """A persistent lockout. The marker counts from here (no clean end), whether or not the write succeeds."""
        if reason in self.markers:
            return
        self.markers.append(reason)
        # ACTIVE blocks restart already. A lock wait or slow filesystem must not precede
        # the independent releases. Flush after the final attempt or the death timeout.
        self.unsaved.append((reason, detail))

    def _save(self, reason, detail):
        try:
            self.store.lockout(self.auth.session, self.who, reason, detail, wait=0)
        except Exception as exc:
            self.j.write("persist_failed", reason=reason, error=type(exc).__name__)
            return False
        self.j.write("persist", reason=reason)          # written after the store, so the record proves the file
        return True

    def retry_marks(self):
        for reason, detail in list(self.unsaved):
            if self._save(reason, detail):
                self.unsaved.remove((reason, detail))
