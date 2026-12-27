"""M7 on the site (research/failure_attribution/plan_m7.md, step 2): how each move's occurrences went, by the rules m7-e-v2
(analysis/sekiro_analysis/gamelog/m7_rules.py), counted from the stored occurrences, failures and hits. Numbers only: the
ranking and the words of a recommendation are step 3. An administrator's only (owner, 2026-12-25, D6 and D7)."""
from typing import Literal

from pydantic import BaseModel


class StrikePosition(BaseModel):
    """A place in a move occurrence as the site numbers it: Strike n or Shot n, counted apart (utils/hits.ts)."""
    kind: Literal["strike", "shot"]
    number: int
    count: int


class PositionResponse(BaseModel):
    """What Wolf did on the first strike that caused a failure, at one place: the response and what it rests on. A
    failure whose first cause has no certain place (m7_rules.failure_detail()) has neither: kind, number and response
    None, source unverified."""
    kind: Literal["strike", "shot"] | None
    number: int | None
    response: str | None
    source: str                     # verdict, inferred or unverified (plan_m8_product.md section 3.2)
    count: int


class MovePractice(BaseModel):
    """One move's occurrences by M7: move_id None for the occurrences whose move is not certain (no rate, no focus)."""
    move_id: str | None
    occurrences: int
    m6_hits: int                    # the occurrences M6 counted hit, for comparison
    # each evaluation: failed, punished, unverified, handled_perfect, handled_guarded, avoided, out_of_reach (m7-e-v2),
    # not_reached, no_strike,
    # and for a met one unhandled, neutral or met_unknown
    counts: dict[str, int]
    success: int                    # handled_perfect + handled_guarded + avoided + out_of_reach
    denominator: int                # success + failed + unhandled
    rate: float | None              # success / denominator once success + failed is at least 5, else None
    positions: list[StrikePosition]     # where its failures' first causes were, most first
    unknown_positions: int          # failures whose first cause has no certain place
    focus: StrikePosition | None    # a strict majority of all its failures, at least 5 of them
    responses: list[PositionResponse]


class FocusResponse(BaseModel):
    """The response on the focus strike that holds a strict majority of the failures there (count of focus.count)."""
    response: str
    source: Literal["verdict", "inferred"]
    count: int


class Recommendation(BaseModel):
    """A move to practise first (m7_rules.recommend(); owner, 2026-12-25, D2-D4), with only the facts that reach their
    thresholds: rate = success / denominator, success = perfect + guarded + avoided (inferred) + out_of_reach (a listed
    action that never reached Wolf, m7-e-v2), denominator = success + failed + unhandled; the focus and its response only
    when they hold a strict majority."""
    move_id: str
    occurrences: int
    failed: int
    unhandled: int
    perfect: int
    guarded: int
    avoided: int
    out_of_reach: int
    success: int
    denominator: int
    rate: float
    focus: StrikePosition | None    # count: the failures there, of failed
    focus_response: FocusResponse | None


class BossPractice(BaseModel):
    boss_id: str
    rule: str                       # m7-e-v2
    fights: int                     # the fights counted: those with the per-hit analysis
    failures_without_strike: int    # failures no strike caused (a sign of a missed hit)
    moves: list[MovePractice]
    recommendations: list[Recommendation]   # at most 3, most failures first (D2, D3)
