"""Every hit of a fight's move occurrences, with what Wolf did and what came of it (V4 M8 step 2,
research/failure_attribution/plan_m8.md). Facts only: whether a response was good is M7's question (owner, 2026-12-12).

A hit is one damage window of an occurrence's animation that its play reached (fights.own_occurrences: the play's time
passed the window's start): an attack window, the windows of one hit number together (3080's judges 400 and 940,
3007's five short pieces), or a shot, the projectiles fired in the same frame together (3047's spread). Its time is read
off the play's frames, so a pause moves it as it moved the game (the Isshin log of 2026-12-04 was paused for 8 s inside
his 3045). The throw after a catch (4100, 4110: the animations with a throw window) has no hits of its own: its damage
is the catch's. A play stopped before a window does not reach it; no hit is added or dropped to make a count fit.

Contacts are what Wolf's side of the log shows when a hit met him (his animation starts by fights.started(), classed by
the owner's table, tables/wolf_classes.csv, 2026-12-12):
  the game's verdict   one of his deflect (Repartition and the projectile deflect included), guard or Mikiri animations,
                       or catching a lightning (fights.CHARGE_ANIMS)
  being struck         a hit reaction, posture break, grab or death, or the lightning shock on the ground
  his HP               a drop (fights.wolf_events, and the HP a lightning reversal costs)
Contacts within MOMENT of each other are one moment (a guard and the HP it cost). The moments are given to the hits
(assign()):
  1. attack windows: a moment from PRE before a window to LAG after it (in the local logs 97% of the moments come within
     0.02 s of a window's end, 99.9% within 0.05 s); the nearest hit takes it, one verdict per hit;
     an HP drop only goes to a hit of the animation the failure attribution named for it (attribution.answer())
  2. shots: the shots of one play take the moments up to BULLET_FLIGHT after them, in order, choosing the shots that
     leave the flight times most alike and then shortest (three shots of Isshin's volley deflected and the fourth
     guarded at a cost: the cost is the fourth's, not the first's). First those that flew STRAIGHT_FLIGHT at most, the
     play fired last before the others, then what is left as far as BULLET_FLIGHT, the plays in order: a moment an arrow
     fired just now explains is not the arrow's of a second before (owner, 2026-12-14)
  3. attack windows again, up to POST after them, as far as the failures look (attribution.answer())
  4. a lightning he caught and did not send back shocks him when he lands (castle 2026-11-30, 0.95 s later): the shot's;
     a throw's damage: the latest hit of the same move up to THROW_SPAN before it (the catch)
Verdicts left over mean a hit the occurrences missed; read_hits() returns them.

What Wolf did (response):
  deflect, guard, mikiri, lightning   the game's verdict that fell to the hit
  dodge, jump, prosthetic,            otherwise what he was doing as it came: of his starts until the contact (or the
  combat_art, attack,
                                      window's end, or the volley's usual flight after a shot, BULLET_REACH when no shot
                                      of it met him), the latest step from STEP_LEAD before the window (getting up with
                                      a step too: the step button pressed while he lies or reels, owner, 2026-12-16),
                                      jump or jump kick from JUMP_LEAD before it with no landing before the window
                                      opened, prosthetic
  guard_up                            tool from TOOL_LEAD before it (the tool is its ID range: 704 = shuriken), combat
                                      art from ATTACK_LEAD before it (its own class, its ID range in tool, e.g. 1103;
                                      owner, 2026-12-16), attack
                                      of his (or his attack the boss deflected) from ATTACK_LEAD before it, or guard
                                      press from GUARD_LEAD before it not let go before the window opened (doing())
  none                                no response observed
  unclear                             verdicts of two kinds fell to one hit
A perfect deflect that empties the boss's posture plays no deflect animation (owner, 2026-12-13, plan_m8.md item 17): it is
HardDeflectStagger (STAGGERS), or the paired deathblow that starts from it at once, ...510100, which counts as the deflect of
one melee hit on the conditions of deflect_deathblows() and stays a deathblow animation. Both are flagged broke.
A hit that killed Wolf while his guard was up and its perfect-deflect window open, by an attack without a 危 window,
is a deflect, flagged died: his death animation replaced the deflect's (owner, 2026-12-12: the 12-09 test video at
23:29.9, the Mortal Blade deflected, its magic damage killing him; the posture it cost equals a deflected Mortal Blade's,
121, a hit's is 236).
A hit that killed Wolf while the boss that struck reacted at the same moment as to an attack Wolf guarded (87xx, 97xx) is a
guard, flagged died: the chip damage of a guard took his last HP (owner, 2026-12-16; guard_that_killed()).
A deflect pressed again in the very frame the hit landed, after the earlier press's window had lapsed, that the game
settled as a guard is a guard, flagged repress (owner, 2026-12-12; repressed()). Wolf's posture tells it (owner,
2026-12-16): a guard costs twice a deflect's (by_posture()), on the scale of that fight alone (plan item 30, 2026-12-19);
his HP only where the posture cannot tell, since a guard costs none with Kuro's Charm. Every such hit keeps how it was
settled (Hit.repress: posture, hp, or unsettled: kept the deflect of its animation with nothing to tell it, which an HP
left whole does not do with the charm). A deflect that costs HP for another reason stays a deflect: the Mortal Blade's slashes
(judges 420, 421 of the Way of Tomoe) carry magic damage (AtkMag 128 beside AtkPhys 32), which a deflect does not stop
(the owner: only the Suzaku's Lotus Umbrella or Divine Confetti does), and Owl's 3017 slash fire damage (AtkFire 104
beside AtkPhys 104): the three other deflects with an HP loss in the logs.
A deflect or guard with the Loaded Umbrella counts as the sword's (owner, 2026-12-16), flagged umbrella, its tool 764;
so does a guard raised with it (guard_up, tool 764).
Each hit also keeps Wolf's guard behind it (press_before()): which press, how long before, and whether its window
(PRESSES, from his TAE: its start and end) was still open. A press right after a deflect shows as a layer (REPRESS).
What came of it (outcomes):
  damage, posture_break, death   Wolf's events that fall to the hit: an HP drop as above, a posture break to the hit
                                 that broke it (as in the failures), a death to the hit that killed
  both_recoil                    a Repartition (owner, 2026-12-12): both sides recoil and a new exchange begins
  contact                        it met Wolf and cost him no HP
  no_contact                     nothing met him
A failure (attribution.merge) is traced to the hits of its events; an event that falls to no hit says why.
"""
import csv
from bisect import bisect_left, bisect_right
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from statistics import median

from . import attribution as fa
from . import fights

TABLES = Path(__file__).resolve().parent / "tables"
PRE, POST = fa.HIT_LOOKBACK, fa.HIT_LOOKBACK + fa.WINDOW_SLACK
LAG = 0.1       # Wolf's verdict, reaction or HP drop shows this long after an attack window at most (99.9% within 0.05 s)
BULLET_FLIGHT = fa.BULLET_FLIGHT
STEP_LEAD, JUMP_LEAD, TOOL_LEAD, ATTACK_LEAD, GUARD_LEAD = 0.4, 1.2, 1.0, 1.0, 1.0
ATTACKS = ("own_attack", "own_attack_deflected")    # his own attack, or his attack the boss just deflected
THROW_SPAN = 4.0                # a catch's throw damages Wolf this long after the catch's window opened at most
STRAIGHT_FLIGHT = 0.4           # a shot that flies straight reached Wolf within 0.35 s in every local log; only a bomb
#                                 thrown on the ground (Owl's 3010, 3064) takes longer, 1.07 to 1.28 s
BULLET_REACH = 0.3              # when no shot of a volley met Wolf and the distance or speed is unknown: how long after
                                # the shot it may have reached him
# a shot's flight from the distance when it was fired and its speed (attack_posture.csv): earliest d / fastest - EARLY,
# likeliest 2 d / (slowest + fastest) + OFFSET, latest d / slowest + LATE; on the local logs the likeliest is within
# 0.04 s of the contact of every shot of a volley that met him (m8_settlement.flight(), which uses this one)
FLIGHT_EARLY, FLIGHT_OFFSET, FLIGHT_LATE = 0.05, 0.035, 0.08
NEAR_S = 0.03                   # the places read this close to a moment are its places
VERDICTS = ("deflect", "guard", "mikiri")           # Wolf's classes that are the game's verdict on a hit
RESPONDED = VERDICTS + ("lightning",)               # ... and catching a lightning
MOMENT = 0.1                                        # contacts this close are one moment
STRUCK = ("hit", "posture_break", "grabbed", "death")
# the boss's own reaction to an attack of his that Wolf guarded (87xx, 97xx; 86xx and 96xx are to a deflected one)
GUARDED_REACTIONS = ((8700, 8799), (9700, 9799))
# his guard broken by a hit he guarded (DeflectGuardBreak, AirDeflectGuardBreak): the game's verdict is a guard, and the
# posture break is its outcome
GUARD_BREAKS = {50190100, 50190150}
SHOCK = {192920, 193020}                            # the lightning shock on the ground: struck, not caught
# his perfect deflect emptied the boss's posture: c0000_transition.hks fires W_HardDeflectStagger where it picks a perfect
# deflect's animation, when the attacker is out of stamina (DAMAGE_TYPE_GUARDATTACKER_STAMZERO). Two _L in the local logs;
# _F and _R have not been seen. It is no posture break of Wolf's
STAGGERS = frozenset(fights.NOT_A_BREAK)
DEFLECT_DEATHBLOW = 510100                          # ... or this paired animation; the IDs' prefix is the enemy's
DEATHBLOW_DELAY = 2 / 60                            # it starts two frames after the contact, where Wolf's posture falls
UMBRELLA = 76                   # the Loaded Umbrella's animation group (a076; tool 764): its guard counts as the sword's
# Wolf's guard presses and the perfect-deflect window each opens (tables/wolf_presses.csv, written by
# research/game_state/wolf_inventory.py from his TAE, owner 2026-12-16): every animation a boss fight can have that adds
# SpEffect 105010, with its start and end, and every guard raise that adds none. Pressing again soon after plays the next
# raise with a shorter window, the game's penalty for mashing; the fourth (50203007) has none. Raising the guard out of a
# hit reaction (StandHitToDeflectGuard, StandDeflectGuardFromDamage_*) opens it from 0.5 to 0.7 s; the umbrella's guard
# starts open theirs too. In the local logs every guard came outside the window of the latest press.
# A press in a 0.3 s stretch of a deflect or a guard plays AddHardDeflectGuard instead (299060, a layer over it; owner,
# 2026-12-13): the animation adds SpEffect 100285 (ref 228) then, at 0 s for a small or middle hit, 0.4 s for a large one,
# 1.0 s for StandDeflectHardExLarge, never for a shot (Minimum) or a Repartition; c0000_transition.hks answers a guard
# press under it with this layer, whose TAE opens a window of its own (105010 at 0-0.3 s) and keeps the press (100382,
# ref 411). As the stretch ends the deflect can be left (100383, ref 412) and the script raises the guard from the press
# it kept, with no new one: a guard-raise animation within REPRESS_KEPT of the layer is the same press, and opens its
# window too.
REPRESS = 299060
REPRESS_KEPT = 0.3
# how settle() settled a deflect pressed in the frame of its hit (Hit.repress): Wolf's posture on the fight's scale, an HP
# loss of an attack whose damage a deflect stops, nothing (the animation's deflect kept, not verified), or another rule
# (guard_that_killed) that had decided it before
REPRESS_BASIS = ("posture", "hp", "unsettled", "other")
PRESSES = {int(r["anim"]): (float(r["window_start"]), float(r["window_end"])) if r["window_start"] else None
           for r in csv.DictReader(open(TABLES / "wolf_presses.csv", encoding="utf-8"))}   # animation -> window or None
RELEASES = {50203010, 50203012}                     # DeflectGuardToStand, ...MoveRun: the guard let go
PRESS_LOOKBACK = 10.0           # a press longer ago than this is not read as the guard behind a hit
FRAME = 1 / 60
# what he did as a hit came: the response each action gives, and how long before the window it still counts
LEADS = {"dodge": STEP_LEAD, "jump": JUMP_LEAD, "prosthetic": TOOL_LEAD, "combat_art": ATTACK_LEAD, "attack": ATTACK_LEAD,
         "guard_up": GUARD_LEAD}
# starts that do not end what he was doing: his deflects and guards (he stays in guard), the guard's own moves, idle
TRANSPARENT = ("deflect", "guard", "guard_input", "non_combat")
UNKNOWN_SPAN = 1.0              # unknown animations of his this long before a hit's window are flagged on it
# Wolf's posture tells a deflect from a guard (owner, 2026-12-16): what a hit cost it, over the attack's AtkStam
# (tables/attack_posture.csv, from the game's attack params) times what one AtkStam costs on the save, is about 1 for a
# deflect and 2 for a guard (a shot's 0.92 and 1.87). What one AtkStam costs differs by save (4.0 on the owner's main
# save, 3.44 on the save with Kuro's Charm, 3.53 to 3.56 on a tester's): settle() takes the median over one fight's
# deflects of melee hits with one AtkStam, at least CALIBRATE of them; a fight with fewer has none, and borrows no other
# fight's (plan item 30, owner 2026-12-19: Wolf's posture maximum cannot tell a save, Yashariku's Sugar halves it).
DEFLECTED, GUARDED = (0.8, 1.2), (1.7, 2.3)
CALIBRATE = 5                   # at least this many deflects to calibrate a fight
POSTURE_WINDOW = (0.08, 0.03)   # Wolf's posture falls from this long before a hit's contact to this long after it
OWN_COST_REACTION = 0.5         # his reaction to his own item's cost (fights.SELF_COST) starts this long after it at most


@lru_cache(maxsize=None)
def wolf_classes():
    """animation -> (state name, class, tool) from the owner's table: every animation of Wolf's a boss fight can have
    (research/game_state/wolf_inventory.py, the completeness review of 2026-12-16)."""
    return {int(r["anim"]): (r["state"], r["class"], int(r["tool"]) if r["tool"] else None)
            for r in csv.DictReader(open(TABLES / "wolf_classes.csv", encoding="utf-8"))}


# Repartition (owner, 2026-12-12): a deflect or guard of his that both sides recoil from, the Repartition animations of
# the table (one per enemy)
REPARTITION = frozenset(a for a, (state, cls, _) in wolf_classes().items()
                        if "Repartition" in state and cls in ("deflect", "guard"))


@lru_cache(maxsize=None)
def non_physical():
    """(boss, character, animation) of the attacks that carry magic, fire or lightning damage (non_physical_attacks.csv,
    from the game's attack params): a perfect deflect stops the physical part only, so these cost HP when deflected."""
    return {(r["boss"], r["character"], int(r["anim"]))
            for r in csv.DictReader(open(TABLES / "non_physical_attacks.csv", encoding="utf-8"))}


@lru_cache(maxsize=None)
def attack_stam():
    """(boss, character, animation) -> the AtkStam values of each of its hits, in the order of hit_windows()
    (attack_posture.csv; a hit whose judges differ can have several)."""
    groups = defaultdict(dict)
    for r in csv.DictReader(open(TABLES / "attack_posture.csv", encoding="utf-8")):
        start = float(r["start_s"])
        key = ("bullet", start) if r["kind"] == "bullet" else ("attack", r["hit"])
        g = groups[(r["boss"], r["character"], int(r["anim"]))].setdefault(key, [start, r["kind"], set()])
        g[0] = min(g[0], start)
        g[2] |= {int(x) for x in r["atk_stam"].split()}
    return {k: [v[2] for v in sorted(g.values(), key=lambda v: (v[0], v[1]))] for k, g in groups.items()}


@lru_cache(maxsize=None)
def shot_speeds():
    """(boss, character, animation) -> of each of its hits, in the order of hit_windows(): the (slowest, fastest) speed
    of its projectile in metres a second, or None when one does not fly straight (attack_posture.csv)."""
    groups = defaultdict(dict)
    for r in csv.DictReader(open(TABLES / "attack_posture.csv", encoding="utf-8")):
        start = float(r["start_s"])
        key = ("bullet", start) if r["kind"] == "bullet" else ("attack", r["hit"])
        g = groups[(r["boss"], r["character"], int(r["anim"]))].setdefault(key, [start, r["kind"], []])
        g[0] = min(g[0], start)
        g[2].append((float(r["speed_min"]), float(r["speed_max"])) if r["speed_min"] else None)
    return {k: [None if None in v[2] else (min(a for a, _ in v[2]), max(b for _, b in v[2]))
                for v in sorted(g.values(), key=lambda v: (v[0], v[1]))] for k, g in groups.items()}


def shot_flight(distance, speed):
    """(earliest, likeliest, latest) seconds after a shot was fired that it can have reached Wolf `distance` metres
    away, at `speed` (slowest, fastest)."""
    slow, fast = speed
    return max(0.0, distance / fast - FLIGHT_EARLY), distance * 2 / (slow + fast) + FLIGHT_OFFSET, distance / slow + FLIGHT_LATE


def shot_reach(frames, h, times=None):
    """The likeliest flight of shot h (shot_flight()) from where Wolf and the shooter were when it was fired, or None
    when the log has no place or the shot no speed. Plan item 31, round 3 (2026-12-19, S020): a shot that met nobody
    was taken to fly BULLET_REACH, 0.3 s, where the arrow 2.2 m away was past him in 0.135 s at the latest."""
    places = getattr(frames, "places", ())
    got = shot_speeds().get((h["boss"], h["char"], h["anim"]))
    speed = got[h["number"] - 1] if got and h["number"] <= len(got) else None
    if not places or speed is None:
        return None
    times = times if times is not None else [f[0] for f in frames]
    for k in range(bisect_left(times, h["t0"] - NEAR_S), bisect_right(times, h["t0"] + NEAR_S)):
        wolf, boss = places[k]
        if wolf and h["char"] in boss:
            return shot_flight(sum((a - b) ** 2 for a, b in zip(wolf, boss[h["char"]])) ** 0.5, speed)[1]
    return None


def stam_of(h):
    """The AtkStam values of hit h (enumerate_hits()); empty when the table has none."""
    got = attack_stam().get((h["boss"], h["char"], h["anim"]))
    return got[h["number"] - 1] if got and h["number"] <= len(got) else set()


def wolf_posture_drops(frames, start, end):
    """[(t, posture lost, posture left)] of each frame start..end in which Wolf's posture fell."""
    out, prev = [], None
    for t, wolf, _ in frames[start:end]:
        if wolf is not None and prev is not None and wolf[1] < prev[1]:
            out.append((t, prev[1] - wolf[1], wolf[1]))
        prev = wolf
    return out


def posture_at(drops, times, t):
    """What Wolf's posture lost at a contact at t (its largest fall in POSTURE_WINDOW) and what it left: (0, None) when no
    fall was recorded, which says nothing of what was left (plan item 30: not an empty posture)."""
    lo, hi = bisect_left(times, t - POSTURE_WINDOW[0]), bisect_right(times, t + POSTURE_WINDOW[1])
    return max(((lost, left) for _, lost, left in drops[lo:hi]), default=(0, None))


def by_posture(lost, left, stam, scale):
    """What Wolf's posture says of a hit: "deflect" or "guard" when its loss over each AtkStam value times the save's
    scale falls in one range only (DEFLECTED, GUARDED; a deflect that emptied it lost less than its worth), else None
    (no scale, no AtkStam, no fall)."""
    if not (lost and scale and stam - {0}) or left is None:
        return None
    ratios = [lost / (s * scale) for s in stam if s]
    as_deflect = any(DEFLECTED[0] <= r <= DEFLECTED[1] for r in ratios) and left > 0
    as_guard = any(GUARDED[0] <= r <= GUARDED[1] for r in ratios)
    return None if as_deflect == as_guard else ("deflect" if as_deflect else "guard")


def wolf_class(anim):
    if anim in STAGGERS:
        return "deflect"
    return wolf_classes().get(anim, ("", "unknown", None))[1]


def is_layer(anim):
    """An additive layer (AddBlendFace_*, AddActionInput*...): it plays over his animation, not instead of it."""
    return wolf_classes().get(anim, ("",))[0].startswith("Add")


def is_landing(anim):
    name = wolf_classes().get(anim, ("",))[0]
    return name.startswith("Land") or "LandReady" in name


def hit_windows(windows):
    """The hits of one animation's windows: [(kind, start, end)], in order. The windows of one hit number are one hit,
    and so are the projectiles shot at the same time."""
    groups = {}
    for kind, hit, s, e in windows:
        if kind not in fights.DAMAGE:
            continue
        key = (kind, s) if kind == "bullet" else (kind, hit)
        g = groups.setdefault(key, [kind, s, e])
        g[1], g[2] = min(g[1], s), max(g[2], e)
    return sorted((tuple(g) for g in groups.values()), key=lambda g: (g[1], g[0]))


def crossing(src, p, x):
    """When the play p of src (fights.LogOverlay) reached time x into its animation, in seconds from the start of the
    log, read off its frames: a pause delays it as it did in the game (the play's start plus x would not). The play's
    last frame when it stopped before x (a window it left early)."""
    prev = None
    for k in range(p["sf"], p["ef"] + 1):
        at = src.active[k].get(p["id"])
        if at is None:
            continue
        t = src.frames[k][0]
        if at >= x:
            back = t - (at - x)
            return max(back, prev) if prev is not None else back
        prev = t
    return src.frames[p["ef"]][0]


def enumerate_hits(occs):
    """Every hit the occurrences' plays reached: dicts with the occurrence index, the animation, its kind, number, the
    window in seconds from the start of the log, the phase and the move. A throw window is no hit of its own: it is
    the damage of the catch before it (assign())."""
    out = []
    for i, o in enumerate(occs):
        for p in o["plays"]:
            wins = hit_windows(fa.tables(o["source"].boss).windows.get((p["char"], p["id"]), ()))
            if any(kind == "throw" for kind, _, _ in wins):
                continue            # the throw after a catch (4100, 4110): its damage is the catch's
            for n, (kind, s, e) in enumerate(wins, 1):
                if p["last"] + 1 / 60 >= s:
                    out.append({"occ": i, "anim": p["id"], "char": p["char"], "kind": kind, "number": n,
                                "t0": crossing(o["source"], p, s), "t1": crossing(o["source"], p, e), "play_t": p["st"],
                                "phase": p["phase"], "moves": set(o["moves"]), "contacts": [], "events": [],
                                "boss": o["source"].boss.slug})
    out.sort(key=lambda h: (h["t0"], h["occ"]))
    return out


def cost(h, t, after=LAG):
    """How far a contact at t is from hit h, or None when it cannot be h's: up to `after` past an attack window."""
    if h["kind"] == "bullet":
        return t - h["t0"] if h["t0"] <= t <= h["t0"] + BULLET_FLIGHT else None
    if h["t0"] - PRE <= t <= h["t1"] + after:
        return max(0.0, h["t0"] - t) + max(0.0, t - h["t1"])
    return None


def moments(contacts):
    """Contacts within MOMENT of the first of them are one moment: a guard and the HP it cost, a hit reaction and the
    drop. [{t, contacts, verdict, anims}] in time order."""
    out = []
    for c in sorted(contacts, key=lambda c: c["t"]):
        if out and c["t"] - out[-1]["t"] <= MOMENT:
            out[-1]["contacts"].append(c)
        else:
            out.append({"t": c["t"], "contacts": [c]})
    for m in out:
        m["verdict"] = any(c["kind"] in RESPONDED for c in m["contacts"])
        m["anims"] = set().union(*(c.get("anims", set()) for c in m["contacts"]))
        m["moves"] = set().union(*(c.get("moves", set()) for c in m["contacts"]))
        m["throw"] = any(c.get("throw") for c in m["contacts"])
    return out


def assign(hits, contacts):
    """Give each moment of contact to one hit, in the module docstring's four passes. Returns the contacts no hit
    took."""
    ms = moments(contacts)

    def allowed(m, hi, after=LAG):
        return cost(hits[hi], m["t"], after) is not None and (not m["anims"] or hits[hi]["anim"] in m["anims"])
    taken, verdict = {}, set()

    def melee(after):
        pairs = [(cost(h, m["t"], after), mi, hi) for mi, m in enumerate(ms) for hi, h in enumerate(hits)
                 if mi not in taken and h["kind"] != "bullet" and allowed(m, hi, after)]
        for _, mi, hi in sorted(pairs):
            if mi in taken or (ms[mi]["verdict"] and hi in verdict):
                continue
            taken[mi] = hi
            if ms[mi]["verdict"]:
                verdict.add(hi)
    melee(LAG)
    volleys = defaultdict(list)                 # the shots of one play of an animation
    for hi, h in enumerate(hits):
        if h["kind"] == "bullet":
            volleys[(h["occ"], h["anim"], h["play_t"])].append(hi)
    late = sorted(volleys.values(), key=lambda shots: -hits[shots[0]]["t0"])
    for shots, reach in [(s, STRAIGHT_FLIGHT) for s in late] + [(s, BULLET_FLIGHT) for s in volleys.values()]:
        shots = [hi for hi in shots if hi not in taken.values()]

        def can(m, hi):
            return allowed(m, hi) and m["t"] - hits[hi]["t0"] <= reach
        free = [mi for mi, m in enumerate(ms) if mi not in taken and any(can(m, hi) for hi in shots)]
        best = None
        for k in range(min(len(free), len(shots)), 0, -1):       # as many moments as can be matched
            for mine in combinations(free, k):
                for chosen in combinations(shots, k):
                    if all(can(ms[mi], hi) for mi, hi in zip(mine, chosen)):
                        flights = [ms[mi]["t"] - hits[hi]["t0"] for mi, hi in zip(mine, chosen)]
                        key = (max(flights) - min(flights), sum(flights))
                        if best is None or key < best[0]:
                            best = (key, list(zip(mine, chosen)))
            if best:
                break
        for mi, hi in best[1] if best else ():
            taken[mi] = hi
    melee(POST)
    met = set(taken.values())
    for mi, m in enumerate(ms):
        if mi in taken or m["verdict"] or not m["anims"]:
            continue
        shots = [hi for hi in met if hits[hi]["kind"] == "bullet" and hits[hi]["anim"] in m["anims"]
                 and hits[hi]["t0"] <= m["t"] <= hits[hi]["t0"] + BULLET_FLIGHT]
        catch = [hi for hi, h in enumerate(hits) if h["t0"] <= m["t"] <= h["t0"] + THROW_SPAN and h["moves"] & m["moves"]
                 and h["kind"] != "bullet"] if m["throw"] else []
        if shots or catch:
            taken[mi] = max(shots or catch, key=lambda hi: hits[hi]["t0"])
    for mi, hi in taken.items():
        hits[hi]["contacts"] += ms[mi]["contacts"]
    return [c for mi, m in enumerate(ms) if mi not in taken for c in m["contacts"]]


def guarded_reactions(frames, start, end):
    """[(t, character)]: each start of a boss character's reaction to an attack of his that Wolf guarded
    (GUARDED_REACTIONS), frames start..end."""
    out, prev = [], {}
    for t, _, present in frames[start:end]:
        for char, (_, _, entries) in present.items():
            out += [(t, char) for a in fights.started(prev.get(char, []), entries)
                    if any(lo <= a % 1_000_000 <= hi for lo, hi in GUARDED_REACTIONS)]
            prev[char] = entries
    return out


def guard_that_killed(char, t, kinds, verdicts, guarded):
    """A hit with no verdict that killed Wolf while the boss character that struck reacted, at the same moment, as to an
    attack Wolf guarded: a guard whose chip damage took his last HP, his death animation in place of the guard's (owner,
    2026-12-16: a tester's castle fight, 17 HP left, Genichiro playing 9700 in the frame Wolf died)."""
    return not verdicts and "death" in kinds and any(c == char and abs(s - t) <= MOMENT for s, c in guarded)


def deflect_deathblows(hits, everything, every_t):
    """The deathblows that start from a perfect deflect (DEFLECT_DEATHBLOW), as that deflect's contact: with his guard's
    window open at the contact (press_before()), exactly one reached melee hit there, and no verdict or blow on that hit
    already. Otherwise nothing is read from it. In the local logs without copies every one in a fight meets this (25), and
    none followed an attack, a Mikiri, a kick or a lightning that emptied the boss's posture: those play 500000, 511100,
    511500 or nothing. Its second half, 510110, is the same deathblow and no contact."""
    for t, a in everything:
        if a < 200_000_000 or a % 1_000_000 != DEFLECT_DEATHBLOW:
            continue
        at = t - DEATHBLOW_DELAY
        press, _ = press_before(everything, every_t, at)
        near = [h for h in hits if h["kind"] != "bullet" and cost(h, at) is not None]
        if press and press[2] and len(near) == 1 and not any(c["kind"] in RESPONDED + STRUCK for c in near[0]["contacts"]):
            near[0]["contacts"].append({"t": at, "kind": "deflect", "anim": a, "broke": True})


def wolf_timeline(frames, start, end, layers=False):
    """[(t, animation)] of every start of Wolf's in the fight; the additive layers too when `layers` (a layer can be
    evidence of a contact, AddDamageStart_F under the Sakura Dance, but it is no action of his)."""
    out, prev = [], []
    for k in range(start, end):
        wolf = frames[k][1]
        cur = wolf[3] if wolf else []
        out += [(frames[k][0], a) for a in fights.started(prev, cur) if layers or not is_layer(a)]
        prev = cur
    return out


def action(a):
    """The response an action of Wolf's gives when it is the latest one (doing()), with its tool, or None."""
    cls = wolf_class(a)
    if cls == "step":
        return "dodge", None
    if cls in ("jump", "jump_kick") and not is_landing(a):
        return "jump", None
    if cls in ("prosthetic", "combat_art"):
        return cls, wolf_classes()[a][2]
    if cls in ATTACKS:
        return "attack", None
    if a in PRESSES:
        return "guard_up", (a // 100_000 if a // 1_000_000 == UMBRELLA else None)    # the umbrella's: tool 764
    return None, None


# a cut out of a step (GroundStepAttack*, owner 2026-12-19: round 3's S030 and round 1's S029, a step and then a cut
# out of it as Isshin's back-step sweep went by): part of the step it came out of, while that step is within its lead
STEP_ATTACKS = frozenset(a for a, (state, _, _) in wolf_classes().items() if state.startswith("GroundStepAttack"))


def step_behind(starts, i):
    """The step that the step attack starts[i] came out of: the latest start before it other than a layer or another
    step attack, when that is a step. (its start, its animation) or None. starts: [(t, animation)]."""
    for ts, a in reversed(starts[:i]):
        if is_layer(a) or a in STEP_ATTACKS:
            continue
        return (ts, a) if wolf_class(a) == "step" else None
    return None


def doing(timeline, times, start, end):
    """What Wolf was doing as a hit came: his latest action up to `end` (the contact, the window's end, or a
    projectile's arrival). An action started after the window opened counts (a step or a press during it); other
    starts there are passed over (he lands from a jump after the window opened). Before the window, the latest start
    that is not TRANSPARENT decides: an action gives its response while it is within its LEADS of the window (a step
    STEP_LEAD, a jump JUMP_LEAD with no landing before the window, a prosthetic tool TOOL_LEAD, a combat art, an attack
    of his or his attack the boss deflected ATTACK_LEAD, a guard press GUARD_LEAD), anything else (moving, landing,
    letting go of the guard, a Mikiri counter, ...) or an action older than its lead gives None: an earlier action does
    not take over
    (review of 2026-12-12: the Tomoe excerpt's 3092 hit 4 came 0.43 s after his back step, which had followed a press).
    Struck by an earlier hit, he is doing nothing of his own. (response, tool, (animation, its start)) or
    (None, None, None). Owner, 2026-12-12: attack (the 12-09 test video at 5:03.1), guard_up (at 5:58.0)."""
    lo = start - max(LEADS.values())
    first = bisect_right(times, lo - LEADS["dodge"])           # the step behind a step attack can be a little older
    near = timeline[first:bisect_right(times, end)]
    for i in range(len(near) - 1, -1, -1):
        ts, a = near[i]
        if ts <= lo:
            break
        if a in STEP_ATTACKS and (step := step_behind(near, i)) and step[0] >= start - LEADS["dodge"]:
            return "dodge", None, (step[1], step[0])
        cls = wolf_class(a)
        if cls in STRUCK:
            return None, None, None
        resp, tool = action(a)
        if ts > start:
            if resp:
                return resp, tool, (a, ts)
            continue
        if resp is None:
            if cls in TRANSPARENT and a not in RELEASES:
                continue
            return None, None, None
        if ts >= start - LEADS[resp]:
            return resp, tool, (a, ts)
        return None, None, None
    return None, None, None


def press_before(timeline, times, t):
    """Wolf's guard behind a hit at t (its contact, or its window's opening): the latest press up to PRESS_LOOKBACK
    before t that was not let go before t, and the press before it. ((animation, start, window open at t) or None,
    the earlier press's (animation, start) or None). timeline: his starts with the layers (REPRESS is one). The guard
    raised from a kept REPRESS is that press: it gives the animation and the start, the guard raised after it the window.
    Let go in between, the guard raised after it is a press of its own.
    The window counts a frame later: Wolf's contact shows up to a frame after the game resolved it."""
    first = bisect_right(times, t - PRESS_LOOKBACK)
    for j in range(bisect_right(times, t + FRAME / 2) - 1, first - 1, -1):
        ts, a = timeline[j]
        if a in RELEASES:
            return None, None
        if a in PRESSES:
            w = PRESSES[a]
            open_ = w is not None and w[1] > w[0] and w[0] - FRAME / 2 <= t - ts <= w[1] + FRAME
            before = next((i for i in range(j - 1, -1, -1) if timeline[i][1] in PRESSES), None)
            if a != REPRESS and before is not None and timeline[before][1] == REPRESS \
                    and ts - timeline[before][0] <= REPRESS_KEPT + FRAME \
                    and not any(x in RELEASES for _, x in timeline[before + 1:j]):
                ts, a = timeline[before]
                before = next((i for i in range(before - 1, -1, -1) if timeline[i][1] in PRESSES), None)
            return (a, ts, open_), (timeline[before][1], timeline[before][0]) if before is not None else None
    return None, None


def pressed_in_frame(press, t):
    """Whether the guard behind a hit at t (press_before()) was pressed in the very frame the hit landed. 20 more looked
    pressed in that frame until the guard raised from a kept REPRESS was read as the press it is (2026-12-13)."""
    return bool(press and abs(t - press[1]) <= FRAME + 0.005)


def repressed(c, scale):
    """How a deflect pressed in the frame of its hit (pressed_in_frame()) was settled (owner, 2026-12-12): (its response,
    the basis, REPRESS_BASIS). The game took a guard's HP and posture and played its sound, but Wolf's animation and the
    sparks were a deflect's (the 12-09 test video at 7:40.9 and 18:43.1; the HP and posture it cost equal a guard's of the
    same attack). Of the 14 deflects and guards in the local logs pressed in the hit's frame, 10 cost a guard's HP and
    posture (1.83 to 2.02 times a deflect's), 4 nothing and a deflect's posture (0.92 to 1.00: three of castle Genichiro's
    3044 shots, one of Owl's 3005). The posture tells it (owner, 2026-12-16; by_posture()), on the fight's scale; where it
    cannot, an HP loss of an attack that carries no damage a deflect lets through (non_physical()) says guard. Otherwise
    the animation's deflect stays, "unsettled": an HP left whole proves no deflect, a guard costs none with Kuro's Charm
    (plan item 30, 2026-12-19). c: {"lost", "left", "stam", "cost_hp", "physical_only"} of the hit; scale: the fight's."""
    said = by_posture(c["lost"], c["left"], c["stam"], scale)
    if said is not None:
        return said, "posture"
    if c["cost_hp"] and c["physical_only"]:
        return "guard", "hp"
    return "deflect", "unsettled"


def settle(fights_hits):
    """Settles the deflects pressed in the frame of their hit that read_hits() left open, each fight on its own (plan item
    30, owner 2026-12-19): what one AtkStam costs Wolf's posture in that fight, the median over its deflects of melee hits
    with one AtkStam pressed earlier, at least CALIBRATE of them; a fight with fewer has none, and no other fight's or
    model's stands in for it. Then repressed() for each, which keeps its basis (Hit.repress). Returns [each fight's scale
    or None], in the order given."""
    scales = []
    for hits in fights_hits:
        units = [h.pop("_unit") for h in hits if "_unit" in h]
        scale = median(units) if len(units) >= CALIBRATE else None
        scales.append(scale)
        for h in hits:
            c = h.pop("_repress", None)
            if c is None:
                continue
            if h["response"] != "deflect":
                h["repress"] = "other"
                continue
            said, h["repress"] = repressed(c, scale)
            if said == "guard":
                h["response"] = "guard"
                h["flags"].insert(0, "repress")
    return scales


def read_hits(frames, ov, start, end, occs, events, rows):
    """The fight's hits with their response and outcomes, the failures' links to them, and the verdicts that fell to
    no hit. frames: the whole log's (the fight is start..end); occs: fights.move_occurrences(); events:
    fights.wolf_events(); rows: attribution.merge() of the events.
    Returns (hits, links, stray): hits are dicts in time order; links[failure row] = (hit indexes, [(event type, t,
    why it has no hit)]); stray = [(t, animation, kind)]. A deflect pressed in the frame of its hit stays a deflect
    until settle() has read the fight's deflects."""
    hits = enumerate_hits(occs)
    contacts = []
    own_at = [c for c, _ in getattr(ov, "own_costs", ())]
    blows = [e["t"] for e in events if e["type"] == "damage"]

    def own_doing(t):
        """A reaction of his to his own item's cost (Bite Down's death), not to a blow: right after the cost, with no other
        HP loss between them (the 2026-12-17 log: Isshin's blow killed him 0.47 s after the sugar's cost)."""
        return any(0 <= t - c <= OWN_COST_REACTION and not any(c < d <= t for d in blows) for c in own_at)
    timeline = wolf_timeline(frames, start, end)
    everything = wolf_timeline(frames, start, end, layers=True)
    for t, a in everything:
        cls = wolf_class(a)
        if a in fights.CHARGE_ANIMS:
            contacts.append({"t": t, "kind": "lightning", "anim": a})
        elif a in SHOCK:
            contacts.append({"t": t, "kind": "hit", "anim": a})
        elif a in GUARD_BREAKS:
            contacts.append({"t": t, "kind": "guard", "anim": a})
        elif cls in VERDICTS or cls in STRUCK:
            if cls in STRUCK and own_doing(t):
                continue                    # what his own item did to him (Bite Down's death): no contact
            contacts.append({"t": t, "kind": cls, "anim": a, "broke": a in STAGGERS})
    by_key = {e["key"]: e for e in events}
    throws = {a for src in (ov, *ov.partners) for (_, a), wins in fa.tables(src.boss).windows.items()
              if any(w[0] == "throw" for w in wins)}
    perils = {key for src in (ov, *ov.partners) for key, wins in fa.tables(src.boss).windows.items()
              if any(w[0] == "peril" for w in wins)}
    for e in events:
        if e["type"] == "damage":
            contacts.append({"t": e["t"], "kind": "damage", "event": e, "anims": {int(a) for a in e["ans"]["anims"]},
                             "moves": set(e["ans"]["moves"]), "throw": bool(throws & {int(a) for a in e["ans"]["anims"]})})
    for t, before, after in ov.reversals:
        contacts.append({"t": t, "kind": "damage", "reversal": (before, after)})
    contacts.sort(key=lambda c: c["t"])
    stray = [(c["t"], c["anim"], c["kind"]) for c in assign(hits, contacts) if c["kind"] in RESPONDED]
    times, every_t = [t for t, _ in timeline], [t for t, _ in everything]
    frame_t = [f[0] for f in frames] if getattr(frames, "places", ()) else None
    deflect_deathblows(hits, everything, every_t)
    guarded = guarded_reactions(frames, start, end)
    drops = [d for d in wolf_posture_drops(frames, start, end) if not any(abs(d[0] - c) < 0.005 for c in own_at)]
    drop_t = [t for t, _, _ in drops]
    hit_of = {}
    for hi, h in enumerate(hits):
        for c in h["contacts"]:
            if "event" in c:
                hit_of[c["event"]["key"]] = hi
    for e in events:                     # posture breaks and deaths fall to the hit behind them
        if e["type"] == "posture_break":
            hi = None
            anims = {int(a) for a in e["ans"]["anims"]}
            near = [(cost(h, e["t"]), i) for i, h in enumerate(hits) if h["anim"] in anims and cost(h, e["t"]) is not None]
            if near:
                hi = min(near)[1]
            else:
                hit = next((d for d in events[::-1] if d["type"] == "damage" and 0 <= e["t"] - d["t"] <= fights.BREAK_AFTER_HIT
                            and d["post_after"] <= fights.BREAK_FROM and d["key"] in hit_of), None)
                hi = hit_of[hit["key"]] if hit else None
            if hi is not None:
                hit_of[e["key"]] = hi
        elif e["type"] == "death" and e["linked"] in hit_of:
            hit_of[e["key"]] = hit_of[e["linked"]]
    for key, hi in hit_of.items():
        hits[hi]["events"].append(by_key[key])
    claimed = set()                             # the reversed lightnings striking the boss, each to one hit
    for h in hits:
        for c in h["contacts"]:
            if c["kind"] == "lightning":
                t = struck_after(ov, c["t"], claimed)
                if t is not None:
                    claimed.add(t)
    flights = defaultdict(list)                 # a volley's flight times, to tell when its other shots arrived
    for h in hits:
        if h["kind"] == "bullet" and h["contacts"]:
            flights[(h["occ"], h["anim"], h["play_t"])].append(min(c["t"] for c in h["contacts"]) - h["t0"])
    for h in hits:
        kinds = {c["kind"] for c in h["contacts"]}
        verdicts = [c for c in h["contacts"] if c["kind"] in RESPONDED]
        h["tool"], h["state"], h["flags"] = None, None, []
        ref = min((c["t"] for c in h["contacts"]), default=h["t0"])
        press, _ = press_before(everything, every_t, ref)
        h["press"] = (press[0], ref - press[1], press[2]) if press else None
        if len({c["kind"] for c in verdicts}) > 1:
            h["response"] = "unclear"
        elif verdicts:
            h["response"] = verdicts[0]["kind"]
        else:
            if h["contacts"]:
                until = min(c["t"] for c in h["contacts"]) - FRAME / 2       # what starts with the hit came too late
            elif h["kind"] == "bullet":
                seen = sorted(flights[(h["occ"], h["anim"], h["play_t"])])
                reach = seen[len(seen) // 2] if seen else shot_reach(frames, h, frame_t)
                until = h["t0"] + (reach if reach is not None else BULLET_REACH)
            else:
                until = h["t1"]
            resp, tool, state = doing(timeline, times, h["t0"], until)
            h["response"], h["tool"], h["state"] = resp or "none", tool, state
        types = {e["type"] for e in h["events"]}
        cost_hp = any(c["kind"] == "damage" for c in h["contacts"])
        physical_only = (h["boss"], h["char"], h["anim"]) not in non_physical()
        brolly = [c["anim"] for c in verdicts if c.get("anim") and c["anim"] // 1_000_000 == UMBRELLA]
        if brolly:                                  # a deflect or guard with the umbrella (owner, 2026-12-16)
            h["flags"].append("umbrella")
            h["tool"] = brolly[0] // 100_000
        if any(c.get("broke") for c in verdicts):
            h["flags"].append("broke")
        if h["response"] == "deflect":             # Wolf's posture: what settle() needs
            lost, left = posture_at(drops, drop_t, ref)
            stam = stam_of(h)
            if pressed_in_frame(press, ref):
                h["_repress"] = {"lost": lost, "left": left, "stam": stam, "cost_hp": cost_hp,
                                 "physical_only": physical_only}
            elif h["kind"] == "attack" and len(stam) == 1 and 0 not in stam and lost and left and not h["flags"]:
                h["_unit"] = lost / min(stam)
        guarded_in_time = bool(press and press[2] and ref - press[1] > FRAME / 2)
        leaks = not physical_only and (h["char"], h["anim"]) not in perils
        if not verdicts and "death" in kinds and guarded_in_time and leaks:
            h["response"] = "deflect"
            h["flags"].append("died")
        elif guard_that_killed(h["char"], ref, kinds, verdicts, guarded):
            h["response"] = "guard"
            h["flags"].append("died")
        if h["response"] in ("combat_art", "attack") and kinds and not cost_hp:    # the Sakura Dance is a combat art
            t = struck_after(ov, ref, claimed)
            if t is not None:
                claimed.add(t)
                h["response"] = "lightning"
                h["flags"].append("art")
        unknown = [(a, t) for t, a in everything[bisect_right(every_t, h["t0"] - UNKNOWN_SPAN):
                                                 bisect_right(every_t, ref + 0.2)]
                   if wolf_class(a) == "unknown"]
        if unknown:
            h["flags"].append("unknown")
            h["unknown"] = unknown
        out = [x for x in ("damage", "posture_break", "death") if x in types]
        if "damage" not in out and any("reversal" in c for c in h["contacts"]):
            out.insert(0, "damage")
        if any(c.get("anim") in REPARTITION for c in verdicts):
            out.append("both_recoil")
        if not out:
            out.append("contact" if kinds else "no_contact")
        h["outcomes"] = tuple(out)
        h["contact_s"] = min((c["t"] for c in h["contacts"]), default=None)
    links = {}
    for ri, r in enumerate(rows):
        idx, missing = set(), []
        for key in r["events"].split():
            if key in hit_of:
                idx.add(hit_of[key])
            else:
                e = by_key[key]
                missing.append((e["type"], e["t"], why_no_hit(e, hits, by_key)))
        links[ri] = (sorted(idx), missing)
        for hi in idx:
            hits[hi].setdefault("failure", ri)
    return hits, links, stray


def struck_after(ov, t, claimed):
    """The first time after t, within fights.REVERSAL_WINDOW, that Boss.reversal (the boss Wolf can strike with his own
    lightning) was struck by a lightning Wolf sent back (fights.reversal_strikes()) and that no other hit claimed. None for a
    boss without lightning or when there is none."""
    lo, hi = fights.REVERSAL_WINDOW
    return next((x for x in getattr(ov, "struck", ()) if lo <= x - t <= hi and x not in claimed), None)


def why_no_hit(e, hits, by_key):
    if e["type"] == "death":
        e = by_key.get(e["linked"], e)
        if e["type"] == "death":
            return "没有致死的那一击"
    anims = {int(a) for a in e.get("ans", {}).get("anims", ())}
    if not anims:
        return "没有候选动画"
    if not any(h["anim"] in anims for h in hits):
        return "命中的动画不在任何出招里"
    return "时间对不上"
