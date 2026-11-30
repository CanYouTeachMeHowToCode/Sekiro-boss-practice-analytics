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
}
LOG = Path(__file__).parent / "data" / "companion_phase3_lightning.csv.gz"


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
