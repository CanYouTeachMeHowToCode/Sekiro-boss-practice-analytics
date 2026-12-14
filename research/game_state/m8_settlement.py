"""How the game settled each hit, read from a battle log without the recognition's rules (V4 M8,
research/failure_attribution/plan_m8.md item 16; owner, 2026-12-13: an automatic reference, reported apart from the
owner's labels, and not used by the recognition in this round).

Usage: python -I m8_settlement.py <log.csv[.gz]> <boss slug>        prints the comparison with the recognition

The recognition (analysis/sekiro_analysis/gamelog/responses.py) reads a deflect or a guard from Wolf's animation, and a
re-press from the HP it cost. The settlement shows in three other places of the log:
  boss_posture   the boss loses posture in the instant of a deflect or a Mikiri (without losing HP then), not of a guard
  reaction       the boss's reaction: 8600-8699 / 9600-9699 his attack was deflected, 8700-8799 / 9700-9799 guarded
                 (c9997.hks: the damage types GUARDED_BOUND_ENEMY and GUARDED_NO_BOUND_ENEMY he is told)
  wolf_posture   what Wolf's posture lost against the attack's worth (attack_posture.csv, AtkStam): a guard costs twice
                 what a deflect does. The worth of one AtkStam is the save's; it is calibrated in each log from the hits
                 with a deflect's boss_posture or reaction
Each hit gets "deflect", "guard", "none" (no trace) or "conflict" (traces of both). A melee attack with posture to take
that took none from the boss is a guard's trace too, unless he had none left or his HP changed then (a deathblow refills both);
shots never cost him any, and attacks of AtkStam 0 cost nobody any.

reverse() looks the other way: traces with no hit of the recognition behind them, which a missed hit would leave.
"""
import csv
import sys
from bisect import bisect_left
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "analysis"))
from sekiro_analysis.gamelog import bosses, fights, responses  # noqa: E402

TABLE = REPO / "research/ground_truth/engine/attack_posture.csv"
BEFORE, AFTER = 0.08, 0.03          # a posture drop belongs to a contact from this long before it to this long after it
REACT_BEFORE, REACT_AFTER = 0.05, 0.2
DROP = 3                            # the boss's posture falling by more than this in one frame (it only rises by itself)
DEFLECTED, GUARDED = (0.8, 1.2), (1.7, 2.3)     # Wolf's loss over the attack's worth (a shot's is 0.94 and 1.87)
CALIBRATE = 5                       # at least this many deflects to calibrate a log
SETTLED = {"deflect": "deflect", "mikiri": "deflect", "guard": "guard"}     # what the game should have settled
REVERSE_SLACK = 0.1
OWN = ("own_attack", "own_attack_deflected", "prosthetic", "deathblow", "final_deathblow", "jump_kick")
OWN_LEAD = 0.6                      # an attack of Wolf's started this long before a drop of the boss's posture can have
#                                     caused it, unless he raised his guard after it; so can one the boss deflects as it drops


@lru_cache(maxsize=None)
def worths():
    """(boss, character, animation) -> the AtkStam of each of its hits, in the order of responses.hit_windows()."""
    groups = defaultdict(dict)
    for r in csv.DictReader(open(TABLE, encoding="utf-8")):
        start = float(r["start_s"])
        key = ("bullet", start) if r["kind"] == "bullet" else ("attack", r["hit"])
        g = groups[(r["boss"], r["character"], int(r["anim"]))].setdefault(key, [start, r["kind"], set()])
        g[0] = min(g[0], start)
        g[2] |= {int(x) for x in r["atk_stam"].split()}
    return {k: [v[2] for v in sorted(g.values(), key=lambda v: (v[0], v[1]))] for k, g in groups.items()}


def worth(boss, hit):
    """The AtkStam values a hit (fights.Hit) can have: several when its window has several judges."""
    chars = [c for c, first, last in boss.phases if first <= hit.phase <= last]
    for c in chars + [c for c in boss.characters.values() if c not in chars]:
        got = worths().get((boss.slug, c, hit.animation))
        if got and hit.number <= len(got):
            return got[hit.number - 1]
    return set()


class Log:
    """HP and posture of Wolf and the boss per frame, and the boss's starts, in seconds from the start of the log."""

    def __init__(self, path, boss):
        self.boss = boss
        rows, t0 = [], None
        with fights.open_log(path) as fh:
            for r in csv.DictReader(fh):
                t = float(r["t_perf"])
                t0 = t if t0 is None else t0
                rows.append((t - t0, r))
        self.t, self.wolf, self.chars = [], [], []
        for t, r in rows:
            if not self.t or self.t[-1] != t:
                self.t.append(t)
                self.wolf.append(None)
                self.chars.append({})
            if not r["hp"] or not r["post"]:
                continue
            v = (int(r["hp"]), int(r["post"]))
            if r["who"] == "wolf":
                self.wolf[-1] = v
            elif r["entity"] and int(r["entity"]) in boss.characters:
                self.chars[-1][(r["entity"], r["chr"])] = v
        frames = fights.read_frames(path, boss)
        self.reactions, prev = [], {}
        for t, _, present in frames:
            for c, v in present.items():
                for a in fights.started(prev.get(c, []), v[2]):
                    n = a % 1_000_000
                    if 8600 <= n < 8800 or 9600 <= n < 9800:
                        self.reactions.append((t, "deflect" if n % 1000 < 700 else "guard", a))
                prev[c] = v[2]
        self.timeline = responses.wolf_timeline(frames, 0, len(frames))
        self.boss_drops, self.wolf_drops = [], []           # (t, posture lost, left), (t, posture lost, HP lost, left)
        self.boss_hp = []                                   # (t,) of every change of the boss's HP
        for k in range(1, len(self.t)):
            for key, (hp, post) in self.chars[k].items():
                if key in self.chars[k - 1]:
                    hp0, post0 = self.chars[k - 1][key]
                    if hp != hp0:
                        self.boss_hp.append((self.t[k],))
                    if post0 - post > DROP and hp == hp0 and hp > 0:
                        self.boss_drops.append((self.t[k], post0 - post, post))
            if self.wolf[k] and self.wolf[k - 1]:
                (hp, post), (hp0, post0) = self.wolf[k], self.wolf[k - 1]
                if post < post0 or hp < hp0:
                    self.wolf_drops.append((self.t[k], max(0, post0 - post), max(0, hp0 - hp), post))


    def can_lose(self, t):
        """Whether a deflect at t would show in the boss's posture: he had some left, and his HP did not change then."""
        before = self.chars[max(0, bisect_left(self.t, t - BEFORE) - 1)]
        return any(post > DROP for _, post in before.values()) and not any(near(self.boss_hp, t, BEFORE, AFTER))


def near(items, t, before, after):
    i = bisect_left(items, (t - before,))
    while i < len(items) and items[i][0] <= t + after:
        yield items[i]
        i += 1


def traces(log, hit, start, scale):
    """The traces at a hit's contact: ({deflect / guard}, {trace: value}). start: the fight's, in the log."""
    t = start + hit.contact_s
    found, seen = set(), {}
    stam = worth(log.boss, hit)
    drop = next((d for _, d, _ in near(log.boss_drops, t, BEFORE, AFTER)), None)
    if drop:
        found.add("deflect")
        seen["boss_posture"] = drop
    elif hit.kind == "attack" and stam and 0 not in stam and log.can_lose(t):
        found.add("guard")
        seen["boss_posture"] = 0
    kinds = {k for _, k, _ in near(log.reactions, t, REACT_BEFORE, REACT_AFTER)}
    if kinds:
        found |= kinds
        seen["reaction"] = " ".join(sorted(kinds))
    _, lost, _, left = max(near(log.wolf_drops, t, BEFORE, AFTER), key=lambda d: d[1], default=(0, 0, 0, 0))
    if lost and scale and stam - {0}:
        ratios = [lost / (s * scale) for s in stam if s]
        as_deflect = any(DEFLECTED[0] <= r <= DEFLECTED[1] for r in ratios) and left > 0     # emptied, it lost less
        as_guard = any(GUARDED[0] <= r <= GUARDED[1] for r in ratios)
        if as_deflect != as_guard:
            found.add("deflect" if as_deflect else "guard")
            seen["wolf_posture"] = round(min(ratios, key=lambda r: abs(r - (1 if as_deflect else 2))), 2)
    return found, seen


def calibrate(log, found):
    """What one AtkStam costs Wolf's posture when he deflects, on this save: the median over the hits whose boss_posture
    or reaction says deflect, and that have one AtkStam."""
    values = []
    for f in found:
        for h in f.hits:
            stam = worth(log.boss, h)
            if h.contact_s is None or len(stam) != 1 or 0 in stam or h.kind != "attack" or h.response == "mikiri":
                continue
            seen, _ = traces(log, h, f.start_s, None)
            lost = max((p for _, p, _, left in near(log.wolf_drops, f.start_s + h.contact_s, BEFORE, AFTER) if left), default=0)
            if seen == {"deflect"} and lost:
                values.append(lost / min(stam))
    return median(values) if len(values) >= CALIBRATE else None


def settle(path, boss):
    """[(fight, {hit index: (settled, traces)})] for every hit with a contact whose response is the game's verdict, the
    log and its scale. settled: deflect, guard, none or conflict."""
    log = Log(path, boss)
    found = fights.analyze(path, boss)
    scale = calibrate(log, found)
    out = []
    for f in found:
        got = {}
        for i, h in enumerate(f.hits):
            if h.contact_s is None or h.response not in SETTLED:
                continue
            s, seen = traces(log, h, f.start_s, None if h.response == "mikiri" else scale)
            got[i] = ("conflict" if len(s) > 1 else s.pop() if s else "none", seen)
        out.append((f, got))
    return out, log, scale


def agrees(hit, settled):
    return "none" if settled == "none" else "same" if settled == SETTLED[hit.response] else "different"


def reverse(log, fight):
    """Traces with no hit behind them, in seconds into the fight: [(t, what)]. A boss reaction (8600-9799) or a posture
    drop of his while Wolf was not striking him, with no deflect, guard or Mikiri there; Wolf's HP (an HP drop of the
    analysis, fights.Fight.hp_drops) or posture falling with no contact there."""
    start, end = fight.start_s, fight.start_s + fight.duration_s
    met = [(start + t, h) for h in fight.hits if h.contact_s is not None
           for t in {h.contact_s, *(t for _, t in h.events), *(h.time_s + t for _, t in h.wolf)}]
    hp_drops = [start + t for t, _, _ in fight.hp_drops]
    out = []

    def behind(t, verdicts, after=REVERSE_SLACK):
        """A hit met Wolf up to `after` before t: at most a moment for a drop, longer for the boss's reaction."""
        return any(-after <= c - t <= REVERSE_SLACK and (not verdicts or h.response in SETTLED) for c, h in met)
    times = [t for t, _ in log.timeline]
    for t, kind, a in log.reactions:
        if start <= t <= end and not behind(t, True, REACT_AFTER):
            out.append((t - start, f"Boss 的反应 {a}（{'被弹开' if kind == 'deflect' else '被格挡'}）"))
    for t, lost, left in log.boss_drops:
        if not start <= t <= end or behind(t, True):
            continue
        i, j, k = (bisect_left(times, x) for x in (t - OWN_LEAD, t, t + 0.1))
        doing = [a for _, a in log.timeline[i:j] if responses.wolf_class(a) in OWN or a in responses.PRESSES]
        if (doing and responses.wolf_class(doing[-1]) in OWN) or \
                any(responses.wolf_class(a) == "own_attack_deflected" for _, a in log.timeline[j:k]):
            continue
        out.append((t - start, f"Boss 的架势掉了 {lost}" + ("，打空" if left == 0 else "")))
    for t, lost, hp, _ in log.wolf_drops:
        hp = hp if any(abs(x - t) < 0.02 for x in hp_drops) else 0
        if start <= t <= end and (hp or lost > DROP) and not behind(t, False):
            out.append((t - start, f"狼掉血 {hp}、掉架势 {lost}"))
    merged = []                         # the traces of one moment together
    for t, what in sorted(out):
        if merged and t - merged[-1][0] <= REVERSE_SLACK:
            merged[-1] = (merged[-1][0], f"{merged[-1][1]}；{what}")
        else:
            merged.append((t, what))
    return merged


def main():
    path, boss = sys.argv[1], bosses.get(sys.argv[2])
    result, log, scale = settle(path, boss)
    print(f"one AtkStam costs {scale:.3f}" if scale else "not calibrated (too few deflects)")
    table, odd = Counter(), []
    for n, (f, got) in enumerate(result, 1):
        for i, (s, seen) in got.items():
            h = f.hits[i]
            name = "repress" if "repress" in h.flags else h.response
            table[(name, "shot" if h.kind == "bullet" else "melee", agrees(h, s))] += 1
            if agrees(h, s) == "different":
                odd.append((n, h.contact_s, h.animation, h.number, name, s, seen))
        back = reverse(log, f)
        print(f"fight {n}: {len(got)} settled hits; traces with no hit behind them: {len(back)} {back[:6]}")
    for k, v in sorted(table.items()):
        print(" ", *k, v)
    for x in odd:
        print("  different:", *x)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main()
