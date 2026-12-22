"""A2.1: the executor protocol, its time limits, the hold journal and the evidence for a release.

Nothing here can send input or touch the game. A2.1's only output is a simulated key (simdevice.py). Every time is a
time.perf_counter() reading, one clock that all processes on the machine share.
"""
from dataclasses import asdict, dataclass, fields
import json
import math
import os
from pathlib import Path
import time

FORMAT = "a2.1-sim-v1"

# Proposals from A2_NEXT_DESIGN.md sections 4-5 and the review. None of them is calibrated.
SLOT_S = 1 / 120                     # S, one 120 Hz read
FRAME_S = 1 / 60                     # F, one game frame
LEASE_S = 3 * SLOT_S                 # a lease lasts three slots past the start of its observation
STOP_BOUND_S = 2 * FRAME_S           # stop, death or takeover signal -> release done
SILENT_BOUND_S = LEASE_S + FRAME_S   # last valid heartbeat or executor status -> release done, under silence
ACK_S = SLOT_S                       # an executor that has not answered a stop by then is terminated
EXECUTOR_SILENT_S = LEASE_S          # no message from the executor this long counts as hung
TERMINATE_WAIT_S = SLOT_S            # wait this long for a terminated executor's death, then release provisionally
DEATH_CONFIRM_S = 5.0                # no confirmed death by then: alarm, manual recovery
SHUTDOWN_S = 1.0                     # an executor told to exit after a lockout gets this long
POLL_S = 0.002                       # how often a waiting process looks at the stop file and its peers
MAX_AGE_S = 0.050                    # an observation older than this when its heartbeat arrives renews nothing (A1)
SKEW_S = 0.002                       # another process's reading of the shared clock may run this far ahead
QUERY_DOWN = 0x8000                  # the high bit of a key-state reading: the key is down
assert SILENT_BOUND_S <= 3 * FRAME_S + 1e-12 and ACK_S + TERMINATE_WAIT_S + 2 * POLL_S < STOP_BOUND_S

WITNESS_MODES = ("query", "manual", "both")
BRANCHES = ("standing", "protected", "direct_repress", "guard_reverse")
APPROVAL_FIELDS = ("session", "approval", "key", "hit", "branch", "sample", "t_down", "expires", "hold_s")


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
    hold_cap_s: float = 0.100         # absolute hold limit, shorter than the 0.2 s raise window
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
            problems.append("A2.1 runs only against the simulated device")
        if not (isinstance(self.session, str) and self.session.isalnum() and 4 <= len(self.session) <= 40):
            problems.append("session must be a short alphanumeric alias")
        if not (isinstance(self.nonce_sha256, str) and len(self.nonce_sha256) == 64):
            problems.append("nonce digest")
        times = (self.valid_from, self.valid_until, self.hold_cap_s, self.release_gap_s)
        if not finite(*times) or self.valid_until <= self.valid_from:
            problems.append("validity")
        if not (isinstance(self.budget, int) and 1 <= self.budget <= 2):
            problems.append("budget is one or two presses")
        if not (self.hits and set(self.hits) <= {1, 2} and len(set(self.hits)) == len(self.hits)):
            problems.append("hits")
        if not (self.branches and set(self.branches) <= set(BRANCHES)):
            problems.append("branches")
        if not 0 < self.hold_cap_s < 0.200:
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


def finite(*values):
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values)


def heartbeat_problem(hb, received, last_seq, last_sample):
    """Why a heartbeat renews nothing, or "". It renews on a finished read and arbitration, whether or not the game
    drew a new frame: `advanced` only says whether the target play moved, which approvals need and leases do not."""
    try:
        seq, sample = hb["seq"], hb["sample"]
        start, read, decide = hb["t_read_start"], hb["t_read_end"], hb["t_decide"]
        ok, advanced = hb["ok"], hb["advanced"]
    except (KeyError, TypeError):
        return "malformed"
    if not (isinstance(seq, int) and isinstance(sample, int) and isinstance(ok, bool) and isinstance(advanced, bool)
            and finite(start, read, decide, received)):
        return "malformed"
    if seq <= last_seq:
        return "old_seq"
    if sample <= last_sample:
        return "old_sample"
    if not start <= read <= decide <= received + SKEW_S:
        return "clock"
    if received - start > MAX_AGE_S:
        return "stale"
    return ""


def approval_shape(m):
    try:
        ok = (all(k in m for k in APPROVAL_FIELDS) and isinstance(m["approval"], str) and 0 < len(m["approval"]) <= 64
              and isinstance(m["key"], list) and len(m["key"]) == 5
              and all(isinstance(v, int) and not isinstance(v, bool) for v in m["key"])
              and isinstance(m["hit"], int) and isinstance(m["sample"], int) and m["branch"] in BRANCHES
              and finite(m["t_down"], m["expires"], m["hold_s"]))
    except TypeError:
        ok = False
    return ok


def witness(device, mode, fg_before, result, continuous):
    """Evidence that the key is up after a release. A zero key-state reading cannot prove it alone: the same zero
    comes back when the query itself is refused (another desktop, or a foreground window of higher integrity). So it
    counts only when the target was in the foreground both before and after it, the release call itself went out
    while the target was in front, and nothing took the foreground away during the hold."""
    fg1 = device.foreground()
    query = device.query() if mode != "manual" and fg1 == "target" else None
    fg2 = device.foreground()
    bracketed = fg1 == "target" and fg2 == "target"
    if query is None:
        verdict = "not_queried" if mode == "manual" else "unknown"
    elif query & QUERY_DOWN:
        verdict = "still_down"
    elif bracketed:
        verdict = "up"
    else:
        verdict = "unknown"
    ok = (result == 1 and continuous and fg_before == "target" and bracketed
          and (verdict == "up" if mode != "manual" else verdict == "not_queried"))
    return dict(ok=ok, verdict=verdict, query=query, fg=[fg_before, fg1, fg2], continuous=continuous, result=result)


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


class StateStore:
    """Per-machine execution state. A lockout or an unfinished session here blocks every later start until the owner
    runs the recovery. Files are replaced atomically; nothing here is ever sent anywhere."""
    LOCKOUT, ACTIVE, USED = "LOCKOUT.json", "ACTIVE.json", "authorizations.jsonl"

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _replace(self, name, value):
        tmp = self.root / (name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(value, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.root / name)

    def blocked(self):
        reasons = []
        if (self.root / self.LOCKOUT).exists():
            reasons.append("lockout")
        if (self.root / self.ACTIVE).exists():
            reasons.append("unfinished_session")
        return reasons

    def used(self, nonce_sha256):
        path = self.root / self.USED
        return path.exists() and any(json.loads(line)["nonce_sha256"] == nonce_sha256
                                     for line in path.read_text(encoding="utf-8").splitlines() if line)

    def begin(self, auth):
        with (self.root / self.USED).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"session": auth.session, "nonce_sha256": auth.nonce_sha256}) + "\n")
        self._replace(self.ACTIVE, {"session": auth.session, "pid": os.getpid()})

    def finish(self, session):
        path = self.root / self.ACTIVE
        if path.exists() and json.loads(path.read_text(encoding="utf-8")).get("session") == session:
            path.unlink()

    def lockout(self, session, who, reason, detail=None):
        path = self.root / self.LOCKOUT
        value = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"entries": []}
        value["entries"].append(dict(session=session, who=who, reason=reason, detail=detail, t=time.perf_counter()))
        self._replace(self.LOCKOUT, value)

    def recover(self, note):
        """The owner has pressed and released the dedicated key with the target in front, and says so."""
        cleared = {}
        for name in (self.LOCKOUT, self.ACTIVE):
            path = self.root / name
            if path.exists():
                cleared[name] = json.loads(path.read_text(encoding="utf-8"))
        if cleared:
            history = self.root / "recovered"
            history.mkdir(exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            (history / f"{stamp}-{os.getpid()}.json").write_text(
                json.dumps({"note": note, "cleared": cleared}, indent=2) + "\n", encoding="utf-8")
            for name in cleared:
                (self.root / name).unlink()
        return sorted(cleared)


# ------------------------------------------------------------------------------------------------------- cleaner


class Cleaner:
    """Releases the key for an executor that is gone or being terminated. Termination is asynchronous: until the
    process's death is confirmed it can still finish a press it had already checked. A release sent before that is
    provisional, and a final one always follows the confirmed death."""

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
        self.j.write("terminate", reason=reason)
        terminate()

    def progress(self, now, dead):
        """One look at the executor's handle. Returns "done", "waiting" or "alarm"."""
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
        fg = self.device.foreground()
        t0 = self.clock()
        try:
            result = self.device.up(tag="cleanup")
        except Exception as exc:  # the device itself failed: no evidence either way
            result = "error:" + type(exc).__name__
        t1 = self.clock()
        ev = witness(self.device, self.auth.witness, fg, result, True)
        status = "confirmed" if ev["ok"] else "unconfirmed"
        self.records.append(self.j.write("cleanup_release", t_call=t0, t_return=t1, provisional=not final,
                                         status=status, **ev))
        if final:
            self.final_status = status
            if status != "confirmed":
                self.mark("cleanup_unconfirmed", dict(ev))
        else:
            self.sent_provisional = True

    def mark(self, reason, detail):
        self.markers.append(reason)
        self.j.write("persist", reason=reason)
        self.store.lockout(self.auth.session, self.who, reason, detail)

    def _mark(self, reason, detail):
        self.markers.append(reason)
        self.j.write("persist", reason=reason)
        self.store.lockout(self.auth.session, self.who, reason, detail)
