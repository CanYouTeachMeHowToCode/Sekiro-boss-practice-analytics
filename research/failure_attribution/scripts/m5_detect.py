"""V4 M5 step 2: whole-fight move detection, first version, measured on the dev-menu recordings' occurrences.

Usage: python -I m5_detect.py scores [recording id ...]      score tracks of each recording (work/<id>/m5_scores.npz)
       python -I m5_detect.py sweep                         detection at a range of thresholds and no-move leads
       python -I m5_detect.py detect <threshold> [--lead <d>]  one setting, per move (work/<id>/m5_occurrences.csv)
       python -I m5_detect.py consistency <threshold> <lead>  the owner's labelled failures (work/m5_consistency.csv)

Scores: the failure attribution compares the 1.5 s before and 1.0 s after a known hit with every reference
(sekiro_analysis.moves.similarity: the mean dot product of the boss features over the frames both crops have a
lock-on dot). Here the same comparison is made at every moment of the fight at once: for a reference, the products of
the whole recording's features with the reference's 75 frames, summed along the diagonals, divided by the number of
frames both have a dot (at least a third of the window, as in similarity()). A move's track is its best reference at
each moment, among the moves of the phase read from the HUD there (phase_read, as predict_rows does). References
are version 5's, leaving the recording's own out (move_match.references).

No-move references (negatives()): the same comparison with moments of the other dev-menu recordings where the overlay
shows no move: the boss parrying or guarding, a play cut before its first damage window, idle and walking stretches.

Detection: a moment is a hit of the best move there when its score is at least the threshold, the highest within
NMS (0.4) seconds either side, and, with --lead, at least that much above the best no-move reference there; hits of
one move within that move's merge window (moves.merge_gaps) form one occurrence. How sure: the best move's lead over
the best move that does not count as the same (moves.margin) at the hit, as in the failure report.

First results (2026-11-29, the 6 dev-menu recordings, leave-one-out): lead 0.02, threshold 0.12 finds 84% of the 547
occurrences with 80% of the detections real, the move right in 95% of them; without the Counter Slash family (165
occurrences) 92% and 90%. Its errors are the boss parrying without a counter and counters cut before their window,
which look the same in the boss crop; a shorter window does not separate them.

Measured against occurrence_truth.py's answers (observations/.../move_occurrences.csv): a detected occurrence matches
an answer when one of its hits falls between 0.3 s before the answer's first damage window and 0.3 s after its end;
recall counts answers matched by an occurrence of an accepted move (common.accepted, as the failure report
is judged: Counter Slash and Deflect Counter Slash are one motion), precision counts detected occurrences that match
an answer (of any move), and the move is judged on the matched pairs.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import accepted, observation_dir, recordings, work_dir  # noqa: E402
import occurrence_truth  # noqa: E402
from failure_answers import MOVES, WINDOWS, read  # noqa: E402
from move_match import Rec, references, settings  # noqa: E402
from sekiro_analysis import phase_read  # noqa: E402
from sekiro_analysis.moves import RATE, margin, phase_at  # noqa: E402

PHASES = {m["slug"]: set(m["phases"]) for m in MOVES}
SLUGS = [m["slug"] for m in MOVES]
ZH = {m["slug"]: m["zh"] for m in MOVES}
DAMAGE = occurrence_truth.DAMAGE
NEG_ANIMS = {3100, 3101, 3102, 3103, 5201, 5211}   # the boss's parries and guards (battle AI: Parry, ShootReaction)
NEG_CLEAR, NEG_IDLE = 1.5, 300
BEFORE_DROP = 1.7                  # a consistency hit: from 1.7 s before an HP drop (arrows fly up to 1.5 s)


def tracks(q, refs, st, labels=SLUGS, chunk=48):
    """(len(q.t), len(labels)) best score of each label (a move) at each moment (-1 where nothing can be compared)."""
    before, after = round(st["window"] * RATE), round(st["after"] * RATE)
    W = before + after
    Q = (q.f * q.ok[:, None]).astype(np.float32)
    okq = q.ok.astype(np.float32)
    T = len(Q)
    out = np.full((T, len(labels)), -1.0, np.float32)
    col = {s: i for i, s in enumerate(labels)}
    usable = []
    for ref in refs:
        r, rrow = ref["rec"], ref["rec"].row(ref["t"])
        if rrow - before + 1 < 0 or rrow + after >= len(r.t):
            continue
        usable.append((ref, r.f[rrow - before + 1:rrow + after + 1] * r.ok[rrow - before + 1:rrow + after + 1, None],
                       r.ok[rrow - before + 1:rrow + after + 1].astype(np.float32)))
    for i in range(0, len(usable), chunk):
        part = usable[i:i + chunk]
        R = np.concatenate([p[1] for p in part]).astype(np.float32)       # (len(part) * W, d)
        G = Q @ R.T                                                         # (T, len(part) * W)
        for j, (ref, _, okr) in enumerate(part):
            g = G[:, j * W:(j + 1) * W]
            dots = np.zeros(T - W + 1, np.float32)
            cnt = np.zeros(T - W + 1, np.float32)
            for k in range(W):
                dots += g[k:T - W + 1 + k, k]
                cnt += okq[k:T - W + 1 + k] * okr[k]
            s = np.where(cnt >= W / 3, dots / np.maximum(cnt, 1), -1.0)
            # window starting at row u is anchored (the reference's hit row) at u + before - 1
            sc = np.full(T, -1.0, np.float32)
            sc[before - 1:before - 1 + len(s)] = s
            for m in ref["moves"]:
                if m in col:
                    out[:, col[m]] = np.maximum(out[:, col[m]], sc)
    return out


def negatives(refs):
    """References for "no move here", from the dev-menu recordings among `refs` (so the query's own stay out), at
    moments the overlay shows: the boss only deflecting or guarding (NEG_ANIMS, 0.2 and 0.5 s in), a play cut before
    its first damage window (occurrence_truth: where that window would have opened), and every second with the dot
    on and no animation with a damage window within NEG_CLEAR seconds (idle, walking, steps; at most NEG_IDLE a
    recording, evenly spread)."""
    out = []
    for rec in {id(r["rec"]): r["rec"] for r in refs if r["kind"] != "drop"}.values():
        obs = observation_dir(rec.rec)
        busy = []
        for r in read(obs / "occurrences.csv"):
            a, ch, s0, e0 = int(r["anim"][5:]), r["character"][:5], float(r["start_time"]), float(r["end_time"])
            if a in NEG_ANIMS:
                out += [{"rec": rec, "t": s0 + d, "kind": "none", "moves": ["none"]} for d in (0.2, 0.5) if s0 + d <= e0 + 0.1]
            if any(w[0] in DAMAGE for w in WINDOWS.get((ch, a), ())):
                busy.append((s0 - NEG_CLEAR, e0 + NEG_CLEAR))
        for c in occurrence_truth.occurrences(rec.id, obs)[1]:
            first = min(w[2] for w in WINDOWS[(c["char"], c["anim"])] if w[0] in DAMAGE)
            out.append({"rec": rec, "t": c["start"] + first, "kind": "none", "moves": ["none"]})
        idle = [t for t in np.arange(2.0, rec.t[-1] - 2.0, 1.0)
                if rec.ok[rec.row(t)] and not any(lo <= t <= hi for lo, hi in busy)]
        for t in idle[::max(1, len(idle) // NEG_IDLE)]:
            out.append({"rec": rec, "t": float(t), "kind": "none", "moves": ["none"]})
    return out


def phases_of(q):
    return np.array([int(phase_read.phase_at(t, q.hud, phase_at(t, q.blows, q.ends))) for t in q.t])


def scores(rec_id, st, recs):
    q = Rec(rec_id, recs[rec_id], st["model"], st["part"], st["trend"])
    refs, gaps = references(recs, st, rec_id)
    tr = tracks(q, refs, st)
    neg = negatives(refs)
    none = tracks(q, neg, st, ["none"])[:, 0]
    np.savez_compressed(work_dir(rec_id) / "m5_scores.npz", t=q.t, ok=q.ok, phase=phases_of(q), scores=tr, none=none,
                        slugs=np.array(SLUGS), gap_moves=np.array(list(gaps)), gap_values=np.array(list(gaps.values())))
    print(f"{rec_id}: {len(q.t)} moments, {len(refs)} references, {len(neg)} no-move references", flush=True)


def phase_scores(z):
    """The score tracks with the moves outside the phase read at each moment set to -1."""
    sc, ph = z["scores"].copy(), z["phase"]
    for j, s in enumerate(list(z["slugs"])):
        sc[np.array([str(p) not in PHASES[s] for p in ph]), j] = -1.0
    return sc


def detect(z, thr, nms, delta=None, counter=None):
    """Occurrences of one recording's score tracks (see the module docstring). counter = (moves, threshold, keep):
    a peak whose best move is one of `moves` needs that threshold instead (and no no-move lead), then keep(row) must
    say yes (m5_counter.py's classifier)."""
    t = z["t"]
    sc = phase_scores(z)
    slugs = list(z["slugs"])
    gaps = dict(zip(list(z["gap_moves"]), z["gap_values"].astype(float)))
    best, bscore = sc.argmax(1), sc.max(1)
    half = max(1, round(nms * RATE))
    hits = []
    for i in range(len(t)):
        special = counter is not None and slugs[best[i]] in counter[0]
        if bscore[i] < (counter[1] if special else thr):
            continue
        lo, hi = max(0, i - half), min(len(t), i + half + 1)
        if bscore[i] < bscore[lo:hi].max() or (bscore[lo:hi] == bscore[i]).argmax() + lo != i:
            continue
        if special:
            if not counter[2](i):
                continue
        elif delta is not None and bscore[i] - z["none"][i] < delta:     # no clearer than "no move here"
            continue
        order = [slugs[j] for j in np.argsort(-sc[i])]
        lead = margin(order, {slugs[j]: float(sc[i, j]) for j in range(len(slugs))})
        hits.append({"t": float(t[i]), "move": slugs[best[i]], "score": float(bscore[i]), "margin": lead})
    occs = []
    for h in hits:
        last = next((o for o in reversed(occs) if o["move"] == h["move"]), None)
        if last and h["t"] - last["hits"][-1]["t"] <= gaps.get(h["move"], 2.0):
            last["hits"].append(h)
        else:
            occs.append({"move": h["move"], "hits": [h]})
    for o in occs:
        o["start"], o["end"] = o["hits"][0]["t"], o["hits"][-1]["t"]
        o["score"] = max(h["score"] for h in o["hits"])
        o["margin"] = max(h["margin"] for h in o["hits"])
    return occs


def truth(rec):
    rows = read(observation_dir(rec) / "move_occurrences.csv")
    for r in rows:
        r["moves"] = [m.strip() for m in r["moves"].split("|") if m.strip()]
        r["lo"], r["hi"] = float(r["first_damage_s"]) - 0.3, float(r["end_s"]) + 0.3
        r["ok"] = set().union(*(accepted(m, r["anims"]) for m in r["moves"]))   # as the failure report counts a move right
    return rows


def evaluate(answers, occs):
    """(answers found with an accepted move, answers, detected that match an answer, detected, matched pairs with the
    right move, matched pairs)."""
    found = 0
    for a in answers:
        if any(any(a["lo"] <= h["t"] <= a["hi"] for h in o["hits"]) and o["move"] in a["ok"] for o in occs):
            found += 1
    real = right = pairs = 0
    for o in occs:
        hit = [a for a in answers if any(a["lo"] <= h["t"] <= a["hi"] for h in o["hits"])]
        if hit:
            real += 1
            pairs += 1
            right += any(o["move"] in a["ok"] for a in hit)
    return found, len(answers), real, len(occs), right, pairs


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    st, recs = settings(), recordings()
    dev_menu = [i for i, r in recs.items() if observation_dir(r) and (observation_dir(r) / "move_occurrences.csv").exists()]
    if sys.argv[1] == "scores":
        for rec_id in sys.argv[2:] or dev_menu:
            scores(rec_id, st, recs)
    elif sys.argv[1] in ("sweep", "detect"):
        lead = float(sys.argv[sys.argv.index("--lead") + 1]) if "--lead" in sys.argv else None
        thrs = [float(sys.argv[2])] if sys.argv[1] == "detect" else [0.08, 0.10, 0.12, 0.14, 0.16, 0.18]
        leads = [lead] if sys.argv[1] == "detect" else [None, 0.0, 0.01, 0.02, 0.03, 0.04]
        nms = 0.4
        zs = {rec_id: dict(np.load(work_dir(rec_id) / "m5_scores.npz")) for rec_id in dev_menu}
        answers = {rec_id: truth(recs[rec_id]) for rec_id in dev_menu}
        for d in leads:
            for thr in thrs:
                tot = np.zeros(6, int)
                for rec_id in dev_menu:
                    tot += np.array(evaluate(answers[rec_id], detect(zs[rec_id], thr, nms, d)))
                f, n, real, det, right, pairs = tot
                print(f"no-move lead {d}, threshold {thr:.2f}: recall {f}/{n} = {f / n:.0%}; precision {real}/{det} = "
                      f"{real / max(det, 1):.0%}; move right {right}/{pairs} = {right / max(pairs, 1):.0%}")
        if sys.argv[1] == "detect":
            per_move(recs, dev_menu, thrs[0], nms, lead)
    elif sys.argv[1] == "consistency":
        consistency(recs, st, float(sys.argv[2]), float(sys.argv[3]))


def consistency(recs, st, thr, lead, counter_for=None):
    """Step 3's check on the labelled recordings without the overlay (set development): every failure the owner
    labelled with one product move should have a detected occurrence of an accepted move with a hit between
    BEFORE_DROP seconds before one of its HP drops (labelled_refs.hits_of: up to a posture break) and 0.3 s after
    (a detection is anchored where the damage window opens; an arrow's drop comes up to 1.5 s later). Scores are
    computed first where missing, leaving the recording's own labelled references out. counter_for(rec_id), when
    given, returns detect()'s `counter` for that recording (m5_counter.py)."""
    from labelled_refs import hits_of
    from reliability import Recording
    ids = [i for i, r in recs.items() if r.get("set") == "development" and not observation_dir(r)]
    tally, rows = {}, []
    for rec_id in ids:
        if not (work_dir(rec_id) / "m5_scores.npz").exists():
            scores(rec_id, st, recs)
        occs = detect(dict(np.load(work_dir(rec_id) / "m5_scores.npz")), thr, 0.4, lead,
                      counter=counter_for(rec_id) if counter_for else None)
        r = Recording(rec_id, recs[rec_id])
        for t in r.truth:
            if not t["moves"] or t["row"]["move"] in ("other", "unsure"):
                continue
            drops = [float(e["time_s"]) for e in hits_of(r, t)]
            key = ZH.get(t["row"]["move"], t["row"]["move"])
            c = tally.setdefault(key, [0, 0, 0, 0, 0])
            c[0] += 1
            if not drops:
                c[4] += 1
                verdict = "no hit on the HP bar"
            else:
                near = [o for o in occs if any(d - BEFORE_DROP <= h["t"] <= d + 0.3 for h in o["hits"] for d in drops)]
                if any(o["move"] in t["moves"] for o in near):
                    c[1] += 1
                    verdict = "found"
                elif near:
                    c[2] += 1
                    verdict = "other move: " + " ".join(sorted({ZH.get(o["move"], o["move"]) for o in near}))
                else:
                    c[3] += 1
                    verdict = "nothing detected"
            rows.append((rec_id, t["row"]["key"], key, verdict))
    n = sum(c[0] for c in tally.values())
    found = sum(c[1] for c in tally.values())
    seen = n - sum(c[4] for c in tally.values())
    print(f"threshold {thr}, no-move lead {lead}: {len(ids)} recordings, {n} labelled failures with one move, "
          f"{seen} with a hit on the HP bar; found with the same move {found}/{seen} = {found / max(seen, 1):.0%}")
    print(f"\n{'labelled move':36s} failures found other-move nothing no-hit")
    for k, c in sorted(tally.items(), key=lambda kv: -kv[1][0]):
        print(f"  {k:34s} {c[0]:5d} {c[1]:5d} {c[2]:5d} {c[3]:5d} {c[4]:5d}")
    out = work_dir(ids[0]).parent / "m5_consistency.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        fh.write("recording,key,move_zh,verdict\r\n")
        for row in rows:
            fh.write(",".join(row) + "\r\n")
    print(f"-> {out}")


def per_move(recs, ids, thr, nms, lead=None):
    """Per answer move: occurrences, found (an occurrence of an accepted move on it), found as the wrong move, missed;
    and per detected move: detections, false (no answer there). Writes work/<id>/m5_occurrences.csv."""
    rows = {}
    false = {}
    for rec_id in ids:
        z = np.load(work_dir(rec_id) / "m5_scores.npz")
        occs = detect(z, thr, nms, lead)
        answers = truth(recs[rec_id])
        for a in answers:
            near = [o for o in occs if any(a["lo"] <= h["t"] <= a["hi"] for h in o["hits"])]
            key = " / ".join(ZH.get(m, m) for m in a["moves"])
            r = rows.setdefault(key, [0, 0, 0, 0])
            r[0] += 1
            if any(o["move"] in a["ok"] for o in near):
                r[1] += 1
            elif near:
                r[2] += 1
            else:
                r[3] += 1
        with open(work_dir(rec_id) / "m5_occurrences.csv", "w", newline="", encoding="utf-8") as fh:
            fh.write("start_s,end_s,move,move_zh,hits,score,margin,answer\r\n")
            for o in occs:
                hit = [a for a in answers if any(a["lo"] <= h["t"] <= a["hi"] for h in o["hits"])]
                if not hit:
                    false[ZH.get(o["move"], o["move"])] = false.get(ZH.get(o["move"], o["move"]), 0) + 1
                fh.write(f"{o['start']:.2f},{o['end']:.2f},{o['move']},{ZH.get(o['move'], o['move'])},{len(o['hits'])},"
                         f"{o['score']:.3f},{o['margin']:.3f},{' '.join(a['index'] for a in hit)}\r\n")
    print(f"\n{'answer move':36s} occurrences found wrong-move missed")
    for k, (n, f, w, m) in sorted(rows.items(), key=lambda kv: -kv[1][0]):
        print(f"  {k:34s} {n:5d} {f:5d} {w:5d} {m:5d}")
    print("\nfalse detections (no answer there) by detected move:")
    for k, v in sorted(false.items(), key=lambda kv: -kv[1]):
        print(f"  {k:34s} {v:5d}")


if __name__ == "__main__":
    main()
