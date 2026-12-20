"""A sample-driven arbiter and a virtual guard button. There is no device backend."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Edge:
    kind: str
    key: tuple
    at: float
    reason: str
    release_at: float | None = None


class DryExecutor:
    """A simulated timer, advanced by the observation clock. Never wait for a reaction to release."""

    def __init__(self):
        self.held = None
        self.last_up = None

    def start(self, plan, now):
        if self.held is not None:
            raise RuntimeError("overlapping simulated presses")
        self.held = Edge("sim_down", plan.key, now, plan.branch, now + (plan.up - plan.down))
        return self.held

    def advance(self, now, cancel=""):
        held = self.held
        if not held or (not cancel and now < held.release_at):
            return []
        due = now >= held.release_at
        self.last_up = held.release_at if due else max(now, held.at)
        self.held = None
        return [Edge("sim_up", held.key, self.last_up, "timer" if due else cancel)]


class Arbiter:
    """No future callback can press: each proposal lives for just one fresh observation."""

    def __init__(self, profile):
        self.profile = profile
        self.executor = DryExecutor()
        self.used = set()
        self.stopped = ""

    def stop(self, now, reason):
        self.stopped = self.stopped or reason
        return self.executor.advance(now, self.stopped)

    def consider(self, plan, now, blocked):
        if self.stopped or blocked:
            return None, self.stopped or blocked
        if plan.key in self.used:
            return None, "already_simulated"
        if now > plan.latest:
            return None, "expired"
        if now < plan.down:
            return None, "waiting"
        ex = self.executor
        if ex.held or (ex.last_up is not None and now < ex.last_up + self.profile.release_gap):
            return None, "release_gap"
        self.used.add(plan.key)
        return ex.start(plan, now), "simulated"
