"""One dry-run timing hypothesis. All times in seconds, on the session's monotonic clock."""
from dataclasses import astuple, dataclass
import math

from .wolf_state import small_or_medium
from sekiro_analysis.gamelog import responses

FRAME = 1 / 60
NORMAL = responses.PRESSES[50203000][1]
REVERSE = responses.PRESSES[50203002][1]
PROTECTION = responses.REPRESS_KEPT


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
            if anim in responses.RELEASES:
                self.released = True
            if anim in responses.PRESSES:
                self.second_raise = True
            if in_window and not self.reaction:
                kind = responses.wolf_class(anim)
                if kind in ("guard", "deflect", "hit", "posture_break"):
                    self.reaction, self.anim = kind, anim


def propose(event, wolf, prior, profile, last_up, first_end):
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
    if event.hit == 2:
        if prior is None or (not prior.reaction and event.elapsed_s <= first_end):
            return None, "await_first"
        if prior.second_raise:
            return None, "observed_repress"
        if (prior.reaction == "deflect" and small_or_medium(prior.anim)
                and wolf.state == "deflect" and wolf.anim == prior.anim):
            # First reaction is the clock. Only use protection if the automatically
            # renewed window covers the contact range and we can still enter in time.
            edge = event.t - wolf.elapsed + PROTECTION
            if wolf.elapsed < PROTECTION:
                if not (edge + p.margin <= lo and hi <= edge + REVERSE - p.margin):
                    return None, "no_protected_coverage"
                branch, protection_end = "protected", edge
            else:
                branch, width = "direct_repress", REVERSE
        elif wolf.state != "ready":
            return None, "guard_recovery" if wolf.state == "guard" else wolf.state
        elif prior.reaction == "guard":
            branch = "guard_recovered"
        elif prior.reaction:
            branch = "recovered"
        elif prior.released:
            branch = "released_no_reaction"
        else:
            # Absence of a reaction doesn't prove a whiff or that the guard ended.
            return None, "unconfirmed_release"
    elif wolf.state != "ready":
        return None, wolf.state

    earliest = hi + p.margin - width - p.delay_min
    latest = lo - p.margin - p.delay_max
    if protection_end is not None:
        # The second window is anchored to the reaction, not to our new press.
        earliest = event.t - wolf.elapsed - p.delay_min
        latest = min(latest, protection_end - p.delay_max - p.margin)
    elif branch == "direct_repress":
        earliest = max(earliest, edge - p.delay_min)
    if latest < earliest:
        return None, "no_full_coverage"
    if last_up is not None:
        earliest = max(earliest, last_up + p.release_gap)
    if earliest > latest or event.t > latest:
        return None, "no_feasible_window"
    down = max(event.t, (earliest + latest) / 2)
    return Plan(event.threat, branch, lo, hi, earliest, latest, down, down + p.hold), ""
