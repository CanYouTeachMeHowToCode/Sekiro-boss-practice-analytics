"""Offline A2 timing measurements. No input API, live reader or profile activation.

The caller must preserve every registered attempt, including misses. Times are
seconds on one session clock. 'onset' bounds are estimates from animation reads,
not the time at which the game polled the mouse.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math

from . import protocol as P


@dataclass(frozen=True)
class Trial:
    session: str
    number: int
    setup: str                 # frozen device, mapping, game, OS and profile combination
    origin: str                # synthetic or archived game evidence
    hz: int
    phase: int                 # frame phase bin measured independently, 0..9
    down: float                # call start
    returned: float
    up: float                  # release call start
    released: float | None     # witnessed release
    onset: tuple | None        # earliest and latest possible effect start
    visible: float | None
    feedback: tuple            # new animation starts only
    clean: bool                # continuous valid clock, unique source, no interference
    ready: bool                # neutral before down, no penalty
    pair: str = ""             # an explicit pair within this session, never implicit
    part: int = 1


def _interval(trial, error):
    """Either retain one conservative observation or give an explicit exclusion."""
    x = trial
    if x.clean is not True or x.ready is not True:
        return None, "uncertain_or_ineligible"
    if x.released is None:
        return None, "release_unconfirmed"
    if not (P.finite(x.down, x.returned, x.up, x.released)
            and 0 <= x.down <= x.returned < x.up <= x.released):
        return None, "edge_order"
    if x.released + 2*error > min(x.up + P.SLOT_S, x.down + .100):
        return None, "late_release"
    if not x.feedback:
        return None, "no_feedback"
    if tuple(x.feedback) != (50203000,):
        return None, "ambiguous_or_nonstanding"
    if x.onset is None or x.visible is None:
        return None, "no_onset_bounds"
    lo, hi = x.onset
    if not P.finite(lo, hi, x.visible) or not lo <= hi <= x.visible:
        return None, "feedback_clock"
    # Include uncertainty once per endpoint. Never clip a negative bound to zero.
    minimum, maximum = lo - x.returned - 2*error, hi - x.down + 2*error
    if minimum < 0:
        return None, "negative_lower_bound"
    if x.up - x.returned <= 2*error:
        return None, "uncertain_hold"
    return dict(minimum=minimum, maximum=maximum, call_to_visible=x.visible - x.down,
                hold=x.up - x.down, held_lower=x.up - x.returned - 2*error,
                held_upper=x.released - x.down + 2*error), ""


def _distribution(values):
    if not values:
        return None
    ordered = sorted(values)
    return {f"p{q:02d}": ordered[math.ceil(len(ordered)*q/100)-1] for q in (5, 50, 95, 99, 100)}


def measure(trials, *, clock_error_s, holdout=()):
    """Report a single predeclared trial group and an independent holdout.

    Exploratory envelopes do not adapt to holdout results. One setup, rate and
    origin per call. Counts describe supplied records, never a rollout permit.
    """
    if not P.finite(clock_error_s) or clock_error_s < 0:
        raise ValueError("clock error")
    train, test = list(trials), list(holdout)
    if not train:
        raise ValueError("no exploration records")
    first = train[0]
    context = (first.setup, first.origin, first.hz)
    if (not first.setup or first.origin not in ("synthetic", "archived_game")
            or not P.integer(first.hz) or first.hz not in (60, 120)):
        raise ValueError("unknown context")
    if {x.session for x in train} & {x.session for x in test}:
        raise ValueError("holdout session reused")
    def group(values, frozen=None):
        phases, sessions = set(), set()
        rows, gaps = [], []
        attempts, pairs = {}, defaultdict(list)
        problems = Counter()
        for x in values:
            if not P.integer(x.hz) or (x.setup, x.origin, x.hz) != context:
                raise ValueError("mixed setup, origin or sampling rate")
            if (not x.session or not P.integer(x.number) or x.number < 1
                    or not P.integer(x.phase) or not 0 <= x.phase < 10
                    or not P.integer(x.part) or x.part not in (1, 2) or (not x.pair and x.part != 1)):
                raise ValueError("invalid attempt")
            key = x.session, x.number
            if key in attempts:
                raise ValueError("duplicate attempt")
            obs, reason = _interval(x, clock_error_s)
            if obs and frozen is not None and (obs["minimum"] < frozen[0] or obs["maximum"] > frozen[1]):
                reason = "outside_frozen_bounds"
            if reason:
                problems[reason] += 1
            else:
                rows.append(obs)
                phases.add(x.phase)
                sessions.add(x.session)
            attempts[key] = reason
            if x.pair:
                pairs[x.session, x.pair].append(x)
        for members in pairs.values():
            pair = sorted(members, key=lambda x: x.part)
            if ([x.part for x in pair] != [1, 2] or pair[1].number != pair[0].number + 1
                    or any(attempts[x.session, x.number] for x in pair)):
                problems["invalid_pair"] += 1
                continue
            gap = pair[1].down - pair[0].released - 2*clock_error_s
            if gap <= 0 or pair[0].visible >= pair[1].down:
                problems["ambiguous_pair"] += 1
                continue
            gaps.append(gap)
        envelope = (min(r["minimum"] for r in rows), max(r["maximum"] for r in rows)) if rows else None
        return dict(attempts=len(values), usable=len(rows), issues=dict(problems), sessions=len(sessions),
                    phases=sorted(phases), envelope_s=envelope, pairs=len(pairs), valid_pairs=len(gaps),
                    min_gap_lower_s=min(gaps, default=None),
                    min_held_lower_s=min((r["held_lower"] for r in rows), default=None),
                    min_hold_s=min((r["hold"] for r in rows), default=None),
                    hold_s=_distribution([r["hold"] for r in rows]),
                    max_held_upper_s=max((r["held_upper"] for r in rows), default=None),
                    call_to_visible_s=_distribution([r["call_to_visible"] for r in rows]))
    exploration = group(train)
    frozen = exploration["envelope_s"]
    validation = group(test, frozen) if test else None
    return dict(setup=first.setup, origin=first.origin, hz=first.hz, clock_error_s=clock_error_s,
                exploration=exploration, holdout=validation, calibrated=False,
                envelope_consistent=bool(frozen and validation and not exploration["issues"]
                                         and not validation["issues"]))
