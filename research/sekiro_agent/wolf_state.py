"""Wolf's current animation, independent of settlement or the rest of the fight."""
import math
import struct
from dataclasses import dataclass

from . import shadow  # sets the analysis import path and owns the observation age limit
from .threats import _is_older, _new_writes
from sekiro_analysis.gamelog import fights, responses

# Owner's round 2 allowlist (review Appendix A, wolf_classes.csv). Expand
# directions within the observed families only. "movement" also includes Sprint.
STOPS = frozenset(range(300, 304)) | frozenset(range(600, 604))
GROUND = {0, 10, 11} | {base + d for base in range(100, 601, 100) for d in range(4)}
# A2 also recognises DeflectGuardToStandMoveWalk, absent from M8's RELEASES.
RELEASES = {50203010, 50203011, 50203012}
FIRST_STANDING = GROUND | RELEASES


@dataclass(frozen=True)
class Wolf:
    state: str = "unknown"
    anim: int | None = None
    elapsed: float = 0.0
    starts: tuple = ()  # new starts only, including the protective layer
    issue: str = ""


def classify(anim):
    if anim == responses.REPRESS:
        return "protected"
    if anim in (50203005, 50203006, 50203007):
        return "penalty"
    if anim in (50203000, 50203002, 50002000):
        return "raised"
    if anim in RELEASES:
        return "releasing"
    if anim in GROUND:
        return "ready"
    cls = responses.wolf_class(anim)
    if cls in ("deflect", "guard", "item", "own_attack", "own_attack_deflected", "prosthetic", "step"):
        return cls
    if cls in ("hit", "posture_break", "death", "grabbed"):
        return "staggered"
    return "unknown" if cls == "unknown" else "busy"


class WolfTracker:
    """Follow fresh base-animation writes underneath face/input layers on a 10-slot ring. overlays: animations to look
    beneath as well, though the owner's table does not call them layers."""

    def __init__(self, overlays=()):
        self.overlays = frozenset(overlays)
        self.reset()

    def _layer(self, anim):
        return responses.is_layer(anim) or anim in self.overlays

    def reset(self):
        self.prev = []
        self.character = None
        self.base = None
        self.base_seen = None

    def step(self, rows):
        actors = [r for r in rows if r.get("who") == "wolf"]
        if len(actors) != 1 or not actors[0].get("chr") or not actors[0].get("raw"):
            self.reset()
            return Wolf(issue="wolf_missing")
        r = actors[0]
        now = float(r["t_perf"])
        try:
            cur = fights.entries(r["raw"])
            if not cur or any(not math.isfinite(t) or t < 0 for _, b, a in cur for t in (b, a)):
                raise ValueError
        except (ValueError, TypeError, struct.error):
            self.reset()
            return Wolf(issue="wolf_invalid")
        changed = self.character is not None and self.character != r["chr"]
        if changed:
            self.reset()
        self.character = r["chr"]
        if self.prev and cur != self.prev and _is_older(cur, self.prev):
            return Wolf(issue="wolf_stale")
        n, gap = (0, False) if cur == self.prev else _new_writes(cur, self.prev)
        starts = tuple(a for a in fights.started(self.prev, cur)
                       if a == responses.REPRESS or not self._layer(a)) if self.prev and not gap else ()
        self.prev = cur
        # A still-visible old entry is not a new action. In particular 299060 is an
        # overlay: keep the base reaction clock separately, including on later frames.
        base = next((e for e in cur[:n] if not self._layer(e[0])), None)
        if base is not None and base != self.base:
            self.base_seen = now
        if base is not None or self.base not in cur or gap:
            self.base = base
        issue = "wolf_changed" if changed else "wolf_gap" if gap else ""
        if self.base is None:
            return Wolf(starts=starts, issue=issue or "no_base")
        if now - self.base_seen > shadow.MAX_AGE_S:
            return Wolf(issue="wolf_stalled")
        anim, _, elapsed = self.base
        return Wolf(classify(anim), anim, elapsed, starts, issue)
