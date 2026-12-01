"""What the game-state analysis needs to know about each boss (step 0 of research/ground_truth/plan_owl_father.md):
who the boss is in a log, where an attempt starts, its phases, when the fight is won, which tables name its moves, and
the few rules of its own. Everything else in gamelog is the same for every boss: Wolf's events, the merge rules, the
chain check.

A boss is found in a log by entity ID (research/ground_truth/characters/<boss>.json, owner-confirmed), never by its HP,
which changes with the save. Castle Genichiro is the only boss so far; Owl (Father) is added once its tables are
approved (plan steps 4-6).
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Boss:
    slug: str                                   # the product boss (backend/seed/bosses.json)
    characters: dict                            # entity ID -> character (model) of the fight
    attempt: str                                # a new instance of this character is a new attempt
    # (character, first phase, last phase), in fight order: the character's phase goes up by one each time its HP
    # refills after a deathblow, up to the last; once a later character is seen it is the one the analysis follows
    phases: tuple
    winner: str                                 # the fight is won when this character's HP reaches 0
    windows: str                                # tables/: attack, throw, projectile and 危 windows
    moveset: str                                # tables/: the product moves and their catalog entries
    catalog: str                                # tables/: the approved AI chains
    classes: tuple                              # tables/: the class of every TAE entry
    v2_actions: str = ""                        # tables/: the version-2 action -> move table, if the boss has one
    v2_apart: dict = field(default_factory=dict)        # version-2 move name -> slug, for the actions counted apart
    by_previous: dict = field(default_factory=dict)     # animation -> {previous animation: slug} (attribution.py)
    # Interrupt options: (character, animation) -> (previous animations, reactions in between, a trigger not on screen)
    interrupts: dict = field(default_factory=dict)
    parry: frozenset = frozenset()              # the boss's own deflect animations (a clash before a Kengeki option)
    reactions: frozenset = frozenset()          # reactions whose attack before and after the chain check reports
    chain_phases: dict = field(default_factory=dict)    # a condition in the chains -> the phases where it holds
    old_hpmax: dict = field(default_factory=dict)       # the feasibility test's older log: maximum HP -> character
    reversal: str = ""                          # the character struck by Wolf's reversed lightning ("" for none)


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

BOSSES = {b.slug: b for b in (GENICHIRO,)}


def get(slug):
    """The boss with this product slug; KeyError when the analysis does not know it."""
    return BOSSES[slug]
