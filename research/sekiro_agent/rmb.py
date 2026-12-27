"""A2.2. One synthetic right-button transaction. No selectable device or window API.

The target is a single-writer actor. Its input is immutable test data, including
route changes. It owns both the last admission check and the one recovery slot.
No caller can supply an output function. All times are monotonic seconds.
"""
from dataclasses import asdict, dataclass
from enum import Enum
from threading import Lock

from . import protocol as P

FORMAT = "a2.2-memory-v2"
CLEANERS = ("supervisor", "guardian")
ROLES = ("executor",) + CLEANERS
KEY = (1, 1120830, 7, 3004, 1)


def _key(key):
    return (type(key) is tuple and len(key) == 5 and all(P.integer(i) and i >= 0 for i in key)
            and key[1] == 1120830 and key[3:] == (3004, 1))


@dataclass(frozen=True)
class Target:
    """Synthetic identifiers. A reused window number is not the same instance."""
    window: int
    pid: int
    created: int
    epoch: int

    def valid(self):
        return all(P.integer(x) and x > 0 for x in (self.window, self.pid, self.created, self.epoch))


@dataclass(frozen=True)
class Grant:
    session: str
    target: Target
    key: tuple
    start: float
    end: float
    hold_cap_s: float = .100
    stage: str = FORMAT
    backend: str = "memory"
    button: str = "right"

    def __post_init__(self):
        if not (type(self.session) is str and self.session.isalnum() and 4 <= len(self.session) <= 64
                and type(self.target) is Target and self.target.valid() and _key(self.key)
                and all(P.finite(x) for x in (self.start, self.end, self.hold_cap_s))
                and 0 <= self.start < self.end and P.SLOT_S + P.CLEANUP_BUDGET_S < self.hold_cap_s < .200
                and (self.stage, self.backend, self.button) == (FORMAT, "memory", "right")):
            raise ValueError("invalid memory-only grant")


@dataclass(frozen=True)
class Route:
    target: Target
    at: float
    foreground: bool = True
    client: bool = True
    capture: str = "none"
    menu: bool = False
    overlay: bool = False
    swapped: bool = False
    exclusive: bool = True

    def safe(self, grant, now):
        return (type(self.target) is Target and self.target.valid() and self.target == grant.target
                and P.finite(self.at) and self.at <= now <= self.at + P.SLOT_S
                and self.foreground is True and self.client is True and self.capture in ("none", "self")
                and self.menu is False and self.overlay is False and self.swapped is False and self.exclusive is True)


@dataclass(frozen=True)
class Approval:
    session: str
    sample: int
    key: tuple
    tag: str
    planned: float
    expires: float
    hold_s: float

    def valid(self, grant, sample, start, now):
        return (self.session == grant.session and _key(self.key) and self.key == grant.key
                and P.integer(self.sample) and self.sample == sample
                and type(self.tag) is str and self.tag.isalnum() and 0 < len(self.tag) <= 64
                and all(P.finite(t) for t in (self.planned, self.expires, self.hold_s))
                and grant.start <= start <= self.planned <= self.expires <= start + P.SLOT_S
                and start <= now <= self.expires and 0 < self.hold_s
                and self.hold_s + P.SLOT_S + P.CLEANUP_BUDGET_S <= grant.hold_cap_s
                and self.expires + self.hold_s + P.SLOT_S <= grant.end)


def from_decision(grant, row):
    """Translate one actual dry-run decision, never a real or retrospectively labelled hit."""
    p = row.get("plan")
    if not (row.get("sent") is False and row.get("kind") == "decision" and row.get("stop") == ""
            and row.get("blocked") == [] and row.get("reason") == "simulated"
            and isinstance(p, dict) and p.get("branch") == "standing"
            and type(row.get("key")) is list and _key(tuple(row["key"])) and row["key"] == list(grant.key)
            and type(p.get("key")) in (tuple, list) and _key(tuple(p["key"])) and tuple(p["key"]) == grant.key):
        raise ValueError("not an approved synthetic first hit")
    t, sample = row["checked_at"], row["sample"]
    if not (P.integer(sample) and sample >= 0 and P.finite(t, row.get("t"), p.get("earliest"),
                                                           p.get("down"), p.get("up"), p.get("latest"))
            and p["earliest"] <= p["down"] <= t <= p["latest"] and p["up"] > p["down"]
            and grant.start <= row["t"] <= t <= row["t"] + P.SLOT_S):
        raise ValueError("outside the plan")
    return Approval(grant.session, sample, grant.key, f"a{sample}", t,
                    min(p["latest"], row["t"] + P.SLOT_S), p["up"] - p["down"])


def local_due(grant, approval, call):
    return min(call + approval.hold_s + P.SLOT_S, call + grant.hold_cap_s, grant.end)


@dataclass(frozen=True)
class Watch:
    """Copied to each cleaner before down. No query or log read on wake."""
    role: str
    approval: Approval
    due: float

    @classmethod
    def arm(cls, role, grant, approval):
        if role not in CLEANERS:
            raise ValueError("only cleaners can arm")
        return cls(role, approval, local_due(grant, approval, approval.planned))

    def wake(self, progress=None, stop=None):
        limit = self.due if progress is None else min(self.due, progress + P.SILENT_BOUND_S)
        if stop is not None:
            limit = min(limit, stop + P.STOP_BOUND_S)
        return limit - (P.TAKEOVER_S if self.role == "supervisor" else P.GUARD_LEAD_S)


@dataclass(frozen=True)
class Snapshot:
    session: str
    target: Target
    at: float
    revision: int
    owner: str | None
    route: Route
    publication: int


@dataclass(frozen=True)
class Attempt:
    session: str
    tag: str
    role: str
    index: int
    revision: int
    at: float


class Outcome(Enum):
    """Only the synthetic transport can attest to a pre-submit rejection."""
    RECEIVED = "received"
    REJECTED = "not_submitted"
    UNKNOWN = "unknown"
    LOST_REPLY = "lost_reply"
    BLOCKED = "in_flight"


class NotSubmitted(OSError):
    """The memory transport alone can attest to failure before submission."""


def first_fault():
    """Inject a specific pre-submit exception, never infer non-delivery from OSError."""
    raise NotSubmitted("memory handoff failed before enqueue")


class Receiver:
    """In-memory test target. Timeouts never invoke a synchronous query.

    A single mailbox serializes lifecycle and route changes. The release claim is
    also nonblocking for two concurrent cleaners. Never wait with this lock held.
    """

    def __init__(self, grant):
        if type(grant) is not Grant:
            raise ValueError("A2.2 grant required")
        self.grant = grant
        self.events = []
        self.receipts = []
        self.control_receipts = []
        self.now = grant.start
        self.sample = self.progress = self.executor_at = None
        self.advanced = False
        self.stop_at = self.locked = None
        self.approval = self.route = self.owner = self.down_at = None
        self.revision = 0
        self.publication = self.rejected_publication = 0
        self.ready = {}
        self.started = self.closed = self.manual = False
        self.reserved = self.inflight = None
        self.attempts = 0
        self.retryable = False
        self.claim = Lock()
        self._record("open", grant=asdict(grant))

    def _record(self, kind, **fields):
        self.events.append(dict(n=len(self.events), t=self.now, kind=kind, **fields))

    def _time(self, now):
        if self.closed:
            raise RuntimeError("sealed receiver")
        if not P.finite(now) or now < self.now:
            self._lock("clock", manual=True)
            raise ValueError("invalid clock")
        self.now = now

    def _lock(self, reason, manual=False, origin=None):
        when = self.now if origin is None else origin
        if self.stop_at is None or when < self.stop_at:
            self.stop_at = when
            self._record("stop", reason=reason, origin=when)
        if not self.locked:
            self.locked = reason
            self._record("locked", reason=reason)
        if manual and not self.manual:
            self.manual = True
            self._record("alarm", reason=reason)

    def stop(self, now, reason, origin=None):
        self._time(now)
        if origin is not None and not (P.finite(origin) and self.grant.start <= origin <= now):
            self._lock("unknown_origin", manual=True)
            return
        self._lock(reason, origin=origin)

    def observe(self, now, route):
        """Receiver publishes a read-only view, independent of the request/reply channel."""
        self._time(now)
        if (type(route) is not Route or not route.safe(self.grant, now)
                or (self.route and route.at < self.route.at)):
            self.route = None
            self.revision += 1
            self._record("bad_route")
            self._lock("route", manual=True)
            return None
        self.route = route
        self.publication += 1
        return self.snapshot()

    def snapshot(self):
        if self.route is not None:
            return Snapshot(self.grant.session, self.grant.target, self.route.at, self.revision,
                            self.owner, self.route, self.publication)

    def _trusted(self, view):
        return (not self.manual and type(view) is Snapshot and view == self.snapshot()
                and type(view.target) is Target and view.target.valid() and P.integer(view.revision)
                and P.integer(view.publication)
                and type(view.route) is Route and view.route.safe(self.grant, self.now))

    def heartbeat(self, now, session, sample, start, *, ok=True, advanced=True):
        self._time(now)
        if self.locked:
            return False
        if (session != self.grant.session or not P.integer(sample) or sample < 0 or ok is not True
                or type(advanced) is not bool or not P.finite(start)
                or not self.grant.start <= start <= now < self.grant.end or now > start + P.LEASE_S
                or (self.sample is not None and (sample <= self.sample or start <= self.progress
                                                or now > self.progress + P.LEASE_S))):
            self._lock("heartbeat")
            return False
        self.sample, self.progress, self.advanced = sample, start, advanced
        self._record("heartbeat", sample=sample, start=start, advanced=advanced)
        if self.approval and self.down_at is None:
            self._lock("superseded")
        return not self.locked

    def status(self, now, sent):
        self._time(now)
        if self.locked or self.executor_at is None:
            return False
        if not (P.finite(sent) and self.executor_at < sent <= now <= self.executor_at + P.HOLD_SILENT_S):
            self._lock("executor_silent")
            return False
        self.executor_at = sent
        self._record("status", sent=sent)
        return True

    def prepare(self, now, approval):
        self._time(now)
        if self.locked or self.approval is not None:
            return False
        if (self.sample is None or not self.advanced or type(approval) is not Approval
                or not approval.valid(self.grant, self.sample, self.progress, now)
                or not self._trusted(self.snapshot())):
            self._lock("denied")
            return False
        self.approval = approval   # consume the single budget even on later cancellation
        self.executor_at = now
        self._record("register", approval=asdict(approval))
        return True

    def arm(self, now, watch):
        self._time(now)
        a = self.approval
        if self.locked or self.started:
            return False
        if (not a or type(watch) is not Watch or watch.role not in CLEANERS
                or watch != Watch.arm(watch.role, self.grant, a) or now > a.expires
                or watch.role in self.ready):
            self._lock("bad_arm")
            return False
        self.ready[watch.role] = watch
        self._record("armed", role=watch.role, due=watch.due)
        return True

    def _admit(self, approval, view):
        return (not self.locked and self.approval is not None and self.approval == approval
                and type(approval) is Approval and self.advanced and approval.planned <= self.now
                and approval.valid(self.grant, self.sample, self.progress, self.now)
                and len(self.ready) == 2 and self._trusted(view) and view.owner is None
                and all(self.now < w.wake(min(self.progress, self.executor_at)) for w in self.ready.values()))

    def begin(self, now, approval, view):
        self._time(now)
        if self.started or not self._admit(approval, view):
            self._lock("down_denied")
            return False
        self.started = True
        self._record("down_check", tag=approval.tag, revision=self.revision)
        return True

    def down(self, now, approval, view, *, lose_reply=False):
        """Final receiver-side gate. No cached approval survives a newer sample."""
        self._time(now)
        if not self.started or self.down_at is not None or not self._admit(approval, view):
            self._lock("commit_denied")
            return False
        self._record("call", edge="down", role="executor", index=0, tag=approval.tag)
        self.down_at = now
        self.owner = approval.tag
        self._edge("down", "executor", 0)
        if lose_reply:
            self._lock("down_reply_lost")
            return False
        self._record("ack", index=0)
        return True

    def _edge(self, edge, role, index):
        self._record("submitted", index=index)
        self.revision += 1
        receipt = dict(edge=edge, role=role, index=index, session=self.grant.session,
                       tag=self.approval.tag, revision=self.revision, route=asdict(self.route))
        inbox = self.receipts if self.route.target == self.grant.target else self.control_receipts
        inbox.append(dict(t=self.now, **receipt))
        self._record("received", **receipt)
        self._record("returned", index=index)

    def tick(self, now):
        """Called by the mailbox even if all producers except one have stopped."""
        self._time(now)
        self._overdue()
        if self.approval and not self.locked and self.down_at is None and now > self.approval.expires:
            self._lock("expired")

    def _overdue(self):
        if not self.locked and self.approval:
            if self.now > self.progress + P.LEASE_S:
                self._lock("lease")
            elif self.now > self.executor_at + P.HOLD_SILENT_S:
                self._lock("executor_silent")

    def _retry_open(self):
        due = min(local_due(self.grant, self.approval, self.down_at), self.stop_at + P.STOP_BOUND_S,
                  min(self.progress, self.executor_at) + P.SILENT_BOUND_S)
        if self.now >= due:
            self._record("held_past_retry", due=due)
            self._lock("retry_expired", manual=True)
            return False
        return True

    def reserve(self, now, role, view, watch=None):
        """At most one initial up, then one cleaner-only retry after proven rejection."""
        if not self.claim.acquire(blocking=False):
            return None
        try:
            self._time(now)
            if not self.owner or self.manual or self.inflight is not None:
                return None
            if role not in ROLES or (role != "executor" and (
                    type(watch) is not Watch or watch != self.ready.get(role))):
                return None
            if self.attempts and (not self.retryable or role == "executor" or self.attempts >= 2):
                return None
            self._overdue()
            if role == "executor":
                if self.locked or now < self.down_at + self.approval.hold_s:
                    return None
            elif not self.locked:
                if now < watch.wake(min(self.progress, self.executor_at)):
                    return None
                self._lock("watchdog")
            if not self._trusted(view) or view.owner != self.approval.tag:
                self._lock("ownership_unknown", manual=True)
                return None
            if self.attempts:
                if view.at < self.rejected_at or view.publication <= self.rejected_publication:
                    self._lock("no_fresh_witness", manual=True)
                    return None
                if not self._retry_open():
                    return None
            self.attempts += 1
            self.retryable = False
            self.inflight = Attempt(self.grant.session, self.owner, role, self.attempts, self.revision, now)
            self._record("claim", **asdict(self.inflight), witness=asdict(view))
            return self.inflight
        finally:
            self.claim.release()

    def complete(self, now, attempt, result=Outcome.RECEIVED):
        """Consume a claim exactly once. Unknown submission is never retryable."""
        self._time(now)
        if attempt is None or self.inflight is not attempt or self.reserved is attempt:
            return False
        self.reserved = attempt
        if (not self._trusted(self.snapshot()) or self.owner != attempt.tag
                or self.revision != attempt.revision):
            self._lock("route_changed", manual=True)
            return False
        role, index = attempt.role, attempt.index
        if index == 2 and not self._retry_open():
            return False
        if role == "executor" and self.locked:
            self._lock("revoked_inflight", manual=True)
            return False
        self._record("call", edge="up", role=role, index=index, tag=attempt.tag)
        if result is Outcome.REJECTED:
            self.inflight = None
            self.rejected_at = now
            self.rejected_publication = self.publication
            self.retryable = index == 1
            self._record("not_submitted", index=index, publication=self.publication)
            self._lock("rejected", manual=not self.retryable)
            return False
        if result is Outcome.BLOCKED:
            self._lock("in_flight", manual=True)
            return False
        if result not in (Outcome.RECEIVED, Outcome.LOST_REPLY):
            self._lock("submission_unknown", manual=True)
            return False
        self.inflight = self.owner = None
        self._edge("up", role, index)
        if result is Outcome.LOST_REPLY:
            self._lock("reply_lost")
            return False
        self._record("ack", index=index)
        return True

    def pre_submit_failure(self, now, token):
        try:
            first_fault()
        except NotSubmitted:
            return self.complete(now, token, Outcome.REJECTED)
        except OSError:
            return self.complete(now, token, Outcome.UNKNOWN)

    def finish(self, now):
        self._time(now)
        if self.inflight or self.owner:
            self._lock("still_held", manual=True)
        if not self.locked and self.down_at is None:
            self._lock("no_press")
        self._record("end", held=self.owner is not None, locked=bool(self.locked), manual=self.manual)
        self.closed = True
        return list(self.events)
