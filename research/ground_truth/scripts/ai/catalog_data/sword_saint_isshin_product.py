"""The site's Sword Saint Isshin moveset, as proposed to the project owner (plan step 5). boss_moveset.py turns it into the
review sheet and, once every row is approved, into the seed.

Names come from catalog_data/sword_saint_isshin.py (MOVES) and phases from the approved action table. The owner's rules
(2026-12-07), the same as for Owl (Father): a move that stays keeps its row and its attempts; a move that only changed its
name takes over the old row with its texts; new moves get no text; a text changes only where it contradicts the move.

The site's Isshin had the Way of Tomoe Genichiro as phase 1 and Isshin as phases 2-4. Isshin is now phases 1-3 and the
Tomoe moves leave for their own boss (catalog_data/genichiro_tomoe_product.py); the migration moves the attempts.

TEXTS: slug -> {field: (English, Chinese, why)}. A field that is not listed keeps the old row's text; None removes it."""

PHASES = {1: ("Phase 1", "第一阶段"), 2: ("Phase 2", "第二阶段"), 3: ("Phase 3", "第三阶段")}
OLD_PHASE = {1: 2, 2: 3, 3: 4}                      # the site's old phase each new one was (for the order of the moves)
SEED_AFTER = "genichiro-way-of-tomoe"               # its seed must be written first: it takes the Tomoe rows' texts

RULES_DATE = "2026-12-07, 沿用义父的规则"
TYPES = {
    "perilous-thrust": "thrust", "slash-into-thrust": "combo", "double-slash": "combo", "iai-perilous-sweep": "sweep",
    "dashing-slash": "combo", "ichimonji-follow-up": "overhead", "ichimonji-double-phases-2-3": "overhead",
    "leaping-slam-follow-up": "combo", "spear-smash": "overhead", "spear-retrieval-spin": "combo",
    "side-on-slash": "combo", "turning-slash": "combo", "left-side-slash": "combo", "clash-perilous-thrust": "thrust",
    "dashing-strike": "combo", "dashing-strike-cross": "combo", "counter-slash": "counter",
    "light-deflect-slash": "counter", "light-deflect-vertical-slash": "counter", "counter-slash-sword": "counter", "hard-deflect-slash": "counter", "rear-turning-slash": "combo",
    "cross-cut-short-perilous-sweep": "sweep", "slash-combo-phases-2-3": "combo", "powerful-shot": "ranged",
    "perilous-thrust-phases-2-3": "thrust", "perilous-sweep-phases-2-3": "sweep", "close-leaping-stab": "thrust",
    "counter-slash-sword-spear": "counter", "counter-slash-spear": "counter", "thrust-spear-pull": "combo",
    "floating-passage-spear": "combo", "mangetsu-phases-2-3": "ranged", "pursuing-slash": "combo",
}

TEXTS = {
    "cross-cut-short-perilous-sweep": {
        "description": ("If the player is close when he readies Ashina Cross, he cancels it into a quick sword smack followed "
                        "by a perilous sweep.",
                        "如果他准备苇名十字斩时玩家离得很近，他会中断改为快速一击，接一记危·下段横扫。",
                        "删掉第二句“玩家连续弹开他的攻击后也会这样做”(你定,2026-12-07):AI 只在他准备十字斩 3072、你在约 3 米内时"
                        "出 3077,拼刀后的选项里没有它;日志里 11 次都紧跟 3072"),
    },
    "lightning-cleave": {
        "counter": ("Lightning damage cannot be deflected: jump and reverse it, or dodge and get away.",
                    "雷电伤害不能弹刀：跳起雷反，或者闪避、躲开。",
                    "原文“可以弹刀，但时机很难把握”(Can be deflected, though the timing is difficult.)来自 Fextralife,"
                    "V1.2.0 起沿用;雷电伤害不能弹,只有雷反和闪避/躲开两种解法(你定,2026-12-26)"),
    },
}
SOURCES = {}

RENAMED = {  # new slug -> the old row it takes over, with its texts and attempts (owner, 2026-12-07)
    "cross-cut-short-perilous-sweep": "ashina-cross-cancel",
    "mangetsu": "charged-horizontal-force-wave",
    "slash-combo": "three-to-four-hit-combo",
    "perilous-thrust": "thrust",
    "dragon-flash-two-shockwaves": "charged-double-projected-force",
    "lightning-sweep": "lightning-spear-sweep",
    "lightning-cleave": "lightning-overhead",
}
KEEP_TEXTS = True                                   # a renamed row keeps its texts (Owl's did not)
WHY_RENAMED = {
    "cross-cut-short-perilous-sweep": "原文“靠近时取消十字斩,先快速一击再接危·下段”;3077 在 0.37 秒一击、0.50 秒出危、1.27 秒下段",
    "mangetsu": "你定的(2026-12-07):蓄力横向剑气就是满月斩",
    "slash-combo": "Fandom 的 Three-hit combo;连斩是 3000 → 3001 → 3002 三刀",
    "perilous-thrust": "Fandom 对到 Perilous Thrust (phase 1);原文“预告明显,识破”",
    "dragon-flash-two-shockwaves": "原文“挥两刀,每刀放出一道剑气”;3090 在 1.47 秒、2.27 秒各一刀,各放一对飞行物;Fandom 的 Dragon Flash (phase 3: two shockwaves)",
    "lightning-sweep": "原文“长矛裹着雷大横扫”;3055 是后撤横扫在第 3 阶段带雷的版本",
    "lightning-cleave": "原文“带雷的大幅度下劈”;3056 是跳跃砸击带雷的版本,wiki 名 Lightning Cleave",
}

DROPPED = {  # slug -> what happens to its manual attempts (owner, 2026-12-07)
    "long-range-wind-attack": "和秘传·龙闪是同一招(你定,2026-12-07)。旧的手动记录归龙闪",
    "close-range-full-screen-sweep": "和满月斩是同一招(你定,2026-12-07)。旧的手动记录归满月斩",
    "lightning-slash": "一心的雷只有雷电横扫和雷电下劈两招(你定,2026-12-07)。分不出是哪一招,旧的手动记录改成“不确定”",
    "distance-slash-phase-3": "新动作表里没有对得上的招(你定删掉,2026-12-07)。旧的手动记录改成“不确定”",
}
MOVED_OUT = {  # slug -> where it goes: the Way of Tomoe Genichiro is its own boss now (owner, 2026-12-07)
    "tomoe-mortal-blade-slash": "搬到巴流 苇名弦一郎,成为“不死斩”;手动记录跟着走",
    "tomoe-deaths-thrust": "搬到巴流 苇名弦一郎,成为“跃起后危·突刺”;手动记录跟着走",
    "tomoe-floating-passage": "搬到巴流 苇名弦一郎,成为“绝技·飞渡浮舟”;手动记录跟着走",
    "tomoe-perilous-attack-follow-up": "搬到巴流 苇名弦一郎,成为“跳劈后续(突刺危/下段危/上挑)”;手动记录跟着走",
    "tomoe-perilous-grab": "搬到巴流 苇名弦一郎,成为“危·投技”;手动记录跟着走",
}
