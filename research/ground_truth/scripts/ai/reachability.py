"""Which animations can a boss fight actually play, per phase, and why not the others?

Usage:
    python -I reachability.py <moves_dir> <tae_dir> <coverage.csv> <out.csv>                      castle Genichiro
    python -I reachability.py --boss owl_father <moves_dir> <tae_dir> <out.csv> [<coverage.csv>]  Owl (Father)
    python -I reachability.py --boss sword_saint_isshin <moves_dir> <tae_dir> <out.csv> [<coverage.csv> ...]
    python -I reachability.py --boss genichiro_tomoe <moves_dir> <tae_dir> <out.csv> [<coverage.csv> ...]
                                                     the Way of Tomoe Genichiro of the Sword Saint fight
                                                                                                  Sword Saint Isshin

    moves_dir     ai_moves.py output: <ai>_moves.json for the fight's AIs and the related AIs below
    tae_dir       tae_dump.py output: <character>_tae.json
    coverage.csv  observations/vanilla/<boss>/<recording>/coverage.csv (recorded occurrences per phase; one with a
                  `character` column, from scripts/log/log_observation.py, is read per character); without it (no
                  recording yet) the recorded_phaseN columns stay empty and the status is reachable / not_reachable.
                  Several coverage files (several logs) are added up.

One row per TAE entry of each fight character (Genichiro: c7100 compared with castle phases 1-2, c7110 with phase 3;
Owl (Father): c5060 in phases 1-2, the bird c5070 in phase 2; Sword Saint Isshin: c5400 in his own phases 1-3).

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
Sword Saint Isshin: none. No attack of his has a throw type, so his throw entry 4100 never plays (NOTES below).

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

Owl (Father) wiring (map m10_00, events in m10_00_00_00; see characters/owl.json), proposed 2026-12-01 and checked
against three logged fights of 2026-12-02 (observations/vanilla/owl_father/2026-12-02-log):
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
          Parry asks for 20006 only with 3506080, which only 20005-20008 and 21003 emit; nothing in Hirata plays 20005 or
          21003, so it never starts (a phase-change action of the Great Shinobi Owl, owner 2026-12-02)
  507000  Act11 needs number 15 = 1, which the script never sets            -> never chosen
  events  c5060 3035 after the bird leaves with 3507000 (event 11005931); c5060 20001 when he comes back
          (11005931); c5060 20020 at the first opening only (11005910: flag 1255 or 1256, set by that opening, skips
          it and he loops 402); c5060 401 / 402 before the start (11005910); c5060 20200
          the final deathblow (11005920); c5070 3032 when Owl has 5033, before the bird's command-20 attack (11005936);
          c5070 20000 / 20001 the bird appearing and leaving (11005912, 11005922, 11005923, 11005931); c5070 3030
          then 20000 from its logic script on AI command 30 (11005935, 3 s after Owl reappears)
Related AIs, listed in requested_by_other_ai: 506300 Inner Father, 506001 Great Shinobi Owl, 507300 Inner Father's bird.

Sword Saint Isshin wiring (map m11_02, events in m11_02_00_00; see characters/isshin.json), proposed 2026-12-01 and
checked against logged fights of 2026-12-04 and 2026-12-07 (observations/vanilla/sword_saint_isshin/). Only Isshin himself
is analysed here; the Way of Tomoe Genichiro (c7110, 1120830) before him in the story fight is its own fight (owner,
2026-12-03), and the Reflection of Strength rematch (m11_02_54_00) starts with Isshin. His phases are numbered 1-3 (owner,
2026-12-03). One character can be driven by several AIs (FIGHT), each playing its own animation set (OFFSET):
  phase 1     c5400 (1120860), AI 540000, set a000. After the first deathblow (remaining deathblows <= 2) it chooses only
              Act40 / Kengeki40 (3015), which therefore counts in phase 2
  phases 2-3  c5400, AI 540010 (event 11125872 sets think param 54000100), set a100 (IDs 100000000 + n): three of its
              requests exist only in a100 (the logs: a000 only in phase 1, a100 from phase 2). 3055 / 3056 replace
              3022 / 3009 once remaining deathblows <= 1 and timer 11 has run out; Act45 (3090) needs remaining
              deathblows <= 1: phase 3 only
Related AIs: 540300 / 540310 Inner Isshin, 543000 Isshin Ashina.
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
    cov_paths = [cov_path]
elif BOSS in ("owl_father", "sword_saint_isshin", "genichiro_tomoe"):
    moves_dir, tae_dir, out_path = args[:3]
    cov_paths = args[3:]
else:
    raise SystemExit(__doc__)
NOTES = {}      # (character, animation) -> why it is not reachable, put before the reasons read from the AI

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

    OFFSET = {}

    def is_marker(e, char):
        return e["type"] == 2 and 980 <= e["params"].get("BehaviorJudgeID", 0) <= 989 and e["params"].get("DummyPolyID") == 6

    def other_requests(ais, char, anim):
        (ai,) = ais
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
elif BOSS == "genichiro_tomoe":
    # The Way of Tomoe Genichiro before Isshin (entity 1120830, also alone in his Reflection of Strength m11_02_71_10):
    # castle phase 3's character and AI (c7110, 711000) with NpcParam 71101000, whose resident SpEffect 3711500 changes
    # the AI (owner 2026-12-03: done with Isshin, counted as its own fight). Read from the decompiled AI:
    #   Activate  the opening (number 7 = 0) is Act40 (3085) instead of Act20; Act15 (7-10 m, 5-7 m) and Act41 (5 m and
    #             closer) get 75; Act17-19 are zeroed
    #   Act09     ends with 3086 instead of 3067;  Act13 does not go on to 3039;  Act15 and Act48 end with 3087 once
    #             timer 8 has run out
    #   Kengeki   Kengeki32, 33, 45, 46, 47 are zeroed; Kengeki22 gets 100 once timer 8 has run out
    #   Interrupt 5029 at 3-8 m: 3085;  5031 (from 3085 / 3087): 3086
    FIGHT = {"711000": ("c7110", ("1",))}
    PHASES, PREFIX = ("1",), "fight"
    INNER = {"c7110": "711300"}
    EXCLUDE_FUNCS = {"711000": {f: "带 3711500 时权重清零(巴流不出)" for f in
                                ("Act17", "Act18", "Act19", "Kengeki32", "Kengeki33", "Kengeki45", "Kengeki46", "Kengeki47")}}
    SPECIAL = {
        ("711000", "Act09", 3067): (set(), "带 3711500 时 Act09 最后接 3086,不接 3067"),
        ("711000", "Act13", 3039): (set(), "只在不带 3711500 时接"),
        ("711000", "Interrupt", 3016): (set(), "随机数条件永远不成立"),
    }
    FORCED = {}
    FOLLOW_UPS = {k: v for k, v in CATCH_OF.items() if k[0] == "c7110"}
    RELATED = ("711000", "711300")
    OFFSET = {}

    def is_marker(e, char):
        return e["type"] == 2 and 980 <= e["params"].get("BehaviorJudgeID", 0) <= 989 and e["params"].get("DummyPolyID") == 6

    def other_requests(ais, char, anim):
        inner = requests(INNER[char], anim, True)
        return [f"{INNER[char]}(心中的弦一郎): " + ", ".join(inner)] if inner else []
elif BOSS == "owl_father":
    FIGHT = {"506000": ("c5060", ("1", "2")), "507000": ("c5070", ("2",))}
    OFFSET = {}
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
        ("506000", "Parry", 20006): (set(), "需要 3506080,只有动画 20005-20008、21003 自己发出,平田的 AI 和事件不播 20005、21003;是天守阁枭转阶段的动作(你确认,2026-12-02)"),
    }
    FORCED = {  # (character, animation) -> phases, event: played by an event, not requested by the AI
        ("c5060", 401): ({"1"}, "11005910"), ("c5060", 402): ({"1"}, "11005910"),
        ("c5060", 20020): ({"1"}, "11005910"), ("c5060", 3035): ({"2"}, "11005931"),
        ("c5060", 20001): ({"2"}, "11005931"), ("c5060", 20200): ({"2"}, "11005920"),
        ("c5070", 3032): ({"2"}, "11005936"), ("c5070", 20000): ({"2"}, "11005912 11005923"),
        ("c5070", 20001): ({"2"}, "11005922 11005923 11005931"),
    }
    # Owl's throws, paired by judge numbers (catch judge N, follow-up Throw Atk N+1): 3040 (judge 800, Act40 after
    # Wolf's posture breaks) -> 4100 (801), not seen yet; 3041 (judge 810, Parry) -> 4110 (811, 812), five times out of
    # five in the 2026-12-02 log.
    OWL_FOLLOW_UPS = {("c5060", 3040): 4100, ("c5060", 3041): 4110}
    FOLLOW_UPS = {(c, follow): catch for (c, catch), follow in OWL_FOLLOW_UPS.items()}
    RELATED = {"c5060": {"506300": "心中的义父", "506001": "巨型忍者 枭"}, "c5070": {"507300": "心中的义父战的鸟"}}

    def is_marker(e, char):
        return e["type"] == 2 and 980 <= e["params"].get("BehaviorJudgeID", 0) <= 989

    def other_requests(ais, char, anim):
        return [f"{o}({label}): " + ", ".join(requests(o, anim, True))
                for o, label in RELATED[char].items() if requests(o, anim, True)]
else:
    FIGHT = {"540000": ("c5400", ("1",)), "540010": ("c5400", ("2", "3"))}
    # 540010 plays the a100 set: three of its requests (3055, 3056, 3066) exist only there, and every one is there
    OFFSET = {"540010": 100_000_000, "540310": 100_000_000}
    PHASES, PREFIX = ("1", "2", "3"), "fight"           # Isshin's own phases (owner, 2026-12-03)
    EXCLUDE_FUNCS = {
        "540000": {"Kengeki20": "Boss 带 200050 时权重被清零"},
        # line 180-184 of the decompiled AI: 100 when number 0 = 1 and timer 6 has run out, then 0 whenever timer 6 has
        # run out, so the second line always wins; no other line gives it a weight (owner asked, 2026-12-07)
        "540010": {"Act14": "权重先在“计数0 = 1 且计时器6已到”时设成 100,紧接着又在“计时器6已到”时清零,永远选不到"},
    }
    AFTER_FIRST = "剩余忍杀数 ≤ 2:第一次忍杀之后、事件换 AI(54000100)之前"
    LIGHTNING = "剩余忍杀数 ≤ 1(第 3 阶段)且计时器 11 已结束"
    SPECIAL = {
        ("540000", "Act40", 3015): ({"2"}, AFTER_FIRST),
        ("540000", "Kengeki40", 3015): ({"2"}, AFTER_FIRST),
        ("540010", "*", 3055): ({"3"}, LIGHTNING),
        ("540010", "*", 3056): ({"3"}, LIGHTNING),
        ("540010", "Act45", 3090): ({"3"}, "剩余忍杀数 ≤ 1(第 3 阶段)"),
    }
    FORCED = {("c5400", 20200): ({"3"}, "11125874")}
    # The 2026-12-01 table paired 4100 with 3075 by their shared judge 230. Wrong: 3075's judge has no throw type, and no
    # attack of Isshin's has one, so he cannot catch Wolf; the logs never show 4100, and the owner read 3075 on the dev
    # menu video as his deflect of Wolf's thrust (2026-12-07).
    FOLLOW_UPS = {}
    NOTES = {("c5400", 4100): "投技的后续,但一心没有任何攻击带投技类型,发不起投技(3075 和它共用判定 230,没有投技类型)"}
    RELATED = {"c5400": {"540300": "心中的一心,剑", "540310": "心中的一心,枪", "543000": "苇名一心(修罗)"}}

    def is_marker(e, char):
        return e["type"] == 2 and 980 <= e["params"].get("BehaviorJudgeID", 0) <= 989

    def other_requests(ais, char, anim):
        out = []
        for o, label in RELATED[char].items():
            base = anim - OFFSET.get(o, 0)
            if 0 <= base < 100_000_000 and requests(o, base, True):
                out.append(f"{o}({label}): " + ", ".join(requests(o, base, True)))
        return out

LOAD = list(FIGHT) + ([a for a in RELATED if a not in FIGHT] if BOSS in ("genichiro", "genichiro_tomoe") else
                      [a for r in RELATED.values() for a in r])


def special(ai, fn, anim):
    """The phase rule of one request (SPECIAL; "*" stands for every function of that AI), or None."""
    return SPECIAL.get((ai, fn, anim)) or SPECIAL.get((ai, "*", anim))
moves = {ai: json.load(open(f"{moves_dir}/{ai}_moves.json", encoding="utf-8")) for ai in LOAD}


def read_coverage(paths):
    """Coverage files added up per (character, animation); a single file is read as it is."""
    out = {}
    for p in paths:
        for r in csv.DictReader(open(p, encoding="utf-8")):
            k = (r.get("character"), r["anim"])
            if k not in out:
                out[k] = dict(r)
                continue
            for col, v in r.items():
                if col.startswith("occ_phase"):
                    out[k][col] = str(int(out[k][col]) + int(v))
    return out


cov = read_coverage(cov_paths) if cov_paths else None


def recorded_row(char, anim):
    return cov.get((char, anim)) or cov[(None, anim)]


def requests(ai, anim, live):
    """Functions of `ai` that request `anim`; live=True: functions the AI can choose or call."""
    return [fn for fn, f in moves[ai]["functions"].items()
            if any(i == anim for _, i in f["requests"]) and bool(f["reachable_by"]) == live]


rows = []
for char in dict.fromkeys(c for c, _ in FIGHT.values()):
    drivers = [(ai, phases, OFFSET.get(ai, 0)) for ai, (c, phases) in FIGHT.items() if c == char]
    phases = tuple(p for p in PHASES if any(p in ph for _, ph, _ in drivers) or
                   any(p in special_phases for (a, _, _), (special_phases, _) in SPECIAL.items()
                       if a in [d[0] for d in drivers]))
    tae = json.load(open(f"{tae_dir}/{char}_tae.json", encoding="utf-8"))["animations"]
    by = {a["id"]: a for a in tae}
    reach = defaultdict(lambda: defaultdict(list))
    for ai, ai_phases, offset in drivers:
        for fn, info in moves[ai]["functions"].items():
            if not info["reachable_by"] or fn in EXCLUDE_FUNCS[ai]:
                continue
            for _, anim in info["requests"]:
                rule = special(ai, fn, anim)
                for ph in (rule[0] if rule else set(ai_phases)):
                    if f"{ai}:{fn}" not in reach[anim + offset][ph]:
                        reach[anim + offset][ph].append(f"{ai}:{fn}")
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
        bullets = [e for e in evs if e["type"] == 2 and not is_marker(e, char)]
        anim = a["id_int"]
        c = recorded_row(char, a["id"]) if cov else None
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
        row[f"{PREFIX}_ai_paths"] = "; ".join(x for x in sorted({f for p in phases for f in reach[anim][p]})
                                              if not x.startswith(CONDITION))
        row["throw_after"] = f"{catch:04d}" if catch is not None else ""
        recorded = any(int(c[f"occ_phase{p}"]) for p in phases) if c else False
        reachable = any(reach[anim][p] for p in phases)
        if cov:
            row[f"{PREFIX}_status"] = ("recorded" if recorded else "reachable_not_recorded") if reachable else (
                "recorded_not_requested_by_ai" if recorded else "not_reachable")
        else:
            row[f"{PREFIX}_status"] = "reachable" if reachable else "not_reachable"
        why = []
        if not reachable and (char, anim) in NOTES:
            why.append(NOTES[(char, anim)])
        if not reachable:
            own = [(ai, anim - offset) for ai, _, offset in drivers if 0 <= anim - offset < 100_000_000]
            for ai, base in own:
                part = []
                gated = [fn for fn in requests(ai, base, True) if fn in EXCLUDE_FUNCS[ai] or special(ai, fn, base)]
                for fn in gated:
                    part.append(f"{fn}: {EXCLUDE_FUNCS[ai].get(fn) or special(ai, fn, base)[1]}")
                dead = requests(ai, base, False)
                if dead:
                    part.append("只在从不被选中的函数里: " + ", ".join(dead))
                if base in moves[ai]["cooldown_ids"] and not gated and not dead:
                    part.append("只作为冷却编号出现")
                if not part:
                    part.append(f"{ai} 从不请求")
                why += [f"{ai} " + x for x in part] if len(own) > 1 else part
            if not own:
                why.append("这一组动画没有 AI 用")
        row[f"{PREFIX}_not_reachable_reason"] = "; ".join(why)
        row["requested_by_other_ai"] = "; ".join(other_requests([d[0] for d in drivers], char, anim))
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
