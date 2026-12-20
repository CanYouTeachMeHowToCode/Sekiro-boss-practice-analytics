"""What a battle log says of each hit besides the Wolf animation the recognition reads, and what it cannot settle (V4 M8,
research/failure_attribution/plan_m8.md items 16 and 19): an automatic reference, reported apart from the owner's labels
and not used by the recognition.

Usage: python -I m8_settlement.py <log.csv[.gz]> <boss slug>        prints the evidence and the anomalies of each fight

The recognition (analysis/sekiro_analysis/gamelog/responses.py) names a deflect, guard, Mikiri or lightning from Wolf's own
animation. Other records of the same moment, each a channel of its own (evidence()):
  boss_posture   the boss loses posture in the instant of a deflect or a Mikiri (without losing HP then); standing still, it
                 speaks for a guard. Melee only: a shot costs him none, and an attack of AtkStam 0 costs nobody any
  reaction       the boss's own animation: 86xx / 96xx his attack was deflected, 87xx / 97xx guarded (c9997.hks: the damage
                 types he is told), 12100 his posture broke on the deflect, 13800 / 13100 he was caught by a Mikiri. In the
                 local logs every one of 144 Mikiris has one of the last two, and none of 1442 deflects
  wolf_posture   what Wolf's posture lost against the attack's worth (attack_posture.csv, AtkStam): a guard costs twice
                 what a deflect does, a Mikiri nothing. One AtkStam's worth is calibrated in each fight on its own, on the
                 deflects the boss's reaction calls deflected (calibrate(); at least CALIBRATE, else none: plan item 30).
                 The analysis reads it, and the HP, for a deflect pressed in the frame of its hit (responses.repressed(),
                 Hit.repress): for those it is no independent check and does not count (plan item 30, 2026-12-19); what
                 it read stays in the record ("used"), with how the analysis settled it and the frame times
  struck         the boss struck by the lightning Wolf sent back: a share of his full HP lost right after Wolf sent it,
                 by any means (fights.reversal_strikes())
  airborne       Wolf was off the ground when he caught it
A record counts for the nearest hit only. Graded against the recognition's answer:
  strong     two channels or more speak for it, and for nothing else
  weak       one channel does, or they cannot tell it from another answer
  none       no channel says anything
  conflict   a channel speaks against it, or they speak against each other
Two channels are two records, not two fights: they come from one log and one settlement, so "strong" says that the log
agrees with itself, not that a person has seen it.

scan() lists what is left open in a fight, by what it would change (KINDS): an event no hit explains, evidence against an
answer, a volley whose shots could be paired otherwise by distance and speed, an animation or a mapping with nothing behind
it. Everything is listed; nothing here is ever counted as right.
"""
import csv
import math
import sys
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "analysis"))
from sekiro_analysis.gamelog import bosses, fights, responses  # noqa: E402

TABLE = REPO / "research/ground_truth/engine/attack_posture.csv"
GIVEN = ("deflect", "guard", "mikiri", "lightning")         # the game's own verdict
FRAME = 1 / 60
DROP = 3                            # the boss's posture falling by more than this in one frame (it only rises by itself)
# a record belongs to a contact from this long before it to this long after it
WINDOWS = {"boss_posture": (0.08, 0.03), "wolf_posture": (0.08, 0.03), "reaction": (0.05, 0.2),
           "struck": (-fights.REVERSAL_WINDOW[0], fights.REVERSAL_WINDOW[1])}
REACTIONS = (((8600, 8699), "deflect"), ((9600, 9699), "deflect"), ((12100, 12100), "deflect"), ((8700, 8799), "guard"),
             ((9700, 9799), "guard"), ((13800, 13800), "mikiri"), ((13100, 13100), "mikiri"))
DEFLECTED, GUARDED = (0.8, 1.2), (1.7, 2.3)     # Wolf's loss over the attack's worth (a shot's is 0.94 and 1.87)
CALIBRATE = 5                       # at least this many deflects to calibrate a fight
RISE, TRAVEL = 0.3, 0.5             # metres: off the ground; a step that went somewhere (in the logs 98% and 99% do)
REVERSE_SLACK = 0.1
NEAR_LIMIT = 2 * FRAME              # an action this close to the age at which it stops counting
ROUNDING = 0.001                    # a hit's times are rounded to the millisecond (fights.Hit)
FRESH_PRESS = 0.4                   # the longest window of a press from standing or sprinting (SprintToDeflectGuard)
OWN = ("own_attack", "own_attack_deflected", "prosthetic", "combat_art", "deathblow", "final_deathblow", "jump_kick")
OWN_LEAD = 0.6                      # an attack of Wolf's started this long before a drop of the boss's posture can have
#                                     caused it, unless he raised his guard after it; so can one the boss deflects as it drops
# what can be left open: code -> (priority, name, the question for a person, what it would change)
KINDS = {
    "event": (1, "失败没对上哪一下", "这次掉血、被打崩或死亡，是哪一下造成的？", "这次失败算在哪一招上不可信，M7 会漏掉或算错"),
    "stray": (1, "狼的判定没对上哪一下", "这里是不是有一下程序没找到？", "可能漏了一下，出招和命中次数会少"),
    "hp": (1, "掉血没对上哪一下", "这次掉血是哪一下造成的？", "可能漏了一下，失败归因不完整"),
    "two": (1, "掉血旁边有两下", "打中你的是哪一下？", "这次掉血可能算在另一招上"),
    "conflict": (2, "痕迹和识别矛盾", "这一下是弹开、格挡还是识破？", "这一下的应对不可信"),
    "trace": (2, "有痕迹却没有这一下", "这里是不是有一下程序没找到，或者认错了应对？", "可能漏了一下弹开或格挡"),
    "volley": (3, "连发有别的配法", "这一轮哪一发没碰到？", "这一轮每一发的应对可能整体错位"),
    "flight": (3, "飞行时间对不上，另一下更说得通", "打中你的是哪一下？", "这一下的应对和掉血可能是另一下的"),
    "unknown": (4, "没见过的狼动画", "这个动作是什么？", "分类表要补这个动画"),
    "unclear": (4, "程序说看不出来", "这一下你做了什么？", "这一下没有应对"),
    "lightning": (4, "雷反没有旁证", "这一下接住雷了吗？", "这一下的雷反只靠狼的动画"),
    "place": (4, "动作和位置对不上", "这一下你真的垫步或起跳了吗？", "这一下的应对可能认错"),
    "again": (4, "重算的动作和识别不同", "这一下到来前你最后做了什么？", "识别或核对有一边算错"),
    "none": (5, "没有任何痕迹", "这一下的应对对吗？", "这一下只有狼的动画作依据"),
    "posture": (5, "Boss 架势掉了，没有弹开的别的迹象", "", "多半是转阶段或忍具造成的，不影响应对"),
    "limit": (5, "卡在时限上，差不到两帧", "", "动作刚好卡在时限上，按定义由日志计算"),
}


# ------------------------------------------------------------------------------------------------------ the records


@lru_cache(maxsize=None)
def table():
    """(boss, character, animation) -> of each of its hits, in the order of responses.hit_windows(): the AtkStam values and
    the (least, most) speed of its projectiles, or None when one does not fly straight."""
    groups = defaultdict(dict)
    for r in csv.DictReader(open(TABLE, encoding="utf-8")):
        start = float(r["start_s"])
        key = ("bullet", start) if r["kind"] == "bullet" else ("attack", r["hit"])
        g = groups[(r["boss"], r["character"], int(r["anim"]))].setdefault(key, [start, r["kind"], set(), []])
        g[0] = min(g[0], start)
        g[2] |= {int(x) for x in r["atk_stam"].split()}
        g[3].append((float(r["speed_min"]), float(r["speed_max"])) if r["speed_min"] else None)
    return {k: [(v[2], None if None in v[3] else (min(a for a, _ in v[3]), max(b for _, b in v[3])))
                for v in sorted(g.values(), key=lambda v: (v[0], v[1]))] for k, g in groups.items()}


def of_hit(boss, hit):
    chars = [c for c, first, last in boss.phases if first <= hit.phase <= last]
    for c in chars + [c for c in boss.characters.values() if c not in chars]:
        got = table().get((boss.slug, c, hit.animation))
        if got and hit.number <= len(got):
            return got[hit.number - 1]
    return set(), None


def entities_of(boss, hit):
    """The entity IDs of the boss's characters in the hit's phase (Boss.phases): the instance being hit. Castle
    Genichiro's phase 1-2 instance stays loaded, its posture full, all through phase 3 (round 3, 2026-12-19)."""
    chars = {c for c, first, last in boss.phases if first <= hit.phase <= last}
    return {e for e, c in boss.characters.items() if c in chars} or set(boss.characters)


def reaction(anim):
    n = anim % 1_000_000
    return next((what for (a, b), what in REACTIONS if a <= n <= b), None)


class Log:
    """HP, posture and place of Wolf and the boss per frame, and the boss's starts, in seconds from the start of the log."""

    def __init__(self, path, boss):
        self.boss = boss
        rows, t0 = [], None
        with fights.open_log(path) as fh:
            for r in csv.DictReader(fh):
                t = float(r["t_perf"])
                t0 = t if t0 is None else t0
                rows.append((t - t0, r))
        self.t, self.wolf, self.chars, self.place = [], [], [], []
        for t, r in rows:
            if not self.t or self.t[-1] != t:
                self.t.append(t)
                self.wolf.append(None)
                self.chars.append({})
                self.place.append([None, []])           # Wolf's, the boss's
            mine = r["entity"] and int(r["entity"]) in boss.characters
            if r["x"]:
                at = (float(r["x"]), float(r["y"]), float(r["z"]))
                if r["who"] == "wolf":
                    self.place[-1][0] = at
                elif mine:
                    self.place[-1][1].append(at)
            if not r["hp"] or not r["post"]:
                continue
            v = (int(r["hp"]), int(r["post"]))
            if r["who"] == "wolf":
                self.wolf[-1] = v
            elif mine:
                self.chars[-1][(r["entity"], r["chr"])] = v
        frames = fights.read_frames(path, boss)
        self.reactions, prev = [], {}                       # (t, what it says, animation)
        for t, _, present in frames:
            for c, v in present.items():
                self.reactions += [(t, reaction(a), a) for a in fights.started(prev.get(c, []), v[2]) if reaction(a)]
                prev[c] = v[2]
        self.timeline = responses.wolf_timeline(frames, 0, len(frames))
        # what his own items cost him (fights.SELF_COST; owner, 2026-12-17) is no record of a hit
        self.own = [frames[k][0] for k, _ in fights.own_costs(frames, 0, len(frames))]
        self.times = [t for t, _ in self.timeline]
        self.boss_drops, self.wolf_drops = [], []           # (t, posture lost, left), (t, posture lost, HP lost, left)
        self.boss_hp = []                                   # (t, HP lost or gained)
        # (t, HP lost) of the boss struck by a lightning Wolf sent back: the analysis's rule (owner, 2026-12-16)
        self.strikes = fights.reversal_strikes(frames, 0, len(frames), boss)
        for k in range(1, len(self.t)):
            for key, (hp, post) in self.chars[k].items():
                if key in self.chars[k - 1]:
                    hp0, post0 = self.chars[k - 1][key]
                    if hp != hp0:
                        self.boss_hp.append((self.t[k], hp0 - hp))
                    if post0 - post > DROP and hp == hp0 and hp > 0:
                        self.boss_drops.append((self.t[k], post0 - post, post))
            if self.wolf[k] and self.wolf[k - 1] and not any(abs(self.t[k] - c) < 0.005 for c in self.own):
                (hp, post), (hp0, post0) = self.wolf[k], self.wolf[k - 1]
                if post < post0 or hp < hp0:
                    self.wolf_drops.append((self.t[k], max(0, post0 - post), max(0, hp0 - hp), post))

    def can_lose(self, t, entities=None):
        """Whether a deflect at t would show in the boss's posture: the instance hit (`entities`, entities_of(); any
        when None) had some left, and his HP did not change then. Round 3 (2026-12-19, A1 and A4): any instance was
        asked, and castle Genichiro's phase 1-2 one, still loaded and full, made a phase-3 deflect with no posture left
        look like a guard."""
        before, after = WINDOWS["boss_posture"]
        chars = self.chars[max(0, bisect_left(self.t, t - before) - 1)]
        return any(post > DROP for (e, _), (_, post) in chars.items() if entities is None or int(e) in entities) and \
            not any(near(self.boss_hp, t, before, after))

    def path(self, a, b):
        """Wolf's places from a to b."""
        return [self.place[k][0] for k in range(bisect_left(self.t, a), bisect_right(self.t, b)) if self.place[k][0]]

    def distance(self, t):
        """Between Wolf and the boss at t, in metres, or None."""
        for k in range(bisect_left(self.t, t - 0.03), bisect_right(self.t, t + 0.03)):
            wolf, boss = self.place[k]
            if wolf and boss:
                return min(math.dist(wolf, b) for b in boss)
        return None


def near(items, t, before, after):
    i = bisect_left(items, (t - before,))
    while i < len(items) and items[i][0] <= t + after:
        yield items[i]
        i += 1


# ----------------------------------------------------------------------------------------------------- the evidence


def claim(events, contacts, channel):
    """Each record to the nearest of the contacts whose window it falls in: {hit index: [record]}."""
    before, after = WINDOWS[channel]
    out = defaultdict(list)
    for e in events:
        who = [(abs(e[0] - t), i) for t, i in contacts if t - before <= e[0] <= t + after]
        if who:
            out[min(who)[1]].append(e)
    return out


def evidence(log, fight, scale):
    """{hit index: {"grade", "says": {channel: the answers it allows}, "values", "used", "repress"}} of every hit the
    recognition gives a verdict of the game. What a channel says never depends on the recognition's answer. scale: the
    fight's (calibrate()). For a deflect pressed in the frame of its hit (Hit.repress set) Wolf's posture decided the answer,
    so it is kept in "used" and not in "says"; "repress" holds how the analysis settled it, the press against the contact
    and the longest frame interval around the contact (plan item 30)."""
    start = fight.start_s
    contacts = [(start + h.contact_s, i) for i, h in enumerate(fight.hits) if h.contact_s is not None and h.response in GIVEN]
    flashes = [(t, i) for t, i in contacts if fight.hits[i].response == "lightning"]
    drops, wolf = claim(log.boss_drops, contacts, "boss_posture"), claim(log.wolf_drops, contacts, "wolf_posture")
    reactions, strikes = claim(log.reactions, contacts, "reaction"), claim(log.strikes, flashes, "struck")
    out = {}
    for t, i in contacts:
        h, says, values, used = fight.hits[i], {}, {}, {}
        stam, _ = of_hit(log.boss, h)
        if h.response == "lightning":
            if strikes[i]:
                says["struck"], values["struck"] = {"lightning"}, strikes[i][0][1]
            ys = [p[1] for p in log.path(t - 0.6, t + 0.05)]
            # a combat art sends it back from the ground, and is told by the blow itself: no second channel
            if ys and max(ys) - min(ys) >= RISE and "art" not in h.flags:
                says["airborne"], values["airborne"] = {"lightning"}, round(max(ys) - min(ys), 2)
        else:
            if h.kind == "attack" and drops[i]:
                says["boss_posture"], values["boss_posture"] = {"deflect", "mikiri"}, drops[i][0][1]
            elif h.kind == "attack" and stam and 0 not in stam and log.can_lose(t, entities_of(log.boss, h)) and \
                    not any(near(log.boss_drops, t, *WINDOWS["boss_posture"])):
                says["boss_posture"], values["boss_posture"] = {"guard"}, 0
            for _, what, anim in reactions[i]:
                says.setdefault("reaction", set()).add(what)
                values["reaction"] = anim
            if len(says.get("reaction", ())) > 1:
                says["reaction"] = set()                        # he did two things at once: they speak against each other
            lost, left = max(((p, left) for _, p, _, left in wolf[i]), default=(0, None))
            if lost and scale and stam - {0}:
                ratios = [lost / (s * scale) for s in stam if s]
                as_deflect = any(DEFLECTED[0] <= r <= DEFLECTED[1] for r in ratios) and left > 0     # emptied, it lost less
                as_guard = any(GUARDED[0] <= r <= GUARDED[1] for r in ratios)
                if as_deflect != as_guard:
                    said = {"deflect" if as_deflect else "guard"}
                    ratio = round(min(ratios, key=lambda r: abs(r - (1 if as_deflect else 2))), 2)
                    if h.repress is None:
                        says["wolf_posture"], values["wolf_posture"] = said, ratio
                    else:
                        used["wolf_posture"] = {"says": sorted(said), "ratio": ratio}
        record = {"grade": grade(h.response, says), "says": {k: sorted(v) for k, v in says.items()}, "values": values}
        if h.repress is not None:
            lost, left = max(((p, left) for _, p, _, left in wolf[i]), default=(0, None))
            used["wolf_posture_raw"] = {"lost": lost, "left": left, "stam": sorted(stam), "scale": scale}
            k = bisect_left(log.t, t)
            gap = max((log.t[j] - log.t[j - 1] for j in range(max(1, k - 2), min(len(log.t), k + 3))), default=None)
            record["repress"] = {"basis": h.repress, "press_s": h.press_s, "frame_gap_s": round(gap, 4) if gap else None}
            record["used"] = used
        out[i] = record
    return out


def in_words(e):
    """What an evidence()'s channels say, for a person."""
    zh = {"deflect": "弹开", "guard": "格挡", "mikiri": "识破", "lightning": "雷反"}
    names = {"boss_posture": "Boss 架势掉了 {}", "reaction": "Boss 的反应 {}", "wolf_posture": "狼扣的架势是弹开的 {} 倍",
             "struck": "Boss 被雷击中掉血 {}", "airborne": "狼离地 {} 米"}
    return "；".join(f"{names[k].format(e['values'][k])}（{'或'.join(zh[x] for x in v) or '前后矛盾'}）" for k, v in e["says"].items()) or "没有"


def grade(response, says):
    if not says:
        return "none"
    common = set.intersection(*map(set, says.values()))
    if response not in common:
        return "conflict"
    return "strong" if common == {response} and len(says) > 1 else "weak"


def calibrate(log, fight):
    """What one AtkStam costs Wolf's posture when he deflects, in this fight alone (plan item 30, 2026-12-19): the median
    over its melee hits the boss's reaction calls deflected and that have one AtkStam, at least CALIBRATE of them; else
    None, never another fight's."""
    values = []
    contacts = [(fight.start_s + h.contact_s, i) for i, h in enumerate(fight.hits) if h.contact_s is not None and h.kind == "attack"]
    said, wolf = claim(log.reactions, contacts, "reaction"), claim(log.wolf_drops, contacts, "wolf_posture")
    for _, i in contacts:
        stam, _ = of_hit(log.boss, fight.hits[i])
        lost = max((p for _, p, _, left in wolf[i] if left), default=0)
        if {what for _, what, _ in said[i]} == {"deflect"} and len(stam) == 1 and 0 not in stam and lost:
            values.append(lost / min(stam))
    return median(values) if len(values) >= CALIBRATE else None


# ------------------------------------------------------------------------------------- the shots, and the last action


def flight(log, fight, hit):
    """When a shot can have reached Wolf, in seconds after it was fired: (earliest, likeliest, latest) from the distance then
    and its speed, or None when it does not fly straight or the log has no place. In the local logs the likeliest is within
    0.04 s of the contact for every shot of a volley that met him."""
    _, speed = of_hit(log.boss, hit)
    d = log.distance(fight.start_s + hit.time_s)
    if speed is None or d is None:
        return None
    return responses.shot_flight(d, speed)


def volleys(log, fight):
    """The plays of an animation with shots that met him: [(hit indexes of its shots, the contacts in order, every way to
    pair them in order that distance and speed allow)]."""
    plays = defaultdict(list)
    for i, h in enumerate(fight.hits):
        if h.kind == "bullet":
            plays[(h.occurrence, h.animation)].append(i)
    for shots in plays.values():
        shots.sort(key=lambda i: fight.hits[i].time_s)
        met = [fight.hits[i].contact_s for i in shots if fight.hits[i].contact_s is not None]
        if not met:
            continue

        def can(i, t):
            at, span = t - fight.hits[i].time_s, flight(log, fight, fight.hits[i])
            return span[0] <= at <= span[2] if span else 0 <= at <= responses.BULLET_FLIGHT
        yield shots, met, [w for w in combinations(shots, len(met)) if all(can(i, t) for i, t in zip(w, sorted(met)))]


def last_actions(log, fight):
    """{hit index: (what, seconds before its window, animation)} of the hits without the game's verdict: the last thing Wolf
    did up to the hit, whatever its age, read again from his starts. what: a response, or None when the last start was no
    action (walking, landing, being struck, letting go of the guard)."""
    flights, out = defaultdict(list), {}
    for h in fight.hits:
        if h.kind == "bullet" and h.contact_s is not None:
            flights[(h.occurrence, h.animation)].append(h.contact_s - h.time_s)
    for i, h in enumerate(fight.hits):
        if h.response in GIVEN:
            continue
        opened = fight.start_s + h.time_s
        seen = sorted(flights[(h.occurrence, h.animation)])
        # a hit's times are kept to the millisecond: a start in the window's last frame counts, as in the analysis (a
        # tester's Isshin fight of 2026-12-13, a step at the end of 3012's window, was read as the step 0.93 s before)
        # a shot that met nobody: its likeliest flight from this log's places (flight()), as the analysis takes it
        # (80366ec); 0.3 s only without a place or a speed
        span = flight(log, fight, h) if h.kind == "bullet" and h.contact_s is None and not seen else None
        until = fight.start_s + h.contact_s - FRAME / 2 if h.contact_s is not None else \
            opened + (seen[len(seen) // 2] if seen else span[1] if span else responses.BULLET_REACH) if h.kind == "bullet" else \
            fight.start_s + h.end_s + ROUNDING
        out[i] = (None, None, None)
        starts = log.timeline[bisect_left(log.times, until - 6):bisect_right(log.times, until)]
        for k in range(len(starts) - 1, -1, -1):
            t, a = starts[k]
            cls, (what, _) = responses.wolf_class(a), responses.action(a)
            # a cut out of a step is part of that step while the step is within its lead (owner, 2026-12-19)
            if a in responses.STEP_ATTACKS and (step := responses.step_behind(starts, k)) and \
                    opened - step[0] <= responses.LEADS["dodge"]:
                out[i] = ("dodge", opened - step[0], step[1])
                break
            if cls in responses.STRUCK:
                break
            if what:
                out[i] = (what, opened - t, a)
                break
            if t <= opened and not (cls in responses.TRANSPARENT and a not in responses.RELEASES):
                break
    return out


def facts(log, fight, hit):
    """What the log has around a hit, in words, for whoever looks at it: Wolf's starts and what he lost, in seconds from
    the hit's window."""
    opened, end = fight.start_s + hit.time_s, fight.start_s + max(hit.end_s, hit.contact_s or 0) + 0.2
    zh = {"deflect": "弹开", "guard": "格挡", "guard_input": "按防御键", "mikiri": "识破", "jump": "跳", "jump_kick": "空中踢", "step": "垫步",
          "own_attack": "出刀", "prosthetic": "忍具", "combat_art": "战技", "own_attack_deflected": "刀被弹开", "deathblow": "忍杀", "hit": "受击",
          "posture_break": "被打崩", "grabbed": "被抓", "death": "死亡", "revival": "复活", "lightning": "雷", "movement": "走动",
          "recovery": "起身", "item": "用道具", "final_deathblow": "忍杀", "unknown": "没见过的动画"}
    said = [(t, "松开防御" if a in responses.RELEASES else "落地" if responses.is_landing(a) else zh[responses.wolf_class(a)])
            for t, a in log.timeline if opened - 1.2 <= t <= end and responses.wolf_class(a) in zh]
    said += [(t, "、".join([f"掉血 {hp}"] * bool(hp) + [f"掉架势 {p}"] * bool(p > DROP))) for t, p, hp, _ in log.wolf_drops
             if opened - 0.1 <= t <= end and (hp or p > DROP)]
    out = []                            # the same thing again and again is told with its first and its last start
    for t, what in sorted(said):
        if out and out[-1][2] == what:
            out[-1][1] = t - opened
        else:
            out.append([t - opened, t - opened, what])
    return "，".join(f"{a:+.2f}{f' 到 {b:+.2f} 一直' if b > a else ''} {what}" for a, b, what in out) or "没有动作"


# ---------------------------------------------------------------------------------------------------- what is open


def reverse(log, fight):
    """Records with no hit behind them, in seconds into the fight: [(t, code, what)]. A reaction of the boss's or a posture
    drop of his while Wolf was not striking him, with no verdict of the game there; Wolf's HP (an HP drop of the analysis,
    fights.Fight.hp_drops) or posture falling with no contact there."""
    start, end = fight.start_s, fight.start_s + fight.duration_s
    met = [(start + t, h) for h in fight.hits if h.contact_s is not None
           for t in {h.contact_s, *(t for _, t in h.events), *(h.time_s + t for _, t in h.wolf)}]
    hp_drops = [start + t for t, _, _ in fight.hp_drops]
    zh = {"deflect": "被弹开", "guard": "被格挡", "mikiri": "被识破"}
    out = []

    def behind(t, verdicts, after=REVERSE_SLACK):
        """A hit met Wolf up to `after` before t: at most a moment for a drop, longer for the boss's reaction."""
        return any(-after <= c - t <= REVERSE_SLACK and (not verdicts or h.response in GIVEN) for c, h in met)
    for t, what, a in log.reactions:
        if start <= t <= end and not behind(t, True, WINDOWS["reaction"][1]):
            out.append((t - start, "trace", f"Boss 的反应 {a}（{zh[what]}）"))
    for t, lost, left in log.boss_drops:
        if not start <= t <= end or behind(t, True):
            continue
        i, j, k = (bisect_left(log.times, x) for x in (t - OWN_LEAD, t, t + 0.1))
        doing = [a for _, a in log.timeline[i:j] if responses.wolf_class(a) in OWN or a in responses.PRESSES]
        if (doing and responses.wolf_class(doing[-1]) in OWN) or \
                any(responses.wolf_class(a) == "own_attack_deflected" for _, a in log.timeline[j:k]):
            continue
        press, _ = responses.press_before(log.timeline, log.times, t)
        could = press and t - press[1] <= FRESH_PRESS + FRAME     # a deflect needs a fresh press
        out.append((t - start, "trace" if could else "posture", f"Boss 的架势掉了 {lost}" + ("，打空" if left == 0 else "")))
    for t, lost, hp, _ in log.wolf_drops:
        hp = hp if any(abs(x - t) < 0.02 for x in hp_drops) else 0
        if start <= t <= end and (hp or lost > DROP) and not behind(t, False):
            out.append((t - start, "hp" if hp else "trace", f"狼掉血 {hp}、掉架势 {lost}"))
    merged = []                         # the records of one moment together, under the gravest
    for t, code, what in sorted(out):
        if merged and t - merged[-1][0] <= REVERSE_SLACK:
            first, was, said = merged[-1]
            merged[-1] = (first, min(was, code, key=lambda c: KINDS[c][0]), f"{said}；{what}")
        else:
            merged.append((t, code, what))
    return merged


def unknown_elsewhere(log, fight):
    """[(seconds into the fight, animation)]: every start of an animation of Wolf's the class table does not know, anywhere
    in the fight, but those a hit is flagged with (owner, 2026-12-17: the plan's "no unknown animation of Wolf's in a boss
    fight", not only those just before a hit; the Homeward Idol had been used with no attack near)."""
    seen = [(a, h.time_s + dt) for h in fight.hits if "unknown" in h.flags for a, dt in h.wolf]
    span = log.timeline[bisect_left(log.times, fight.start_s):bisect_left(log.times, fight.start_s + fight.duration_s + FRAME)]
    return [(round(t - fight.start_s, 3), a) for t, a in span if responses.wolf_class(a) == "unknown"
            and not any(a == b and abs(t - fight.start_s - x) < 0.02 for b, x in seen)]


def scan(log, fight, found):
    """Everything left open in a fight: [{"code", "t" (seconds into the fight), "hits": [index], "what"}]. found:
    evidence()'s."""
    out, hits = [], fight.hits
    add = lambda code, t, idx, what="": out.append({"code": code, "t": round(t, 3), "hits": list(idx), "what": what})
    zh = {"damage": "掉血", "posture_break": "被打崩", "death": "死亡"}
    for f in fight.failures:
        for kind, t, why in f.unmatched:
            add("event", t, [], f"{zh.get(kind, kind)}：{why}")
    for t, a, _ in fight.unmatched_responses:
        add("stray", t, [], f"狼的动画 {a}")
    for t, code, what in reverse(log, fight):
        add(code, t, [], what)
    windows = [{"kind": h.kind, "t0": h.time_s, "t1": h.end_s} for h in hits]
    for i, h in enumerate(hits):
        if h.contact_s is not None and h.kind == "attack":
            rivals = [j for j, x in enumerate(hits) if j != i and x.kind == "attack" and
                      responses.cost(windows[j], h.contact_s) is not None and (x.response, x.outcomes) != (h.response, h.outcomes)]
            if rivals and any(kind == "damage" for kind, _ in h.events):
                add("two", h.contact_s, [i, *rivals])
        if "unknown" in h.flags:
            add("unknown", h.time_s, [i], "、".join(str(a) for a, _ in h.wolf if responses.wolf_class(a) == "unknown"))
        if h.response == "unclear":                     # verdicts of two kinds fell to this hit: once per hit
            add("unclear", h.time_s, [i], "、".join(f"{a}（{responses.wolf_class(a)}）" for a, _ in h.wolf
                                                    if responses.wolf_class(a) in responses.RESPONDED))
    for t, a in unknown_elsewhere(log, fight):
        add("unknown", t, [], f"狼的动画 {a}（附近没有 Boss 的攻击）")
    for i, e in found.items():
        if e["grade"] == "conflict":
            add("conflict", hits[i].contact_s, [i], in_words(e))
        elif e["grade"] == "none":
            add("lightning" if hits[i].response == "lightning" else "none", hits[i].contact_s, [i])
    for shots, met, ways in volleys(log, fight):
        now = tuple(i for i in shots if hits[i].contact_s is not None)
        if len(ways) > 1 or ways and now not in ways:
            which = lambda w: f"第 {'、'.join(str(shots.index(i) + 1) for i in w)} 发"
            add("volley", met[0], shots, f"按距离和速度，碰到的是{'，或者'.join(map(which, ways))}；程序说是{which(now)}")
        for i in now if not ways else ():                   # too long or too short a flight, and another hit that fits
            t, span = hits[i].contact_s, flight(log, fight, hits[i])
            if span and not span[0] <= t - hits[i].time_s <= span[2] and (rivals := [
                    j for j, x in enumerate(hits) if j not in shots and (
                        (s := flight(log, fight, x)) and s[0] <= t - x.time_s <= s[2] if x.kind == "bullet" else
                        responses.cost(windows[j], t) is not None)]):
                add("flight", t, [i, *rivals], f"飞了 {t - hits[i].time_s:.2f} 秒，按距离和速度最多 {span[2]:.2f} 秒")
    for i, (what, age, anim) in last_actions(log, fight).items():
        h, lead = hits[i], responses.LEADS.get(what)
        if h.response == "unclear":
            continue
        begun = fight.start_s + h.time_s - age if what else None
        last = fight.start_s + (h.contact_s if h.contact_s is not None else h.end_s)
        differs = (what if what and age <= lead else None) != (None if h.response == "none" else h.response)
        if what and abs(age - lead) <= NEAR_LIMIT:
            add("limit", h.time_s, [i], f"动作在 {age:.3f} 秒前开始，时限 {lead} 秒")
        elif differs and what and abs(begun - last) <= FRAME:
            add("limit", h.time_s, [i], "动作和判定结束在同一帧")
        elif differs:
            add("again", h.time_s, [i], f"重算是 {what}，{age:.3f} 秒前" if what else "重算没有动作")
        if h.response in ("dodge", "jump") and what == h.response:
            till = begun + (0.4 if h.response == "dodge" else 0.6)
            if h.outcomes != ("no_contact",) and last < till:
                continue                                        # struck on the way: he did not get there
            way = log.path(begun - 0.05, till)
            if h.response == "jump":
                odd = way and max(p[1] for p in way) - way[0][1] < RISE and responses.wolf_class(anim) != "jump_kick"
            else:                                               # GroundStep_N, the step on the spot, goes nowhere
                odd = way and max(math.dist((p[0], p[2]), (way[0][0], way[0][2])) for p in way) < TRAVEL and \
                    not responses.wolf_classes()[anim][0].endswith("_N")
            if odd:
                add("place", h.time_s, [i], str(anim))
    return sorted(out, key=lambda a: (KINDS[a["code"]][0], a["t"]))


def read(path, boss):
    """[(fight, its evidence, what is left open)] of a log, with the log and each fight's scale."""
    log = Log(path, boss)
    found = fights.analyze(path, boss)
    scales = [calibrate(log, f) for f in found]
    out = []
    for f, scale in zip(found, scales):
        e = evidence(log, f, scale)
        out.append((f, e, scan(log, f, e)))
    return out, log, scales


def main():
    result, _, scales = read(sys.argv[1], bosses.get(sys.argv[2]))
    for n, ((f, e, left), scale) in enumerate(zip(result, scales), 1):
        print(f"fight {n}: {len(f.hits)} hits; one AtkStam costs " + (f"{scale:.3f}" if scale else "nothing calibrated (too few deflects)"))
        print(f"   {dict(Counter((f.hits[i].response, x['grade']) for i, x in e.items()))}")
        for a in left:
            print(f"   P{KINDS[a['code']][0]} {KINDS[a['code']][1]} {a['t']} {a['what']} {[(f.hits[i].animation, f.hits[i].number, f.hits[i].response) for i in a['hits']]}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main()
