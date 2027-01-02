"""One-play 3004 rehearsal and offline accounting. No target, input or authorization API."""
from collections import Counter
from dataclasses import dataclass

from . import protocol as P
from .deflect import PROTECTED_DEFLECTS, Profile
from .dry_run import ATTACK, ENTITY, DryRun


class Rehearsal:
    """Follow the causal dry arbiter, never convert proposals into device commands.

    Pin the first eligible playback, including its cancellation. Evidence of
    exclusive control and timer completion is test data supplied per sample.
    The ordinary dry-run trace may offer more branches than the rehearsal.
    """
    def __init__(self, profile=Profile()):
        self.dry = DryRun(profile)
        self.play = self.stopped = self.reaction = None
        self.down, self.up, self.reached = {}, {}, set()
        self.closed = False

    def _stop(self, why):
        self.stopped = self.stopped or why

    def step(self, group, *, exclusive=None, receipt=None):
        if self.closed:
            raise RuntimeError("rehearsal closed")
        if self.reached == {1, 2} and self.down.keys() == self.up.keys():
            return []
        rows, _ = self.dry.step(group)
        if self.play is None:
            candidate = next((r for r in rows if r["kind"] == "candidate" and r["key"][-1] == 1), None)
            if candidate is None:
                return []
            self.play = tuple(candidate["key"][:-1])
        if exclusive is not True:
            self._stop("handover_unknown" if exclusive is None else "intervention")
        if self.dry.arbiter.stopped:
            self._stop(self.dry.arbiter.stopped)
        changes = []
        for r in rows:
            if r["sent"] is not False:
                raise ValueError("unexpected input")
            kind, key = r["kind"], tuple(r["key"])
            if kind in ("invalid_boss_time", "stop"):
                self._stop(kind)
            if key[:-1] != self.play:
                if kind == "candidate" and 2 not in self.reached:
                    self._stop("other_play")
                continue
            hit = key[-1]
            if kind == "reached":
                self.reached.add(hit)
            if kind == "cancelled":
                self._stop("cancelled")
            if kind == "sim_up" and hit in self.down:
                # Cleanup is still due after stopping. Never infer release from elapsed time.
                if (receipt is not True or hit in self.up or r["reason"] != "timer"
                        or r["at"] != self.down[hit]["release_at"]):
                    self._stop("release_unconfirmed")
                else:
                    self.up[hit] = r["at"]
                continue
            if self.stopped:
                continue
            if kind == "decision" and hit == 2 and 1 in self.reached:
                for anim in r["starts"]:
                    if anim in PROTECTED_DEFLECTS:
                        if self.reaction is not None or 1 not in self.up:
                            self._stop("ambiguous_first")
                        else:
                            self.reaction = anim
                if r["wolf"] in ("guard", "hit", "posture_break") or r["reason"] == "observed_repress":
                    self._stop("first_failed_or_repress")
            if kind != "sim_down":
                continue
            if hit in self.down or hit not in (1, 2) or not r["at"] < r["release_at"]:
                self._stop("bad_edge")
                continue
            decision = next((x for x in rows if x["kind"] == "decision" and tuple(x["key"]) == key
                             and x["reason"] == "simulated" and not x["blocked"] and not x["stop"]), None)
            if decision is None or decision["checked_at"] != r["at"]:
                self._stop("no_fresh_decision")
                continue
            if hit == 1:
                if r["reason"] != "standing" or self.reached:
                    self._stop("first_ineligible")
                    continue
            elif (1 not in self.reached or 1 not in self.up or self.reaction is None
                  or r["reason"] != "protected" or r["wolf"] != "deflect" or r["wolf_anim"] != self.reaction
                  or r["at"] < self.up[1] + self.dry.profile.release_gap or 2 in self.reached):
                self._stop("second_ineligible")
                continue
            self.down[hit] = r
            changes.append(dict(key=key, simulated_at=r["at"], release_at=r["release_at"],
                                branch=r["reason"], sent=False))
        return changes

    def finish(self):
        if self.closed:
            raise RuntimeError("rehearsal closed")
        self.closed = True
        self.dry.finish()
        if self.down.keys() != self.up.keys():
            self._stop("release_unconfirmed")
        if self.play and self.reached != {1, 2}:
            self._stop("incomplete_play")
        return dict(play=self.play, reached=sorted(self.reached), simulated=sorted(self.down),
                    released=sorted(self.up), stop=self.stopped, sent=0,
                    rehearsal_complete=not self.stopped and len(self.up) == 2,
                    agent_deflect_rate=None)


@dataclass(frozen=True)
class Hit:
    """Post-session evidence for one pre-registered threat. No simulation receives credit."""
    key: tuple
    outcome: str                   # deflect, guard, damage, other, miss, cancelled, unknown
    source: str                    # agent, player, conflict, unknown, none, simulation
    press_id: str = ""
    down: float | None = None
    released: float | None = None
    unique_feedback: bool = False
    independent_receipts: bool = False
    matched: bool = False          # unambiguous settlement with this threat


def _category(hit):
    if hit.source in ("player", "conflict"):
        return "I"
    if hit.outcome == "cancelled":
        return "X"
    if hit.outcome == "miss":
        return "W0"
    if not hit.matched or hit.source in ("unknown", "simulation") or hit.outcome == "unknown":
        return "U"
    if hit.outcome != "deflect":
        return {"guard": "G", "damage": "D", "other": "O"}[hit.outcome]
    complete = (hit.source == "agent" and hit.unique_feedback is True and hit.independent_receipts is True
                and type(hit.press_id) is str and bool(hit.press_id.strip())
                and P.finite(hit.down, hit.released) and 0 <= hit.down < hit.released)
    return "P" if complete else "U"


def account(plays, *, origin, difficulty, profile_id, release_gap_s):
    """One frozen cohort. Missing rows must be explicit. No invented zero-opportunity trials."""
    if (origin not in ("synthetic", "observed") or difficulty not in ("double_hard", "normal", "unknown")
            or not profile_id or not P.finite(release_gap_s) or release_gap_s < 0):
        raise ValueError("invalid cohort")
    counts = Counter(dict.fromkeys(("P", "G", "D", "O", "I", "X", "W0", "U", "T", "B"), 0))
    sessions = set()
    pairs = []
    for session, first, second in plays:
        if type(session) is not str or not session or session in sessions:
            raise ValueError("one predeclared play per session")
        sessions.add(session)
        for i, h in enumerate((first, second), 1):
            if (type(h.key) is not tuple or len(h.key) != 5 or not all(P.integer(n) and n >= 0 for n in h.key)
                    or h.key[1] != ENTITY or h.key[3:] != (ATTACK, i) or h.key[:-1] != first.key[:-1]):
                raise ValueError("different or invalid playback")
            if (h.source not in ("agent", "player", "conflict", "unknown", "none", "simulation")
                    or h.outcome not in ("deflect", "guard", "damage", "other", "miss", "cancelled", "unknown")
                    or type(h.matched) is not bool):
                raise ValueError("invalid hit evidence")
        a, b = _category(first), _category(second)
        if origin == "synthetic":
            a, b = ("U" if value == "P" else value for value in (a, b))
        if b == "P" and (a != "P" or second.press_id == first.press_id
                         or second.down <= first.released or second.down < first.released + release_gap_s):
            b = "U"
        counts.update([a, b])
        counts["T"] += int(a in ("P", "G", "D", "O") and b in ("P", "G", "D", "O"))
        counts["B"] += int(a == b == "P")
        pairs.append([a, b])
    counts["C"] = sum(counts[k] for k in ("P", "G", "D", "O"))
    counts["N"] = 2 * len(sessions)
    measured = origin == "observed" and difficulty != "unknown"
    def rate(n, d):
        return n / d if measured and d else None
    return dict(origin=origin, profile_id=profile_id, difficulty=difficulty, counts=dict(counts),
                pairs=pairs, agent_deflect_rate=rate(counts["P"], counts["C"]),
                conservative=rate(counts["P"], counts["C"] + counts["U"] + counts["I"]),
                combo_rate=rate(counts["B"], counts["T"]),
                all_plays_rate=rate(counts["B"], len(sessions)))
