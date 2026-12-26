"""The companion app's log analysis (analysis/sekiro_analysis/gamelog), which the worker runs on uploaded logs.

Its tables are copies of owner-approved research files, so they must not drift from them. The analysis was frozen and
measured in step 3 of the companion plan (2026-11-30); the log here pins its behaviour on a stretch the owner recorded
for the lightning-reversal rule: 57 s of phase 3 (cut from research/game_state/work/lightning-reversals.csv, only the
game's numbers, no images) with three jump reversals that cost HP, one with the Sakura Dance art that cost none,
lightning that hit Wolf on the ground, and a death.
"""
from pathlib import Path

import pytest

from sekiro_analysis.gamelog import VERSION, attribution, fights

REPO = Path(__file__).resolve().parents[2]
TABLES = {
    "genichiro_attack_windows.csv": "engine/genichiro_attack_windows.csv",
    "genichiro_product_moveset.csv": "semantic/genichiro_product_moveset.csv",
    "genichiro_v2_actions.csv": "semantic/genichiro_v2_actions.csv",
    "genichiro_catalog.csv": "semantic/genichiro_catalog.csv",
    "genichiro_castle_tae_classes.csv": "engine/genichiro_castle_tae_classes.csv",
    "genichiro_castle_tae_deferred.csv": "deferred/genichiro_castle_tae_deferred.csv",
    "owl_father_attack_windows.csv": "engine/owl_father_attack_windows.csv",
    "owl_father_actions.csv": "semantic/owl_father_actions.csv",
    "owl_father_catalog.csv": "semantic/owl_father_catalog.csv",
    "owl_father_tae_classes.csv": "engine/owl_father_tae_classes.csv",
    "sword_saint_isshin_attack_windows.csv": "engine/sword_saint_isshin_attack_windows.csv",
    "sword_saint_isshin_actions.csv": "semantic/sword_saint_isshin_actions.csv",
    "sword_saint_isshin_catalog.csv": "semantic/sword_saint_isshin_catalog.csv",
    "sword_saint_isshin_tae_classes.csv": "engine/sword_saint_isshin_tae_classes.csv",
    "genichiro_tomoe_actions.csv": "semantic/genichiro_tomoe_actions.csv",
    "genichiro_tomoe_catalog.csv": "semantic/genichiro_tomoe_catalog.csv",
    "genichiro_tomoe_tae_classes.csv": "engine/genichiro_tomoe_tae_classes.csv",
    "wolf_classes.csv": "engine/wolf_classes.csv",
    "wolf_presses.csv": "engine/wolf_presses.csv",
    "non_physical_attacks.csv": "engine/non_physical_attacks.csv",
    "attack_posture.csv": "engine/attack_posture.csv",
    "m7_met_stam.csv": "semantic/m7_met_stam.csv",       # M7 option E: the reviewed contacts that cost posture
    "m7_out_of_reach.csv": "semantic/m7_out_of_reach.csv",   # M7 m7-e-v2: handled when they never reach Wolf
}
LOG = Path(__file__).parent / "data" / "companion_phase3_lightning.csv.gz"
# 76 s of the owner's second fight of 2026-12-02 (game numbers only): the first deathblow, the bird, a Mikiri Counter that
# killed, a resurrection, the fire owl, two slashes of one combo, and a posture break by the shuriken fan
OWL_LOG = Path(__file__).parent / "data" / "owl_father_phase_change.csv.gz"
# 150 s of the owner's first Sword Saint fight of 2026-12-07 (game numbers only, Wolf and Isshin): both deathblows, the
# phase 2-3 moves of the a100 set, his lightning and one lightning reversal
ISSHIN_LOG = Path(__file__).parent / "data" / "isshin_phases_lightning.csv.gz"
# 20 s of the owner's Way of Tomoe Genichiro fight of 2026-12-07 (Wolf and Tomoe): the Mortal Blade that hit
TOMOE_LOG = Path(__file__).parent / "data" / "tomoe_mortal_blade.csv.gz"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


@pytest.mark.parametrize("name", sorted(TABLES))
def test_the_package_tables_are_the_research_files(name):
    package = REPO / "analysis/sekiro_analysis/gamelog/tables" / name
    research = REPO / "research/ground_truth" / TABLES[name]
    assert text(package) == text(research), f"copy {research} to {package}"


def test_the_package_has_no_other_tables():
    names = {p.name for p in (REPO / "analysis/sekiro_analysis/gamelog/tables").iterdir()}
    assert names == set(TABLES)


def test_every_boss_names_tables_the_package_has():
    from sekiro_analysis.gamelog import bosses

    for boss in (*bosses.BOSSES.values(), *bosses.OWL_FATHER.companions):
        named = {boss.windows, boss.moveset, boss.catalog, boss.v2_actions, boss.actions, *boss.classes} - {""}
        assert named <= set(TABLES), boss.slug
        assert boss.attempt == boss.phases[0][0] and boss.winner == boss.phases[-1][0]
        assert {ch for ch, _, _ in boss.phases} <= set(boss.characters.values())


def test_castle_genichiro_is_found_by_the_owner_confirmed_entities():
    import json

    from sekiro_analysis.gamelog import bosses

    placements = json.loads((REPO / "research/ground_truth/characters/genichiro.json").read_text(encoding="utf-8"))
    castle = {p["entity"]: p["part"][:5] for p in placements["placements"] if p["encounter"].startswith("天守阁")}
    assert bosses.GENICHIRO.characters == castle


def test_owl_is_found_by_the_owner_confirmed_entities():
    import json

    from sekiro_analysis.gamelog import bosses

    placements = json.loads((REPO / "research/ground_truth/characters/owl.json").read_text(encoding="utf-8"))["placements"]
    models = {p["entity"]: p["part"][:5] for p in placements}
    assert bosses.OWL_FATHER.characters == {e: models[e] for e in (1000900, 1000901)}
    # Inner Father and the Great Shinobi Owl are other fights
    assert not {1000990, 1110850} & set(bosses.OWL_FATHER.characters)


def test_owl_is_open_to_uploads_since_he_passed_his_measurement():
    from sekiro_analysis.gamelog import bosses

    assert bosses.get("owl-father") is bosses.OWL_FATHER          # plan step 7, owner 2026-12-03


def test_every_approved_owl_action_has_a_move_of_the_site():
    import json

    from sekiro_analysis.gamelog import bosses

    table = attribution.tables(bosses.OWL_FATHER)
    seed = json.loads((REPO / "backend/seed/bosses.json").read_text(encoding="utf-8"))
    owl = next(b for b in seed if b["id"] == "owl-father")
    assert len(table.action) == 40
    assert {m["slug"] for m in table.moves} == {m["id"] for p in owl["phases"] for m in p["moves"]}


def test_an_owl_fight_is_counted_by_the_action_that_hit():
    from sekiro_analysis.gamelog import bosses

    (fight,) = fights.analyze(OWL_LOG, bosses.OWL_FATHER)
    assert (fight.phase_reached, fight.won, fight.chain_mismatches) == (2, False, 0)
    failures = [(f.type, f.phase, f.sure, f.move, len(f.events)) for f in fight.failures]
    assert failures == [
        ("death", 2, True, "mikiri-counter", 3),                      # both hits of the counter, and the death
        ("damage", 2, True, "slash-combo", 2),                        # 3000 and 3001 of one play
        ("posture_break", 2, True, "backflip-shuriken", 2),
    ]
    moves = {m for o in fight.occurrences for m in o.moves}
    assert {"fire-owl", "owl-teleport", "shadowrush", "stomp-deathblow"} <= moves   # the bird's 3004 is read too


def test_isshin_and_tomoe_are_found_by_the_owner_confirmed_entities():
    import json

    from sekiro_analysis.gamelog import bosses

    def models(name):
        placements = json.loads((REPO / f"research/ground_truth/characters/{name}.json").read_text(encoding="utf-8"))
        return {p["entity"]: p["part"][:5] for p in placements["placements"]}

    assert bosses.ISSHIN.characters == {1120860: models("isshin")[1120860]} == {1120860: "c5400"}
    assert bosses.TOMOE.characters == {1120830: models("genichiro")[1120830]} == {1120830: "c7110"}
    # open to uploads since they passed their measurement (plan_sword_saint_isshin.md step 7, owner 2026-12-09)
    assert bosses.get("isshin-sword-saint") is bosses.ISSHIN and bosses.get("genichiro-way-of-tomoe") is bosses.TOMOE


def test_every_approved_isshin_and_tomoe_action_has_a_move_of_the_site():
    import json

    from sekiro_analysis.gamelog import bosses

    seed = {b["id"]: b for b in json.loads((REPO / "backend/seed/bosses.json").read_text(encoding="utf-8"))}
    for boss, actions in ((bosses.ISSHIN, 65), (bosses.TOMOE, 42)):
        table = attribution.tables(boss)
        assert len(table.action) == actions
        assert {m["slug"] for m in table.moves} == {m["id"] for p in seed[boss.slug]["phases"] for m in p["moves"]}


def test_a_back_step_right_after_wolf_gets_up_is_explained():
    """The common AI steps back once (5201 / 5211) while its target has SpEffect 110015, which Wolf's revival adds
    (owner, 2026-12-13). Isshin's catalog has 5201 only after a clash, so it was 对不上 on the server's fights."""
    from sekiro_analysis.gamelog import bosses, chains

    def rows(revivals):
        occ = [{"anim": a, "phase": "1", "character": "c5400_0000", "start_frame": sf, "end_frame": ef,
                "start_time": st, "end_time": et, "t_first": "0.00"}
               for a, sf, ef, st, et in (("a000_003012", "0", "60", "10.000", "11.000"),
                                         ("a000_005201", "180", "220", "13.030", "13.700"))]
        return chains.transitions("t", occ, boss=bosses.ISSHIN, revivals=revivals)

    assert rows([13.0])[-1]["verdict"] == "回生后后跳"
    assert rows([])[-1]["verdict"] == "对不上"
    assert rows([12.5])[-1]["verdict"] == "对不上"          # 0.53 s: SpEffect 110015 is gone


def test_isshins_a000_deflects_at_the_start_of_phase_2_are_the_phase_1_ais():
    """Phase 2 starts with the phase-1 AI: until 3015 brings the spear and his first a100 animation, an attack of
    Wolf's still draws the a000 deflect 3100 (owner, 2026-12-13; the server's fight 13 had two before 3015)."""
    from sekiro_analysis.gamelog import bosses, chains

    def rows(*plays):
        occ = [{"anim": a, "phase": "2", "character": "c5400_0000", "start_frame": str(sf), "end_frame": str(sf + 10),
                "start_time": f"{sf / 60:.3f}", "end_time": f"{(sf + 10) / 60:.3f}", "t_first": "0.00"}
               for a, sf in plays]
        return [(r["anim"], r["verdict"]) for r in chains.transitions("t", occ, boss=bosses.ISSHIN)]

    # fight 13's opening: 3100, 8511, 3100, 8511, 41500, 3015 ... his first a100 animation
    opening = [("a000_003100", 0), ("a000_008511", 11), ("a000_003100", 55), ("a000_008511", 66),
               ("a000_041500", 70), ("a000_003015", 127), ("a100_009502", 500)]
    assert rows(*opening) == [("3100", "阶段开始"), ("3100", "弹刀"), ("3015", "拼刀后选招")]
    # after the switch an a000 3100 is no longer the phase-1 AI's
    assert rows(*opening, ("a000_003100", 560))[-1] == ("3100", "对不上")


def test_isshins_second_animation_set_keeps_its_own_ids_in_the_chain_check():
    from sekiro_analysis.gamelog import bosses, chains

    c = chains.chains_of(bosses.ISSHIN)
    # a100's 3000 -> 3001 (phases 2-3) is not a000's 3000 -> 3001 (phase 1)
    assert c.step[("c5400", "2", "100003000", "100003001")] and c.step[("c5400", "1", "3000", "3001")]
    assert not c.step.get(("c5400", "2", "3000", "3001"))
    assert c.klass[("c5400", "100008500")] == "hit_reaction"
    assert chains.anim_id("a100_003000") == "100003000" and chains.anim_id("a000_000000") == "0"


def test_an_isshin_fight_follows_his_three_phases_and_both_animation_sets():
    from sekiro_analysis.gamelog import bosses

    (fight,) = fights.analyze(ISSHIN_LOG, bosses.ISSHIN)
    assert (fight.phase_reached, fight.won, fight.chain_mismatches) == (3, False, 0)
    failures = [(f.time_s, f.phase, f.sure, f.move, len(f.events)) for f in fight.failures]
    assert failures == [
        (23.63, 2, True, "counter-slash-sword-spear", 1),         # a100 3013
        (61.57, 2, True, "counter-slash-sword-spear", 1),
        (89.42, 2, True, "quad-shot", 1),                         # a gunshot: a projectile of a100 3018
        (111.77, 2, True, "quad-shot", 1),
        (130.07, 3, True, "lightning-sweep", 2),                  # a100 3055, both hits of one play
        (145.08, 3, True, "dragon-flash-two-shockwaves", 1),
        (148.73, 3, True, "leaping-slam", 1),
    ]
    # the lightning Wolf caught and sent back cost HP, but is no failure (castle Genichiro's rule)
    assert fight.reversals == 1
    assert {o.phase for o in fight.occurrences} == {1, 2, 3}


def test_a_tomoe_fight_counts_the_mortal_blade_by_the_action_that_hit():
    from sekiro_analysis.gamelog import bosses

    (fight,) = fights.analyze(TOMOE_LOG, bosses.TOMOE)
    assert [(f.type, f.phase, f.sure, f.move) for f in fight.failures] == [("damage", 1, True, "mortal-blade")]
    assert fight.chain_mismatches == 0


def test_a_wolf_animation_start_counts_each_play_once():
    """fights.started, shared with research/game_state/wolf_animations.py (V4 M8; review of 2026-12-12). In the Isshin
    excerpt an additive layer (AddBlendFace_4) covers the Mikiri follow-up 243511800 started at 45.249 s, which shows
    again at 46.267 s, 1.03 s into the same play: four plays, not five."""
    from sekiro_analysis.gamelog import bosses

    frames = fights.read_frames(ISSHIN_LOG, bosses.ISSHIN)
    starts = fights.wolf_starts(frames, 0, len(frames), {243511800})
    assert [round(frames[k][0], 3) for k, _ in starts] == [31.583, 45.249, 90.784, 102.617]


def test_started_reads_the_ring_of_updates():
    a, b = 243511800, 790040
    # an entry stays in the ring for a few frames: no new start
    assert fights.started([(a, 0.0, 0.017)], [(b, 0.0, 0.017), (a, 0.0, 0.017)]) == [b]
    # a restart that repeats an entry still in the ring counts (multisets, not sets)
    assert fights.started([(a, 0.0, 0.017)], [(a, 0.0, 0.017), (a, 0.0, 0.017)]) == [a]
    # the same animation twice in a row, the second while the first is still in the ring
    assert fights.started([(a, 0.3, 0.317)], [(a, 0.0, 0.017), (a, 0.3, 0.317)]) == [a]
    # only starts count (time before 0), not an entry that is new because its times moved on
    assert fights.started([(a, 0.0, 0.017)], [(a, 0.017, 0.033), (a, 0.0, 0.017)]) == []
    # several starts in one frame come out in one order, whatever the record's order
    jump = [(299020, 0.0, 0.017), (213100, 0.0, 0.017)]
    assert fights.started([], jump) == fights.started([], jump[::-1]) == [213100, 299020]

EXCERPTS = [(LOG, "genichiro-ashina"), (OWL_LOG, "owl-father"), (ISSHIN_LOG, "isshin-sword-saint"),
            (TOMOE_LOG, "genichiro-way-of-tomoe")]


@pytest.mark.parametrize("log,boss", EXCERPTS, ids=lambda x: x if isinstance(x, str) else x.stem)
def test_every_failure_is_traced_to_the_hits_of_its_events(log, boss):
    """V4 M8 step 2: every hit lies in its occurrence, every occurrence has one, and each failure is linked both ways to
    the hits its events fall to; every deflect, guard, Mikiri and lightning catch of Wolf's falls to a hit."""
    (fight,) = fights.analyze(log, boss)
    assert not fight.unmatched_responses
    assert {h.occurrence for h in fight.hits} == set(range(len(fight.occurrences)))
    assert [h.time_s for h in fight.hits] == sorted(h.time_s for h in fight.hits)
    for i, h in enumerate(fight.hits):
        o = fight.occurrences[h.occurrence]
        assert o.start_s - 0.02 <= h.time_s <= h.end_s <= o.end_s + 0.02     # a window left early ends with its play
        assert h.failure is None or i in fight.failures[h.failure].hits
    for n, f in enumerate(fight.failures):
        assert f.hits and not f.unmatched
        assert all(fight.hits[i].failure == n for i in f.hits)


def test_each_shot_of_a_volley_has_its_own_response():
    """Isshin's quad shot, twice in the excerpt: three shots deflected (the projectile deflect after the first), the
    fourth guarded at a cost. The cost belongs to the fourth shot, not the first (the shots take the contacts in order)."""
    from sekiro_analysis.gamelog import bosses

    (fight,) = fights.analyze(ISSHIN_LOG, bosses.ISSHIN)
    shots = [h for h in fight.hits if h.animation == 100003018]
    assert [(h.kind, h.number, h.response, h.outcomes) for h in shots] == 2 * [
        ("bullet", 1, "deflect", ("contact",)), ("bullet", 2, "deflect", ("contact",)),
        ("bullet", 3, "deflect", ("contact",)), ("bullet", 4, "guard", ("damage",))]
    assert [h.wolf[0][0] for h in shots[:3]] == [50130101, 50130000, 50130000]
    assert all(fight.failures[h.failure].move == "quad-shot" for h in shots if h.failure is not None)
    assert [h.failure is not None for h in shots] == 2 * [False, False, False, True]


def test_a_shot_dodged_in_a_volley_takes_no_contact():
    """The owner's 12-09 test video at 6:24 and 11:28.5: three shots deflected, the last dodged. A shot dodged in the
    middle of a volley leaves its contact to the next one."""
    from sekiro_analysis.gamelog import responses

    def volley():
        return [{"kind": "bullet", "t0": t, "t1": t + 0.03, "anim": 100003018, "occ": 0, "play_t": 0.0,
                 "moves": {"quad-shot"}, "contacts": [], "number": n} for n, t in enumerate((10.0, 10.23, 10.43, 10.7), 1)]

    shots = volley()
    assert responses.assign(shots, [{"t": t + 0.1, "kind": "deflect", "anim": 50130000} for t in (10.0, 10.23, 10.43)]) == []
    assert [len(h["contacts"]) for h in shots] == [1, 1, 1, 0]
    shots = volley()
    assert responses.assign(shots, [{"t": t + 0.1, "kind": "deflect", "anim": 50130000} for t in (10.0, 10.23, 10.7)]) == []
    assert [len(h["contacts"]) for h in shots] == [1, 1, 0, 1]
    # the step he started after the last shot was fired, before it arrived: GroundStep_R
    timeline = [(10.33, 50130000), (10.77, 213304)]
    assert responses.doing(timeline, [t for t, _ in timeline], 10.7, 10.8) == ("dodge", None, (213304, 10.77))
    assert responses.doing(timeline, [t for t, _ in timeline], 10.7, 10.75) == (None, None, None)


def test_shots_of_two_plays_are_matched_by_when_they_can_have_arrived():
    """A shot that flies straight is there within 0.35 s in every local log; only a thrown bomb takes a second. Castle
    Genichiro's arrow 3034, then 3036 a second later (2026-11-30 test, fight 2 at 70.93 s): hit 0.02 s after the second, the
    damage was the first one's, whose play came first. Owl's bomb 3010, then his shuriken 3018 (2026-12-03, fight 3): the
    shuriken deflected 0.09 s after it was thrown was the bomb's, 1.42 s before."""
    from sekiro_analysis.gamelog import responses

    def given(shots, *moments):
        hits = [{"kind": "bullet", "t0": t, "t1": t, "anim": anim, "occ": play, "play_t": float(play), "moves": set(), "contacts": []}
                for play, anim, t in shots]
        assert responses.assign(hits, [{"t": t, "kind": "damage", "anims": {a for _, a, _ in shots}} for t in moments]) == []
        return [[c["t"] for c in h["contacts"]] for h in hits]

    assert given([(1, 3034, 10.0), (2, 3036, 11.0)], 11.02) == [[], [11.02]]
    assert given([(1, 3010, 10.0), (2, 3018, 11.33)], 11.42) == [[], [11.42]]
    assert given([(1, 3034, 10.0), (2, 3036, 11.0), (2, 3036, 11.27)], 10.05, 11.1, 11.37) == [[10.05], [11.1], [11.37]]
    assert given([(1, 3010, 10.0), (2, 3018, 10.5)], 11.15) == [[11.15], []]       # no shuriken flies 0.65 s
    assert given([(1, 3010, 10.0)], 11.15) == [[11.15]]                     # the bomb alone: as before
    assert given([(1, 3010, 10.0), (2, 3018, 11.0)], 11.08, 11.2) == [[11.2], [11.08]]      # each its own


def test_each_hit_keeps_the_guard_press_behind_it():
    """Wolf's guard-raise animation tells which press it was; the window it opens is in his TAE (0.2 s for the first press,
    0.1 s when pressed again soon after). The Isshin excerpt's quad shots: the last shot guarded at a cost came 0.13 and
    0.15 s after a second press, past its shortened window."""
    from sekiro_analysis.gamelog import bosses, responses

    (fight,) = fights.analyze(ISSHIN_LOG, bosses.ISSHIN)
    shots = [h for h in fight.hits if h.animation == 100003018]
    last = [(h.press, h.press_s, h.press_window) for h in shots if h.number == 4]
    assert last == [(50203005, 0.133, False), (50203005, 0.15, False)]
    assert shots[0].press in responses.PRESSES and shots[0].press_window          # the first shot deflected in time
    assert all(h.press is not None for h in fight.hits if h.response in ("deflect", "guard"))


def test_a_deflect_pressed_again_in_the_frame_of_the_hit_is_a_guard():
    """The 12-09 test video at 7:40.9 (owner, 2026-12-12): the first press's window had lapsed, the second press came in
    the frame the hit landed. The game took a guard's HP, posture and sound; the animation was a deflect's."""
    from sekiro_analysis.gamelog import responses

    def read(timeline, t):
        press, earlier = responses.press_before(timeline, [x for x, _ in timeline], t)
        return press, earlier, responses.pressed_in_frame(press, t)

    press, earlier, again = read([(10.0, 50203000), (10.234, 50203005)], 10.234)
    assert press == (50203005, 10.234, True) and earlier == (50203000, 10.0) and again
    assert read([(9.0, 50203000), (9.4, 50203010), (10.234, 50203000)], 10.234)[2]     # what came before does not matter
    assert not read([(10.0, 50203000)], 10.15)[2]                            # one press, in its window
    assert read([(10.0, 50203000), (10.05, 50203010)], 10.15)[:2] == (None, None)   # let go before the hit
    assert read([(10.0, 50203000), (10.1, 50203005), (10.15, 50203006), (10.2, 50203007)], 10.21)[0][2] is False
    # the deflect with damage the game plays then (12-09 test video 18:43.1, owner 2026-12-12) is a deflect's animation
    assert responses.wolf_classes()[50130300][:2] == ("HardDeflectDmgLarge", "deflect")


def test_wolfs_posture_tells_a_guard_pressed_in_the_frame_of_the_hit():
    """Owner, 2026-12-16: a guard costs twice a deflect's posture, and with Kuro's Charm no HP. Castle Genichiro's 3000
    has AtkStam 9; one AtkStam costs 4.0 on the owner's main save, so a deflect of it costs 36 and a guard 72. Where the
    posture cannot tell, the HP does, for an attack whose damage a deflect stops."""
    from sekiro_analysis.gamelog import responses

    assert responses.stam_of({"boss": "genichiro-ashina", "char": "c7100", "anim": 3000, "number": 1}) == {9}

    def again(lost, cost_hp, scale=4.0, physical_only=True, left=50):
        return responses.repressed({"lost": lost, "left": left, "stam": {9}, "cost_hp": cost_hp,
                                    "physical_only": physical_only}, scale)

    assert again(72, cost_hp=False) == ("guard", "posture")         # a guard's posture with the charm: no HP lost
    assert again(36, cost_hp=True, physical_only=False) == ("deflect", "posture")  # the Mortal Blade's magic let through
    assert again(36, cost_hp=True) == ("deflect", "posture")        # the posture outweighs the HP
    # 1.4 times: in neither range; no HP lost proves no deflect, a guard costs none with the charm (plan item 30)
    assert again(50, cost_hp=False) == ("deflect", "unsettled")
    assert again(0, cost_hp=True, scale=None) == ("guard", "hp")    # no scale in this fight: the HP
    assert again(0, cost_hp=True, scale=None, physical_only=False) == ("deflect", "unsettled")
    assert again(0, cost_hp=False, scale=None) == ("deflect", "unsettled")
    assert again(72, cost_hp=False, left=None) == ("deflect", "unsettled")     # no fall recorded tells nothing
    assert responses.by_posture(30, 0, {9}, 4.0) is None        # a deflect that emptied his posture lost less: unknown


def test_the_posture_scale_is_calibrated_on_each_fights_own_deflects():
    """settle() (plan item 30, owner 2026-12-19): the median over one fight's deflects of melee hits with one AtkStam,
    pressed earlier; at least five; a fight with fewer has no scale and borrows none, from another fight or a model; what
    other fights hold, in any order, changes nothing of it. Every candidate keeps how it was settled."""
    from sekiro_analysis.gamelog import responses

    def hit(unit=None, repress=None):
        h = {"response": "deflect", "flags": []}
        if unit is not None:
            h["_unit"] = unit
        if repress is not None:
            h["_repress"] = dict(repress)
        return h

    candidate = {"lost": 70, "left": 50, "stam": {9}, "cost_hp": False, "physical_only": True}
    five = [hit(3.44), hit(3.43), hit(3.45), hit(3.44), hit(3.46), hit(repress=candidate)]
    assert responses.settle([five]) == [3.44]
    assert five[-1]["response"] == "guard" and five[-1]["flags"] == ["repress"] and five[-1]["repress"] == "posture"
    assert all(k not in h for h in five for k in ("_unit", "_repress"))
    for n in (0, 4):                                        # too few: no scale, the HP (none lost), not verified
        few = [hit(3.44) for _ in range(n)] + [hit(repress=candidate)]
        assert responses.settle([few]) == [None]
        assert few[-1]["response"] == "deflect" and few[-1]["flags"] == [] and few[-1]["repress"] == "unsettled"
    # another fight's deflects lend it nothing, wherever they come and whatever their save
    for others in ([[hit(4.0) for _ in range(9)]], [[hit(3.44) for _ in range(9)], [hit(4.0)]], []):
        few = [hit(3.44), hit(repress=candidate)]
        scales = responses.settle([*others, few])
        assert scales[-1] is None and few[-1]["repress"] == "unsettled" and few[-1]["response"] == "deflect"
    lost_hp = [hit(repress={**candidate, "cost_hp": True})]
    assert responses.settle([lost_hp]) == [None] and lost_hp[0]["response"] == "guard" and lost_hp[0]["repress"] == "hp"
    decided = [{"response": "guard", "flags": ["died"], "_repress": dict(candidate)}]       # another rule came first
    responses.settle([decided])
    assert decided[0]["repress"] == "other" and decided[0]["flags"] == ["died"]


def test_no_fall_recorded_is_not_an_empty_posture():
    """Plan item 30: posture_at() without a fall says nothing of what was left."""
    from sekiro_analysis.gamelog import responses

    assert responses.posture_at([], [], 1.0) == (0, None)
    assert responses.posture_at([(1.0, 60, 0)], [1.0], 1.0) == (60, 0)           # a fall that emptied it
    assert responses.by_posture(36, None, {9}, 4.0) is None


def test_a_deflect_at_a_full_posture_bar_is_no_posture_break():
    """Owner, 2026-12-19: a deflect never breaks Wolf's posture, even with the bar full (his posture value 0). A break is
    his break animation (BREAK_ANIMS), or a blow's with the refill, never the value alone."""
    from sekiro_analysis.gamelog import fights

    frames = []
    for k in range(180):
        t = k / 60
        deflect = [(50130100, round(t - 1.0, 4), round(t - 1.0 + 1 / 60, 4))] if t >= 1.0 else []
        frames.append((t, (1120, 0, 420, deflect), {}))         # the bar full all along, a deflect at 1.0 s
    assert fights.break_starts(frames, 0, len(frames)) == []
    assert fights.refill_times(frames, 0, len(frames)) == []


def test_the_lightning_share_is_of_the_hp_after_the_placeholder():
    """Plan item 30 (GPT's boundary case): castle Genichiro's phase 3 spawns with a placeholder HP (23371) for about 1.4 s
    before his own (21087). A strike of 2200 is 10.4% of 21087, a strike; of 23371 it would be 9.4%, none."""
    from sekiro_analysis.gamelog import bosses, fights

    def run(placeholder, lost=2200):
        frames, chr_ = [], "0x7ff4aa3f9c00"
        for k in range(600):                                    # 10 s
            t = k / 60
            hp = placeholder if t < 1.4 else (21087 if t < 8.0 else 21087 - lost)
            wolf = [(50308900, round(t - 7.75, 4), round(t - 7.75 + 1 / 60, 4))] if t >= 7.75 else []
            frames.append((t, (1120, 420, 420, wolf), {"c7110": (chr_, hp, [])}))
        return fights.reversal_strikes(frames, 0, len(frames), bosses.GENICHIRO)

    assert [round(lost) for _, lost in run(23371)] == [2200]
    assert [round(lost) for _, lost in run(21087)] == [2200]
    assert run(23371, lost=1800) == []                         # 8.5%: a blow of his own
    assert fights.reversal_strikes([(t / 60, (1120, 420, 420, []), {"c7110": ("x", 21087 - 3000 * (t == 60), [])})
                                    for t in range(120)], 0, 120, bosses.GENICHIRO) == []    # in the placeholder time


def test_a_press_right_after_a_deflect_is_the_layer_and_the_guard_raised_from_it():
    """Pressed within 0.3 s of a deflect, guard plays AddHardDeflectGuard (299060) over it; 0.3 s into the deflect the game
    raises the guard (50203002) from that press, with no new one (c0000_transition.hks, owner 2026-12-13). The layer is
    the press; each of the two opens a perfect-deflect window."""
    from sekiro_analysis.gamelog import responses

    def read(timeline, t):
        return responses.press_before(timeline, [x for x, _ in timeline], t)

    chain = [(10.0, 50203000), (10.1, 50130102), (10.2, 299060), (10.417, 50203002)]
    assert read(chain[:3], 10.4) == ((299060, 10.2, True), (50203000, 10.0))            # 0.2 s, in the layer's 0.3 s
    press, earlier = read(chain, 10.417)                                    # the guard raised in the frame of the hit
    assert press == (299060, 10.2, True) and earlier == (50203000, 10.0)
    assert not responses.pressed_in_frame(press, 10.417)                   # ... is no press in that frame
    assert read(chain, 10.6)[0] == (299060, 10.2, True)                     # the window of the guard raised after it
    assert read(chain, 10.7)[0] == (299060, 10.2, False)
    assert read([(10.0, 299060), (11.0, 50203000)], 11.05)[0] == (50203000, 11.0, True)         # later: a new press
    let_go = [(9.0, 50203000), (9.8, 299060), (9.9, 50203010), (10.0, 50203000)]    # let go in between: a new press too
    press, earlier = read(let_go, 10.0)
    assert press == (50203000, 10.0, True) and earlier == (299060, 9.8)
    assert responses.pressed_in_frame(press, 10.0)                         # ... in the frame of the hit
    assert responses.is_layer(299060)                                       # evidence of the press, no action of his


def test_a_deflect_that_empties_the_bosss_posture_is_a_deflect():
    """Owner, 2026-12-13 (plan_m8.md item 17). The Isshin excerpt's first hit: guard raised 0.13 s before 3003 met him at
    3.23 s, Isshin's posture 25 -> 0, Wolf's 310 -> 250 (a deflect of it costs 60, a guard 120), then 242510100 and, as the
    same deathblow, 242510110. The deathblow at 121 s follows an attack of his and is no contact."""
    from sekiro_analysis.gamelog import bosses, responses

    (fight,) = fights.analyze(ISSHIN_LOG, bosses.ISSHIN)
    first = fight.hits[0]
    assert (first.animation, first.number, first.response, first.outcomes) == (3003, 1, "deflect", ("contact",))
    assert first.flags == ("broke",) and [a for a, _ in first.wolf] == [242510100] and first.press_window
    assert sum("broke" in h.flags for h in fight.hits) == 1
    assert responses.wolf_class(242510100) == "deathblow"                   # it stays one
    assert {responses.wolf_class(a) for a in (50190500, 50190501, 50190502)} == {"deflect"}


def test_a_deathblow_is_read_as_a_deflect_only_where_nothing_else_fits():
    from sekiro_analysis.gamelog import responses

    def read(timeline, *windows, contacts=()):
        hits = [{"kind": kind, "t0": a, "t1": b, "contacts": [{"kind": c, "t": a} for c in contacts]} for kind, a, b in windows]
        before = len(contacts)
        responses.deflect_deathblows(hits, timeline, [t for t, _ in timeline])
        return [len(h["contacts"]) - before for h in hits]

    slash, deathblow = ("attack", 10.0, 10.07), (10.08, 242510100)
    press = (9.95, 50203000)
    assert read([press, deathblow, (10.7, 242510110)], slash) == [1]         # its second half is not counted again
    assert read([deathblow], slash) == [0]                                   # no guard: an attack of his, say
    assert read([(9.7, 50203000), deathblow], slash) == [0]                  # its window has closed
    assert read([press, (10.0, 50203010), deathblow], slash) == [0]          # let go
    assert read([press, (10.08, 242500000)], slash) == read([press, (10.08, 227511100)], slash) == [0]     # other deathblows
    assert read([press, (10.08, 228511500)], slash) == [0]                   # after a kick
    assert read([press, deathblow]) == [] and read([press, deathblow], ("attack", 10.4, 10.5)) == [0]      # no hit there
    assert read([press, deathblow], ("bullet", 10.0, 10.0)) == [0]           # a shot costs the boss no posture
    assert read([press, deathblow], slash, ("attack", 10.1, 10.2)) == [0, 0]         # two hits it could be
    for already in ("deflect", "guard", "mikiri", "hit"):
        assert read([press, deathblow], slash, contacts=[already]) == [0]    # counted already, or it struck him
    assert read([press, deathblow], slash, contacts=["damage"]) == [1]       # an attack a deflect does not stop whole


def test_a_guard_raised_without_a_verdict_is_guard_up():
    """The 12-09 test video at 5:58.0 (owner, 2026-12-12): Wolf pressed guard 0.14 s before Isshin's 3011 and let go
    0.17 s after its window opened; it did not reach him. Letting go before the window opened is no guard."""
    from sekiro_analysis.gamelog import responses

    def doing(timeline, start, end):
        return responses.doing(timeline, [t for t, _ in timeline], start, end)[0]

    assert doing([(9.17, 400), (9.86, 50203000), (10.17, 50203010)], 10.0, 10.13) == "guard_up"
    assert doing([(9.5, 50203000), (9.9, 50203010)], 10.0, 10.13) is None              # let go before
    assert doing([(9.5, 50203000), (9.8, 213304)], 10.0, 10.13) == "dodge"             # the latest action counts
    assert doing([(8.5, 50203000)], 10.0, 10.13) is None                               # longer ago than GUARD_LEAD
    assert doing([(9.5, 50203000), (9.7, 100202)], 10.0, 10.13) is None                 # struck since: guard down
    # only the latest action counts (review of 2026-12-12): the Tomoe excerpt's 3092 hit 4 came 0.43 s after his back
    # step, which had followed a press and a deflect; the step is too old, and the press does not take over
    assert doing([(17.5, 50203002), (17.566, 50130102), (17.949, 213302)], 18.382, 18.483) is None
    assert doing([(9.5, 50203000), (9.7, 50130102)], 10.0, 10.13) == "guard_up"         # a deflect keeps the guard up
    assert doing([(9.5, 50203000), (9.7, 400)], 10.0, 10.13) is None                    # he ran: no guard
    # contact with a raised guard draws the game's verdict (owner, 2026-12-12): a broken guard is a guard
    assert {responses.wolf_classes()[a][0] for a in responses.GUARD_BREAKS if a in responses.wolf_classes()} == {
        "DeflectGuardBreak", "AirDeflectGuardBreak"}


def test_getting_up_with_a_step_is_a_dodge():
    """The owner's M8 test of 2026-12-16, castle fight 2, 3092 hit 7 (owner, 2026-12-16): broken and struck down, Wolf
    got up with a step 0.33 s before the hit (StandStepFromDown_FaceDown_R). It is the step button pressed while he lay:
    c0000_transition.hks (_execDamageStep) answers the step or jump button with this step while he lies or reels.
    Getting up on his own (WakeUp) is no response."""
    from sekiro_analysis.gamelog import responses

    def doing(timeline, start, end):
        return responses.doing(timeline, [t for t, _ in timeline], start, end)[0]

    assert doing([(9.0, 190000), (9.6, 191000), (10.0, 206123)], 10.33, 10.46) == "dodge"
    assert doing([(9.6, 100202), (10.0, 206100)], 10.33, 10.46) == "dodge"      # a step out of a hit reaction
    assert doing([(9.6, 100311), (10.0, 100321)], 10.33, 10.46) is None         # getting up on his own
    table = responses.wolf_classes()
    steps = {a for a, (state, _, _) in table.items() if "StepFrom" in state}
    assert steps >= {206100, 206101, 206110, 206111, 206112, 206113, 206120, 206121, 206122, 206123}
    assert {table[a][1] for a in steps} == {"step"}
    assert {cls for state, cls, _ in table.values() if "WakeUp" in state} == {"recovery"} and table[100321][1] == "recovery"


def test_guard_animations_no_earlier_log_had_are_guards():
    """The owner's M8 test of 2026-12-16, castle fight 1, 3023 hit 1 (owner, 2026-12-16): Wolf guarded the arrow just
    after letting go of the guard, and the game played StandDeflectEasyExLarge (50120700), which no earlier log had. It
    cost 30% of the HP an unguarded 3023 costs and posture twice its deflect's, and did not knock him down: a guard. The
    five other StandDeflectEasy animations no log has shown yet are guards too."""
    from sekiro_analysis.gamelog import responses

    added = (50120100, 50120103, 50120200, 50120203, 50120204, 50120700)
    assert {a: responses.wolf_class(a) for a in added} == dict.fromkeys(added, "guard")
    assert all(responses.wolf_classes()[a][0].startswith("StandDeflectEasy") for a in added)


def test_every_animation_a_boss_fight_can_have_is_classed():
    """The completeness review of Wolf's animations (owner, 2026-12-16): the table has every animation of the game's files
    a boss fight can have (1704 of 2327), each with a class; the scenes no boss fight has, the non-combat states and cut
    scenes, and what the game cannot play are left out. Every item Wolf can use is in, whatever the scene (owner,
    2026-12-17: 37 more, the Homeward Idol's among them); not the leftovers no item of Sekiro's uses."""
    from sekiro_analysis.gamelog import responses

    table = responses.wolf_classes()
    assert len(table) >= 1741 and not {cls for _, cls, _ in table.values()} & {"unknown", "unused", ""}
    assert not [s for s, c, _ in table.values() if c != "item" and any(k in s for k in ("Swim", "Dive", "Hang", "Eavesdrop", "Telescope"))]
    items = {a for a, (_, c, _) in table.items() if c == "item"}
    assert {251500, 251510, 250900, 250400, 251900, 250700, 251700} <= items      # Homeward Idol, sugar, Bite Down...
    assert not {711500, 711600, 900030} & set(table)                               # ItemBloodMessage..., ItemDebug0
    cls = {a: c for a, (_, c, _) in table.items()}
    assert cls[50132102] == "deflect" and cls[50122102] == "guard"                    # in the air: AirDeflectHard/EasySmall
    assert cls[50190500] == cls[50190502] == "deflect"                                 # HardDeflectStagger_F, _R, as _L
    assert cls[199201] == "grabbed"                                                    # ThrowDef: the Guardian Ape's grab
    arts = {a: tool for a, (s, c, tool) in table.items() if c == "combat_art"}
    assert len({t for t in arts.values()}) == 11 and all(t == a // 100_000 for a, t in arts.items())
    umbrella = {a: (c, tool) for a, (s, c, tool) in table.items() if a // 1_000_000 == responses.UMBRELLA}
    assert umbrella[76405300] == ("deflect", 764) and umbrella[76405210] == ("guard", 764)
    assert umbrella[76405400] == ("posture_break", 764) and umbrella[76405010] == ("guard_input", 764)
    assert {50139920, 50129900, 50129920} <= responses.REPARTITION                    # each enemy's Repartition


def test_a_press_is_read_from_the_tae_with_its_window():
    """The guard presses come from Wolf's TAE (owner, 2026-12-16): the perfect-deflect window each opens, from its start;
    raising the guard out of a hit reaction opens it from 0.5 to 0.7 s; the fourth press of a mash opens none; the
    umbrella's guard is a press too, its tool 764."""
    from sekiro_analysis.gamelog import responses

    assert responses.PRESSES[50203000] == (0.0, 0.2) and responses.PRESSES[50203007] is None
    assert responses.PRESSES[50206200] == (0.5, 0.7) and responses.PRESSES[responses.REPRESS] == (0.0, 0.3)
    timeline = [(10.0, 50206200)]
    times = [10.0]
    assert responses.press_before(timeline, times, 10.3)[0] == (50206200, 10.0, False)     # not open yet
    assert responses.press_before(timeline, times, 10.6)[0] == (50206200, 10.0, True)
    assert responses.press_before(timeline, times, 10.8)[0] == (50206200, 10.0, False)     # closed again
    assert responses.action(76405010) == ("guard_up", 764) and responses.action(50203000) == ("guard_up", None)


def test_a_combat_art_is_a_response_of_its_own():
    """Owner, 2026-12-16 (a tester's logs: two combat arts, about 100 starts): a combat art (SpecialAttack) is its own
    response, with its ID range, counted like an attack; it was an attack before, the owner's 1103 included."""
    from sekiro_analysis.gamelog import responses

    def doing(timeline, start, end):
        return responses.doing(timeline, [t for t, _ in timeline], start, end)[:2]

    arts = {a: (state, cls, art) for a, (state, cls, art) in responses.wolf_classes().items() if "SpecialAttack" in state}
    assert {cls for _, cls, _ in arts.values()} == {"combat_art"} and {art for *_, art in arts.values()} >= {1023, 1063, 1103}
    assert all(art == a // 100_000 for a, (_, _, art) in arts.items())
    assert doing([(9.5, 213301), (9.8, 102316000)], 10.0, 10.1) == ("combat_art", 1023)
    assert doing([(8.9, 110316700)], 10.0, 10.1) == (None, None)                      # longer ago than ATTACK_LEAD
    assert doing([(9.5, 102316000), (9.8, 50300000)], 10.0, 10.1) == ("attack", None)  # the latest action counts


def test_a_mikiri_that_empties_the_posture_is_a_mikiri():
    """Owner, 2026-12-16 (a tester's Isshin logs, three times): Wolf's Mikiri emptied Isshin's posture and the deathblow
    started at once (…511100, Isshin playing 13100, 'Mikiri'd'): a Mikiri, as a perfect deflect that empties the posture
    is a deflect (item 17)."""
    from sekiro_analysis.gamelog import responses

    found = {a: cls for a, (_, cls, _) in responses.wolf_classes().items() if a % 1_000_000 == 511100 and a >= 200_000_000}
    assert 242511100 in found and set(found.values()) == {"mikiri"}


def test_a_guard_whose_chip_damage_killed_is_a_guard():
    """Owner, 2026-12-16 (a tester's castle fight): 17 HP left, Wolf guarded Genichiro's 3015 and its chip damage killed
    him; his death animation replaced the guard's, and Genichiro played 9700 (an attack of his guarded) in that frame."""
    from sekiro_analysis.gamelog import responses

    def frame(t, *anims):
        return (t, None, {"c7100": ("c7100", 1000, [(a, 0.0, 0.016) for a in anims])})

    frames = [frame(39.80, 3015), frame(39.85, 9700), frame(39.87), frame(40.50, 8600), frame(41.00, 9701)]
    guarded = responses.guarded_reactions(frames, 0, len(frames))
    assert guarded == [(39.85, "c7100"), (41.00, "c7100")]                  # 8600 is to a deflected attack
    assert responses.guard_that_killed("c7100", 39.853, {"damage", "death"}, [], guarded)
    assert not responses.guard_that_killed("c7100", 39.853, {"damage"}, [], guarded)             # he did not die
    assert not responses.guard_that_killed("c7110", 39.853, {"damage", "death"}, [], guarded)     # another character
    assert not responses.guard_that_killed("c7100", 40.2, {"damage", "death"}, [], guarded)       # not that moment
    assert not responses.guard_that_killed("c7100", 39.853, {"death"}, [{"kind": "deflect"}], guarded)


def test_a_hit_is_timed_by_the_frames_of_its_play():
    """The Isshin log of 2026-12-04 was paused for 8 s with his 3045 at 0.9 s: its shot came 8 s later than its start
    plus the window's offset."""
    from types import SimpleNamespace

    from sekiro_analysis.gamelog import responses

    times, at = [], []
    for k in range(60 * 12):
        t = k / 60
        times.append(t)
        at.append(min(t, 0.9) if t < 9.0 else 0.9 + (t - 9.0))
    src = SimpleNamespace(frames=[(t, None, {}) for t in times], active=[{3045: a} for a in at])
    play = {"id": 3045, "sf": 0, "ef": len(times) - 1, "last": at[-1]}
    assert responses.crossing(src, play, 0.5) == pytest.approx(0.5, abs=1 / 60)
    assert responses.crossing(src, play, 2.0667) == pytest.approx(9.0 + 2.0667 - 0.9, abs=1 / 60)


def test_lightning_caught_is_a_response_and_its_cost_no_failure(fight):
    """The castle excerpt: three lightnings sent back from a jump (the owner's rule: their HP is no failure) and one
    sent back with the Sakura Dance, which cost nothing; the late jump into the lightning smash, a hit and then the
    shock, is one failure."""
    caught = [h for h in fight.hits if h.response == "lightning"]
    assert [(h.animation, h.outcomes, h.failure, h.flags) for h in caught] == [
        (3039, ("damage",), None, ()), (3039, ("damage",), None, ()), (3039, ("contact",), None, ("art",)),
        (3042, ("damage",), None, ())]
    smash = fight.hits[fight.failures[0].hits[0]]
    assert (smash.animation, smash.response, smash.outcomes) == (3043, "jump", ("damage",))
    assert [e for e, _ in smash.events] == ["damage", "damage"]
    killed = fight.hits[fight.failures[1].hits[0]]
    # his air attacks were over: he had started running 0.05 s before (only the latest action counts)
    assert (killed.animation, killed.response, killed.outcomes) == (3000, "none", ("damage", "death"))


def test_a_lightning_sent_back_with_the_sakura_dance(fight):
    """Review of 2026-12-12: at 42.816 s of the castle excerpt Wolf starts the Sakura Dance, the lightning meets him
    (only the additive layer AddDamageStart_F shows it, which the actions leave out but the contacts keep), and Genichiro
    is struck by it 1.3 s later. A lightning reversal with no HP lost; the layer alone would not make it one."""
    (h,) = [h for h in fight.hits if abs(h.time_s - 42.816) < 0.01]
    assert (h.response, h.outcomes, h.flags) == ("lightning", ("contact",), ("art",))
    assert {a for a, _ in h.wolf} >= {110316700, 100002}         # GroundSpecialAttackJumpReady, AddDamageStart_F


def test_a_catch_takes_the_damage_of_its_throw():
    """Owl's Mikiri Counter: the catch (3041) is the hit; the throw that follows it (4110) has no hit of its own, and
    its damage and the death are the catch's."""
    from sekiro_analysis.gamelog import bosses

    (fight,) = fights.analyze(OWL_LOG, bosses.OWL_FATHER)
    assert not [h for h in fight.hits if h.animation == 4110]
    (catch,) = [fight.hits[i] for i in fight.failures[0].hits]
    # the counter catches Wolf's thrust: he was attacking (owner, 2026-12-12: an attack is a response)
    assert (catch.animation, catch.response, catch.outcomes) == (3041, "attack", ("damage", "death"))
    assert [e for e, _ in catch.events] == ["damage", "damage", "death"]
    assert [a for a, _ in catch.wolf] == [50313001, 221600120]        # his step attack (GroundStepAttack_F), grabbed


def test_floating_passage_hit_by_hit_and_the_repartition():
    """The Tomoe excerpt: Floating Passage 3068 -> 3092, 2 + 7 hits. The seventh, deflected perfectly, plays the
    Repartition (owner, 2026-12-12: a deflect, and both sides recoil)."""
    from sekiro_analysis.gamelog import bosses

    (fight,) = fights.analyze(TOMOE_LOG, bosses.TOMOE)
    passage = [h for h in fight.hits if h.animation in (3068, 3092)]
    assert [(h.animation, h.number, h.response) for h in passage] == [
        (3068, 1, "deflect"), (3068, 2, "deflect"), (3092, 1, "deflect"), (3092, 2, "deflect"), (3092, 3, "dodge"),
        (3092, 4, "none"), (3092, 5, "deflect"), (3092, 6, "deflect"), (3092, 7, "deflect")]
    assert passage[-1].outcomes == ("both_recoil",) and passage[-1].wolf[0][0] == 50139910
    assert len({h.occurrence for h in passage}) == 1


def test_tomoe_is_beaten_once_his_deathblow_marker_is_gone_even_at_1_hp():
    """The final fight keeps him immortal: his last deathblow leaves 1 HP, then Isshin takes over (owner, 2026-12-09)."""
    from types import SimpleNamespace

    from sekiro_analysis.gamelog import bosses

    def won(boss, tomoe_hp, wolf_hp):
        model = boss.winner
        frames = [(k / 60, (w, 100, 100, []), {model: ("0x1", h, [])}) for k, (h, w) in enumerate(zip(tomoe_hp, wolf_hp))]
        return fights.is_won(frames, SimpleNamespace(boss=boss, phase=[boss.phases[-1][2]] * len(frames)))

    assert won(bosses.TOMOE, [9000, 4000, 1, 1, 1], [800, 800, 800, 800, 800])          # marker gone, Wolf alive
    assert won(bosses.TOMOE, [9000, 4000, 0, 0, 0], [800, 800, 800, 800, 800])          # his Reflection: 0 HP
    assert not won(bosses.TOMOE, [9000, 4000, 1, 1, 1], [800, 800, 800, 300, 0])       # Wolf died before the deathblow
    assert not won(bosses.TOMOE, [9000, 1, 5000, 4000, 4000], [800, 800, 800, 800, 800])   # 1 HP, then back up
    assert not won(bosses.TOMOE, [9000, 4000, 3000, 2000, 2000], [800, 800, 800, 800, 800])
    # every other boss still needs 0 HP
    assert not won(bosses.GENICHIRO, [9000, 4000, 1, 1, 1], [800, 800, 800, 800, 800])
    assert not won(bosses.ISSHIN, [9000, 4000, 1, 1, 1], [800, 800, 800, 800, 800])
    assert [b.slug for b in bosses.BOSSES.values() if b.win_at_one] == ["genichiro-way-of-tomoe"]

def test_tomoes_rules_by_context():
    from sekiro_analysis.gamelog import bosses

    def move(anim, entries, prev):
        return [m["slug"] for m in attribution.moves_of_hit("c7110", anim, entries, 1, prev, bosses.TOMOE)[0]]

    # 3003 opening Act41 (T-02: 3003 -> 3045 -> 3085) is Slash into Back Kick; inside the slash combo it is the combo
    assert move(3003, ["T-02"], None) == ["two-hit-combo"]
    assert move(3003, ["T-01"], 3002) == ["slash-combo"]
    # the perilous sweep 3067 after the jumping smash 3030 is the perilous follow-up, on its own it is the sweep
    assert move(3067, ["T-17"], 3030) == ["perilous-attack-follow-up"]
    assert move(3067, ["T-24"], 3100) == ["perilous-sweep"]


def event(key, t, kind, move, chain, **more):
    """An event as fights.wolf_events() gives it, with the one move that hit."""
    moves = {move: {"slug": move, "zh": move, "en": move}} if move else {}
    return {"key": key, "t": t, "time_s": f"{t:.2f}", "type": kind, "phase": 2,
            "ans": {"hits": [], "anims": [], "entries": set(), "moves": moves, "plays": [], "chains": {chain}, "flags": []}, **more}


def test_owls_stomp_after_a_posture_break_is_a_failure_of_its_own():
    from sekiro_analysis.gamelog import bosses

    events = [
        event("e0", 10.0, "damage", "backflip-shuriken", 1), event("e1", 10.1, "posture_break", "backflip-shuriken", 1),
        event("e2", 11.0, "damage", "slash-combo", 2),             # a hit while staggered joins the break
        event("e3", 11.5, "damage", "stomp-deathblow", 3), event("e4", 11.8, "damage", "stomp-deathblow", 3),
    ]
    death = {"key": "e5", "t": 11.8, "time_s": "11.80", "type": "death", "phase": 2, "linked": "e4"}

    rows = attribution.merge([*events, death], bosses.OWL_FATHER)
    assert [(r["type"], r["move"], r["events"]) for r in rows] == [
        ("posture_break", "backflip-shuriken", "e0 e1 e2"),
        ("death", "stomp-deathblow", "e3 e5 e4"),                   # at the same moment the death comes first
    ]
    # castle Genichiro keeps the rule without exceptions: everything in the window joins the break
    assert [r["events"] for r in attribution.merge([*events, death])] == ["e0 e1 e2 e3 e5 e4"]


def test_a_fight_is_won_only_in_the_last_phase():
    """The owner's rule (2026-12-03): the HP is empty and no deathblow is left, so 0 HP in an earlier phase is no win."""
    from sekiro_analysis.gamelog import bosses

    wolf = (1120, 420, 420, [])
    hp = [21054] * 80 + [0] * 30 + [1] * 30 + [18738] * 80
    frames = [(k / 60, wolf, {"c5060": ("0x1", h, [])}) for k, h in enumerate(hp)]
    assert not fights.is_won(frames, fights.LogOverlay("f", frames, bosses.OWL_FATHER))
    frames += [((len(frames) + i) / 60, wolf, {"c5060": ("0x1", 0, [])}) for i in range(30)]
    assert fights.is_won(frames, fights.LogOverlay("f", frames, bosses.OWL_FATHER))


def test_the_site_takes_fights_of_the_bosses_the_analysis_knows():
    from app.services.companion_service import DEFAULT_FIGHT_BOSS, FIGHT_BOSSES
    from sekiro_analysis.gamelog import bosses

    assert set(FIGHT_BOSSES) == set(bosses.BOSSES)
    assert DEFAULT_FIGHT_BOSS == bosses.GENICHIRO.slug       # apps before 0.3.0 name no boss


def test_a_boss_the_analysis_does_not_know_is_an_error():
    with pytest.raises(KeyError):
        fights.analyze(LOG, "guardian-ape")


@pytest.fixture(scope="module")
def fight():
    found = fights.analyze(LOG)
    assert len(found) == 1
    return found[0]


def test_the_fight(fight):
    assert VERSION == "log-v2"
    assert fight.from_log_start and not fight.won
    assert fight.phase_reached == 3
    assert fight.duration_s == pytest.approx(56.98, abs=0.01)
    assert fight.chain_mismatches == 0


def test_lightning_sent_back_in_the_air_is_no_failure(fight):
    # the three jump reversals each cost 81 HP; the Sakura Dance one cost nothing and is no event at all
    assert fight.reversals == 3


def test_the_failures_and_their_moves(fight):
    got = [(f.time_s, f.type, f.phase, f.sure, f.move) for f in fight.failures]
    assert got == [
        # the jump started too late: knocked back (-81), then the shock (-496), one failure
        (22.22, "damage", 3, True, "lightning-of-tomoe-smash"),
        (34.63, "death", 3, True, "slash-combo"),
    ]
    assert fight.failures[0].events == (("damage", 22.217), ("damage", 22.384))
    assert fight.failures[0].candidates == (("lightning-of-tomoe-smash", 1.0),)


def test_the_move_occurrences(fight):
    assert len(fight.occurrences) == 13
    assert sum(o.hit for o in fight.occurrences) == 2
    assert fight.cut_plays == 4
    slugs = {m["slug"] for m in attribution.MOVES}
    for o in fight.occurrences:
        assert o.start_s <= o.first_damage_s <= o.end_s + 1 / 60
        assert set(o.moves) <= slugs and o.phase == 3


def test_a_plain_log_reads_like_the_compressed_one(tmp_path):
    import gzip

    plain = tmp_path / "fight.csv"
    plain.write_bytes(gzip.decompress(LOG.read_bytes()))
    assert fights.analyze(plain) == fights.analyze(LOG)


# --- lining up a recording with a fight (align.py) --------------------------------------------------------------------

from sekiro_analysis.gamelog import align  # noqa: E402


def video_of(drops, offset, scale=0.8, extra=()):
    """The drops a video of the fight would show: at fight time + offset, the bar `scale` of HP (a shorter bar on
    screen), plus noise drops."""
    return sorted([align.Drop(t + offset, a * scale / 1120, b * scale / 1120) for t, a, b in drops]
                  + [align.Drop(t, a, b) for t, a, b in extra], key=lambda d: d.t)


def test_the_recording_of_the_fight_lines_up(fight):
    log = [align.Drop(*d) for d in fight.hp_drops]
    video = video_of(fight.hp_drops, 37.25, extra=[(5.0, 0.8, 0.7), (70.0, 0.5, 0.45)])
    result, why = align.match(log, video, 120.0)
    assert why is None and result.offset_s == pytest.approx(37.25, abs=0.01)
    assert result.matched == len(log) == 6


def test_another_attempt_does_not_line_up(fight):
    log = [align.Drop(*d) for d in fight.hp_drops]
    # another attempt: hits at other moments and of other sizes
    other = [(3.1, 1120, 980), (9.8, 980, 600), (15.2, 600, 590), (31.0, 590, 120), (44.7, 1120, 400), (51.0, 400, 0)]
    result, why = align.match(log, video_of(other, 20.0), 120.0)
    assert result is None and why == "not_this_fight"


def test_a_shifted_copy_of_some_hits_is_not_enough(fight):
    log = [align.Drop(*d) for d in fight.hp_drops]
    # two of the fight's hits at the right gap and size, the rest missing: too few to say it is this fight
    video = video_of(fight.hp_drops[1:3], 10.0)
    assert align.match(log, video, 120.0) == (None, "not_this_fight")


def test_too_few_hits_cannot_be_checked():
    log = [align.Drop(5.0, 1120, 900), align.Drop(30.0, 900, 0)]
    assert align.match(log, [align.Drop(5.0, 1.0, 0.8)], 60.0) == (None, "too_few_hits")


def test_a_recording_of_part_of_the_fight_lines_up(fight):
    log = [align.Drop(*d) for d in fight.hp_drops]
    # the recording starts 20 s into the fight: the drops before are not in it
    video = [d for d in video_of(fight.hp_drops, -20.0) if d.t >= 0]
    result, why = align.match(log, video, 60.0)
    assert why is None and result.offset_s == pytest.approx(-20.0, abs=0.01) and result.matched == result.considered


def test_the_hp_bar_series_gives_its_drops():
    times = [i / 30 for i in range(60)]
    levels = [0.8] * 20 + [0.6] * 2 + [0.55] * 18 + [None] * 5 + [0.55] * 15
    drops = align.drops_of_series(times, levels)
    assert len(drops) == 1 and drops[0].t == pytest.approx(20 / 30) and drops[0].after == 0.55


def test_wolfs_own_items_cost_is_no_failure_and_no_hit():
    """Owner, 2026-12-17: Yashariku's Sugar halves his HP and posture 1.2-1.4 s into ItemCandyAttackBuffSacrifice (1.28-1.32
    s in the log of that night); the cost is his own, not a blow. A drop out of that window, or after another animation of
    his began (a hit reaction), is not it; a layer over the item (a face blend) changes nothing. Plan item 30 (2026-12-19):
    the sugar costs only where his posture maximum falls then (taken again while it is on, it costs nothing: the 12-18 test
    log at 1300.43 had a blow of 288 HP there), and a drop a blow's animation follows within BLOW_AFTER_S is a blow, even
    when the hit reaction begins a frame after the HP fell."""
    from sekiro_analysis.gamelog import fights

    def run(drop_at, also=(), halves=True, item=250900):
        frames = []
        for k in range(240):                                    # 4 s at 60 frames a second
            t = k / 60
            entries = [(a, round(t - s, 4), round(t - s + 1 / 60, 4)) for a, s in ((item, 0.5), *also) if t >= s]
            hp, post, top = (560, 210, 210 if halves else 420) if t >= drop_at - 1e-9 else (1120, 420, 420)
            frames.append((t, (hp, post, top, entries), {}))
        return [frames[k][0] for k, _ in fights.own_costs(frames, 0, len(frames))]

    assert run(0.5 + 1.3) == [pytest.approx(1.8)]
    assert run(0.5 + 1.8) == []                                 # too late for the sugar's cost
    assert run(0.5 + 1.3, also=((100100, 1.6),)) == []          # a hit reaction began in between: a blow
    assert run(0.5 + 1.3, also=((790020, 1.6),)) == [pytest.approx(1.8)]    # a face blend over it
    assert run(0.5 + 1.3, halves=False) == []                   # his posture maximum did not fall: no sugar's cost
    assert run(0.5 + 1.3, also=((100202, 1.8 + 1 / 60),)) == []     # the hit reaction a frame after the drop: a blow
    assert run(0.5 + 1.3, also=((100000, 1.8 + 1 / 60),)) == []     # a damage layer is a blow's too
    assert run(0.5 + 1.3, also=((100202, 1.9),)) == [pytest.approx(1.8)]    # a blow of its own, later
    assert run(0.5 + 2.1, halves=False, item=250400) == [pytest.approx(2.6)]   # Bite Down: HP only, the maximum stays


def test_a_blow_while_the_sugar_is_on_stays_a_failure_traced_to_its_hit(monkeypatch):
    """Plan item 30 (2026-12-19): the 12-18 test log at 1300.43 s, Yashariku's Sugar taken again while it was on (his
    posture maximum already halved, so it did not fall) and a blow of 288 HP 1.3 s later, with his hit reaction one
    frame after the drop. The frozen version before (fca35f2) took the drop for the sugar's cost: no event, no failure.
    Here the same on the excerpt: Wolf takes the sugar 1.3 s before the knock-back at 22.217 s and does nothing else
    until it lands. The drop must stay a raw damage event, fall to the boss's hit, and merge with the shock 0.17 s later
    into one failure; the fight keeps its two failures and the sugar no cost."""
    real = fights.read_frames

    def with_sugar(path, boss):
        frames = real(path, boss)
        drops = [k for k in range(1, len(frames)) if frames[k][1] and frames[k - 1][1]
                 and frames[k - 1][1][0] - frames[k][1][0] == 81]
        (k_drop,) = [k for k in drops if any(0 < frames[j][0] - frames[k][0] < 0.3 and frames[j - 1][1][0] - frames[j][1][0] == 496
                                             for j in range(k + 1, min(k + 30, len(frames))))]
        t_item = frames[k_drop][0] - 1.3
        k_item = next(k for k in range(len(frames)) if frames[k][0] >= t_item - 1e-9)
        for k in range(k_item, k_drop + 1):     # the sugar's play only, up to and with the frame of the drop
            t, wolf, rest = frames[k]
            el = frames[k][0] - frames[k_item][0]
            frames[k] = (t, (*wolf[:3], [(250900, round(el, 4), round(el + 1 / 60, 4))]), rest)
        return frames

    monkeypatch.setattr(fights, "read_frames", with_sugar)
    (fight,) = fights.analyze(LOG)
    assert fight.own_costs == ()                                                # the item, but no cost of it
    assert [(f.time_s, f.type, f.move) for f in fight.failures] == \
        [(22.22, "damage", "lightning-of-tomoe-smash"), (34.63, "death", "slash-combo")]
    first = fight.failures[0]
    assert first.events == (("damage", 22.217), ("damage", 22.384))             # the raw event stays, merged
    assert first.hits and not first.unmatched                                   # both events fall to a hit
    assert all(fight.hits[i].failure == 0 for i in first.hits)


def test_a_shot_that_met_nobody_is_timed_by_its_flight():
    """Round 3 (2026-12-19, S020): castle Genichiro's 3044 fired with Wolf 2.2 m away and met nobody; Wolf had attacked
    0.48 s before and raised his guard 0.234 s after it was fired. The arrow is past him by 0.135 s at the latest, so
    what he was doing then was the attack; the fixed 0.3 s (BULLET_REACH) took in the guard raised after it. The flight
    is the distance's (responses.shot_flight(), which the cross-check uses too); without places, the 0.3 s as before."""
    from sekiro_analysis.gamelog import responses

    frames = fights.Frames([k / 60, None, {}] for k in range(120))
    frames.places = [[(0.0, 0.0, 0.0), {"c7100": (2.2, 0.0, 0.0)}] for _ in frames]
    shot = {"boss": "genichiro-ashina", "char": "c7100", "anim": 3044, "number": 1, "t0": 1.0}
    reach = responses.shot_reach(frames, shot)
    earliest, likeliest, latest = responses.shot_flight(2.2, responses.shot_speeds()[("genichiro-ashina", "c7100", 3044)][0])
    assert reach == likeliest == pytest.approx(0.09, abs=0.01) and latest < 0.234 < responses.BULLET_REACH
    assert responses.shot_reach(fights.Frames([k / 60, None, {}] for k in range(120)), shot) is None     # no places
    assert responses.shot_reach([list(f) for f in frames], shot) is None                                 # a plain list
    assert responses.shot_reach(frames, dict(shot, char="c7110")) is None                                # nobody there


def test_a_cut_out_of_a_step_is_part_of_the_step():
    """Owner, 2026-12-19 (round 3's S030 and round 1's S029: Isshin's back-step sweep, a step and then a cut out of it
    while the window was open): a GroundStepAttack is part of the step it came out of while that step is within its
    lead, whatever follows the cut; out of an older step, or of no step, it is an attack as before."""
    from sekiro_analysis.gamelog import responses

    step, cut, face, slash = 213301, 50313001, 790010, 50300000     # GroundStep_F, GroundStepAttack_F, a face, a slash

    def run(*starts, start=10.0, end=10.233):
        timeline = list(starts)
        return responses.doing(timeline, [t for t, _ in timeline], start, end)

    assert run((9.835, step), (10.185, cut)) == ("dodge", None, (step, 9.835))              # S030
    assert run((9.835, step), (9.9, face), (10.185, cut)) == ("dodge", None, (step, 9.835))  # a layer between
    assert run((9.4, step), (9.9, cut)) == ("attack", None, (cut, 9.9))                      # the step 0.6 s before
    assert run((9.6, slash), (9.9, cut)) == ("attack", None, (cut, 9.9))                     # no step behind it
