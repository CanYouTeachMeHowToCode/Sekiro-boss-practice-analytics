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
}
LOG = Path(__file__).parent / "data" / "companion_phase3_lightning.csv.gz"
# 76 s of the owner's second fight of 2026-12-02 (game numbers only): the first deathblow, the bird, a Mikiri Counter that
# killed, a resurrection, the fire owl, two slashes of one combo, and a posture break by the shuriken fan
OWL_LOG = Path(__file__).parent / "data" / "owl_father_phase_change.csv.gz"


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

    for boss in (*bosses.BOSSES.values(), bosses.OWL_FATHER, *bosses.OWL_FATHER.companions):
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


def test_owl_is_not_open_to_uploads_before_his_measurement():
    from sekiro_analysis.gamelog import bosses

    assert bosses.OWL_FATHER.slug not in bosses.BOSSES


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


def test_the_site_takes_fights_of_the_bosses_the_analysis_knows():
    from app.services.companion_service import DEFAULT_FIGHT_BOSS, FIGHT_BOSSES
    from sekiro_analysis.gamelog import bosses

    assert set(FIGHT_BOSSES) == set(bosses.BOSSES)
    assert DEFAULT_FIGHT_BOSS == bosses.GENICHIRO.slug       # apps before 0.3.0 name no boss


def test_a_boss_the_analysis_does_not_know_is_an_error():
    with pytest.raises(KeyError):
        fights.analyze(LOG, "owl-father")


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
