"""What the game-state analysis needs to know about each boss (step 0 of research/ground_truth/plan_owl_father.md):
who the boss is in a log, where an attempt starts, its phases, when the fight is won, which tables name its moves, and
the few rules of its own. Everything else in gamelog is the same for every boss: Wolf's events, the merge rules, the
chain check.

A boss is found in a log by entity ID (research/ground_truth/characters/<boss>.json, owner-confirmed), never by its HP,
which changes with the save. The site takes the fights of every boss in BOSSES: castle Genichiro; Owl (Father) since he
passed his measurement (plan step 7, owner 2026-12-03); Sword Saint Isshin and the Way of Tomoe Genichiro of the same fight
(his own boss since 2026-12-07) since theirs (plan_sword_saint_isshin.md step 7, owner 2026-12-09).
"""
from dataclasses import dataclass, field


@dataclass(frozen=True, eq=False)           # a boss is itself only: the table caches are keyed by it
class Boss:
    slug: str                                   # the product boss (backend/seed/bosses.json)
    characters: dict                            # entity ID -> character (model) of the fight
    attempt: str                                # a new instance of this character is a new attempt
    # (character, first phase, last phase), in fight order: the character's phase goes up by one each time its HP
    # refills after a deathblow, up to the last; once a later character is seen it is the one the analysis follows
    phases: tuple
    winner: str                                 # the fight is won when this character's HP reaches 0 in its last phase
    windows: str                                # tables/: attack, throw, projectile and 危 windows
    moveset: str                                # tables/: the product moves and their catalog entries ("" with `actions`)
    catalog: str                                # tables/: the approved AI chains
    classes: tuple                              # tables/: the class of every TAE entry
    # tables/: the owner-approved action -> move table of a boss classified by the action that hits: an animation's move is
    # looked up here, and its chain only tells which animations are one play
    actions: str = ""
    # other characters that fight at the same time (Owl's bird), each as a Boss with its own phases; `characters` has them too
    companions: tuple = ()
    v2_actions: str = ""                        # tables/: the version-2 action -> move table, if the boss has one
    v2_apart: dict = field(default_factory=dict)        # version-2 move name -> slug, for the actions counted apart
    by_previous: dict = field(default_factory=dict)     # animation -> {previous animation: slug} (attribution.py)
    # animation -> {chain entry: slug}: the move when the chain check leaves the animation in that entry only (attribution.py)
    by_entry: dict = field(default_factory=dict)
    # Interrupt options: (character, animation) -> (previous animations, reactions in between, a trigger not on screen)
    interrupts: dict = field(default_factory=dict)
    parry: frozenset = frozenset()              # the boss's own deflect animations (a clash before a Kengeki option)
    reactions: frozenset = frozenset()          # reactions whose attack before and after the chain check reports
    chain_phases: dict = field(default_factory=dict)    # a condition in the chains -> the phases where it holds
    # a phase that starts before the boss changes AI: phase -> (the earlier phase, the animations its AI can still play),
    # looked up in the earlier phase's chains until the boss's first animation from another set (an ID of 100,000,000 + n)
    carryover: dict = field(default_factory=dict)
    old_hpmax: dict = field(default_factory=dict)       # the feasibility test's older log: maximum HP -> character
    # moves that stay a failure of their own right after a posture break, instead of joining it (attribution.merge)
    own_after_break: frozenset = frozenset()
    reversal: str = ""                          # the character struck by Wolf's reversed lightning ("" for none)
    # the winner's last deathblow may leave his HP at 1 instead of 0 (an immortal boss): the fight is also won when his HP
    # falls to 1 in his last phase, never rises above 1 again, and Wolf is alive when the log ends (fights.is_won)
    win_at_one: bool = False


GENICHIRO = Boss(
    slug="genichiro-ashina",
    characters={1110800: "c7100", 1110801: "c7110"},
    attempt="c7100",
    phases=(("c7100", 1, 2), ("c7110", 3, 3)),
    winner="c7110",
    windows="genichiro_attack_windows.csv",
    moveset="genichiro_product_moveset.csv",
    catalog="genichiro_catalog.csv",
    classes=("genichiro_castle_tae_classes.csv", "genichiro_castle_tae_deferred.csv"),
    v2_actions="genichiro_v2_actions.csv",
    v2_apart={"普通射箭攻击": "arrow-shot", "危·突刺": "perilous-thrust"},
    # 3080 (P3-30) is the thrust after a perfect deflect: of 3032 it belongs to the phase-3 perilous follow-up, of the
    # last hit of a Floating Passage set (3028, 3041, 3092) to Floating Passage (the owner's P3-30 label, 2026-10-15)
    by_previous={3080: {3032: "perilous-attack-follow-up-phase-3", 3028: "floating-passage-phase-3",
                        3041: "floating-passage-phase-3", 3092: "floating-passage-phase-3"}},
    interrupts={
        ("c7100", "3092"): ({"3063", "3068"}, set(), ""),
        ("c7110", "3092"): ({"3063", "3068"}, set(), ""),
        ("c7100", "3017"): ({"3040", "3092"}, set(), ""),
        ("c7110", "3018"): ({"3040"}, set(), ""),
        ("c7110", "3008"): ({"3040"}, set(), "你使用道具"),
        ("c7110", "3009"): ({"3008"}, set(), ""),
        ("c7100", "3023"): ({"3044"}, set(), "你使用道具"),
        ("c7110", "3080"): (set(), {"8604", "8704"}, ""),
    },
    parry=frozenset({"3100", "3101", "3102", "3103"}),
    reactions=frozenset({"8604", "8704"}),
    chain_phases={"剩余忍杀数 ≤ 1": {"2"}},            # true in phase 2 only
    old_hpmax={13183: "c7100", 21087: "c7110"},          # the owner's save (2026-11-28)
    reversal="c7110",
)

_OWL_TABLES = dict(windows="owl_father_attack_windows.csv", moveset="", catalog="owl_father_catalog.csv",
                   classes=("owl_father_tae_classes.csv",), actions="owl_father_actions.csv")
# the bird can hurt with one animation (3004, 火枭), and only in phase 2
OWL_HAWK = Boss(slug="owl-father", characters={1000901: "c5070"}, attempt="c5070", phases=(("c5070", 2, 2),), winner="c5070",
                **_OWL_TABLES)
OWL_FATHER = Boss(
    slug="owl-father",
    characters={1000900: "c5060", 1000901: "c5070"},
    attempt="c5060",
    phases=(("c5060", 1, 2),),
    winner="c5060",
    companions=(OWL_HAWK,),
    # what makes each Interrupt option fire (engine/owl_father_ai.md, section 1)
    interrupts={
        ("c5060", "3028"): ({"3026", "3027", "3091"}, set(), ""),
        ("c5060", "3029"): ({"3026", "3027", "3091"}, set(), ""),
        ("c5060", "3034"): ({"3033"}, set(), ""),
        ("c5060", "3003"): (set(), set(), "你使用道具"),
    },
    parry=frozenset({"3100", "3101", "3102", "3103"}),
    chain_phases={"第 1 阶段": {"1"}, "第 2 阶段": {"2"}},
    own_after_break=frozenset({"stomp-deathblow"}),      # owner, 2026-12-03: it is dodged in its own way
    **_OWL_TABLES,
)

# Sword Saint Isshin (research/ground_truth/characters/isshin.json, owner-confirmed 2026-12-01): one character, entity
# 1120860, whose own phases are 1-3 (owner, 2026-12-04). Phase 1 is AI 540000 playing the a000 set, phases 2-3 AI 540010
# playing a100 (IDs 100,000,000 + n). Each deathblow refills his HP (18480 in phase 1, 23469 after).
ISSHIN = Boss(
    slug="isshin-sword-saint",
    characters={1120860: "c5400"},
    attempt="c5400",
    phases=(("c5400", 1, 3),),
    winner="c5400",
    windows="sword_saint_isshin_attack_windows.csv",
    moveset="",
    catalog="sword_saint_isshin_catalog.csv",
    classes=("sword_saint_isshin_tae_classes.csv",),
    actions="sword_saint_isshin_actions.csv",
    # what makes each Interrupt option fire (semantic/sword_saint_isshin_catalog.md, the trigger column): the animations
    # that add the special effect it waits for, or a trigger not on screen; the options his fight cannot play are left out
    interrupts={
        ("c5400", "3012"): ({"3009", "3011", "3037"}, set(), ""),
        ("c5400", "3023"): ({"3009", "3011", "3037", "3084"}, set(), ""),
        ("c5400", "3024"): (set(), set(), "你使用道具"),
        ("c5400", "3041"): ({"3103", "3016"}, set(), ""),
        # after either Ashina Cross (3072, I-24; 3006, I-09): the cross feinting into the low perilous sweep (owner,
        # 2026-12-13; the 12-09 log has 3006 -> 3077 once, 3072 -> 3077 eleven times)
        ("c5400", "3077"): ({"3006", "3072"}, set(), ""),
        ("c5400", "100003005"): ({"100003007", "100003009", "100003056"}, set(), ""),
        ("c5400", "100003007"): (set(), set(), "你使用道具"),
        ("c5400", "100003012"): ({"100003004", "100003007", "100003009", "100003028", "100003056", "100003091",
                                  "100003092"}, set(), "你使用道具"),
        ("c5400", "100003013"): ({"100003015"}, set(), ""),
        ("c5400", "100003015"): ({"100003016", "100003017", "100003021", "100003040"}, set(), ""),
        ("c5400", "100003026"): ({"100003007", "100003009", "100003056"}, set(), ""),
        ("c5400", "100003028"): ({"100003027"}, set(), ""),
        ("c5400", "100003100"): (set(), set(), "他被飞行物打中"),
    },
    parry=frozenset({"3100", "3101", "3102", "3103", "100003100", "100003101", "100003102", "100003103"}),
    # 540010 runs phases 2-3: two deathblows left in phase 2, one in phase 3
    chain_phases={"2 ≤ 剩余忍杀数": {"2"}},
    # phase 2 starts with the phase-1 AI still running (engine/sword_saint_isshin_ai.md, section 1): with 剩余忍杀数 ≤ 2 it
    # only chooses 3015 (I-14), which brings the spear, and an event switches to 540010 and the a100 set about 5 s later.
    # Until then an attack of Wolf's still draws his a000 deflect 3100, which only phase 1's chains have (owner,
    # 2026-12-13: as long as Wolf keeps attacking; the server's fight 13 has two before 3015, and 9.0 s to the first a100)
    carryover={"2": ("1", frozenset({"3100"}))},
    # castle Genichiro's rule for a lightning Wolf catches and sends back: the HP it costs is no failure (owner, 2026-12-08)
    reversal="c5400",
)

# The Way of Tomoe Genichiro (research/ground_truth/characters/genichiro.json): entity 1120830, c7110 with AI 711000 as in
# castle phase 3, but NpcParam 71101000 gives him SpEffect 3711500 for good (the Mortal Blade options; no lightning). One
# phase. The story fight goes on with Isshin, whose entity is read apart: each boss's analysis sees its own fight.
TOMOE = Boss(
    slug="genichiro-way-of-tomoe",
    characters={1120830: "c7110"},
    attempt="c7110",
    phases=(("c7110", 1, 1),),
    winner="c7110",
    windows="genichiro_attack_windows.csv",          # the same c7110 animations as castle phase 3
    moveset="",
    catalog="genichiro_tomoe_catalog.csv",
    classes=("genichiro_tomoe_tae_classes.csv",),
    actions="genichiro_tomoe_actions.csv",
    # the owner's rules (semantic/genichiro_tomoe_actions.md, 2026-12-07): the castle's 3067 after 3030 is the perilous
    # follow-up; 3003 opening Act41 (T-02: 3003 -> 3045 -> 3085) is Slash into Back Kick
    by_previous={3067: {3030: "perilous-attack-follow-up"}},
    by_entry={3003: {"T-02": "two-hit-combo"}},
    interrupts={
        ("c7110", "3092"): ({"3063", "3068"}, set(), ""),
        ("c7110", "3018"): ({"3040"}, set(), ""),
        ("c7110", "3008"): ({"3040"}, set(), "你使用道具"),
        ("c7110", "3009"): ({"3008"}, set(), ""),
        ("c7110", "3080"): (set(), {"8604", "8704"}, ""),
        ("c7110", "3085"): ({"3040"}, set(), ""),
        ("c7110", "3086"): ({"3085", "3087"}, set(), ""),
    },
    parry=frozenset({"3100", "3101", "3102", "3103"}),
    reactions=frozenset({"8604", "8704"}),
    # he has SpEffect 3711500 throughout the fight
    chain_phases={"Boss有特效3711500": {"1"}, "计时器4已到 且 非 Boss有特效3711500": set()},
    # the final fight keeps him immortal (event 11125840 of m11_02) and hands over to Isshin once his deathblow marker
    # is used up (11125830): his HP stops at 1 there, at 0 in his Reflection of Strength. Won when the red marker is gone
    # (owner, 2026-12-09)
    win_at_one=True,
)

BOSSES = {b.slug: b for b in (GENICHIRO, OWL_FATHER, TOMOE, ISSHIN)}


def get(slug):
    """The boss with this product slug; KeyError when the analysis does not know it."""
    return BOSSES[slug]
