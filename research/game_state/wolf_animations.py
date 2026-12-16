"""Every animation Wolf starts in the game-state logs, with what was going on around it: the draft of Wolf's animation
table for V4 M8 step 1 (research/failure_attribution/plan_m8.md). Read-only.

Usage: python -I wolf_animations.py <states.csv> <out.csv> <out.md> [<log> ...]
Also writes wolf_classes.csv next to out.csv: the classes the owner decided, which the analysis reads (M8 step 2).

    states.csv   Wolf's behavior states (state, anim_id, ...), read from c0000's behavior graph
                 (research/ground_truth/scripts/engine/beh_states.py); the graph stays local, the names and IDs are
                 metadata like the state names fights.py already uses
    log          game-state logs (sekiro_state.py fights or the companion app's); by default every local one

For each start of a Wolf animation it looks at the following. A start is what fights.started() finds, the same rule
as the analysis: an entry of his animation record created in that frame (time before 0, not held the frame before; the
record is a ring of the last ten updates, so an entry stays a few frames): looking only at the newest entry would count a play
twice when an additive layer (AddBlendFace_*, ...) briefly becomes the newest entry and the play shows again after it
(review of 2026-12-12: 243511800 at 45.249 s and 46.267 s of the Isshin test excerpt, one play started at 45.23 s).
- the boss: whether one of the bosses' characters (castle Genichiro, Owl and his bird, the Way of Tomoe, Isshin) is in
  an attack or throw window of its animation then (bosses' attack windows, +-0.1 s), and in the boss's 危 animations;
- Wolf's HP and posture: drops between LEAD before the start and WINDOW after it (the game resolves a hit a frame or
  two before Wolf's reaction animation starts);
- the boss's posture: a drop over the same span (a deflect of his attack costs him posture);
- the boss's reaction: whether his next animation within WINDOW is a clash reaction (84xx-87xx) or a parry (3100-3103);
- a deathblow: whether a boss's HP falls to 1 or less within DEATHBLOW after the start;
- the animations before and after it.
Each animation then gets a proposed class: by its state name, or for the animations without one by the evidence. The
owner reviews the classes (plan step 1); nothing here is decided.
"""
import csv
import glob
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "analysis"))
from sekiro_analysis.gamelog import bosses, fights  # noqa: E402

TABLES = REPO / "analysis/sekiro_analysis/gamelog/tables"
WINDOW = 0.4                   # seconds after a start in which HP, posture and reactions count
LEAD = 0.25                    # ... and before it: the hit is resolved a frame or two before the reaction animation starts
DEATHBLOW = 1.5                # a deathblow animation takes longer than WINDOW to bring the boss's HP down
SLACK = 0.1                    # an attack window counts this much before and after
R = Path("C:/Users/wuyil/.sekiro-research")

CLASSES = {  # class -> (Chinese label, what it means for M8)
    "deflect": ("弹开", "你弹开了对方的攻击"),
    "guard": ("格挡", "你防住了，但没弹准"),
    "guard_input": ("举刀/收刀", "按下或放开防御键的动作，本身不是结果"),
    "mikiri": ("识破", "识破反击"),
    "jump": ("跳", "起跳、落地"),
    "jump_kick": ("跳踢/踩头", "空中踢、蹬对方起跳"),
    "step": ("垫步", "垫步闪身;倒地或受击时按垫步键(或跳跃键)起身的垫步也算(你定,2026-12-16)"),
    "own_attack": ("你的攻击", "刀、垫步攻击、冲刺攻击、空中攻击,以及少数其他攻击"),
    "prosthetic": ("义手忍具", "义手忍具,按动画编号段分出是哪一种;算一种应对(你定,2026-12-12)"),
    "combat_art": ("战技", "战技(状态名含 SpecialAttack),按动画编号段分出是哪一种;单独算一种应对(你定,2026-12-16)"),
    "own_attack_deflected": ("你的刀被弹开", "你的攻击被对方弹开或挡住"),
    "deathblow": ("忍杀", "你忍杀对方,用掉一个红色忍杀点"),
    "final_deathblow": ("最终忍杀", "对稀世强者的最后一下忍杀:最后一个忍杀点用完之后的演出,回忆和连战里才有(你定,2026-12-12)"),
    "hit": ("受击", "被打中的反应"),
    "posture_break": ("被打崩", "架势被打满"),
    "grabbed": ("被投", "被对方抓住"),
    "death": ("死亡", "死亡和倒地"),
    "revival": ("复活", "回生"),
    "lightning": ("雷", "接雷、雷反、被雷击"),
    "item": ("道具", "喝葫芦和用别的道具"),
    "recovery": ("起身", "倒地后自己爬起来;按键起身的垫步算垫步(你定,2026-12-16)"),
    "movement": ("移动", "走、跑、冲刺、转身、落地"),
    "non_combat": ("非战斗", "叠加层、待机、过图、鬼佛等"),
    "unknown": ("不清楚", "需要再查"),
}

RULES = [  # (substring of the state name, class), first match wins
    ("AddActionInput", "non_combat"),            # the input layers (AddActionInputJump is a button, not the jump)
    ("Init", "non_combat"),                      # loading a save
    ("DeflectGuardBreak", "posture_break"), ("DamageBreak", "posture_break"), ("Stagger", "own_attack_deflected"),
    ("Deflected", "own_attack_deflected"), ("DeflectAtk", "own_attack_deflected"), ("HardDeflectDmg", "own_attack_deflected"),
    ("StandDeflectHardRepartition", "deflect"), ("StandDeflectHardMinimum", "deflect"), ("StandDeflectHard", "deflect"), ("StandDeflectEasy", "guard"), ("FreeFallDeflect", "guard_input"),
    ("AirDeflectGuard", "guard_input"), ("LandAirDeflectGuard", "guard_input"),
    ("ToDeflectGuard", "guard_input"), ("DeflectGuardTo", "guard_input"), ("DeflectGuardMove", "guard_input"),
    ("DeflectGuardIdle", "guard_input"),        # holding the guard, standing (a tester's log, 2026-12-16)
    ("Electro", "lightning"), ("Electric", "lightning"),
    ("Death", "death"), ("Revival", "revival"),
    # the step or jump button pressed while he lies or reels: c0000_transition.hks (_execDamageStep) answers it with
    # StandStepFromDown / StandStepFromDamage, a step out of it (owner, 2026-12-16: a step)
    ("StepFromDamage", "step"), ("StepFromDown", "step"), ("WakeUp", "recovery"),
    ("Damage", "hit"),
    # combat arts (SpecialAttack, eleven ID ranges 1003-1103): a class of their own (owner, 2026-12-16), named by
    # by_name() with their range; this rule is for a name alone
    ("AirKick", "jump_kick"), ("SpecialAttack", "combat_art"),
    ("Attack", "own_attack"), ("Item", "item"),  # the gourd and every other item (Ohagi, Pill Tonic, a failed use, ...)
    ("StepAttack", "own_attack"), ("GroundStep_", "step"), ("SprintStartFromStep", "movement"),
    ("Jump", "jump"), ("FreeFall", "movement"),
    ("Walk", "movement"), ("Run", "movement"), ("Sprint", "movement"), ("QuickTurn", "movement"), ("MoveStart", "movement"),
    ("Add", "non_combat"), ("AnimeTest", "non_combat"), ("Statue", "non_combat"), ("MapEnter", "non_combat"),
    ("NonCombatArea", "non_combat"), ("Event", "non_combat"),
]


# Animations without a state name of their own: Wolf's enemy-specific sets, a2xx_5xxxxx / a2xx_6xxxxx. The prefix
# (ID // 1,000,000) follows the enemy: 242 with Isshin's phase 1, 243 with his phases 2-3, 228 with the Way of Tomoe
# (2026-12-07 and 12-09 logs); 221 and 227 are in the castle and Owl logs. By the last six digits:
BY_ID = {
    511800: ("mikiri", "识破后的反击:前面是 GroundStep_N,Boss 正在出危字突刺(一心 3003、3021,巴流 3080),Boss 掉架势"),
    511100: ("mikiri", "你定(2026-12-16):识破把 Boss 的架势打空、直接忍杀,算识破(和完美弹开打空架势的 510100 一样)。前面是原地垫步,"
                       "Boss 掉架势到空、播被识破的反应 13100,血掉到 1 或 0;测试者的一心日志里 3 次"),
    500000: ("deathblow", "提议:冲上去忍杀的起手。前面是你的攻击,后面紧接忍杀 510000"),
    501700: ("final_deathblow", "你定(2026-12-12):对稀世强者的最终忍杀的起手。最后一个忍杀点用完、事件动画(Event 3900xx)之后,接 511700"),
    511700: ("final_deathblow", "你定(2026-12-12):对稀世强者的最终忍杀。回忆和连战才有,剧情最终战里的巴流没有;12-09 测试录像巴流第 4 场:"
                                "27:09 正常忍杀(228510000)把血打到 1、红点用完,27:14.7 这一下才打到 0"),
    510000: ("deathblow", "忍杀:同时 Boss 播被忍杀的动画(一心 12000)"),
    510100: ("deathblow", "忍杀:同时 Boss 播被忍杀的动画(一心 12100)。"
                            "从完美弹开打空他架势的那一下直接开始,所以对得上那一下时,那一下记弹开(你定,2026-12-13)"),
    510110: ("deathblow", "忍杀的后续:同时 Boss 播 12110"),
    511110: ("deathblow", "和忍杀同一段编号,之后 Boss 的血掉到 1 或 0(要看录像)"),
    511500: ("deathblow", "和忍杀同一段编号,前面是踩头 213115(要看录像)"),
}


# The owner's decisions: animation -> (class, reason). They come before every rule below. The owner confirmed every
# proposed class in three batches on 2026-12-12 (non-responses; responses; deathblows and grabs) and checked the video
# examples: deflect vs guard, bullets, Mikiri, deathblows.
REPARTITION = ("你定(2026-12-12):弹开,结果多记\"双方震开\"。完美弹开某些收尾刀时播的专用拼刀演出:弦一郎判定 292 的刀"
               "(飞渡浮舟各套的收尾、跳劈后续的上挑)被完美弹开 80 次里 80 次是它;同一帧 Boss 播拼刀反应 8604,两边一起硬直,"
               "重新开始一个回合(原版没有破绽);巴流之后 1.05 秒固定出 3080 危·突刺(9/9),第 1、2 阶段之后出什么不固定。"
               "原始编号照存:复兴 mod 里这一下是可以立刻接伤害的重弹,到时按那个规则集另行解释")
OWNER = {
    50139910: ("deflect", REPARTITION + "。对弦一郎(Rival)"),
    50139930: ("deflect", REPARTITION + "。对义父(Osa)"),
    50139900: ("deflect", REPARTITION + "。对一心"),
    50130000: ("deflect", "你定(2026-12-12):弹开飞行物(StandDeflectHardMinimum),不伤 Boss 的架势。12-09 测试录像 6:24、11:28.5:"
                          "一心四连火铳前三发完美弹开、最后一发垫步躲开,两次都没受伤"),
    50130300: ("deflect", "你定(2026-12-12):补按时游戏播的弹开(带伤害)。全部日志里 2 次,都在挨打的那一帧补按防御之后,同时掉血、掉架势;"
                          "12-09 测试录像 18:43.1(一心挥矛下砸):你看过是没完美弹开、抖刀了。原来按名字(HardDeflectDmg)归进了\"你的刀被弹开\",不对"),
    50190501: ("deflect", "你定(2026-12-13):你的完美弹开打空 Boss 架势时播的。脚本 c0000_transition.hks 在选完美弹开动画的地方、攻击方架势归零时播它;_F、_R 两个方向还没在日志里出现过"),
    50129910: ("guard", "你定(2026-12-12):格挡(没弹准)的 Repartition 版,对弦一郎;结果多记\"双方震开\""),
    50129930: ("guard", "你定(2026-12-12):格挡(没弹准)的 Repartition 版,对义父;结果多记\"双方震开\""),
}


# Prosthetic tools: Wolf's behavior graph has ten sets of SubAttack states, one per tool, by ID range: 704, 714, ...,
# 794 (ID // 100,000). Only 704 is in the logs so far: the shuriken (the owner saw it in the 12-09 test video at 0:04.8
# and 1:36.7, 2026-12-12). The others are named once the owner has seen them used.
TOOLS = {704: "手里剑(你确认,2026-12-12)"}

# Animations no local log has shown, added to the table by the owner (2026-12-16). Classed by the rules like the rest;
# their evidence columns stay empty until a local log has them. Only their IDs and state names (the game's metadata) are
# kept here, never a tester's log or what was counted in it.
GUARDS_WHY = ("日志里还没出现过;你定(2026-12-16)补进表:正式测量天守阁第 1 场 1:25.4,狼挡住 3023 的箭时播了 50120700"
              "(掉血是没挡时的三成,掉架势是弹开的两倍,没被打飞),同组另外 5 个一起补")
TESTER_WHY = "你的日志里还没出现过;测试者的日志里出现过,你定(2026-12-16)按规则补进表"
UNSEEN = {
    # the guard animations of the StandDeflectEasy family: the formal M8 test met 50120700 (castle fight 1, 3023 hit
    # 1), Wolf guarding the arrow just after letting go of the guard
    **dict.fromkeys((50120100, 50120103, 50120200, 50120203, 50120204, 50120700), GUARDS_WHY),
    # the ones a tester's logs (2026-12-16, 16 fights) have that the rules can class; those they cannot stay unknown:
    # 102300, 102320 (FallHitDmg...), 200000 (SelfFallStart), 71412003, 75412000 (SubWeaponExpand), 242510120
    **dict.fromkeys((202, 411, 443, 1511, 100701, 100721, 190001, 190011, 200010, 201055, 201106, 201116, 201146,
                     250001, 250300, 252000, 259000, 50002000, 50002011, 50002201, 50002202, 50203011, 50206201,
                     50206203, 50304010, 50304020, 50304021, 50304022, 50304110, 50304120, 50304121, 50304122,
                     50308020, 50313002, 71400000, 71400100, 71410000, 78412010, 102316000, 102316010, 102316100,
                     102316200, 106316000, 106316010, 106316110, 106316200, 242511100, 242511110), TESTER_WHY),
}


def tool_of(anim):
    k = anim // 100_000
    return k if 704 <= k <= 794 and k % 10 == 4 else None


def art_of(anim):
    """A combat art's ID range: 1003, 1013, ..., 1103 (ID // 100,000), one per art."""
    return anim // 100_000


def by_name(name, anim=None):
    if anim in OWNER:
        return OWNER[anim]
    if anim is not None and tool_of(anim) and "SubAttack" in name and "Break" not in name and not name.startswith("Add"):
        k = tool_of(anim)
        return "prosthetic", f"义手忍具,编号段 {k}:" + TOOLS.get(k, "哪一种待定")
    if anim is not None and "SpecialAttack" in name:
        return "combat_art", f"战技,编号段 {art_of(anim)}:哪一种待定"
    if anim is not None and anim % 1_000_000 in BY_ID and anim >= 200_000_000:
        return BY_ID[anim % 1_000_000]
    if name.startswith("a000_6001") or name.startswith("a000_6006"):
        return "grabbed", "没有状态名;编号和名字里的 DeathStart、Revival 像被抓住处决(要看录像)"
    for key, cls in RULES:
        if key in name:
            return cls, f"名字含 {key}"
    return None, ""


def windows():
    out = defaultdict(list)          # (model, anim) -> [(kind, start, end)]
    for f in TABLES.glob("*_attack_windows.csv"):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            out[(r["character"], int(r["anim"]))].append((r["kind"], float(r["start_s"]), float(r["end_s"])))
    return out


def default_logs():
    return (sorted(glob.glob(str(R / "worktrees/game-state/research/game_state/work/*.csv")))
            + sorted(glob.glob(str(R / "local-site/recordings/fights/*/*.csv.gz")))
            + sorted(glob.glob(str(R / "work/owl/fights_*.csv"))) + sorted(glob.glob(str(R / "work/isshin/fights_*.csv")))
            + [str(R / "work/isshin/step7/fights_2026-12-09_002725.csv")])


MODEL = {e: m for b in (bosses.GENICHIRO, bosses.OWL_FATHER, bosses.TOMOE, bosses.ISSHIN) for e, m in b.characters.items()}
for b in bosses.OWL_FATHER.companions:
    MODEL.update(b.characters)


def frames_of(path):
    """[(t, wolf (hp, post, entries) | None, {entity: (model, hp, post, anim, time)})]"""
    out, key, cur = [], None, None
    with fights.open_log(path) as fh:
        for r in csv.DictReader(fh):
            if r["t_perf"] != key:
                key = r["t_perf"]
                cur = [float(r["t_perf"]), None, {}]
                out.append(cur)
            if r["who"] == "wolf":
                if r["hp"] and r["raw"]:
                    e = fights.entries(r["raw"])
                    cur[1] = (int(r["hp"]), int(r["post"]), e) if e else None
            elif r["entity"] and int(r["entity"]) in MODEL and r["raw"]:
                e = fights.entries(r["raw"])
                if e:
                    cur[2][int(r["entity"])] = (MODEL[int(r["entity"])], int(r["hp"]), int(r["post"]) if r["post"] else None,
                                                e[0][0], e[0][2])
    return out


def is_reaction(a):
    return 8400 <= a % 1_000_000 < 8800 or a % 1_000_000 in (3100, 3101, 3102, 3103)


def main():
    states, out_csv, out_md = sys.argv[1:4]
    logs = sys.argv[4:] or default_logs()
    names = {}
    for r in csv.DictReader(open(states, encoding="utf-8")):
        names.setdefault(int(r["anim_id"]), r["state"])
    win = windows()
    stats = defaultdict(lambda: defaultdict(list))
    prev_of, next_of, boss_of = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    used, skipped = 0, []
    for path in logs:
        with fights.open_log(path) as fh:
            head = fh.readline()
        if "t_perf" not in head or ",who," not in head:          # not a log, or the feasibility test's older format
            skipped.append(Path(path).name)
            continue
        used += 1
        fr = frames_of(path)
        starts, prev = [], []           # (frame index, animation): fights.started, the analysis's own rule
        for k, (t, wolf, _) in enumerate(fr):
            cur = wolf[2] if wolf else []
            starts += [(k, a) for a in fights.started(prev, cur)]
            prev = cur
        for i, (k, a) in enumerate(starts):
            t, wolf, present = fr[k]
            j = k
            while j > 0 and t - fr[j - 1][0] <= LEAD:
                j -= 1
            before = fr[j - 1] if j else fr[j]
            span = [f for f in fr[j:k + 200] if f[0] - t <= WINDOW]
            long_span = [f for f in fr[j:k + 400] if f[0] - t <= DEATHBLOW]
            s = stats[a]
            s["n"].append(1)
            if i:
                prev_of[a][starts[i - 1][1]] += 1
            if i + 1 < len(starts) and fr[starts[i + 1][0]][0] - t <= 2.0:
                next_of[a][starts[i + 1][1]] += 1
            in_attack = peril = False
            for ent, (model, hp, post, ba, bt) in present.items():
                for kind, ws, we in win.get((model, ba), []):
                    if kind in ("attack", "throw") and ws - SLACK <= bt <= we + SLACK:
                        in_attack = True
                    if kind == "peril" and ws <= bt:
                        peril = True
                if in_attack:
                    boss_of[a][f"{model} {ba % 100_000_000}"] += 1
            s["in_attack"].append(in_attack)
            s["peril"].append(peril)
            w0 = before[1] or wolf
            hps = [f[1][0] for f in span if f[1]]
            posts = [f[1][1] for f in span if f[1]]
            s["wolf_hp_drop"].append(bool(hps) and min(hps) < w0[0])
            drop = w0[1] - min(posts) if posts else 0
            s["wolf_post_drop"].append(drop > 0)
            if drop > 0:
                s["wolf_post_amount"].append(drop)
            boss_post = deathblow = reaction = False
            for ent, (model, hp, post, ba, bt) in before[2].items():
                later = [f[2][ent] for f in span if ent in f[2]]
                if post is not None and any(x[2] is not None and x[2] < post for x in later):
                    boss_post = True
                if hp > 1 and any(f[2][ent][1] <= 1 for f in long_span if ent in f[2]):
                    deathblow = True
                if any(is_reaction(x[3]) and x[3] != ba for x in later):
                    reaction = True
            s["boss_post_drop"].append(boss_post)
            s["boss_deathblow"].append(deathblow)
            s["boss_reaction"].append(reaction)
    rows = []
    for a, s in stats.items():
        name = names.get(a, "")
        cls, basis = by_name(name or f"a000_{a % 1_000_000:06d}", a)
        n = len(s["n"])
        share = {k: sum(s[k]) / n for k in ("in_attack", "peril", "wolf_hp_drop", "wolf_post_drop", "boss_post_drop",
                                            "boss_deathblow", "boss_reaction")}
        if cls is None:
            if share["boss_deathblow"] >= 0.5:
                cls, basis = "deathblow", f"没有状态名;{share['boss_deathblow']:.0%} 的时候 Boss 的血掉到 1 或 0"
            else:
                cls, basis = "unknown", "没有状态名"
        rows.append({
            "anim": a, "state": name or f"a000_{a % 1_000_000:06d}", "proposed": cls, "proposed_zh": CLASSES[cls][0],
            "decided": "你定" if a in OWNER or cls != "unknown" else "",
            "basis": basis, "starts": n,
            **{k: f"{v:.0%}" for k, v in share.items()},
            "wolf_post_median": int(statistics.median(s["wolf_post_amount"])) if s["wolf_post_amount"] else "",
            "before": " ".join(f"{x}×{c}" for x, c in prev_of[a].most_common(3)),
            "after": " ".join(f"{x}×{c}" for x, c in next_of[a].most_common(3)),
            "boss_attacks": " ".join(f"{x}×{c}" for x, c in boss_of[a].most_common(3)),
        })
    for a, why in UNSEEN.items():       # added by the owner before a log showed them: no evidence of their own
        if a in stats:
            continue
        cls, basis = by_name(names.get(a, ""), a)
        assert cls, f"{a} {names.get(a)}: no rule classes it"
        rows.append({
            "anim": a, "state": names.get(a, ""), "proposed": cls, "proposed_zh": CLASSES[cls][0], "decided": "你定",
            "basis": f"{basis};{why}", "starts": 0,
            **dict.fromkeys(("in_attack", "peril", "wolf_hp_drop", "wolf_post_drop", "boss_post_drop", "boss_deathblow",
                             "boss_reaction"), "—"),
            "wolf_post_median": "", "before": "", "after": "", "boss_attacks": "",
        })
    order = list(CLASSES)
    rows.sort(key=lambda r: (order.index(r["proposed"]), -r["starts"]))
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    # the classes the owner decided, for the analysis (copied to analysis/sekiro_analysis/gamelog/tables): what M8 step 2
    # reads, without this table's evidence columns, which change with every log added
    decided = sorted((r for r in rows if r["decided"]), key=lambda r: r["anim"])
    with open(Path(out_csv).with_name("wolf_classes.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["anim", "state", "class", "tool"])
        w.writerows([r["anim"], r["state"], r["proposed"], tool_of(r["anim"]) if r["proposed"] == "prosthetic" else
                     art_of(r["anim"]) if r["proposed"] == "combat_art" else ""] for r in decided)
    md = [f"# 狼的动画(M8 第 1 步草稿,{used} 份日志,{len(rows)} 种动画)", "",
          f"跳过的(不是读内存的日志,或者可行性测试时的旧格式):{', '.join(skipped) or '无'}。", "",
          "由 `research/game_state/wolf_animations.py` 生成。类别是提议,等你审。次数没去重:本机 15 份日志里有 6 份是同一场天守阁战斗(2026-12-13 发现),天守阁常见的动画偏多,分类不受影响。列的意思:开始次数;开始时 Boss 在攻击判定里的比例;"
          "Boss 这一招有危字的比例;开始前 0.25 秒到开始后 0.4 秒内狼掉血、狼掉架势、Boss 掉架势、Boss 出拼刀反应的比例,1.5 秒内 Boss 的血掉到 1 或 0 的比例;"
          "狼掉架势的中位数;前后的狼动画;当时 Boss 在出的招。", ""]
    for cls in order:
        group = [r for r in rows if r["proposed"] == cls]
        if not group:
            continue
        md += [f"## {CLASSES[cls][0]}({cls},{len(group)} 种,{sum(r['starts'] for r in group)} 次):{CLASSES[cls][1]}", "",
               "| 动画 | 状态名 | 你定 | 次数 | 在判定里 | 危 | 狼掉血 | 狼掉架势(中位) | Boss掉架势 | Boss拼刀反应 | Boss忍杀 | 之前 | 之后 | Boss的招 | 依据 |",
               "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in group:
            md.append(f"| {r['anim']} | {r['state']} | {r['decided'] or '—'} | {r['starts']} | {r['in_attack']} | {r['peril']} | {r['wolf_hp_drop']} | "
                      f"{r['wolf_post_drop']}({r['wolf_post_median']}) | {r['boss_post_drop']} | {r['boss_reaction']} | "
                      f"{r['boss_deathblow']} | {r['before']} | {r['after']} | {r['boss_attacks']} | {r['basis']} |")
        md.append("")
    Path(out_md).write_text("\n".join(md), encoding="utf-8")
    print(used, "logs,", len(rows), "animations:", dict(Counter(r["proposed"] for r in rows)))
    print("skipped:", skipped)


if __name__ == "__main__":
    main()
