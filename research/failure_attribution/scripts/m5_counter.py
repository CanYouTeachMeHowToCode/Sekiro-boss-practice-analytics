"""V4 M5 step 3: did a Counter Slash reach its damage window? A small classifier for the detector's counter moments.

Usage: python -I m5_counter.py eval          leave one dev-menu recording out, a few settings, against the answers
       python -I m5_counter.py consistency   trained on all six, then the owner's 28 labelled fights (m5_detect.py)

Why: the detector (m5_detect.py) finds most moves, but at the moments it takes for a Counter Slash or Deflect Counter
Slash the boss often only parried Wolf, or started the counter and was cut before its damage window; the owner's rule
counts neither (2026-11-29). In the boss crop the first 2.5 s look the same, so a classifier decides, for these
moments only, whether the counter reached its window.

Candidates: the detector's peaks whose best move is one of the family, with a lower threshold for them (COUNTER_THR)
so that few real counters are lost, and without the no-move lead (it is a feature instead). Labels, from the overlay
answers (occurrence_truth.py): a real counter when the peak falls inside an answer whose accepted moves include the
family, else not (another move's answer, a counter cut before its window, or no counter at all).

Features of a candidate at row i:
  - the boss features from 0.5 s before to 0.7 s after, in six 0.2 s slices (mean of the crops with a dot), reduced
    by PCA (fit on the training recordings only) to K components;
  - the family's score, the no-move score, their difference, the best other move's score and the family's lead;
  - Wolf's posture rise and HP drop from 0.1 s before to 0.6 s after (hud.csv), and the share of crops with a dot.
Model: L2-regularised logistic regression (Newton steps), written here in numpy so that the research environment's
packages stay as they are (decoding must not change). The probability threshold is chosen on the training
recordings only, by an inner leave-one-out (best F1 of their out-of-fold probabilities).
"""
import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m5_detect as md  # noqa: E402
from common import observation_dir, recordings, work_dir  # noqa: E402
from move_match import Rec, settings  # noqa: E402
from sekiro_analysis.moves import RATE, SURE_MARGIN  # noqa: E402

CS = {"counter-slash", "deflect-counter-slash"}
THR, LEAD, NMS = 0.12, 0.02, 0.4           # the detector's setting for every other move (m5_detect.py, 2026-11-29)
COUNTER_THR = 0.08
IMG_BEFORE, IMG_AFTER, SLICES = 0.5, 0.7, 6
HUD_BEFORE, HUD_AFTER = 0.1, 0.6
GRID = [(k, lam, thr) for thr in (0.08, 0.10) for k in (16, 32) for lam in (1.0, 10.0)]


class Fight:
    """One recording: its score tracks, boss features and HUD."""

    def __init__(self, rec_id, rec, st):
        self.id, self.rec = rec_id, rec
        self.z = dict(np.load(work_dir(rec_id) / "m5_scores.npz"))
        self.q = Rec(rec_id, rec, st["model"], st["part"], st["trend"])
        rows = list(csv.DictReader(open(work_dir(rec_id) / "hud.csv", encoding="utf-8")))
        self.ht = np.array([float(r["time_s"]) for r in rows])
        self.po = np.array([float(r["posture"]) if r["posture_bar"] == "1" else 0.0 for r in rows])
        self.hp = np.array([float(r["hp"]) for r in rows])
        self.sc = md.phase_scores(self.z)
        self.cs_cols = [j for j, s in enumerate(self.z["slugs"]) if s in CS]
        self.other_cols = [j for j, s in enumerate(self.z["slugs"]) if s not in CS]
        self.answers = md.truth(rec) if observation_dir(rec) and (observation_dir(rec) / "move_occurrences.csv").exists() else None

    def candidates(self, thr):
        rows = []
        md.detect(self.z, THR, NMS, LEAD, counter=(CS, thr, lambda i: rows.append(i) or True))
        return rows

    def label(self, i):
        h = self.z["t"][i]
        inside = [a for a in self.answers if a["lo"] <= h <= a["hi"]]
        return int(any(a["ok"] & CS for a in inside))

    def contact(self, t0):
        a, b = np.searchsorted(self.ht, t0 - HUD_BEFORE), np.searchsorted(self.ht, t0 + HUD_AFTER)
        if b <= a + 2:
            return 0.0, 0.0
        seg = self.po[a:b]
        rise = float(max(seg[k] - seg[:k + 1].min() for k in range(len(seg))))
        return rise, float(self.hp[max(0, a - 3):a + 1].max() - self.hp[a:b].min())

    def features(self, i):
        lo, n = i - round(IMG_BEFORE * RATE), round((IMG_BEFORE + IMG_AFTER) * RATE) // SLICES
        f, ok = self.q.f, self.q.ok
        img = []
        for s in range(SLICES):
            r = slice(max(0, lo + s * n), max(0, min(len(f), lo + (s + 1) * n)))
            m = ok[r]
            img.append(f[r][m].mean(0) if m.any() else np.zeros(f.shape[1], np.float32))
        cs = float(self.sc[i, self.cs_cols].max())
        other = float(self.sc[i, self.other_cols].max())
        none = float(self.z["none"][i])
        rise, drop = self.contact(float(self.z["t"][i]))
        w = slice(max(0, lo), min(len(ok), lo + SLICES * n))
        num = [cs, none, cs - none, other, cs - other, rise, drop, float(ok[w].mean())]
        return np.concatenate(img), np.array(num, np.float32)


def fit(img, num, y, k, lam):
    """PCA of the image features to k components, z-scored numeric features, L2 logistic regression."""
    mu = img.mean(0)
    _, _, vt = np.linalg.svd(img - mu, full_matrices=False)
    P = vt[:k].T
    X = np.hstack([(img - mu) @ P, num])
    m, s = X.mean(0), X.std(0) + 1e-6
    X = (X - m) / s
    Xb = np.hstack([X, np.ones((len(X), 1))])
    w = np.zeros(Xb.shape[1])
    reg = lam * np.r_[np.ones(X.shape[1]), 0.0]
    for _ in range(100):
        p = 1 / (1 + np.exp(-Xb @ w))
        g = Xb.T @ (p - y) + reg * w
        H = (Xb * (p * (1 - p))[:, None]).T @ Xb + np.diag(reg + 1e-9)
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return {"mu": mu, "P": P, "m": m, "s": s, "w": w}


def prob(model, img, num):
    X = (np.hstack([(img - model["mu"]) @ model["P"], num]) - model["m"]) / model["s"]
    return 1 / (1 + np.exp(-(np.hstack([X, np.ones((len(X), 1))]) @ model["w"])))


def best_threshold(p, y):
    cands = np.unique(np.round(p, 3))
    f1 = [2 * ((p >= c) & (y == 1)).sum() / max(1, (p >= c).sum() + (y == 1).sum()) for c in cands]
    return float(cands[int(np.argmax(f1))])


def dataset(fights, thr):
    data = {}
    for f in fights:
        rows = f.candidates(thr)
        feats = [f.features(i) for i in rows]
        data[f.id] = {"rows": rows, "img": np.array([x[0] for x in feats]).reshape(len(rows), -1),
                      "num": np.array([x[1] for x in feats]).reshape(len(rows), -1),
                      "y": np.array([f.label(i) for i in rows]) if f.answers is not None else None}
    return data


def stack(data, ids):
    return (np.vstack([data[i]["img"] for i in ids]), np.vstack([data[i]["num"] for i in ids]),
            np.concatenate([data[i]["y"] for i in ids]))


def train(data, ids, k, lam):
    """A model on `ids` and its probability threshold from an inner leave-one-out over them."""
    oof_p, oof_y = [], []
    for j in ids:
        rest = [x for x in ids if x != j]
        mdl = fit(*stack(data, rest), k, lam)
        oof_p.append(prob(mdl, data[j]["img"], data[j]["num"]))
        oof_y.append(data[j]["y"])
    return fit(*stack(data, ids), k, lam), best_threshold(np.concatenate(oof_p), np.concatenate(oof_y))


def score(fight, occs):
    """evaluate()'s six numbers plus sure matched pairs and sure right ones."""
    f, n, real, det, right, pairs = md.evaluate(fight.answers, occs)
    sure = sure_right = 0
    for o in occs:
        hit = [a for a in fight.answers if any(a["lo"] <= h["t"] <= a["hi"] for h in o["hits"])]
        if hit and o["margin"] >= SURE_MARGIN:
            sure += 1
            sure_right += any(o["move"] in a["ok"] for a in hit)
    return np.array([f, n, real, det, right, pairs, sure, sure_right])


def line(name, tot):
    f, n, real, det, right, pairs, sure, sr = tot
    return (f"{name}: recall {f}/{n} = {f / n:.0%}; precision {real}/{det} = {real / max(det, 1):.0%}; "
            f"sure {sure}/{pairs} = {sure / max(pairs, 1):.0%}, sure right {sr}/{sure} = {sr / max(sure, 1):.0%}")


def evaluate_grid():
    st, recs = settings(), recordings()
    ids = [i for i, r in recs.items() if observation_dir(r) and (observation_dir(r) / "move_occurrences.csv").exists()]
    fights = {i: Fight(i, recs[i], st) for i in ids}
    base = sum(score(f, md.detect(f.z, THR, NMS, LEAD)) for f in fights.values())
    print(line("without the classifier", base))
    datasets = {}
    for k, lam, thr in GRID:
        if thr not in datasets:
            datasets[thr] = dataset(fights.values(), thr)
            ys = np.concatenate([d["y"] for d in datasets[thr].values()])
            print(f"\ncounter threshold {thr}: {len(ys)} candidates, {ys.sum()} real counters, {len(ys) - ys.sum()} not")
        data = datasets[thr]
        tot, cand = np.zeros(8, int), np.zeros(4, int)
        for test in ids:
            mdl, pthr = train(data, [i for i in ids if i != test], k, lam)
            p = prob(mdl, data[test]["img"], data[test]["num"])
            keep = {r for r, x in zip(data[test]["rows"], p) if x >= pthr}
            tot += score(fights[test], md.detect(fights[test].z, THR, NMS, LEAD, counter=(CS, thr, keep.__contains__)))
            y = data[test]["y"]
            cand += [((p >= pthr) & (y == 1)).sum(), (y == 1).sum(), ((p >= pthr) & (y == 0)).sum(), (y == 0).sum()]
        print(line(f"  PCA {k}, L2 {lam}", tot) +
              f"   [candidates kept: real {cand[0]}/{cand[1]}, not {cand[2]}/{cand[3]}]")


def consistency():
    k, lam, thr = (int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (16, 10.0, 0.08)
    st, recs = settings(), recordings()
    ids = [i for i, r in recs.items() if observation_dir(r) and (observation_dir(r) / "move_occurrences.csv").exists()]
    data = dataset([Fight(i, recs[i], st) for i in ids], thr)
    mdl, pthr = train(data, ids, k, lam)
    print(f"trained on {len(ids)} dev-menu recordings (PCA {k}, L2 {lam}, counter threshold {thr}), probability >= {pthr}")

    def counter_for(rec_id):
        f = Fight(rec_id, recs[rec_id], st)
        d = dataset([f], thr)[rec_id]
        p = prob(mdl, d["img"], d["num"]) if d["rows"] else []
        keep = {r for r, x in zip(d["rows"], p) if x >= pthr}
        return CS, thr, keep.__contains__
    md.consistency(recs, st, THR, LEAD, counter_for)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"eval": evaluate_grid, "consistency": consistency}[sys.argv[1]]()
