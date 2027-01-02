"""One dry-run timing hypothesis. All times in seconds, on the session's monotonic clock."""
from dataclasses import astuple, dataclass
import math

from .wolf_state import FIRST_STANDING, RELEASES, STOPS
from sekiro_analysis.gamelog import responses

FRAME = 1 / 60
NORMAL = responses.PRESSES[50203000][1]
REVERSE = responses.PRESSES[50203002][1]
PROTECTION = responses.REPRESS_KEPT

# TAE reference 227 ends in seconds of the same reaction (round 2 review, §5).
# Guard eligibility also requires evidence for the direct raise in development logs.
GUARD_END = {50120100: 0.9333, 50120101: 0.9333, 50120102: 0.9333,
             50120104: 0.9333, 50120105: 0.9333, 50120201: 1.7667, 50120202: 1.7667}
DIRECT_END = {50130100: 0.7, 50130101: 0.8, 50130102: 0.7,
              50130200: 1.3, 50130201: 1.3, 50130202: 1.3}
# The six deflects share reference 228 until 0.3 s and 412 at 0.3 s.
PROTECTED_DEFLECTS = frozenset(DIRECT_END)


@dataclass(frozen=True)
class ReactionWindows:
    """Replay can verify a previous recording with its original evidence tables."""
    guard_end: dict[int, float]
    direct_end: dict[int, float]
    protected: frozenset[int]


REACTIONS = ReactionWindows(GUARD_END, DIRECT_END, PROTECTED_DEFLECTS)


@dataclass(frozen=True)
class Profile:
    """Uncalibrated sensitivity scenario, never a measurement of the player's device."""
    delay_min: float = 2 * FRAME
    delay_max: float = 4 * FRAME
    contact_min: float = 0.0
    contact_max: float = 2 * FRAME
    margin: float = FRAME
    hold: float = 3 * FRAME
    release_gap: float = 2 * FRAME
    max_distance: float = 3.0
    # Conservative floor. Across 10 development logs, raises were accepted at
    # 0.033 s (50120104) and 0.067 s (50120105). TAE reference 227 starts at 0 s.
    guard_reverse_min: float = 0.100
    # A press just after a deflect opens a window of its own (AddHardDeflectGuard). Above 0, the second press is timed so
    # that this window alone covers the second hit, whether or not the game also raises the guard again by itself.
    repress_window: float = 0.0

    def __post_init__(self):
        if any(type(x) not in (int, float) or not math.isfinite(x) or x < 0 for x in astuple(self)):
            raise ValueError("expected finite, non-negative profile values")
        if (self.delay_min > self.delay_max or self.contact_min > self.contact_max
                or not 0 < self.hold < NORMAL or self.max_distance <= 0):
            raise ValueError("invalid interval, hold or range")


@dataclass(frozen=True)
class Plan:
    key: tuple
    branch: str
    contact_min: float
    contact_max: float
    earliest: float
    latest: float
    down: float
    up: float


@dataclass
class FirstHit:
    """Facts observed only after the first reached window of this specific playback."""
    reaction: str = ""
    anim: int | None = None
    released: bool = False
    second_raise: bool = False

    def observe(self, wolf, in_window):
        for anim in wolf.starts:
            if anim in RELEASES:
                self.released = True
            if anim in responses.PRESSES:
                self.second_raise = True
            if in_window and not self.reaction:
                kind = responses.wolf_class(anim)
                if kind in ("guard", "deflect", "hit", "posture_break"):
                    self.reaction, self.anim = kind, anim


def propose(event, wolf, prior, profile, last_up, first_end, *, reactions=REACTIONS):
    """Return (proposal, reason). It expires unless recomputed on another advancing sample.

    Contact is a forecast from current animation progress at 1x, never a claim of contact.
    Bound both early guard and late damage, including the trial latency spread.
    """
    if wolf.issue:
        return None, wolf.issue
    p = profile
    window = event.t + event.window_s - event.elapsed_s
    lo, hi = window + p.contact_min, window + p.contact_max
    width = NORMAL
    branch = "standing"
    protection_end = None
    read_bounds = None
    if event.hit == 2:
        if prior is None or (not prior.reaction and event.elapsed_s <= first_end):
            return None, "await_first"
        if prior.second_raise:
            return None, "observed_repress"
        start = event.t - wolf.elapsed
        if prior.reaction == "guard":
            if wolf.state != "guard" or wolf.anim != prior.anim:
                return None, "guard_ended"
            if wolf.anim not in reactions.guard_end:
                return None, "unverified_guard"
            # The first guard failed. A single new raise starts at the game
            # read, with neither the protected layer nor an automatic raise.
            branch, width = "guard_reverse", REVERSE
            read_bounds = start + p.guard_reverse_min, start + reactions.guard_end[wolf.anim]
        elif prior.reaction == "deflect" and wolf.state == "deflect" and wolf.anim == prior.anim:
            if wolf.anim not in reactions.protected:
                return None, "unverified_deflect"
            # First reaction is the clock. Only use protection if the automatically
            # renewed window covers the contact range and we can still enter in time.
            edge = start + PROTECTION
            if wolf.elapsed < PROTECTION:
                if not (edge + p.margin <= lo and hi <= edge + REVERSE - p.margin):
                    return None, "no_protected_coverage"
                branch, protection_end = "protected", edge
            else:
                if wolf.anim not in reactions.direct_end:
                    return None, "unverified_direct_repress"
                branch, width = "direct_repress", REVERSE
                read_bounds = edge, start + reactions.direct_end[wolf.anim]
        elif wolf.state != "ready":
            return None, wolf.state
        elif wolf.anim not in STOPS:
            # The new standing allowlist only expands the first hit.
            return None, "unverified_recovery"
        elif prior.reaction:
            branch = "recovered"
        elif prior.released:
            branch = "released_no_reaction"
        else:
            # Absence of a reaction doesn't prove a whiff or that the guard ended.
            return None, "unconfirmed_release"
    elif wolf.anim not in FIRST_STANDING:
        return None, wolf.state

    earliest = hi + p.margin - width - p.delay_min
    latest = lo - p.margin - p.delay_max
    if protection_end is not None:
        # The second window is anchored to the reaction, not to our new press.
        earliest = event.t - wolf.elapsed - p.delay_min
        if p.repress_window:
            earliest = max(earliest, hi + p.margin - p.repress_window - p.delay_min)
        latest = min(latest, protection_end - p.delay_max - p.margin)
    elif read_bounds is not None:
        # Every possible read must land inside the reaction's acceptance
        # interval, even at the two extremes of the latency hypothesis.
        earliest = max(earliest, read_bounds[0] - p.delay_min)
        latest = min(latest, read_bounds[1] - p.delay_max)
    if latest < earliest:
        return None, "no_full_coverage"
    if last_up is not None:
        earliest = max(earliest, last_up + p.release_gap)
    if earliest > latest or event.t > latest:
        return None, "no_feasible_window"
    down = max(event.t, (earliest + latest) / 2)
    return Plan(event.threat, branch, lo, hi, earliest, latest, down, down + p.hold), ""
