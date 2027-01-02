"""The check of the raw records (raw_check.py), on a recording of the simulated fight. No game, no key."""
from arena import STANCE, Arena
from research.sekiro_agent import defend, raw_check
from research.sekiro_agent.foes import CASTLE, ISSHIN, OWL
from research.sekiro_agent.game_key import boss_fight


def test_a_loop_beneath_his_attacks_is_found_and_a_program_that_takes_it_for_a_move_does_not_know_his_blows(tmp_path, monkeypatch):
    a = Arena([(3.0, 3068), (7.0, 3030)], foe=CASTLE, stance=[(1.27, 4.9), (5.6, 9.0)])
    log = tmp_path / "session.csv"
    with open(log, "x", encoding="utf-8", newline="") as f:
        boss_fight.fight(a, a, f, lambda: False, lambda: a.t + 0.001)
    met, beneath = raw_check.study(log)
    assert [m[:3] for m in met] == [(CASTLE.entity, 3068, 1), (CASTLE.entity, 3068, 2), (CASTLE.entity, 3030, 1)] and all(m[-1] for m in met)
    assert beneath[CASTLE.entity, STANCE] == 2 and {a for _, a in beneath} <= defend.LAYERS
    monkeypatch.setattr(defend, "LAYERS", range(9000, 10000))           # as it was in the first live fight with him
    met, _ = raw_check.study(log)
    assert len(met) == 3 and not any(m[-1] for m in met)


def test_a_blow_that_comes_together_with_another_counts_as_that_one(tmp_path):
    """3045: from close by, his sword and the wave it sends are one contact, and foes.py has one blow for both."""
    a = Arena([(1.0, 3045), (5.0, 3000)], foe=ISSHIN)
    log = tmp_path / "session.csv"
    with open(log, "x", encoding="utf-8", newline="") as f:
        boss_fight.fight(a, a, f, lambda: False, lambda: a.t + 0.001)
    met, _ = raw_check.study(log)
    assert [(m[1], m[-1]) for m in met] == [(3045, True), (3000, True)]


def test_the_blow_of_one_who_strikes_beside_him_is_looked_for_too(tmp_path):
    """The fire of Owl's bird meets Wolf, because the game is not in front."""
    a = Arena([(1.0, 3042, 3.5), (6.0, 3000)], beside=[(1.45, 3032), (2.45, 3004)], foe=OWL, front=lambda t: t > 5.0)
    log = tmp_path / "session.csv"
    with open(log, "x", encoding="utf-8", newline="") as f:
        boss_fight.fight(a, a, f, lambda: False, lambda: a.t + 0.001)
    met, _ = raw_check.study(log)
    assert [m[:3] for m in met] == [(OWL.entity, 3004, 1), (OWL.entity, 3000, 1)] and all(m[-1] for m in met)
