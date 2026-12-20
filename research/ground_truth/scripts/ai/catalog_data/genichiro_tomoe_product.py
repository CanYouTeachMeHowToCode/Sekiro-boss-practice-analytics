"""The site's Way of Tomoe Genichiro (the first part of the Sword Saint fight), a boss of its own since plan step 5 of
Sword Saint Isshin (owner, 2026-12-07). boss_moveset.py turns it into the review sheet and the seed.

Names come from catalog_data/genichiro_tomoe.py (MOVES), phases from the approved action table. Five moves were the site's
Isshin phase 1: their rows and manual attempts move here (RENAMED, OLD_BOSS). The texts of the moves castle phase 3 shares
come from the castle's rows (COPY): the owner reviewed them in V3.1 against the same c7110 animations, and they take
precedence over the older Fandom texts of the Isshin page (owner, 2026-12-07). TEXTS changes only what differs in this
fight (AI 711000 with SpEffect 3711500).

TEXTS: slug -> {field: (English, Chinese, why)}. A field that is not listed keeps the text it starts from; None removes it."""

BOSS_ENTRY = {  # owner, 2026-12-07: own boss, the name of Fandom and of the site's old phase, the place of the Isshin fight
    "id": "genichiro-way-of-tomoe",
    "name": "Genichiro, Way of Tomoe",
    "name_zh": "巴流 苇名弦一郎",
    "game": "sekiro",
    "location": "Ashina Reservoir - Secret Passage",
    "location_zh": "苇名城 贮水城区 - 秘密通道",
    "source_name": "Fandom Sekiro Wiki",
    "source_url": "https://sekiro-shadows-die-twice.fandom.com/wiki/Isshin,_the_Sword_Saint",
}
INSERT_BEFORE = "isshin-sword-saint"
PHASES = {1: ("Phase 1", "第一阶段")}
OLD_BOSS = "isshin-sword-saint"                     # where the old rows are
OLD_PHASE = {1: 1}

CASTLE = "genichiro-ashina"
COPY = {  # slug -> (boss, slug) whose texts and type it starts from
    **{s: (CASTLE, s) for s in ("slash-combo", "advance", "horizontal-slash", "chasing-slice", "perilous-sweep", "arrow-shot",
                                "closing-tide", "receding-tide", "perilous-thrust", "counter-slash", "two-hit-combo")},
    "floating-passage": (CASTLE, "floating-passage-phase-3"),
    "perilous-attack-follow-up": (CASTLE, "perilous-attack-follow-up-phase-3"),
    "perilous-grab": (CASTLE, "perilous-grab-phase-3"),
}

RULES_DATE = "2026-12-07, 沿用义父的规则"
TYPES = {}

TEXTS = {
    "floating-passage": {
        "description": ("A deadly seven-hit combo ending in a guard-breaking strike. If you perfectly deflect the last hit, he "
                        "follows with a delayed Perilous Thrust; otherwise the first variant ends with a Mortal Blade swing. "
                        "In the first variant, if you are away from him when he finishes the fourth hit, he switches: a "
                        "Mortal Blade swing at about 3–8 m, a Sword Dive Thrust at about 8–11 m, two arrows beyond 11 m.",
                        "致命的七连击，最后一击能破防。完美弹开最后一下，他会再接一记延迟的危·突刺；没有完美弹开的话，第一套最后接"
                        "不死斩。第一套打完第 4 刀时如果你离得远：约 3–8 米改出不死斩，8–11 米改出跳起突刺，11 米以外改射两箭。",
                        "你定的(2026-12-07):天守阁第 3 阶段的文字,按巴流的 AI 改两处:第一套(3040 → 3041)最后接 3086 不死斩,"
                        "不是 3067;第 4 刀时的特效 5029 在 3–8 米先出 3085 不死斩"),
    },
    "deaths-thrust": {
        "description": ("Lunges forward, thrusting over a long distance. If it hits you, he follows up with a Perilous Grab.",
                        "向前扑刺，突刺距离很长。打中你的话，他会接危·投技。",
                        "你定的(2026-12-07):用网站巴流这一行的文字,“可能接”改成“打中你的话会接”(AI 只在它打中时出 3009);"
                        "不用天守阁的“第三阶段几乎总以这招开场”,巴流开场是不死斩"),
    },
    "closing-tide": {
        "description": ("Slides and shoots one or two arrows, then rolls forward and slashes once.",
                        "滑步射出一到两支箭，然后向前翻滚斩击一次。",
                        "你定的(2026-12-07):删掉天守阁才有的“第一阶段他的第一招几乎总是这招”"),
    },
    "perilous-sweep": {
        "description": ("Sweeps the floor.", "贴地横扫。",
                        "你定的(2026-12-07):删掉“一二阶段之后会接一箭,三阶段不接”;巴流和天守阁第 3 阶段一样不接射击"),
    },
    "two-hit-combo": {
        "description": ("Spins his body, slashing, then kicks right after, and follows with a Mortal Blade swing.",
                        "转身斩击，紧接着踢一脚，之后接不死斩。",
                        "你定的(2026-12-07):巴流的 Act41 是 3003 → 3045 → 3085"),
    },
}
SOURCES = {}

RENAMED = {  # new slug -> the old Isshin row it takes over, with its attempts (owner, 2026-12-07)
    "mortal-blade": "tomoe-mortal-blade-slash",
    "deaths-thrust": "tomoe-deaths-thrust",
    "floating-passage": "tomoe-floating-passage",
    "perilous-attack-follow-up": "tomoe-perilous-attack-follow-up",
    "perilous-grab": "tomoe-perilous-grab",
}
KEEP_TEXTS = True
WHY_RENAMED = {s: "网站一心第 1 阶段的这一招(你定,2026-12-07)" for s in RENAMED}

DROPPED = {}
MOVED_OUT = {}
