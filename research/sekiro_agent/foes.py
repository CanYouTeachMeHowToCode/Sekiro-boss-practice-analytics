"""What each boss does, for the program that fights him (A3-A5): one Foe for every body of his, found by its entity in the rows.

Which of his animations strike and when their windows open is in the product's tables, what each of them is in the owner's. When a blow then meets
Wolf, and from how far, is measured on recorded fights. defend.py decides from this which key goes down when, attack.py when there is time for a
swing. A new boss needs a Foe here and his rows in openings.csv (opening_table.py). No key code here.
"""
import csv
from dataclasses import dataclass, field
from functools import cached_property

from . import replay                                        # sets the analysis path
from sekiro_analysis.gamelog import attribution, bosses, responses

REACH_M = 4.5                   # in the owner's fights no blow met Wolf from farther than 3.98 m, 0.15 s before it
UNSEEN = (.000, .100)           # when a blow never met so far is taken to arrive
# Arrows fly at one speed, and no farther than 40 m (Bullet 71100500: 80 m/s at first, but held to 60 at most). When one meets Wolf, beside
# distance / speed: 77 arrows from 1 to 8.7 m away, whose reactions came .009-.050 s after that.
ARROW_M, ARROW = 40, (-.025, .050)
# From how far off he is answered. He rushes in: a thrust met Wolf who had stood 6.9 m away 0.2 s before it, the Mortal Blade 5.9 m. The sweeps
# came from 4.4 m at most. A step or a jump nobody needed costs nothing: his next blow comes 1.25 s after a sweep at the earliest, 1.9 s after the
# Mortal Blade, 2.0 s after his lightning.
AFAR = {"step": 10.0, "dodge": 10.0, "slip": 40.0, "through": 40.0, "dance": 40.0, "jump": 6.0, "back": 8.0}
# A boss with two sets of animations (Isshin) has his scenes, his reactions and what runs beneath his attacks in both, under the same numbers.
SETS = 0, 100_000_000


@dataclass(frozen=True, eq=False)
class Foe:
    """Blows are {animation: ((number, when its window opens), ...)}, times in seconds after the animation's beginning."""
    name: str
    boss: bosses.Boss               # the product's boss, whose analysis reads the fight afterwards
    entity: int
    full_hp: tuple                  # his full HP in each of SAVES
    names: dict                     # animation -> the owner's name of its move
    ordinary: dict                  # what a guard answers
    arrows: dict                    # so what he shoots
    perilous: dict                  # what is answered in another way
    answer: dict                    # which: step (into a thrust), jump, dodge or slip (a step out of it), through (a step forward, past it and up to
    #                                 him), back (a step back), dance (his lightning, caught with a combat art), held (the guard the game raises by
    #                                 itself); of (animation, blow) where the others of it need something else
    met: dict                       # (animation, blow) -> the earliest and the latest it meets Wolf, after its window opens
    speed: dict                     # (animation, shot) -> metres a second
    like: dict = field(default_factory=dict)        # animation -> (the same move, how many blows of it come before)
    short: dict = field(default_factory=dict)       # (animation, blow) -> it does not reach him from farther than this
    guarded: frozenset = frozenset()                # the blows a step answers that a guard stops as well, if there is no time for the step
    lands: dict = field(default_factory=dict)       # (animation, blow) of a leap -> how long after the blow's window opens he is down again
    back: frozenset = frozenset()                   # the blows of his long combo that a step back takes Wolf out of
    fifth: frozenset = frozenset()                  # and the one whose protection has to serve for the next one as well
    near: float = REACH_M                           # from how far off his blows are answered at least
    still: frozenset = frozenset()                  # no walking up to him before its blows are over
    swats: bool = False                             # whether a blow from the air after a kick off his head ends whatever he has begun
    head: bool = True                               # whether a kick off his head is worth the time in the air
    helpers: tuple = ()                             # who strikes beside him: a Foe each, never the one Wolf fights
    gone: dict = field(default_factory=dict)        # animation -> from when on no key can lock on to him in it, or the one that holds does not show
    shots: tuple = ("箭", "支", "箭")                # what he shoots, and how the summary counts it

    @property
    def character(self):
        return self.boss.characters[self.entity]

    @cached_property
    def blows(self):
        return self.ordinary | self.arrows | self.perilous

    def answers(self, anim, blow):
        """How this blow is answered: "guard" or one of `answer`."""
        return self.answer.get((anim, blow)) or self.answer.get(anim, "guard")

    def contact(self, anim, blow, far=0.0):
        """(earliest, latest) in seconds after the blow's window opens, or after a shot leaves him `far` metres away."""
        other, before = self.like.get(anim, (anim, 0))
        if (anim, blow) in self.speed:
            return tuple(max(0.0, far / self.speed[anim, blow] + x) for x in self.met.get((anim, blow), ARROW))
        return self.met.get((other, blow + before), UNSEEN)

    def reach(self, anim, blow):
        """From how far off this blow is still answered."""
        return ARROW_M if (anim, blow) in self.speed else self.short.get((anim, blow)) or max(AFAR.get(self.answers(anim, blow), 0.0), self.near)


# What the save's two factors on his HP say (SpEffect 7986-7993 for the Way of Tomoe, 7950-7957 for the castle, 7974-7981 for Isshin), hardest first.
SAVES = "双难（护符交还，钟鬼敲响）", "护符交还，没有敲钟", "护符在身，钟鬼敲响", "普通（护符在身，没有敲钟）"


def _table(file):
    with open(attribution.TABLES / file, encoding="utf-8") as f:
        return {(r["character"], int(r["anim"])): r for r in csv.DictReader(f)}


def _foe(name, boss, entity, full_hp, actions, column, answer, instead=(), single=(), speed=None, **rest):
    """answer: what each attack that is not an ordinary blow or arrow needs, "guard" for some. single: the same for single blows of an attack.
    instead: animations whose windows are taken from here. What follows once he has caught Wolf (投技, and 4xxx) has no answer."""
    char = boss.characters[entity]
    mine = {a: r for (c, a), r in actions.items() if c == char and r["kind"] != "投技" and a // 1000 != 4}
    windows, instead = attribution.tables(boss).windows, dict(instead)
    blows = {a: instead.get(a) or tuple((n, start) for n, (_, start, _) in enumerate(responses.hit_windows(windows[char, a]), 1)) for a in mine}
    needs = {a: answer.get(a, "guard" if r["kind"] in ("普通", "飞行物") else None) for a, r in mine.items()}
    if None in needs.values():
        raise ValueError(f"{name}: no answer for {[a for a, x in needs.items() if x is None]}")
    shots = {a for a, r in mine.items() if r["kind"] == "飞行物"}
    speeds = responses.shot_speeds()
    return Foe(name=name, boss=boss, entity=entity, full_hp=full_hp, names={a: r[column].split("（")[0] for a, r in mine.items()},
               ordinary={a: b for a, b in blows.items() if needs[a] == "guard" and a not in shots},
               arrows={a: b for a, b in blows.items() if needs[a] == "guard" and a in shots},
               perilous={a: b for a, b in blows.items() if needs[a] != "guard"},
               answer={a: x for a, x in needs.items() if x != "guard"} | dict(single),
               speed=speed or {(a, n): v[0] for a in mine for n, v in enumerate(speeds.get((boss.slug, char, a), ()), 1) if v}, **rest)


# ---- Genichiro: the Way of Tomoe (c7110), and in the castle phases 1-2 (c7100) and phase 3 (c7110 again). The two models share most animations.
# When a blow meets Wolf after its window opens, from the 253 ordinary blows of the Way of Tomoe that met him in ten recorded fights. Wolf's
# reaction shows 0-34 ms after the contact, so the range runs from the earliest reaction less 34 ms to the latest one; with fewer than five
# examples it is 15 ms wider on both sides. All 45 blows of the first two live runs came within these ranges.
_SHARED = {
    (3000, 1): (.074, .149), (3001, 1): (.010, .074), (3003, 1): (.033, .126), (3004, 1): (.000, .068), (3004, 2): (.007, .086),
    (3005, 1): (.000, .101), (3015, 1): (.166, .233), (3016, 1): (.000, .075), (3019, 1): (.000, .082), (3029, 1): (.000, .048),
    (3029, 2): (.026, .100), (3030, 1): (.000, .067), (3032, 1): (.001, .065), (3045, 1): (.000, .051), (3050, 1): (.059, .150),
    (3063, 1): (.033, .084), (3063, 2): (.000, .067), (3068, 1): (.015, .100), (3068, 2): (.000, .085), (3076, 1): (.117, .181),
    (3092, 1): (.000, .076), (3092, 2): (.000, .084), (3092, 3): (.018, .116), (3092, 4): (.000, .075), (3092, 5): (.000, .102),
    (3092, 6): (.000, .084), (3092, 7): (.033, .135)}
# His thrusts, by the same rule, from the 92 that met Wolf; the leaping one and 3080 come later from farther off. For a sweep all the time its
# window is open.
_SHARED |= {(3008, 1): (.000, .150), (3025, 1): (.000, .066), (3062, 1): (.000, .100), (3080, 1): (.000, .183),
            (3007, 1): (.000, .167), (3067, 1): (.000, .167)}
# The grab reaches for Wolf from .83 to 2.47 s, and he runs after him all the time. Of the six recorded ones two steps back, .77-.88 and
# 1.60-1.73 s after its beginning, got Wolf away both times.
_GRAB, _GRAB_MET = {3009: ((1, .833), (2, 1.667))}, dict.fromkeys(((3009, 1), (3009, 2)), (.000, .150))        # c7110 only: c7100's 3009 is an arrow
_SEVEN = {3028: (3092, 0), 3040: (3092, 0), 3041: (3092, 4)}           # his long combo in other parts: never met so far, but the same spacing
# The third of its seven blows having met Wolf, the fourth met him 14 times in 14 from 2.81 m at most, 0.11 s before its window, and once in 10
# from 2.94 m on.
_LONG_COMBO = dict(short={(3092, 4): 2.95, (3028, 4): 2.95, (3040, 4): 2.95}, back=frozenset({(3092, 3), (3028, 3), (3040, 3)}),
                   fifth=frozenset({(3092, 5), (3028, 5), (3041, 1)}))
_THRUSTS, _SWEEPS = dict.fromkeys((3008, 3025, 3062, 3080), "step"), dict.fromkeys((3007, 3067), "jump")
_TOMOE, _CASTLE = _table("genichiro_tomoe_actions.csv"), _table("genichiro_v2_actions.csv")

# The Mortal Blade costs HP even when deflected. The sword itself has to meet Wolf: 13 of 95 did, all in this time.
TOMOE = _foe(
    "巴流弦一郎", bosses.TOMOE, 1120830, (22141, 18211, 17923, 14377), _TOMOE, "move_zh",
    answer=_THRUSTS | _SWEEPS | {3009: "back"} | dict.fromkeys((3085, 3086, 3087), "dodge"), instead=_GRAB,
    met=_SHARED | _GRAB_MET | {(3085, 1): (.000, .067), (3086, 1): (.000, .100), (3087, 1): (.000, .067)}, like=_SEVEN | {3055: (3050, 0)}, **_LONG_COMBO)

# In the castle's own recordings (his two bodies there, and the same two in the Reflection of Strength), where they say something else. The grab
# of phases 1-2 (3020) can be deflected (the owner's table), but only perfectly: raised .17 s before it met him the guard stopped it, .23 s
# before and lowered again it did not. A fresh raise deflects for longer than the grab's window is open, so all of that window counts. His four
# arrows (3044) come at 40 m/s but for the last, .23, .27 and .47 s apart. A protection stops the second, the guard that the game then raises by
# itself the third, with no press (HELD_S in defend.py), and out of the fourth Wolf steps forward and strikes, as the owner does. Where the third
# comes too late for that guard he steps out of it and deflects the fourth. 3022 comes only when Wolf is down (his AI asks for that); every step
# back that began .18-.63 s before its window at .9 s got him away.
CASTLE = _foe(
    "苇名城弦一郎", bosses.GENICHIRO, 1110800, (13183, 10546, 9887, 8389), _CASTLE, "proposed_move",
    answer={a: x for a, x in (_THRUSTS | _SWEEPS).items() if a not in (3008, 3080)} | {3020: "guard", 3022: "back"}, instead={3022: ((1, .5),)},
    met=_SHARED | {
        (3004, 2): (.000, .086), (3005, 1): (.000, .134), (3015, 1): (.050, .117), (3016, 1): (.000, .100), (3020, 1): (.000, .134),
        (3022, 1): (.000, .150), (3030, 1): (.000, .084), (3037, 1): (.016, .118), (3045, 1): (.000, .067), (3055, 1): (.000, .067),
        (3065, 1): (.066, .168), (3068, 1): (.000, .100), (3071, 1): (.000, .084), (3076, 1): (.066, .166),
        (3044, 1): (-.048, .010), (3044, 2): (-.048, .010), (3044, 3): (-.048, .010)},
    like=_SEVEN, single={(3044, 3): "held", (3044, 4): "through"}, **_LONG_COMBO)

# His lightning (3039 shot, 3042 slash, 3043 smash) is caught with the Sakura Dance (樱舞), as the owner does it. That combat art takes no damage from
# lightning (SpEffect 141001 sets it to nothing for the first 1.5 s), where catching it with a jump cost 55-81 HP every time. None of the owner's 12
# dances in the recordings cost HP: eight into the shot, three into the slash, one into the smash. Nine sent the lightning back, for 3,600 to 4,100
# of his HP, and then he lay there for 4 s; the other three shots missed Wolf. Without that art Wolf steps out of it. Four recorded steps out of the
# shot cost none; nobody has stepped out of the slash or the smash yet, but their parameters (AtkParam 71100361) differ from a cut's only in the
# kind of damage. All the time a window is open counts, though the slash met Wolf .07-.15 s and the smash 0-.07 s after it opened.
CASTLE_3 = _foe(
    "苇名城弦一郎", bosses.GENICHIRO, 1110801, (21087, 16869, 15815, 13419), _CASTLE, "proposed_move",
    answer=_THRUSTS | _SWEEPS | {3009: "back"} | dict.fromkeys((3039, 3042, 3043), "dance"), instead=_GRAB,
    met=_SHARED | _GRAB_MET | {(3005, 1): (.000, .134), (3076, 1): (.066, .166), (3042, 1): (.000, .233), (3043, 1): (.000, .167)},
    like=_SEVEN | {3055: (3050, 0)}, **_LONG_COMBO)
for _f in (CASTLE, CASTLE_3):
    _f.names.update({a: TOMOE.names[a] for a in (3030, 3032, 3067) if a in _f.names})      # the castle's table names them by what may follow


# ---- Sword Saint Isshin (c5400): phase 1 with the sword; in phases 2 and 3, with spear and gun, his second set (_SPEAR). By the same rules, from five
# recorded fights on double hard (41 minutes, 922 contacts). Where no blow met Wolf: UNSEEN, for a sweep all its window. What the table does not say:
#   - of a run that ends in a thrust or a sweep (3003, 3077, 3021) only the last blow is answered as one, those before it with a guard;
#   - his gun (3018, 3023): three of its four shots are deflected .2 s apart, by one raise and one protection. The fourth comes when that is over, and
#     each of the four recorded guards of it cost HP; no step out of it did;
#   - a deflect of his overhead cut (3011, 3027) holds Wolf for 1.3 s, and the second cut comes .5 s after it: he steps out of the first. The owner did
#     so 10 times in 13;
#   - the wave of his Dragon Flash (3045) leaves a line of cuts behind it, 2, 6, 10 ... m away from him, that go off 1.35 s later one after the other,
#     .1 s apart and for .2 s each (Bullet 54000275); no table of the product's knows them. They are taken as one that runs outwards at 40 m/s. The
#     first strike is deflected and drives Wolf back 4 to 6 m; he steps forward through the second (number 3: in the product's tables 2 is the sword of
#     the first);
#   - he leaps back with a sweep (3022) and then shoots. A step forward takes Wolf past it and up to him: the sweep met none of the 39 recorded ones,
#     the swing out of it took 340 HP 19 times, and his shots came once. After the 20 deflects it was 79 posture, no HP, and shots 12 times;
#   - the full moon (3044, 3031, 3032) is no sweep: of 33 jumps over it 5 were hit, for 706 to 979 HP. It costs HP through a guard (AtkParam), none when
#     deflected. That takes 159 to 265 posture from him, and there is time for one swing more before it; the kick off his head 42, with the blows
#     that follow it 189 to 253;
#   - of his opening of phase 2 (3015) the first blow only throws Wolf back, to 5 or 6 m. The second goes round him for .43 s: it met nobody who stayed
#     5.8 m away, and the one who was up again 2 m in front of him at its very end, for 652 HP (the second live fight); of two others that near one
#     stepped just then and the other one had gone. So Wolf lies until it begins, and the step that gets him up takes him through it and up to him;
#   - his lightning (3055, 3056) met Wolf in all 26 recorded plays, from 1.3 to 6.4 m away. Sent back it takes a fifth to a quarter of his HP (3,687 to
#     5,371, by the owner's jumps, each of which cost Wolf 81), and he lies there for 3 s: the dance, which costs none. It sends the lightning back .4 s
#     before his gun, which he draws meanwhile, can fire. Without that art Wolf steps out of it. It strikes for as long as its window is open: of 8
#     steps that were over .03 s before it closed one was hit, for 689 HP;
#   - the waves fly slower than his bullets: from close by, his sword (3045, 3090) and the wave are one contact.
_SPEAR = SETS[1] + 3000
_MET = {(3000, 1): (.034, .099), (3001, 1): (.029, .100), (3002, 1): (.000, .048), (3003, 1): (.000, .067), (3003, 2): (.000, .167),
        (3004, 1): (.018, .115), (3004, 2): (.000, .065), (3005, 1): (.000, .200), (3006, 1): (.020, .099), (3006, 2): (.018, .100),
        (3009, 1): (.000, .034), (3011, 1): (.000, .133), (3012, 1): (.001, .065), (3013, 1): (.018, .082), (3015, 2): (.283, .433), (3016, 1): (.018, .082),
        (3023, 1): (.001, .065), (3024, 1): (.000, .034), (3026, 1): (.018, .148), (3041, 1): (.035, .115), (3044, 1): (.000, .132),
        (3045, 1): (-.059, .049), (3045, 3): (-.050, .150), (3060, 1): (.067, .150), (3071, 1): (.000, .061), (3072, 1): (.018, .082), (3072, 2): (.018, .082),
        (3075, 1): (.000, .065), (3077, 1): (.000, .050), (3077, 2): (.000, .100), (3083, 1): (.035, .115)}
_MET |= {(_SPEAR + a, n): met for a, n, *met in (
    (0, 1, .000, .067), (1, 1, .033, .117), (2, 1, .015, .100), (3, 1, .000, .048), (4, 1, .000, .117), (5, 1, .000, .082), (6, 1, .000, .133),
    (7, 1, .050, .167), (11, 1, .000, .051), (12, 1, .016, .083), (13, 1, .000, .066), (13, 2, .000, .048), (14, 1, .000, .200), (15, 1, .118, .182),
    (16, 1, .066, .150), (17, 1, .051, .181), (19, 1, -.039, .027), (20, 1, .000, .152), (20, 2, .000, .135), (20, 3, .000, .102), (20, 4, .000, .076),
    (21, 1, .000, .135), (21, 2, .000, .066), (21, 3, .000, .068), (22, 1, .000, .233), (24, 1, .050, .117), (24, 2, .050, .101), (26, 1, .001, .065),
    (26, 2, .000, .049), (27, 1, .000, .064), (31, 1, .000, .150), (32, 1, .000, .150), (55, 1, .000, .233), (56, 1, .000, .133), (60, 1, .000, .165),
    (65, 1, .101, .165), (66, 1, .068, .132), (90, 2, -.016, .048), (90, 4, -.016, .048), *((a, n, -.035, .043) for a in (18, 23) for n in (1, 2, 3, 4)))}
ISSHIN = _foe(
    "剑圣苇名一心", bosses.ISSHIN, 1120860, (18480, 14918, 13860, 7280), _table("sword_saint_isshin_actions.csv"), "move_zh",
    answer={3003: "guard", 3077: "guard", 3005: "jump", 3026: "step", 3011: "slip", 3015: "slip"} | {_SPEAR + a: x for a, x in (
        (21, "guard"), (6, "jump"), (14, "jump"), (16, "step"), (17, "step"), (22, "through"), (27, "slip"), (55, "dance"), (56, "dance"))},
    single={(3003, 2): "step", (3045, 3): "through", (3077, 2): "jump", (_SPEAR + 21, 3): "step", (_SPEAR + 18, 4): "slip", (_SPEAR + 23, 4): "slip"},
    instead={3015: ((2, 3.367),), 3045: ((1, 2.067), (3, 3.517)), _SPEAR + 90: ((2, 1.5), (4, 2.333))},
    speed={(3045, 1): 40.0, (3045, 3): 40.0, (_SPEAR + 19, 1): 60.0, (_SPEAR + 90, 2): 33.0, (_SPEAR + 90, 4): 33.0} | {(_SPEAR + a, n): 70.0 for a in (18, 23) for n in (1, 2, 3, 4)},
    met=_MET, like={_SPEAR + 9: (_SPEAR + 7, 0)},
    lands={(_SPEAR + 55, 1): .367, (_SPEAR + 56, 1): .2},                       # his lightning: the effect he carries in the air (5900) ends then
    near=10.0,                          # he leaps in: .15 s before a blow met Wolf he stood up to 9.4 m off, .3 s before a sweep up to 8.7 m
    still=frozenset({3015}), shots=("枪弹和剑气", "发", "发"),
    swats=True)                         # kicked out of a sweep he begins the next attack .5 s later; all 32 recorded blows from the air made him parry instead

# ---- Owl (Father) (c5060), and the bird that comes with his second phase (c5070). By the same rules, from six recorded fights on double hard (37
# minutes, 564 contacts). What the table does not say:
#   - his big overhead cut (3026, 3027, 3091) takes 810 HP and more, and out of it Wolf has to step late: until 1.40 s after its beginning his AI looks
#     every .3 s where Wolf is, and cuts sideways instead if he has left. 44 of the owner's 46 late steps cost nothing, the five forward among them, and
#     most of the swings that followed met him. So with the slash of fire (3017), whose deflect still costs 265 HP; the bombs before it do nothing;
#   - the slice he jumps in with after his shuriken (3018) holds Wolf for 1.5 s when deflected. The 12 recorded steps forward went past it, and the swing
#     out of each met him. Past the fan of shuriken he throws as he leaps back (3007) all 32 went;
#   - his firecrackers (3010, 3064) lie where they fell and go off 1.0 to 1.3 s after the throw, for 244 HP: a step is invincible for just as long;
#   - a guard stops the strike with which he comes back out of the smoke (3035, 3036, 3038), but what follows it is worse. Left alone he stands there
#     for a second. So Wolf steps out of it, wherever it comes from.
# In his second phase he vanishes in smoke at the end of an attack every 20 to 30 s, .82 s after his animation puts the effect 3506021 on him (3506022
# at the change of phase). That takes the lock-on away, and 3 s later he comes back anywhere around Wolf. As he leaps back with the fan (3007) the
# point that is locked on to stays behind: there the lock-on holds, but does not show.
_OWL = _table("owl_father_actions.csv")
# The bird's fire, 768 HP, starts 1.45 s after he has called it (3042, 3043), even if that was broken off. It passed Wolf 1.57 to 1.98 s after its own
# beginning, from where the bird came from; all 13 jumps begun 1.30 to 1.57 s after it were over it.
HAWK = _foe("义父的鸟", bosses.OWL_HAWK, 1000901, (), _OWL, "move_zh", answer={3004: "jump"}, met={(3004, 1): (.070, .480)}, short={(3004, 1): 40.0})
OWL = _foe(
    "义父", bosses.OWL_FATHER, 1000900, (21054, 16843, 15790, 13398), _OWL, "move_zh",
    answer=dict.fromkeys((3024, 3004, 3090), "jump") | {3033: "step"} | dict.fromkeys((3007, 3017, 3026, 3027, 3091), "through")
    | dict.fromkeys((3010, 3064, 3035, 3036, 3038, 3040), "slip"),
    single={(3018, 2): "through"}, instead={3017: ((2, 1.1333),)}, guarded=frozenset({(3018, 2), (3017, 2), (3035, 1), (3036, 1), (3038, 1)}),
    met={(3000, 1): (.032, .117), (3001, 1): (.016, .084), (3003, 1): (.034, .115), (3005, 1): (.000, .084), (3011, 1): (.000, .034), (3013, 1): (.000, .034),
         (3013, 2): (.033, .084), (3015, 1): (.000, .132), (3016, 1): (.016, .067), (3016, 2): (.018, .099), (3028, 1): (.133, .184), (3060, 1): (.033, .067),
         (3061, 1): (.000, .084), (3063, 1): (.000, .101), (3063, 2): (.034, .134), (3065, 1): (.000, .067), (3066, 1): (.000, .099), (3068, 1): (.000, .050),
         (3068, 2): (.033, .100), (3033, 1): (.133, .317), (3018, 2): (.100, .300), (3010, 1): (1.033, 1.284), (3064, 1): (1.033, 1.284),
         (3038, 1): (.000, .167)}
    | {(a, 1): (.000, .133) for a in (3024, 3004, 3090, 3026, 3027, 3091)} | {(3017, 2): (.000, .133)} | {(a, 1): (.000, .200) for a in (3035, 3036, 3040)},
    near=10.0,                          # he leaps in as well
    head=False,                         # one of the five recorded kicks landed, for 42 posture, and he went on. Wolf comes down just as his kick (3005) lands
    short={(3033, 1): 15.0},            # it met Wolf from up to 13.4 m
    helpers=(HAWK,), shots=("手里剑", "发", "发"),
    gone={3007: 0.0, 400000: 0.0, 40000: 0.0, 20001: 0.0} | {a: round(s + .8, 2) for a, s in (
        (3002, 1.2333), (3003, 1.5333), (3010, .9667), (3015, 1.3333), (3017, 1.4333), (3026, 1.8333), (3027, 1.8667), (3028, 1.0), (3029, 1.2),
        (3033, 2.2667), (3064, .6333), (5201, .7333), (5202, .6), (5203, .6))})

FOES = TOMOE, CASTLE, CASTLE_3, ISSHIN, OWL                 # of one fight, the later body after the earlier
BODIES = {f.entity: f for foe in FOES for f in (foe, *foe.helpers)}


def present(rows):
    """The body he fights in now: of those in the rows the latest one, or None. An earlier one can stay loaded, with its HP full."""
    here = {r.get("entity") for r in rows if r.get("who") == "boss"}
    return next((f for f in reversed(FOES) if str(f.entity) in here), None)
