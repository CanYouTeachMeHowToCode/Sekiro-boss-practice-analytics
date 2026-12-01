"""Which animations can a boss fight actually play, per phase, and why not the others?

Usage:
    python -I reachability.py <moves_dir> <tae_dir> <coverage.csv> <out.csv>                      castle Genichiro
    python -I reachability.py --boss owl_father <moves_dir> <tae_dir> <out.csv> [<coverage.csv>]  Owl (Father)

    moves_dir     ai_moves.py output: <ai>_moves.json for the fight's AIs and the related AIs below
    tae_dir       tae_dump.py output: <character>_tae.json
    coverage.csv  observations/vanilla/<boss>/<recording>/coverage.csv (recorded occurrences per phase); without it
                  (no recording yet) the recorded_phaseN columns stay empty and the status is reachable / not_reachable

One row per TAE entry of each fight character (Genichiro: c7100 compared with castle phases 1-2, c7110 with phase 3;
Owl (Father): c5060 in phases 1-2, the bird c5070 in phase 2).

Category, from the TAE events (an ImportOtherAnim entry uses the events of the entry it imports):
  attack      has InvokeAttackBehavior
  throw       no attack, but Throw Atk: the damage of a throw that caught Wolf (version 5, throws.py)
  bullet      neither, but InvokeBulletBehavior other than the marker below
  other       none of these
  Genichiro: a bullet with judge 980-989 on DummyPoly 6 is a marker of unknown meaning, not a projectile. Owl (Father):
  every bullet with judge 980-989 is the 危 marker (attack_windows.py), not a projectile.

Throw follow-ups are played by the game when the catch connects; no AI requests them. Such a follow-up can play in every
phase where its catch can: <prefix>_ai_phaseN copies the catch, <prefix>_ai_paths stays empty (no AI function requests
it) and throw_after names the catch. Genichiro: throws.FOLLOW_UPS (c7100 3020 -> 4100, c7110 3009 -> 4110,
owner-confirmed 2026-11-27). Owl (Father): OWL_FOLLOW_UPS below, paired by judge numbers only, to confirm in a recording.

Castle Genichiro wiring (map m11_01, params, events; see characters/genichiro.json):
  phases 1-2  AI 710000, NpcParam 71001000: boss has SpEffect 200050, not 200051; remaining deathblows 2 then 1
  phase 3     AI 711000, NpcParam 71100000: boss has 200050, not 3711500
Read from the decompiled scripts and applied on top of ai_moves.py:
  710000  Kengeki20 is zeroed when the boss has 200050                     -> never chosen at the castle
          Interrupt 3017 needs remaining deathblows <= 1                   -> phase 2 only
          Kengeki38 ends with 3067 only when remaining deathblows <= 1      -> 3067 phase 2 only
  711000  Act40, Act41, Kengeki22 are weighted only with 3711500           -> never chosen at the castle
          Act09 ends with 3086, Act15/Act48 with 3087, only with 3711500   -> not at the castle
          Interrupt 3085 needs 3711500; 3086 needs SpEffect 5031, which only 3085/3087 emit
          Interrupt 3016 is skipped whenever random(1..100) > 0, i.e. always
Encounters of the other AIs: 710000 also runs the prologue fight (with 200051), 711000 the Way of Tomoe phase of the
Isshin fight (with 3711500), 710300 / 711300 run Inner Genichiro. Their reachability is not computed here.

Owl (Father) wiring (map m10_00, events in m10_00_00_00; see characters/owl.json), proposed 2026-12-01, not yet
checked in a recording:
  Owl     entity 1000900, AI 506000, NpcParam 50601010 (has 200004, so Interrupt runs). One character for both phases.
          Phase 2 starts when he gets event message 20: event 11005912 gives him SpEffect 200051, and when he has
          3506022 (his back steps 5201-5203 emit it) he vanishes in smoke (bullet 250600990, no attack) and the bird
          appears where he stood.
  bird    entity 1000901 (c5070), AI 507000, enabled by that event, so phase 2 only. Its AI acts on event requests:
          10 (events 11005912, 11005930) and 20 (event 11005936).
Read from the decompiled scripts and the events, applied on top of ai_moves.py:
  506000  Act20 is weighted only with 200051 (and timer 1, distance 3-12)   -> phase 2 only
          Act42 is weighted only with 200051 and number 3 = 0               -> phase 2 only
          Act37 (3036) and Act39 (3038) need 3506040, which only 20001 emits    -> phase 2 only
          Interrupt on 3506000 (put on Wolf by judge 130): 3006 without 200051, 3007 with it
  507000  Act11 needs number 15 = 1, which the script never sets            -> never chosen
  events  c5060 3035 after the bird leaves with 3507000 (event 11005931); c5060 20001 when he comes back
          (11005931); c5060 20020 at the start (11005910); c5060 401 / 402 before the start (11005910); c5060 20200
          the final deathblow (11005920); c5070 3032 when Owl has 5033, before the bird's command-20 attack (11005936);
          c5070 20000 / 20001 the bird appearing and leaving (11005912, 11005922, 11005923, 11005931)
Related AIs, listed in requested_by_other_ai: 506300 Inner Father, 506001 Great Shinobi Owl, 507300 Inner Father's bird.
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from throws import CATCH_OF, CONDITION, throws  # noqa: E402

args = sys.argv[1:]
BOSS = "genichiro"
if args[:1] == ["--boss"]:
    BOSS, args = args[1], args[2:]
if BOSS == "genichiro":
    moves_dir, tae_dir, cov_path, out_path = args
elif BOSS == "owl_father":
    moves_dir, tae_dir, out_path = args[:3]
    cov_path = args[3] if len(args) > 3 else None
else:
    raise SystemExit(__doc__)

if BOSS == "genichiro":
    FIGHT = {"710000": ("c7100", ("1", "2")), "711000": ("c7110", ("3",))}
    PHASES, PREFIX = ("1", "2", "3"), "castle"
    INNER = {"c7100": "710300", "c7110": "711300"}
    EXCLUDE_FUNCS = {"710000": {"Kengeki20": "Boss 带 200050 时权重被清零"},
                     "711000": {"Act40": "只在 Boss 带 3711500 时加权", "Act41": "只在 Boss 带 3711500 时加权",
                                "Kengeki22": "只在 Boss 带 3711500 时加权"}}
    SPECIAL = {  # (ai, function, animation) -> castle phases where that request can happen, and why
        ("710000", "Interrupt", 3017): ({"2"}, "剩余忍杀数 ≤ 1"),
        ("710000", "Kengeki38", 3067): ({"2"}, "剩余忍杀数 ≤ 1"),
        ("711000", "Act09", 3086): (set(), "只在 Boss 带 3711500 时"),
        ("711000", "Act15", 3087): (set(), "只在 Boss 带 3711500 时"),
        ("711000", "Act48", 3087): (set(), "只在 Boss 带 3711500 时"),
        ("711000", "Interrupt", 3085): (set(), "只在 Boss 带 3711500 时"),
        ("711000", "Interrupt", 3086): (set(), "需要特效 5031,只有 3085/3087 会发出"),
        ("711000", "Interrupt", 3016): (set(), "随机数条件永远不成立"),
    }
    FORCED = {}
    FOLLOW_UPS = CATCH_OF
    RELATED = ("710000", "711000", "710300", "711300")
    GATED_FUNCS_3711500 = {("711000", f) for f in ("Act40", "Act41", "Kengeki22")}
    GATED_REQUESTS_3711500 = {k for k, (ph, why) in SPECIAL.items() if "3711500" in why or "5031" in why}

    def is_marker(e):
        return e["type"] == 2 and 980 <= e["params"].get("BehaviorJudgeID", 0) <= 989 and e["params"].get("DummyPolyID") == 6

    def other_requests(ai, char, anim):
        other = []
        if any((ai, fn) in GATED_FUNCS_3711500 or (ai, fn, anim) in GATED_REQUESTS_3711500 for fn in requests(ai, anim, True)):
            other.append(f"{ai} 带 3711500(剑圣战巴流)")
        inner = requests(INNER[char], anim, True)
        if inner:
            other.append(f"{INNER[char]}(心中的弦一郎): " + ", ".join(inner))
        for o in RELATED:
            if o not in (ai, INNER[char]) and requests(o, anim, True):
                other.append(f"{o}(另一个角色的 AI)")
        return other
else:
    FIGHT = {"506000": ("c5060", ("1", "2")), "507000": ("c5070", ("2",))}
    PHASES, PREFIX = ("1", "2"), "fight"
    PHASE2 = "只在 Boss 带 200051 时(第 2 阶段,事件 11005912 加上)"
    EXCLUDE_FUNCS = {"506000": {}, "507000": {"Act11": "需要 number 15 = 1,脚本里从不设置"}}
    SPECIAL = {
        **{("506000", "Act20", a): ({"2"}, PHASE2) for a in (3010, 3033, 3042, 3043)},
        ("506000", "Act42", 5201): ({"2"}, PHASE2 + ",且 number 3 = 0"),
        ("506000", "Act37", 3036): ({"2"}, "只在 Boss 带 3506040 时,只有 20001(从鸟的位置重新出现,第 2 阶段)加上"),
        ("506000", "Act39", 3038): ({"2"}, "只在 Boss 带 3506040 时,只有 20001(从鸟的位置重新出现,第 2 阶段)加上"),
        ("506000", "Interrupt", 3006): ({"1"}, "狼带 3506000 时;Boss 不带 200051"),
        ("506000", "Interrupt", 3007): ({"2"}, "狼带 3506000 时;Boss 带 200051"),
    }
    FORCED = {  # (character, animation) -> phases, event: played by an event, not requested by the AI
        ("c5060", 401): ({"1"}, "11005910"), ("c5060", 402): ({"1"}, "11005910"),
        ("c5060", 20020): ({"1"}, "11005910"), ("c5060", 3035): ({"2"}, "11005931"),
        ("c5060", 20001): ({"2"}, "11005931"), ("c5060", 20200): ({"2"}, "11005920"),
        ("c5070", 3032): ({"2"}, "11005936"), ("c5070", 20000): ({"2"}, "11005912 11005923"),
        ("c5070", 20001): ({"2"}, "11005922 11005923 11005931"),
    }
    # Owl's throws, paired by judge numbers (catch judge N, follow-up Throw Atk N+1): 3040 (judge 800, Act40 after
    # Wolf's posture breaks) -> 4100 (801); 3041 (judge 810, Parry) -> 4110 (811, 812). Not in a recording yet.
    OWL_FOLLOW_UPS = {("c5060", 3040): 4100, ("c5060", 3041): 4110}
    FOLLOW_UPS = {(c, follow): catch for (c, catch), follow in OWL_FOLLOW_UPS.items()}
    RELATED = {"c5060": {"506300": "心中的义父", "506001": "巨型忍者 枭"}, "c5070": {"507300": "心中的义父战的鸟"}}

    def is_marker(e):
        return e["type"] == 2 and 980 <= e["params"].get("BehaviorJudgeID", 0) <= 989

    def other_requests(ai, char, anim):
        return [f"{o}({label}): " + ", ".join(requests(o, anim, True))
                for o, label in RELATED[char].items() if requests(o, anim, True)]

LOAD = list(FIGHT) + ([a for a in RELATED if a not in FIGHT] if BOSS == "genichiro" else
                      [a for r in RELATED.values() for a in r])
moves = {ai: json.load(open(f"{moves_dir}/{ai}_moves.json", encoding="utf-8")) for ai in LOAD}
cov = {r["anim"]: r for r in csv.DictReader(open(cov_path, encoding="utf-8"))} if cov_path else None


def requests(ai, anim, live):
    """Functions of `ai` that request `anim`; live=True: functions the AI can choose or call."""
    return [fn for fn, f in moves[ai]["functions"].items()
            if any(i == anim for _, i in f["requests"]) and bool(f["reachable_by"]) == live]


rows = []
for ai, (char, phases) in FIGHT.items():
    tae = json.load(open(f"{tae_dir}/{char}_tae.json", encoding="utf-8"))["animations"]
    by = {a["id"]: a for a in tae}
    reach = defaultdict(lambda: defaultdict(list))
    for fn, info in moves[ai]["functions"].items():
        if not info["reachable_by"] or fn in EXCLUDE_FUNCS[ai]:
            continue
        for _, anim in info["requests"]:
            for ph in SPECIAL.get((ai, fn, anim), (set(phases), ""))[0]:
                if fn not in reach[anim][ph]:
                    reach[anim][ph].append(fn)
    for (c, anim), (phs, event) in FORCED.items():
        if c == char:
            for ph in phs:
                reach[anim][ph].append(f"event {event}")
    for a in tae:
        src = a
        while src["kind"] == "import_other_anim":
            src = by[src["imports_from"]]
        evs = src["events"]
        attacks = [e for e in evs if e["type"] == 1]
        bullets = [e for e in evs if e["type"] == 2 and not is_marker(e)]
        anim = a["id_int"]
        c = cov[a["id"]] if cov else None
        catch = FOLLOW_UPS.get((char, anim))
        if catch is not None:      # a throw follow-up plays wherever its catch can (no AI function requests it)
            for p in phases:
                reach[anim][p] = reach[anim][p] or ([f"{CONDITION} {catch}"] if reach[catch][p] else [])
        row = {
            "character": char, "anim": a["id"],
            "category": "attack" if attacks else "throw" if throws(evs) else "bullet" if bullets else "other",
            "reuse": f"imports {a['imports_from']}" if a["kind"] == "import_other_anim" else
                     (f"plays {a['hkx']}" if a.get("hkx") and a["hkx"] != a["id"] else ""),
        }
        for p in PHASES:
            row[f"recorded_phase{p}"] = c[f"occ_phase{p}"] if p in phases and c else ""
            row[f"{PREFIX}_ai_phase{p}"] = ("yes" if reach[anim][p] else "no") if p in phases else ""
        row[f"{PREFIX}_ai_paths"] = "; ".join(fn if fn.startswith("event ") else f"{ai}:{fn}"
                                              for fn in sorted({f for p in phases for f in reach[anim][p]})
                                              if not fn.startswith(CONDITION))
        row["throw_after"] = f"{catch:04d}" if catch is not None else ""
        recorded = any(int(c[f"occ_phase{p}"]) for p in phases) if c else False
        reachable = any(reach[anim][p] for p in phases)
        if cov:
            row[f"{PREFIX}_status"] = ("recorded" if recorded else "reachable_not_recorded") if reachable else (
                "recorded_not_requested_by_ai" if recorded else "not_reachable")
        else:
            row[f"{PREFIX}_status"] = "reachable" if reachable else "not_reachable"
        why = []
        if not reachable:
            gated = [fn for fn in requests(ai, anim, True) if fn in EXCLUDE_FUNCS[ai] or (ai, fn, anim) in SPECIAL]
            for fn in gated:
                why.append(f"{fn}: {EXCLUDE_FUNCS[ai].get(fn) or SPECIAL[(ai, fn, anim)][1]}")
            dead = requests(ai, anim, False)
            if dead:
                why.append("只在从不被选中的函数里: " + ", ".join(dead))
            if anim in moves[ai]["cooldown_ids"] and not gated and not dead:
                why.append("只作为冷却编号出现")
            if not why:
                why.append(f"{ai} 从不请求")
        row[f"{PREFIX}_not_reachable_reason"] = "; ".join(why)
        row["requested_by_other_ai"] = "; ".join(other_requests(ai, char, anim))
        rows.append(row)

with open(out_path, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

sys.stdout.reconfigure(encoding="utf-8")
for char in dict.fromkeys(c for c, _ in FIGHT.values()):
    rs = [r for r in rows if r["character"] == char]
    for cat in ("attack", "throw", "bullet", "other"):
        rc = [r for r in rs if r["category"] == cat]
        st = defaultdict(int)
        for r in rc:
            st[r[f"{PREFIX}_status"]] += 1
        print(f"{char} {cat:6s} total {len(rc):3d} " + " ".join(f"{k} {v}" for k, v in sorted(st.items())))
