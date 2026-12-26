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


def test_a_strike_is_numbered_as_the_site_numbers_it():
    # the Isshin excerpt's spear Floating Passage changes animation (100003020 -> 100003021): the strike that met Wolf
    # at 29.432 s is the first of 100003021 but Strike 5 of its occurrence on the site (Codex's verification, 2026-12-26)
    path = str(REPO / "backend/tests/data/isshin_phases_lightning.csv.gz")
    (fight, _, _, _), = rr.analyze(path, "isshin-sword-saint")
    h = next(h for h in fight.hits if h.contact_s is not None and abs(h.contact_s - 29.432) < 0.001)
    assert (h.animation, h.number) == (100003021, 1)
    names = {("isshin-sword-saint", m["slug"]): m["zh"] for m in rr.attribution._tables(rr.bosses.get("isshin-sword-saint")).moves}
    assert rr.describe("isshin-sword-saint", fight, h, names, rr.strike_numbers(fight)).endswith("（第 5 下）")


def test_strikes_and_shots_are_counted_apart_in_the_order_they_began():
    from sekiro_analysis.gamelog.fights import Fight, Hit, Occurrence
    def hit(t, kind):
        return Hit(time_s=t, end_s=t + 0.2, phase=1, occurrence=0, animation=3000, kind=kind, number=1, response="deflect",
                   tool=None, outcomes=("contact",), contact_s=t, wolf=(), events=(), failure=None)
    hits = (hit(1.0, "attack"), hit(1.5, "bullet"), hit(2.0, "attack"), hit(2.5, "bullet"))
    occ = Occurrence(start_s=0.5, end_s=3.0, first_damage_s=1.0, phase=1, moves=("m",), animations=(3000,), hit=False)
    fight = Fight(start_s=0, duration_s=5, from_log_start=False, won=False, phase_reached=1, failures=(),
                  occurrences=(occ,), cut_plays=0, chain_mismatches=0, reversals=0, hits=hits)
    numbers = rr.strike_numbers(fight)
    assert [numbers[id(h)] for h in hits] == [1, 1, 2, 2]
