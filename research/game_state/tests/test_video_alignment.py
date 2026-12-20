"""Where a log is in its video (analysis/sekiro_analysis/gamelog/align.py): Wolf's HP bar read up to its end, so a
shorter bar (fewer prayer necklaces) is read as the video pipeline reads it. Made-up HUD strips, no video.
Run: python -m pytest research/game_state/tests"""
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "analysis"))
from sekiro_analysis import hud_read  # noqa: E402
from sekiro_analysis.gamelog import align  # noqa: E402

WIDTH = hud_read.HP_X1 - hud_read.HP_X0
RED, TRACK, CAP, SCENE = (5, 200, 150), (0, 50, 40), (0, 20, 230), (100, 100, 100)


def strip(red, end):
    """One frame's HP strip (h, s, v per column, as hud_read.columns gives it): `red` columns of HP, the dark track up
    to the bar's end cap at `end` (two columns), the game behind the HUD after it."""
    cols = np.zeros((WIDTH, 3), np.uint8)
    cols[:] = SCENE
    cols[:end] = TRACK
    cols[:red] = RED
    cols[end:end + 2] = CAP
    return cols


def frames(end):
    """Two seconds at full HP, then half of it lost: one drop."""
    return [strip(end, end)] * 60 + [strip(end // 2, end)] * 60, [n / 30 for n in range(120)]


def test_a_shorter_bar_is_read_up_to_its_end():
    strips, times = frames(400)
    assert hud_read.hp_cut(strips) == (400, 402)
    drops = align.drops_of_series(times, align.levels_of_strips(strips))
    assert [(round(d.t, 3), round(d.share, 2)) for d in drops] == [(2.0, 0.5)]
    # read whole, the game behind the HUD hides it in every frame, and the drop is lost (the reading before 2026-12-19)
    whole = [hud_read.read_hp(cols)[0] for cols in strips]
    assert not any(whole)


def test_a_bar_that_ends_at_the_strips_end_is_read_whole():
    strips, times = frames(WIDTH - 2)
    assert hud_read.hp_cut(strips) == (WIDTH - 2, None)
    drops = align.drops_of_series(times, align.levels_of_strips(strips))
    assert [(round(d.t, 3), round(d.share, 2)) for d in drops] == [(2.0, 0.5)]


def test_without_a_cap_found_often_enough_the_strip_is_read_whole():
    strips, times = frames(400)
    strips = strips[:40]
    assert hud_read.hp_cut(strips) == (None, None)
