"""The Way of Tomoe Genichiro of the Sword Saint fight (entity 1120830, also alone in his Reflection of Strength): what
boss_catalog.py and boss_actions.py cannot read from the files by themselves. Done with Isshin but counted as its own
fight (owner, 2026-12-03). Castle Genichiro's phase 3 character, TAE and AI (c7110, 711000) with NpcParam 71101000,
whose resident SpEffect 3711500 changes the AI (scripts/ai/reachability.py, genichiro_tomoe). Sources: the decompiled AI,
the castle tables (engine/genichiro_attack_windows.csv), Tomoe's own params (engine/genichiro_tomoe_behaviors.csv) and
the game-state log of 2026-12-07. The 38 damage animations he shares with castle phase 3 keep the moves the owner
approved for the castle (analysis/sekiro_analysis/gamelog/tables/genichiro_v2_actions.csv); the triggers of the Act and
Kengeki options were drafted from the castle flowcharts (engine/genichiro_castle_ai.md, section 711000)."""

TITLE = "巴流 苇名弦一郎(剑圣战)"
SLUG = "genichiro_tomoe"
REACHABILITY = "genichiro_tomoe_ai_reachability.csv"
WINDOWS = "genichiro_attack_windows.csv"
BEHAVIORS = "genichiro_tomoe_behaviors.csv"
OBSERVATIONS = ("observations/vanilla/genichiro_tomoe/2026-12-07-log",)
AIS = {"711000": "c7110"}
CHARACTERS = {"c7110": ("T", "巴流 c7110")}
PHASES = ("1",)
LEGEND = [
    "- 巴流和天守阁第 3 阶段是同一个角色、同一套动画和 AI;他身上常驻的特效 3711500 让 AI 改了几处:开场先出不死斩(Act40)、近处多了 Act41、Act09 最后接不死斩 3086、Act15 / Act48 接不死斩 3087、拼刀后多了 Kengeki22;巴之雷(Act17–19)和几个拼刀后选项被清零,所以巴流不放雷。",
    "- 不死斩的伤害不在攻击参数的物理数值里:12-07 那一下 3085 让你从 1120 掉到 304。",
]
SPLIT = {"Interrupt": lambda a: f"Interrupt:{a}"}
CHAINS = {("711000", f"Interrupt:{a}"): str(a) for a in (3008, 3009, 3018, 3080, 3085, 3086, 3092)}
FOLLOW_UPS = {("c7110", 3009): 4110}       # the castle's phase-3 throw (owner-confirmed 2026-11-27)
EVENT_MOVES = {}
NOT_MOVES = {}

TRIGGERS = {
    ("711000", "Act01"): "主动选招:计数7 = 0、Boss有特效3711500(1);计数7 = 0(1);3–5 米(5);≤ 3 米(5)；玩家有特效109900时权重改为 5",
    ("711000", "Act02"): "主动选招:≤ 3 米(10)；计时器1未到时权重改为 0；玩家有特效109900时权重改为 5",
    ("711000", "Act03"): "主动选招:≤ 3 米(5)；计时器0未到时权重改为 0；玩家有特效109900时权重改为 5",
    ("711000", "Act06"): "主动选招:5–7 米(5);3–5 米(5)；计时器0未到时权重改为 1",
    ("711000", "Act09"): "主动选招:5–7 米(30);3–5 米(15);≤ 3 米、SP比例 ≤ 0.75(300)；玩家有特效109900时权重改为 0；计时器8未到时权重改为 0；计时器6未到时权重改为 0",
    ("711000", "Act10"): "主动选招:5–7 米(10)；玩家有特效109900时权重改为 30",
    ("711000", "Act13"): "主动选招:其他情况(100)",
    ("711000", "Act15"): "主动选招:7–10 米(5);7–10 米(75);5–7 米(75)；玩家有特效109900时权重改为 0",
    ("711000", "Act17"): "主动选招:≤ 3 米(30)；玩家有特效109900时权重改为 0；计时器4未到 或 Boss有特效3711500时权重改为 0",
    ("711000", "Act18"): "主动选招:7–10 米(30);5–7 米(30);3–5 米(30)；玩家有特效109031 或 玩家有特效110125时权重改为 1；玩家有特效109900时权重改为 0；计时器4未到 或 Boss有特效3711500时权重改为 0",
    ("711000", "Act19"): "主动选招:3–5 米(20);≤ 3 米(30)；玩家有特效109900 且 距离 ≤ 4时权重改为 30；计时器4未到 或 Boss有特效3711500时权重改为 0",
    ("711000", "Act20"): "主动选招:计数7 = 0(30000);≥ 10 米(30);7–10 米(30)；玩家有特效109900时权重改为 0",
    ("711000", "Act21"): "主动选招:玩家有特效110060 或 玩家有特效110010(1);玩家有特效110060 或 玩家有特效110010(100);其他情况(10)",
    ("711000", "Act22"): "主动选招:其他情况(100)；45°方向2m内无空间 且 -45°方向2m内无空间时权重改为 0",
    ("711000", "Act23"): "计数2 = 1时权重改为 6000；90°方向1m内无空间 且 -90°方向1m内无空间时权重改为 0；玩家有特效110621时权重改为 0",
    ("711000", "Act24"): "计时器3未到时权重改为 0；180°方向2m内无空间时权重改为 0；玩家有特效110621时权重改为 0",
    ("711000", "Act25"): "180°方向1m内无空间时权重改为 0",
    ("711000", "Act27"): "主动选招:玩家有特效110060 或 玩家有特效110010(100)",
    ("711000", "Act28"): "主动选招:玩家有特效110060 或 玩家有特效110010(100)",
    ("711000", "Act40"): "主动选招:计数7 = 0、Boss有特效3711500(100000)；计时器8未到时权重改为 0",
    ("711000", "Act41"): "主动选招:3–5 米(75);≤ 3 米、Boss有特效3711500(75)；玩家有特效109900时权重改为 0；计时器8未到时权重改为 0",
    ("711000", "Act48"): "玩家有特效109900时权重改为 30",
    ("711000", "Kengeki01"): "拼刀后:拼刀类型 200200、计数3 = 0(50);拼刀类型 200201、计数3 = 0(50);≥ 2.5 米、拼刀类型 200205(100);≤ 1 米、拼刀类型 200205(100);拼刀类型 200205、计数5 ≤ 4(100);拼刀类型 200216、计数3 = 0(50);拼刀类型 200215、计数3 = 0(50)",
    ("711000", "Kengeki02"): "拼刀后:拼刀类型 200200、2 ≤ 计数0(10);拼刀类型 200201、2 ≤ 计数0(10)",
    ("711000", "Kengeki04"): "拼刀后:拼刀类型 200200(100);拼刀类型 200201(100);拼刀类型 200206、计数5 ≤ 4(100)",
    ("711000", "Kengeki14"): "拼刀后:拼刀类型 200206、计数5 ≤ 4(50);拼刀类型 200216(50);拼刀类型 200215(50)",
    ("711000", "Kengeki15"): "拼刀后:拼刀类型 200201、2 ≤ 计数0(30);拼刀类型 200216、2 ≤ 计数0(10);拼刀类型 200215、2 ≤ 计数0(10)",
    ("711000", "Kengeki17"): "拼刀后:拼刀类型 200210(100)",
    ("711000", "Kengeki20"): "拼刀后:拼刀类型 200200、2 ≤ 计数0(10);拼刀类型 200201、2 ≤ 计数0(10);拼刀类型 200216、2 ≤ 计数0(20);拼刀类型 200216(50);拼刀类型 200215、2 ≤ 计数0(20);拼刀类型 200215(50)",
    ("711000", "Kengeki22"): "拼刀后:Boss有特效3711500、计时器8已到(100)",
    ("711000", "Kengeki30"): "拼刀后:拼刀类型 200200、2 ≤ 计数0(5);拼刀类型 200205(500);拼刀类型 200216、2 ≤ 计数0(45)",
    ("711000", "Kengeki31"): "拼刀后:拼刀类型 200201、2 ≤ 计数0(5);拼刀类型 200210(50);拼刀类型 200211(50);拼刀类型 200215、2 ≤ 计数0(15)",
    ("711000", "Kengeki32"): "拼刀后:拼刀类型 200200、2 ≤ 计数0、计数6 = 0(20);拼刀类型 200201、2 ≤ 计数0、计数6 = 0(500);拼刀类型 200216、2 ≤ 计数0、计数6 = 0(50);拼刀类型 200215、2 ≤ 计数0、计数6 = 0(50)",
    ("711000", "Kengeki33"): "拼刀后:拼刀类型 200200、2 ≤ 计数0(20);拼刀类型 200201、2 ≤ 计数0(500);拼刀类型 200216、2 ≤ 计数0(50);拼刀类型 200215、2 ≤ 计数0(50)",
    ("711000", "Kengeki35"): "拼刀后:拼刀类型 200206(100)",
    ("711000", "Kengeki38"): "拼刀后:拼刀类型 200200、2 ≤ 计数0(5);拼刀类型 200201、2 ≤ 计数0(5);拼刀类型 200210(50);拼刀类型 200211(50);拼刀类型 200216、2 ≤ 计数0(30);拼刀类型 200215、2 ≤ 计数0(30)",
    ("711000", "Kengeki39"): "拼刀后:拼刀类型 200216、2 ≤ 计数0(10);拼刀类型 200215、2 ≤ 计数0(10)",
    ("711000", "Kengeki40"): "拼刀后:计时器6已到 且 HP比例 ≤ 0.75(50)",
    ("711000", "Kengeki43"): "拼刀后:拼刀类型 200216、2 ≤ 计数0(10);拼刀类型 200215、2 ≤ 计数0(10)",
    ("711000", "Kengeki44"): "拼刀后:拼刀类型 200216、2 ≤ 计数0(10);拼刀类型 200215、2 ≤ 计数0(10)",
    ("711000", "Kengeki45"): "拼刀后:≥ 2.5 米、拼刀类型 200200(60);≥ 2.5 米、拼刀类型 200201(60)",
    ("711000", "Kengeki46"): "拼刀后:≥ 2.5 米、拼刀类型 200200(60);拼刀类型 200200、2 ≤ 计数0(60);≥ 2.5 米、拼刀类型 200201(60);拼刀类型 200201、2 ≤ 计数0(60);拼刀类型 200216、2 ≤ 计数0(60);拼刀类型 200215、2 ≤ 计数0(60);拼刀类型 200215(100)",
    ("711000", "Kengeki50"): "拼刀后:≥ 2.5 米、拼刀类型 200200(1);≥ 2.5 米、拼刀类型 200201(1);≥ 3 米、拼刀类型 200216(10);拼刀类型 200216(100);≥ 3 米、拼刀类型 200215(10);拼刀类型 200215(100)",
    ("711000", "Interrupt:3085"): "他身上出现特效 5029 时,你在 3–8 米(只有带 3711500 的巴流会出)",
    ("711000", "Interrupt:3008"): "他身上出现特效 5029 时,你在 5.5–11 米;或你在 12.5 米内用道具",
    ("711000", "Interrupt:3018"): "他身上出现特效 5029 时,不在上面两种距离",
    ("711000", "Interrupt:3086"): "他身上出现特效 5031(不死斩 3085、3087 加),6.5 米内,50% 的机会",
    ("711000", "Interrupt:3092"): "出现特效 3710030 且他带 3710032",
    ("711000", "Interrupt:3009"): "出现特效 3711000",
    ("711000", "Interrupt:3080"): "他身上出现特效 5030",
    ("711000", "Parry"): "他弹开你的攻击时(AI 的 Parry)",
    ("711000", "ShootReaction"): "被飞行物打中时:3100",
}
PHASE_OF = {}
WIKI = {}
NOTES = {}
RULES_TITLE = "沿用天守阁弦一郎第 3 阶段你定过的招式,加上巴流这边你定的"
RULES = [
    "和天守阁第 3 阶段共用的 38 个动画，沿用你给天守阁定的招式（包括 3067 和 3080 按前一个动作决定归哪一招的规则）。",
    "3085、3086、3087 统一算一招“不死斩”（挥动不死斩的范围攻击；你定，2026-12-07）；3086 出现在飞渡浮舟最后一下时也算不死斩。",
    "3045 是天守阁弦一郎“横砍踢击”里的踢击（你定，2026-12-07），巴流只在 Act41 里出：3003 → 3045 → 不死斩 3085。",
    "3003 按前后动作决定归哪一招：在 Act41 里（后面接 3045 踢击）算横砍踢击，其他时候算连斩，和天守阁第 1、2 阶段的 3003 同一规则（你定，2026-12-07）。",
    "巴流的招式名都去掉阶段字样（你定，2026-12-07）：绝技·飞渡浮舟、危·投技、跳劈后续（突刺危/下段危/上挑）。",
    "巴流单独算一场、单独统计，不放进一心（你定，2026-12-03）。",
]
MOVES = {  # slug -> (Chinese name, English name, response, where the response comes from)
    "slash-combo": ("连斩（肘击横砍收尾 / 危·突刺收尾 / 变招）", "Slash Combo (Elbow and Slash Finish / Perilous Thrust Finish / Cut Short)", "", ""),
    "advance": ("二连横砍", "Two-Hit Slash", "", ""),
    "horizontal-slash": ("横砍", "Horizontal Slash", "", ""),
    "chasing-slice": ("追击二连横砍", "Chasing Two-Hit Slash", "", ""),
    "perilous-sweep": ("危·下段横扫（后可接射击）", "Perilous Sweep (Follow-up Shot Available)", "", ""),
    "deaths-thrust": ("跃起后危·突刺", "Leaping Perilous Thrust", "", ""),
    "perilous-grab": ("危·投技", "Perilous Grab", "", ""),
    "arrow-shot": ("普通射箭攻击", "Arrow Shot", "", ""),
    "closing-tide": ("涨潮（射箭+前滚劈砍）", "Closing Tide (Bow into Rolling Slash)", "", ""),
    "receding-tide": ("退潮（射箭+居合斩/射两箭）", "Receding Tide (Bow into Iaijutsu / Two Arrows)", "", ""),
    "perilous-thrust": ("危·突刺", "Perilous Thrust", "", ""),
    "floating-passage": ("绝技·飞渡浮舟", "Floating Passage", "", ""),
    "perilous-attack-follow-up": ("跳劈后续（突刺危/下段危/上挑）", "Perilous Attack Follow Up (Thrust/Sweep/Upward Slash)", "", ""),
    "counter-slash": ("拼刀反斩", "Counter Slash", "", ""),
    "mortal-blade": ("不死斩", "Mortal Blade", "", ""),
    "two-hit-combo": ("横砍踢击", "Slash into Back Kick", "", ""),
}
ACTIONS = [  # (character, animations, slug, why, what to ask the owner)
    ("c7110", (3000,), "slash-combo", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3001,), "slash-combo", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3002,), "slash-combo", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3003,), "slash-combo", "天守阁第 3 阶段你定的招式;按前后动作决定:在 Act41 里(后面接 3045 踢击)算横砍踢击,其他时候算连斩(你定,2026-12-07,和天守阁第 1、2 阶段的 3003 同一规则)", ""),
    ("c7110", (3004,), "advance", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3005,), "horizontal-slash", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3006,), "chasing-slice", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3007,), "perilous-sweep", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3008,), "deaths-thrust", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3009,), "perilous-grab", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3010,), "slash-combo", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3012,), "arrow-shot", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3013,), "arrow-shot", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3014,), "arrow-shot", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3015,), "closing-tide", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3016,), "horizontal-slash", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3018,), "arrow-shot", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3019,), "receding-tide", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3025,), "perilous-thrust", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3028,), "floating-passage", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3029,), "receding-tide", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3030,), "perilous-attack-follow-up", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3031,), "arrow-shot", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3032,), "perilous-attack-follow-up", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3034,), "arrow-shot", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3036,), "arrow-shot", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3040,), "floating-passage", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3041,), "floating-passage", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3050,), "counter-slash", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3055,), "counter-slash", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3062,), "perilous-thrust", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3063,), "floating-passage", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3067,), "perilous-sweep", "天守阁第 3 阶段你定的招式;天守阁按前一个动作决定归哪一招(跟在 3030 后面算跳劈后续,单独出算危·下段横扫);巴流里 Act09 不再接 3067", ""),
    ("c7110", (3068,), "floating-passage", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3076,), "counter-slash", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3080,), "perilous-thrust", "天守阁第 3 阶段你定的招式;天守阁按前一个动作决定(3032 之后算跳劈后续,飞渡浮舟最后一下之后算飞渡浮舟)", ""),
    ("c7110", (3092,), "floating-passage", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (4110,), "perilous-grab", "天守阁第 3 阶段你定的招式", ""),
    ("c7110", (3085,), "mortal-blade", "巴流特有:开场 Act40、近处 Act41、打断反应(5029,3–8 米);判定 420;12-07 打中你一次(1120 → 304)", "你确认是挥动不死斩的范围攻击之一;名字?录像 15:57.8"),
    ("c7110", (3087,), "mortal-blade", "巴流特有:Act15、Act48 的结尾,拼刀后 Kengeki22;和 3085 同一个判定(420)", "和 3085 同一记斩击,两天里没出现;名字和 3085 一起定"),
    ("c7110", (3086,), "mortal-blade", "巴流特有:Act09 的结尾(代替天守阁的 3067),打断反应(3085、3087 之后的 5031,50%);判定 421", "你确认是挥动不死斩的范围攻击之一;名字?录像 16:00.0"),
    ("c7110", (3045,), "two-hit-combo", "巴流特有:Act41 里 3003 → 3045 → 3085;判定 410(物 16 / 躯 3),加特效 3710050", "两天里没出现;是什么动作?"),
]
OWNER_RULED = {**{("c7110", a): "2026-12-07" for a in (3085, 3086, 3087, 3045)},
               **{("c7110", a): "天守阁第 3 阶段" for a in (3000, 3001, 3002, 3003, 3004, 3005, 3006, 3007, 3008, 3009, 3010, 3012, 3013, 3014, 3015, 3016, 3018, 3019, 3025, 3028, 3029, 3030, 3031, 3032, 3034, 3036, 3040, 3041, 3050, 3055, 3062, 3063, 3067, 3068, 3076, 3080, 3092, 4110)}}

# ---------------------------------------------------------------- animations that cannot hurt Wolf (boss_classify.py)
# The same character file as castle phase 3, so the castle's draft classification (deferred/genichiro_castle_tae_deferred.csv,
# counted in the castle recordings) is reused as it is; the "日志里" column of the output counts the Tomoe log. The three
# entries the castle left unknown fall to boss_classify's default.
def _castle_other():
    import csv
    from pathlib import Path
    rows = csv.DictReader(open(Path(__file__).resolve().parents[3] / "deferred" / "genichiro_castle_tae_deferred.csv", encoding="utf-8"))
    groups = {}
    for r in rows:
        if r["character"] == "c7110" and r["tae_category"] not in ("attack", "throw", "bullet") and r["class"] != "unknown":
            groups.setdefault((r["class"], r["basis"], r["confidence"]), set()).add(int(r["anim"][5:]))
    return [(("c7110",), ids, cls, "沿用天守阁第 3 阶段的分类(同一个角色文件,数字是天守阁录像里的):" + basis, conf, conf)
            for (cls, basis, conf), ids in groups.items()]


OTHER = _castle_other()
