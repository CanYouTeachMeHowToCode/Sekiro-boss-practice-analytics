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
    assert VERSION == "log-v1"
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
