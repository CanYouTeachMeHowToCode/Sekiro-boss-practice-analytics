"""Propose the move behind every failure in a dev-menu recording, from the overlay's animation IDs.

Usage: python -I failure_answers.py <recording id | all>

Only for recordings with the dev-menu overlay (recordings.json "overlay": true) whose overlay readings are in
research/ground_truth/observations/<ruleset>/genichiro/<recording>/ (V3.1). Reads the HUD events of hud_pipeline.py
(work/<recording>/events.csv) and writes work/<recording>/failure_answers.csv for the review page; the owner's
verdicts go to the annotations (review_events.py). These are the automatic answers the plan counts on: the overlay
says which animation was playing when Wolf was hit. The animation lines are only read here, from the V3.1 tables,
never from the video.

For every damage or posture-break event:
  1. Which animation hit Wolf. At the frame the HP starts to drop, and up to HIT_LOOKBACK before it, the overlay gives
     every animation Genichiro is playing and how far into it he is. An animation is a candidate when that time is
     inside one of its attack windows (engine/genichiro_attack_windows.csv), give or take WINDOW_SLACK. Arrows and
     lightning hit after they are fired, so when no attack window fits, an animation that fired a projectile in the
     BULLET_FLIGHT before the drop is a candidate. Several candidates, or none, are flagged for the owner.
  2. Which catalog entry: the chain check (observations/vanilla/genichiro/chain_check.csv) gives, for every play of an
     animation, the entries whose AI chain explains it.
  3. Which product move: the moveset (semantic/genichiro_product_moveset.csv) lists each move's catalog entries and
     phases; P12-20 belongs to two moves, one per phase, so the phase picks. P3-30 (3080) belongs to two moves of
     phase 3, so the animation before it picks (BY_PREVIOUS).
  4. Version 2 (the owner approved the action -> move table on 2026-11-11, semantic/genichiro_v2_actions.csv): a hit
     by an animation the table counts apart takes the table's move instead, whatever chain it came in: a plain arrow
     before or after another move is arrow-shot (普通射箭攻击), a Mikiri thrust inside another move (3025, 3080) is
     perilous-thrust (危·突刺).
Phase: 1 + Wolf's deathblows so far (each ends a phase); a death that is not resurrected ends the attempt.
The rules below (candidates, moves, merging) are in analysis/sekiro_analysis/gamelog/attribution.py, shared with the
worker's analysis of the companion app's logs; this script reads the overlay and writes the answers.

Failures, merged by the owner's rules (plan.md, 2026-10-16):
  - hits from one play of a move are one failure: the same chain (a chain step or a visible interrupt continues it,
    any other option starts a new one) and the same product move;
  - a death joins the failure of the hit that killed;
  - a posture break joins the hit that broke it (within BREAK_WITH) and every hit taken while Wolf is still staggered
    (PUNISH_WINDOW after it); the failure is attributed to the move that broke the posture.
The failure's type is the most serious of its events: death, then posture break, then damage.
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import GT, observation_dir, recordings, work_dir  # noqa: E402
from sekiro_analysis.moves import phase_at  # noqa: E402  (shared with the worker)
# the rules are in the analysis package, shared with the worker's log analysis (companion plan step 4)
from sekiro_analysis.gamelog.attribution import (BREAK_WITH, BULLET_FLIGHT, BY_PREVIOUS, CONTINUES,  # noqa: E402,F401
                                                 FIELDS, HIT_LOOKBACK, MOVES, PUNISH_WINDOW, SEVERITY, V2_APART,
                                                 V2_MOVE, WINDOW_SLACK, WINDOWS, Animations, answer, merge, mmss_to_s,
                                                 moves_for, moves_of_hit, read)


class Overlay(Animations):
    """The dev-menu overlay's readings of one recording (V3.1 observations): the animation lines of every frame."""

    def __init__(self, rec_id, obs):
        self.frames = read(obs / "frames.csv")
        self.fps = (len(self.frames) - 1) / float(self.frames[-1]["time_s"])
        self.chars, last = [], "c7100"
        for r in self.frames:
            last = r["character"][:5] if r["character"] else last
            self.chars.append(last)
        self.occ = defaultdict(list)    # anim -> [(start_frame, end_frame, start_time)]
        for r in read(obs / "occurrences.csv"):
            self.occ[int(r["anim"][5:])].append((int(r["start_frame"]), int(r["end_frame"]), float(r["start_time"])))
        self.set_chain([r for r in read(obs.parent / "chain_check.csv") if r["recording"] == rec_id])

    def lines(self, k):
        r = self.frames[k]
        for i in range(1, 6):
            if r[f"line{i}"]:
                anim, t = r[f"line{i}"].split("@")
                yield int(anim), float(t)


def build(rec_id, rec):
    obs = GT / "observations" / rec.get("ruleset", "vanilla") / "genichiro" / rec_id
    ov = Overlay(rec_id, obs)
    events = read(work_dir(rec_id) / "events.csv")
    for e in events:
        e["t"] = float(e["time_s"])
    blows = [e["t"] for e in events if e["type"] == "deathblow"]
    ends = [e["t"] for e in events if e["type"] == "death" and e["note"].startswith("not resurrected")]
    for e in events:
        e["phase"] = phase_at(e["t"], blows, ends)
        if e["type"] in ("damage", "posture_break"):
            e["ans"] = answer(ov, e, e["phase"])

    rows = merge(events)

    out = work_dir(rec_id) / "failure_answers.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    n = defaultdict(int)
    for r in rows:
        n[r["type"]] += 1
    print(f"wrote {out}: {len(rows)} failures {dict(n)}, {sum(1 for r in rows if r['flags'])} flagged")


def main():
    recs = recordings()
    ids = [i for i, r in recs.items() if observation_dir(r)] if sys.argv[1] == "all" else [sys.argv[1]]
    for rec_id in ids:
        if not observation_dir(recs[rec_id]):
            sys.exit(f"{rec_id} has no overlay readings (observations/...): its answers come from the owner's labels")
        build(rec_id, recs[rec_id])


if __name__ == "__main__":
    main()
