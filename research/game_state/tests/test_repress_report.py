"""The same-frame re-press report (repress_report.py): how each settlement reads, the numbers behind it, the newest log
of a folder, and a run on the repository's own excerpt that leaves the analysis as it was.
Run: python -m pytest research/game_state/tests"""
import os
import sys
from collections import namedtuple
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "research/game_state"))
import repress_report as rr  # noqa: E402

H = namedtuple("H", "response repress")


def inputs(lost=40.0, left=500, stam=(10,), cost_hp=False):
    return {"lost": lost, "left": left, "stam": set(stam), "cost_hp": cost_hp, "physical_only": True}


def test_a_deflect_settled_by_posture_is_a_success_and_a_guard_is_not():
    assert rr.verdict(H("deflect", "posture"), inputs(), 4.0) == "按弹刀结算（成功）"
    assert rr.verdict(H("guard", "posture"), inputs(80.0), 4.0) == "按格挡结算（没成功）"
    assert rr.verdict(H("guard", "hp"), inputs(cost_hp=True), None).startswith("按格挡结算（没成功；架势分不出，但掉了血")


def test_an_unsettled_one_says_why_it_is_to_check():
    assert rr.verdict(H("deflect", "unsettled"), inputs(), None) == (
        "待核（这场普通弹刀不到 5 次，架势没法校准；没掉血，用黑之护符时格挡也不掉血）")
    assert rr.verdict(H("deflect", "unsettled"), inputs(lost=0, left=None), 4.0).startswith("待核（这一下没记到架势的变化")
    assert rr.verdict(H("deflect", "unsettled"), inputs(lost=60.0, cost_hp=True), 4.0) == (
        "待核（架势的倍数不在弹刀和格挡的范围里）")
    assert rr.verdict(H("guard", "other"), inputs(), 4.0) == "由别的规则判定（guard），不看架势"


def test_the_numbers_give_the_multiple_of_a_deflect_for_each_atkstam():
    assert rr.ratios(inputs(40.0, stam=(10, 20)), 4.0) == [1.0, 0.5]
    assert rr.numbers(inputs(80.0), 4.0) == "；架势扣 80，是弹刀的 2.00 倍；没掉血"
    assert rr.numbers(inputs(80.0, cost_hp=True), None) == "；架势扣 80；掉了血"
    assert rr.numbers(inputs(0, left=None), 4.0) == "；没掉血"


def test_a_folder_gives_its_newest_log(tmp_path):
    old, new = tmp_path / "fights_a.csv", tmp_path / "fights_b.csv"
    for i, p in enumerate((new, old)):
        p.write_text("t_perf\n", encoding="utf-8")
        os.utime(p, (1_000_000 + i * 10, 1_000_000 + i * 10))
    (tmp_path / "status_c.jsonl").write_text("{}", encoding="utf-8")
    assert rr.newest_log(tmp_path) == str(old)
    assert rr.newest_log(tmp_path / "missing") is None


def test_the_repository_excerpt_has_no_same_frame_re_press_and_the_analysis_is_left_as_it_was():
    original = rr.responses.settle
    text = rr.report(str(REPO / "backend/tests/data/isshin_phases_lightning.csv.gz"))
    assert rr.responses.settle is original
    assert "剑圣 苇名一心 第 1 场" in text and "架势校准：普通弹刀" in text
    assert "同帧补按：没有" in text
