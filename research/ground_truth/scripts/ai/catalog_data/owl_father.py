"""Owl (Father): what boss_catalog.py and boss_actions.py cannot read from the files by themselves. Everything here is a
proposal with its evidence, except what is marked as decided by the project owner. Sources: the decompiled AI 506000 / 507000, the events of
m10_00_00_00, the TAE and params (engine/owl_father_*.csv), the game-state log of 2026-12-02, and the two wikis as mapped
in semantic/wiki_mapping/owl-father.json. Clash types: 200200 / 200201 you deflect him; 200210 / 200211 he deflects you
hard (3101); 200215 / 200216 he deflects you lightly (3100). Read from which options follow 3100 and 3101 in the log."""

TITLE = "义父(平田宅邸)"
SLUG = "owl_father"
REACHABILITY = "owl_father_ai_reachability.csv"
WINDOWS = "owl_father_attack_windows.csv"
BEHAVIORS = "owl_father_behaviors.csv"
OBSERVATIONS = ("observations/vanilla/owl_father/2026-12-02-log",)
AIS = {"506000": "c5060", "507000": "c5070"}
CHARACTERS = {"c5060": ("O", "义父 c5060"), "c5070": ("B", "鸟 c5070")}
PHASES = ("1", "2")

PARRY = "Parry:3041"
GUARDS = "Parry:guards"

# Options whose requests are told apart: each animation is its own option, except the guards and the step back.
SPLIT = {"Interrupt": lambda a: f"Interrupt:{a}",
         "Parry": lambda a: PARRY if a == 3041 else "Parry:20006" if a == 20006 else GUARDS}

BACKFLIP = "3005 → [判定 130 碰到你(你得到特效 3506000): 第 1 阶段 3006 ｜ 第 2 阶段 3007]"
CHAINS = {  # (ai, option) -> chain text, where the function text alone does not say it
    ("506000", "Act04"): BACKFLIP, ("506000", "Kengeki12"): BACKFLIP,
    ("506000", "Interrupt:3006"): BACKFLIP, ("506000", "Interrupt:3007"): BACKFLIP,
    ("506000", "Interrupt:3003"): "3003", ("506000", "Interrupt:3028"): "3028", ("506000", "Interrupt:3029"): "3029",
    ("506000", "Interrupt:3034"): "3034",
    ("506000", "Act40"): "3040 → [踩中: 4100]",
    ("506000", PARRY): "3041 → [识破成功: 4110]",
    ("506000", "Parry:20006"): "20006", ("506000", GUARDS): "3100 / 3101 / 3102 / 3103 / 5201",
    ("506000", "ShootReaction"): "3100 / 3101 / 3102 / 3103 / 5201",
    ("507000", "Act20"): "20000 → 3004",
    ("event", "c5060 3035"): "3035",
}
FOLLOW_UPS = {("c5060", 3040): 4100, ("c5060", 3041): 4110}   # played by the game when the catch connects

# Animations an event plays that can hurt Wolf, and those that cannot (listed with the not-moves).
EVENT_MOVES = {"c5060 3035": ("c5060", {3035})}

PHASE_OF = {  # options limited to one phase; the rest can happen in both
    ("506000", "Act20"): "2", ("506000", "Act37"): "2", ("506000", "Act39"): "2", ("506000", "Act42"): "2",
    ("event", "c5060 3035"): "2",
}

TRIGGERS = {
    ("506000", "Act01"): "主动选招:≤ 3 米(400)、3–7 米(300);3000 出过后 5 秒内权重降为 1",
    ("506000", "Act03"): "主动选招:≤ 3 米(200)、3–7 米(250);侧步 5202 给他加 5031,这时 6.5 米内必出;10 秒内出过 3020–3023 时权重降为 1",
    ("506000", "Act04"): "主动选招:≤ 7 米(100);4 秒内出过 3005、8 秒内出过 3006/3007 时权重降为 1",
    ("506000", "Kengeki12"): "他强弹开你之后(300 / 200);计数5 ≥ 27 的拼刀后(150)",
    ("506000", "Interrupt:3006"): "3005 的判定 130 碰到你之后立刻接,只在第 1 阶段",
    ("506000", "Interrupt:3007"): "3005 的判定 130 碰到你之后立刻接,只在第 2 阶段",
    ("506000", "Act06"): "主动选招:≥ 7 米(100);3003 的 15 秒冷却",
    ("506000", "Act07"): "计数5 ≥ 30(他连续出招多)且你在 3 米内(100);15 秒冷却",
    ("506000", "Act08"): "主动选招:≥ 7 米(200);10 秒冷却",
    ("506000", "Act09"): "主动选招:≥ 7 米(150);10 秒冷却",
    ("506000", "Act10"): "主动选招:≤ 7 米(100);15 秒冷却",
    ("506000", "Act11"): "主动选招:≥ 7 米(100);侧步后带 5031 且 ≥ 6.5 米时必出;10 秒冷却",
    ("506000", "Act12"): "主动选招:7–10 米(250)、≥ 10 米(300);10 秒冷却",
    ("506000", "Act15"): "主动选招:≥ 7 米(200);10 秒冷却",
    ("506000", "Act17"): "主动选招:≥ 7 米(300)、3–7 米(100);10 米内先 3010,10 米外先 3020 → 3021;16 秒冷却",
    ("506000", "Act20"): "只在第 2 阶段:计时器 1(30 秒)到了、3–12 米、他不带 5034 时必出;5 米内先出 3010",
    ("506000", "Act24"): "计数5 ≥ 30 且你在 3 米内(100,后面 5 米有空间才后跳)",
    ("506000", "Act25"): "后方 1 米内没有空间时(权重 1)",
    ("506000", "Act30"): "主动选招:3–7 米(300)、≤ 3 米(250);你在他身后且 7 米内时(100);5 秒冷却",
    ("506000", "Act37"): "从鸟的位置重新出现后(20001 给他 3506040)、你在 8 米内:必出",
    ("506000", "Act39"): "从鸟的位置重新出现后(20001 给他 3506040)、你在 8 米外:必出",
    ("506000", "Act40"): "你的架势被打崩时:必出",
    ("506000", "Act42"): "第 2 阶段开始时:必出,随后隐身放出鸟",
    ("506000", "Interrupt:3003"): "你使用道具(包括喝药)时,他没有正在起手,距离大于 5 米、不超过约 9.0 米(10.7 - 1 - 他的半径 0.7):等 0.1 秒出;20 秒内只触发一次",
    ("506000", "Interrupt:3028"): "大幅度下劈蓄力时(3027 的 0.77–1.60 秒、3026 的 0.83–1.47 秒、3091 的 0.77–1.53 秒)他带 205030,每 0.3 秒触发一次 5030;触发时你不在他正面 80° 内:改出 3028",
    ("506000", "Interrupt:3029"): "大幅度下劈蓄力时(3027 的 0.77–1.60 秒、3026 的 0.83–1.47 秒、3091 的 0.77–1.53 秒)他带 205030,每 0.3 秒触发一次 5030;触发时你在他正面 80° 内、5 米或更远:改出 3029;5 米内不改,继续下劈",
    ("506000", "Interrupt:3034"): "3033 的判定 310 打中你(你得到 3506004)后立刻接",
    ("506000", "Kengeki01"): "拼刀后(3 米内):你弹开他(100)、他强弹开你(100)、他弱弹开你(100–200)",
    ("506000", "Kengeki02"): "拼刀后(3 米内):你弹开他(100)、他强弹开你(100)、他弱弹开你(200)",
    ("506000", "Kengeki03"): "拼刀后(3 米内):你弹开他(150)、他弱弹开你(100);5 秒冷却",
    ("506000", "Kengeki04"): "他强弹开你之后、3 米内(100);5 秒冷却",
    ("506000", "Kengeki05"): "拼刀后(3 米内):你弹开他(200)、他强弹开你(100);计数5 ≥ 30 时他弱弹开你(500)",
    ("506000", "Kengeki06"): "拼刀后(3 米内):你弹开他(100);计数5 ≥ 30 时他弱弹开你(100)",
    ("506000", "Kengeki07"): "拼刀后(3 米内):你弹开他(100)、他弱弹开你(100)",
    ("506000", "Kengeki08"): "拼刀类型 200226(200):多半是你弹开从鸟位置出现的那一刀之后",
    ("506000", "Kengeki09"): "拼刀类型 200226(100):多半是你弹开从鸟位置出现的那一刀之后",
    ("506000", "Kengeki11"): "他强弹开你之后(100),3 米内",
    ("506000", "Kengeki13"): "拼刀后(3 米内):你弹开他(250);5 秒冷却",
    ("506000", "Kengeki24"): "计数5 ≥ 27 的拼刀后(100)",
    ("506000", PARRY): "你的攻击按住、变成突刺时(狼的攻击动画播到 0.4–0.6 秒后带 109970),你在他正面、他弹刀距离内,而且他没带 3506070",
    ("506000", "Parry:20006"): "他带 3506080(烟雾弹相关)时你攻击他",
    ("506000", GUARDS): "你攻击他时:弱弹 3100、强弹 3101、特殊弹刀 3102(他带 3506070)、3103(你在连续攻击);你带 109980 时后跳 5201",
    ("506000", "ShootReaction"): "被你的飞行物打中时",
    ("507000", "Act20"): "事件 11005936(义父带 5033 时)发指令 20",
    ("event", "c5060 3035"): "事件 11005931:鸟带 3507000(3003、3020 之后)离开,义父出现后立刻接",
}
BIRD = "鸟的飞行或待机,没有伤害判定"

# (ai, option) -> (wiki product move, why). Confirmed ones do not exist yet.
WIKI = {
    ("506000", "Act01"): ("five-slash-firecracker-combo、double-slash-perilous-sweep",
                          "30% 那支 3000 → 3001 → 3013 → 3017 = 三刀、肘击、爆竹接一刀;另一支 3001 之后 3024(危)。两支都在日志里走完过"),
    ("506000", "Act03"): ("perilous-sweep、double-slash-perilous-sweep(后半)", "3024 是危·下段(带 400200),之后接 3027 大幅度下劈"),
    ("506000", "Act04"): ("backflip、backflip-shuriken", "物理 1、躯干 15;第 2 阶段 3007 多一枚飞行物(判定 131)"),
    ("506000", "Act06"): ("shuriken-slash", "两次手里剑(判定 150)后 3003 斩击;还没录到"),
    ("506000", "Act07"): ("firecrackers", "3010 放 5 枚爆竹(判定 190–194)"),
    ("506000", "Act08"): ("running-slash(起手)", "3011 → 3016 两段;wiki 只写一记冲刺斩,弱"),
    ("506000", "Act10"): ("firecrackers → double-shuriken-flip", "wiki 说爆竹可以接手里剑"),
    ("506000", "Act11"): ("shuriken-throw、shuriken-slash", "3025 是一枚手里剑,60% 接 3003 斩击"),
    ("506000", "Act12"): ("double-shuriken-flip", "3018 有手里剑(150)和空翻下砸(200)"),
    ("506000", "Act15"): ("running-slash(起手)、double-slash-perilous-sweep(后半)", "3011 → 3016 → 3004(危·下段)→ 3027"),
    ("506000", "Act17"): ("firecrackers → shadowfall", "3033 是危·突刺(987);wiki 说爆竹可以接落杀"),
    ("506000", "Act20"): ("fire-owl-shadowfall", "3042/3043 放出鸟,鸟的 3004(危)后义父接 3033"),
    ("506000", "Act37"): ("owl-teleport", "从鸟的位置出现后下砍"),
    ("506000", "Act39"): ("owl-teleport", "从鸟的位置出现后下砍,远距离版本"),
    ("event", "c5060 3035"): ("owl-teleport", "从鸟的位置出现后下砍,鸟先俯冲时接它"),
    ("506000", "Act40"): ("stomp-deathblow", "你的架势被打崩时踩踏,再刺胸口;没有危字"),
    ("506000", PARRY): ("mikiri-counter", "Fandom:踩住武器、砍后背、刺胸口;4110 正好有两段伤害(811、812)"),
    ("506000", "Interrupt:3034"): ("shadowfall(后续)", "wiki:命中后跳起,落下两记大斩;3034 有 330、331 两段"),
    ("506000", "Interrupt:3028"): ("large-overhead-slash(横斩)", "wiki:闪避太早会改成快速横斩;两次都在 3027 之后"),
    ("506000", "Interrupt:3029"): ("large-overhead-slash(横斩)", "同上,远距离版本;还没录到"),
    ("506000", "Kengeki11"): ("large-overhead-slash", "判定 210,和 3027 同一个(物理 208、躯干 36)"),
    ("506000", "Kengeki09"): ("owl-teleport → large-overhead-slash", "Fandom:瞬移斩被弹开后接 Nimble Strike;判定 210"),
    ("506000", "Kengeki08"): ("owl-teleport → perilous-sweep", "Fandom:瞬移斩被弹开后接危·下段;3090 带 400200"),
    ("506000", "Kengeki13"): ("perilous-sweep", "3024 是危·下段(带 400200)"),
    ("506000", "Kengeki03"): ("firecrackers", "3064 放 5 枚爆竹(判定 190–194),和 3010 同一组"),
    ("506000", "Kengeki04"): ("five-slash-firecracker-combo(后半)", "3068 的判定和 3013 相同,之后接 3017 爆竹斩"),
}
NOTES = {
    ("506000", "Act03"): "3023、3021 是突进步,不伤人;3024 带 400200(跳踩伤害 ×8)",
    ("506000", "Act20"): "3042、3043 带 5033,约 1.4 秒后鸟的 3004(危,判定 130,物理 128)出现;日志里 7 次,没有一次打中你",
    ("506000", PARRY): "日志里 5 次全都打中:先掉 163 血,再受第二段,5 次你都死了。你确认这 5 次是长按攻击出的突刺(2026-12-02)。日志里你按住的攻击(不算强弹后的 HardDeflectAtk)有 15 次播到会被识破的时间:他站着或走动时 4 次,4 次都识破;他出招收招时 10 次,一次都没识破;他刚起手 3000 才 0.22 秒时 1 次,识破了",
    ("506000", "Act40"): "日志里只出过 1 次,没踩中,4100 还没见到",
    ("506000", "Act01"): "两处随机是同一个数:30% 走 3001 → 3013 → 3017,50% 走 3001 → 3023,20% 走 3001 → 3024;每一段都要你还在距离内。日志里 3000 → 3001 之后:3013 4 次、3023 16 次、3024 6 次、2 次没接下去;这 16 次 3023 之后没有一次接 3024",
    ("507000", "Act20"): "鸟唯一会用、能伤到狼的动画;和义父的 3042 / 3043 是同一招",
}

# ---------------------------------------------------------------- action -> move (boss_actions.py)
# The owner's rule (2026-12-02): a hit counts for the move of the action that hit, by the response it needs; the AI chains
# are only evidence. Decided the same day: 3000 and 3001 are one move whose name lists what may follow, and a hit by the
# firecracker slash or the sweep that follows counts for that move, not for this one; the sweep 3024 is one move in every
# chain. Everything else is a proposal. Names are the site's current ones, unless the owner gave another.
RULES = [
    "被哪个动作打中，就算哪一招；AI 连段只作证据。",
    "3000、3001 合成一招“连斩（后续可能接鞭炮斩 / 危·下段 / 变招）”。被这两刀砍到算连斩；被后面的鞭炮斩或危·下段打到，算对应的招式，不算连斩。",
    "危·下段横扫 3024 在几条连段里都有，合成一招（弦一郎的“下段危不跨招式合并”不用在义父上）。",
    "鞭炮斩 = 3013、3068（扔爆竹前的肘击和斩击）加 3017（扔爆竹再砍）；AI 里 3013 和 3068 的下一步都只有 3017。",
    "大幅度下劈蓄力时他改出的横斩 3028、3029 单独是一招“下劈变招横斩”。",
    "手里剑之后或你用道具时出的 3003 是“突进重斩（手里剑后 / 用道具时）”，只算这一斩。",
    "拼刀后的 3060、3061、3065、3066 是一招“拼刀反斩”，不并进连斩；3063 和 3016（冲刺斩之后的两段）是“二连斩”，以后做巨型忍者枭时沿用同一个名字。",
]
MOVES = {  # slug -> (Chinese name, English name, response, where the response comes from)
    "slash-combo": ("连斩（后续可能接鞭炮斩 / 危·下段 / 变招）", "Slash Combo (May Lead into Firecracker Slash / Perilous Sweep / Cut Short)",
                    "弹刀或防御", "建议"),
    "five-slash-firecracker-combo": ("鞭炮斩", "Firecracker Slash", "弹开或防御，扔出爆竹时向右闪避", "wiki"),
    "perilous-sweep": ("危·下段横扫", "Perilous Sweep", "跳", "wiki；TAE 带 400200（跳踩躯干伤害 ×8）"),
    "large-overhead-slash": ("大幅度下劈", "Large Overhead Slash", "最后一刻闪避，或者后退到范围外", "wiki"),
    "overhead-cut-short": ("下劈变招横斩", "Horizontal Slash (Overhead Slash Cut Short)", "弹刀", "日志里两次都弹开了"),
    "firecrackers": ("爆竹", "Firecrackers", "向后闪避", "wiki"),
    "shuriken-throw": ("投掷手里剑", "Shuriken Throw", "防御、弹刀或侧闪", "wiki"),
    "shuriken-slash": ("突进重斩（手里剑后 / 用道具时）", "Lunging Heavy Slash (After Shuriken / On Item Use)", "防御或弹刀", "wiki"),
    "double-shuriken-flip": ("双手里剑 + 后翻", "Double Shuriken + Flip", "弹开手里剑，侧闪躲开空翻斩", "wiki"),
    "shadowfall": ("秘传·巨型忍者落杀", "Shadowfall", "识破", "wiki"),
    "fire-owl": ("火枭", "Fire Owl", "跳过火枭", "wiki"),
    "backflip": ("后空翻", "Backflip", "弹刀", "wiki"),
    "backflip-shuriken": ("后空翻 + 手里剑", "Backflip + Shuriken", "防御或弹刀", "wiki"),
    "owl-teleport": ("枭之瞬移", "Owl Teleport", "弹刀，或者跑开", "wiki"),
    "running-slash": ("冲刺斩", "Running Slash", "防御、弹刀或向左闪避", "wiki"),
    "counter-slash": ("拼刀反斩", "Counter Slash", "弹刀或防御", "建议"),
    "double-slash": ("二连斩", "Double Slash", "弹刀或防御", "建议"),
    "stomp-deathblow": ("踩踏（忍杀）", "Stomp (Deathblow)", "向后闪避或受身翻滚", "wiki"),
    "mikiri-counter": ("识破反击", "Mikiri Counter", "突刺留到他收招时再用", "你定，2026-12-02；日志里他收招时 10 次都没识破"),
    "": ("不算招（建议）", "", "", ""),
}
OWNER_RULED = {("c5060", a) for a in (3000, 3001, 3017, 3024, 3016, 3060, 3061, 3063, 3065, 3066, 3041, 4110, 3013, 3068, 3028, 3029, 3003)}     # the move was decided on 2026-12-02
ACTIONS = [  # (character, animations, slug, why, what to ask the owner)
    ("c5060", (3000, 3001), "slash-combo", "你定的：两刀合成一招", ""),
    ("c5060", (3013,), "five-slash-firecracker-combo", "你定的：算鞭炮斩。3013 有两段（肘击判定 140、斩击 141），接在 3001 后面。AI 里只有 Act01、Act08 请求它，下一步都固定是 3017，没有别的分支；成功距离 6 米减他的半径 0.7，你退出去才不接。日志里 5 次全接，间隔约 1.0 秒",
     ""),
    ("c5060", (3017,), "five-slash-firecracker-combo", "扔 5 枚爆竹再砍一刀；你说的鞭炮斩", ""),
    ("c5060", (3068,), "five-slash-firecracker-combo", "你定的：算鞭炮斩。和 3013 是同一套动作的另一份动画：判定、伤害相同，两段各早约 0.07 秒；接在 3000 后面或拼刀后。AI 里只有 Act09、Kengeki04 请求它，下一步都固定是 3017；日志里 11 次全接，其中 2 次打中了你也照样接",
     ""),
    ("c5060", (3024,), "perilous-sweep", "你定的：几条连段里的 3024 合成一招", ""),
    ("c5060", (3004,), "perilous-sweep", "和 3024 同一个判定 120、同样带 400200", "和 3024 是同一种横扫吗？"),
    ("c5060", (3090,), "perilous-sweep", "危字，带 400200；拼刀类型 200226 之后出（Fandom：瞬移斩被弹开后接横扫）；没录到",
     "动作是下段横扫吗？"),
    ("c5060", (3026, 3027, 3091), "large-overhead-slash", "同一个判定 210（物理 208、躯干 36）", "三个动作都是蓄力下劈吗？"),
    ("c5060", (3028, 3029), "overhead-cut-short", "你定的：单独一招，两个动作都是横斩。AI：大幅度下劈蓄力时每 0.3 秒看一次你的位置（特效 205030 → 5030）：离开他正面 80° 改出 3028，正面 5 米外改出 3029。和 wiki 的“闪避太早会改成快速横斩”一致。日志里下劈 22 次，2 次改出 3028（都在 3027 开始后约 1.4 秒），你两次都完美弹开；3029 没出过",
     ""),
    ("c5060", (3010, 3064), "firecrackers", "同一组爆竹（判定 190–194）", "两个都是扔爆竹吗？"),
    ("c5060", (3009, 3014, 3025), "shuriken-throw", "同一种飞行物（判定 150）；照弦一郎的做法，连段里的手里剑单独算", ""),
    ("c5060", (3003,), "shuriken-slash", "你定的名字：只算这一斩，前面的手里剑算投掷手里剑。三种出法：Act06 3009 → 3014 → 3003；Act11 3021 → 3025 → 60% 3003（另 40% 3018）；你在 5–9 米用道具时直接出（前面没有手里剑）。三种都没有固定后续。日志里 3 次：喝药 2 次（你在 8.9、7.8 米，都是喝药 0.12 秒后出），3025 之后 1 次；另外 9 次用道具都不在 5–9 米内，他都没出 3003", ""),
    ("c5060", (3018,), "double-shuriken-flip", "一个动画里既有手里剑（判定 150）又有空翻下砸（判定 200）", "被这里的手里剑打中，也算这一招吗？"),
    ("c5060", (3033,), "shadowfall", "危·突刺（判定 310），单独出、爆竹后、火枭后都是同一个动作", "是突刺、要识破吗？"),
    ("c5060", (3034,), "shadowfall", "3033 打中你之后必接的两记大斩，像投技的后续一样算进落杀；没录到", ""),
    ("c5070", (3004,), "fire-owl", "鸟唯一会用、能伤到你的动画；在义父 3042 / 3043 之后约 1.4 秒。网站现在的“火枭 + 落杀”按动作拆成火枭和落杀两招",
     "是着火的枭冲过来吗？"),
    ("c5060", (3005,), "backflip", "物理 1、躯干 15，和 wiki 的“不掉血、掉大量躯干”一致；两个阶段都有", ""),
    ("c5060", (3007,), "backflip-shuriken", "第 2 阶段 3005 碰到你之后接，放一枚飞行物（判定 131）", "单独算一招，还是并进“投掷手里剑”（照弦一郎的普通箭）？"),
    ("c5060", (3035, 3036, 3038), "owl-teleport", "从鸟的位置重新出现（20001）后立刻出的一斩，只在第 2 阶段", "三种都算同一招吗？"),
    ("c5060", (3011,), "running-slash", "7 米外冲过来的第一刀", "是冲刺斩吗？"),
    ("c5060", (3016,), "double-slash", "你定的：3011 冲刺斩之后的两段斩，判定和 3063 相同（171、172），也算二连斩", ""),
    ("c5060", (3015,), "running-slash", "7 米外的另一种起手，日志里 4 次全都接 3000", "这个动作是什么？算冲刺斩吗？"),
    ("c5060", (3060, 3061, 3065, 3066), "counter-slash", "你定的名字：只在拼刀后出的单刀（Kengeki06、01、07、02），不在任何主动连段里", ""),
    ("c5060", (3063,), "double-slash", "你定的名字：两段；平田义父只在拼刀后出（Kengeki05），天守阁的巨型忍者枭也会主动出（506001 的 Act01、Act09），两边统一叫二连斩", ""),
    ("c5060", (3040, 4100), "stomp-deathblow", "你的架势被打崩时出；4100 是踩中后游戏接着播的，没录到", ""),
    ("c5060", (3041, 4110), "mikiri-counter", "你确认(2026-12-02)：你长按攻击出突刺，被他识破；他前摇、后摇时不会识破，当着他的面放基本一定会。日志里你按住的攻击(不算强弹后的 HardDeflectAtk)有 15 次播到会被识破的时间:他站着或走动时 4 次,4 次都识破;他出招收招时 10 次,一次都没识破;他刚起手 3000 才 0.22 秒时 1 次,识破了。5 次全都接 4110", ""),
    ("c5060", (20006,), "", "飞行物 720 没有伤害数值；他带 3506080 时你攻击他才出，没录到", "是烟雾弹之类、不会伤人的动作吗？"),
]
