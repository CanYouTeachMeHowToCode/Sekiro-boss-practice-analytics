"""The site's Owl (Father) moveset, as proposed to the project owner (plan step 5). boss_moveset.py turns it into the review
sheet and, once every row is approved, into the seed.

Names come from catalog_data/owl_father.py (MOVES) and phases from the approved action table. Rules of the owner
(2026-12-02): keep the slugs that stay; a move keeps the wiki's text unless it contradicts the new definition; the responses
the owner gave are the counters; responses marked 建议 are not written; new moves get no description, except where the old
wiki text of a move that was split belongs to them.

TEXTS: slug -> {field: (English, Chinese, why)}. A field that is not listed keeps the site's text; None removes it."""

FEXTRALIFE = None                                                          # the boss's source; nothing to set per move
FANDOM = ("Fandom Sekiro Wiki", "https://sekiro-shadows-die-twice.fandom.com/wiki/Owl_(Father)")

TYPES = {"slash-combo": "combo", "double-slash": "combo", "overhead-cut-short": "counter", "counter-slash": "counter",
         "shadowrush": "thrust", "fire-owl": "ranged", "shadowfall": "combo"}

TEXTS = {
    "shadowrush": {
        "description": ("Unblockable thrust.", "无法防御的突刺。", "从网站的“秘传·巨型忍者落杀”拆过来的 wiki 原文"),
        "telegraph": ("Charges up before the unblockable thrust.", "无法防御的突刺前会蓄力。", "从网站的“秘传·巨型忍者落杀”拆过来的 wiki 原文"),
        "counter": ("Mikiri Counter it as soon as he lunges. If you do not, Shadowfall follows.",
                    "看到出手直接识破；识破未成功的话会触发后续的巨型忍者落杀。", "你定的应对(2026-12-02);日志里 17 次你识破 16 次"),
    },
    "shadowfall": {
        "description": ("If Shadowrush hits you or you deflect it, he jumps off and comes down with two huge slashes.",
                        "巨型忍者突刺打中你或被你弹开后，他会跳起再落下，接两记巨大的斩击。",
                        "wiki 原文的后半句;加上“被你弹开”(你说的,2026-12-02)"),
        "telegraph": (None, None, "这句说的是突刺,移到突刺那一招"),
        "counter": ("It does not come if you Mikiri Counter the thrust before it. If it does, both slashes can be deflected, "
                    "even after the thrust hit you.", "识破前面的突刺它就不会出；出了的话两刀都可以弹，被突刺打中后也能弹。", "你定的应对(2026-12-02)"),
    },
    "fire-owl": {
        "description": ("Summons his owl and throws an unblockable fire owl projectile.", "召唤出枭并扔出一只无法防御的火枭。",
                        "从网站的“火枭 + 落杀”拆过来的 wiki 原文"),
        "counter": ("Jump over the fire owl.", "跳过火枭。", "从网站的“火枭 + 落杀”拆过来的 wiki 原文"),
    },
    "shuriken-slash": {
        "description": ("A heavy slash that follows a thrown shuriken, or comes out on its own when you use an item 5 to 9 m away.",
                        "重斩。接在手里剑之后，或者你在 5–9 米外使用道具时单独出。",
                        "现在只算这一斩,手里剑算投掷手里剑;用道具的距离来自 AI,日志里 11 次用道具全部符合"),
        "counter": ("Block or deflect. A well-timed dodge to the right is also possible.",
                    "防御或弹刀。时机准确的话，也可以向右闪避。", "wiki 原文去掉“两下都”,因为只剩这一斩"),
    },
    "double-shuriken-flip": {
        "counter": ("Deflect the shuriken, then step forward and attack while he recovers. Deflecting the chasing slice is not "
                    "recommended: even a perfect deflect staggers Wolf.",
                    "先弹手里剑，再向前垫步，趁他收招打；不推荐弹派生追斩，即使是完美弹反也会对狼造成硬直。", "你定的应对(2026-12-02)"),
    },
    "firecrackers": {
        "description": ("Throws blinding firecrackers followed by an explosion; can chain into Shuriken + Chasing Slice, Shadowrush "
                        "or, in phase 2, Fire Owl.",
                        "扔出致盲的爆竹并引发爆炸；之后可能接手里剑 + 派生追斩、绝技·巨型忍者突刺，第二阶段还可能接火枭。",
                        "后续换成新的招式名;按 AI:3010 之后接 3018、3033 或第 2 阶段的 3042 / 3043"),
    },
    "backflip-shuriken": {
        "description": ("Same as the Phase 1 kick-off backflip, followed by five shuriken thrown in a fan.",
                        "和第一阶段的踩踏后跳相同，之后再扔出 5 枚扇形手里剑。",
                        "wiki 写“一枚”;参数里一次 5 枚、-30° 到 +30°,和 Fandom 一致"),
        "counter": ("Deflect the kick-off backflip, step forward to dodge the shuriken, then you can chase him and attack.",
                    "建议弹踩踏后跳，向前垫步躲手里剑，可以上去追砍。", "你定的应对(2026-12-02)"),
    },
    "owl-teleport": {
        "description": ("Disappears, reappears where his owl is, and comes down with a slash.",
                        "先消失，再从枭所在的位置出现，落下时挥刀斩击。", "Fandom 的写法;事件把他挪到鸟的位置,不是玩家上方"),
        "counter": ("Step or run away when he appears. If you deflect it, he follows at once with a Perilous Sweep or a Large "
                    "Overhead Slash, so do not rush to counterattack.",
                    "他出现时垫步或跑开；弹开后他会马上接危·下段或大幅度下劈，别急着反击。", "你定的应对(2026-12-02)"),
    },
    "stomp-deathblow": {
        "counter": ("Dodge backwards or safety roll to avoid it. Dodge quickly or roll to the side to avoid the stomp.",
                    "向后闪避或受身翻滚躲开。迅速闪避、侧翻躲开踩踏。", "wiki 原文,后面加上你定的那句(2026-12-02)"),
    },
    "mikiri-counter": {
        "counter": ("Save your thrusts for his recovery.", "突刺留到他收招时再用。", "你定的应对(2026-12-02);日志里他收招时 10 次都没识破"),
    },
    "overhead-cut-short": {
        "counter": ("Deflect it.", "弹刀。", "日志里 2 次都弹开了;这条你没有单独说过,请确认"),
    },
}
SOURCES = {"owl-teleport": FANDOM, "backflip-shuriken": FANDOM}            # the text comes from this page, not the boss's

DROPPED = {  # slug -> (the site's name, what happens to its manual attempts)
    "fire-owl-shadowfall": "拆成火枭、突刺、落杀。旧的手动记录改成“不确定”(你定,2026-12-02)",
    "double-slash-perilous-sweep": "拆成连斩和危·下段横扫。旧的手动记录改成“不确定”(你定,2026-12-02)",
}
RENAMED = {"shadowrush": "shadowfall"}                                     # the old shadowfall row becomes this move
