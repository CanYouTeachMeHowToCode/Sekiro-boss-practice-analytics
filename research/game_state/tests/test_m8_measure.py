"""The M8 measurement's tools on made-up units (m8_measure.py, m8_label.py) and on the excerpts of backend/tests/data
(m8_settlement.py). Run: python -m pytest research/game_state/tests"""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "research/game_state"))
import m8_label  # noqa: E402
import m8_measure as mm  # noqa: E402
import m8_settlement as st  # noqa: E402

DATA = REPO / "backend/tests/data"


def unit(uid, t, response="deflect", shot=False, occurrence=None, outcomes=("contact",), fight=1):
    return {"id": uid, "recording": "v", "boss": "genichiro-ashina", "fight": fight,
            "occurrence": uid if occurrence is None else occurrence, "animation": 3000, "numbers": [1],
            "kinds": ["bullet" if shot else "attack"], "volley": 1 if shot else 0, "video_t0": t, "video_t1": t + 0.1,
            "melee": [] if shot else [[t, t + 0.1]], "shots": [t] if shot else [], "move": "招", "response": response,
            "outcomes": list(outcomes), "flags": []}


def mark(t, response="deflect", kind="melee", uncertain=False):
    return {"mark": "1", "video_t": t, "type": kind, "response": response, "outcomes": "contact", "uncertain": uncertain}


SEGMENT = {"id": 1, "recording": "v", "boss": "genichiro-ashina", "fight": 1, "video_start": 100.0, "video_end": 120.0}


def folder(tmp_path, mode="formal", randoms=100, hards=0):
    """A prepared folder: one segment with one unit, and `randoms` + `hards` samples."""
    out = tmp_path / "run"
    out.mkdir()
    units = [unit(0, 110.0)] + [unit(i, 200.0 + i, "dodge" if i > randoms else "deflect") for i in range(1, randoms + hards + 1)]
    key = [{"unit": i, "group": "random" if i <= randoms else "hard", "sample": f"S{i:03d}"} for i in range(1, randoms + hards + 1)]
    samples = [{"id": k["sample"], "recording": "v", "boss_zh": "天守阁弦一郎", "fight": 1, "video_t0": 200.0 + k["unit"],
                "video_t1": 200.1 + k["unit"], "move": "招", "hit": ""} for k in key]
    files = {"units": units, "key": key, "segments": [dict(SEGMENT, boss_zh="天守阁弦一郎")], "samples": samples,
             "settlement": {"units": {}, "reverse": []}}
    for name, data in files.items():
        mm.save(out / f"{name}.json", data)
    mm.save(out / "manifest.json", {
        "mode": mode, "repository_commit": mm.git("rev-parse", "HEAD"), "repository_clean": True, "plan_commit": "p" * 40,
        "config": dict(mm.PLAN, recordings=[{"name": "v", "video": "none.mp4"}]), "units": len(units), "pool": len(key),
        "segments": 1, "samples": len(key), "groups": {}, "fights": [dict(SEGMENT)],
        "sha256": {f"{n}.json": mm.sha256(out / f"{n}.json") for n in files}})
    return m8_label.Labels(out)


def fill(labels, unsure=0, skip=0, wrong=0):
    """Label everything as the program does, but the first `skip` samples not at all, then `unsure`, then `wrong` ones."""
    labels.mark({"segment": 1, "video_t": 110.05, "type": "melee", "response": "deflect", "outcomes": ["contact"]})
    labels.finish({"segment": 1, "done": True})
    units = {u["id"]: u for u in mm.load(labels.out, "units")}
    for n, k in enumerate(mm.load(labels.out, "key")[skip:]):
        response = "unsure" if n < unsure else "jump" if n < unsure + wrong else units[k["unit"]]["response"]
        labels.sample({"sample": k["sample"], "response": response, "outcomes": ["contact"]})


def report(labels):
    mm.seal(labels.out)
    mm.score(labels.out)
    return (labels.out / "report.md").read_text(encoding="utf-8")


def test_only_the_whole_filled_hundred_gives_a_verdict(tmp_path):
    for name, args, filled, expected in (
            ("pass", {}, {"wrong": 10}, "**达标**"),
            ("fail", {}, {"wrong": 11}, "**未达标**"),
            ("ten", {}, {"unsure": 10}, "**达标**"),
            ("eleven", {}, {"unsure": 11}, "**证据不足（能判断的不够）**"),
            ("sixty", {"randoms": 60}, {}, "**样本不合规，不下结论**"),
            ("rehearsal", {"mode": "rehearsal", "randoms": 18}, {}, "**演练，不下结论**")):
        (tmp_path / name).mkdir()
        labels = folder(tmp_path / name, **args)
        fill(labels, **filled)
        assert expected in report(labels), name


def test_nothing_is_sealed_or_scored_until_every_label_is_filled_in(tmp_path):
    labels = folder(tmp_path)
    fill(labels, skip=1)
    with pytest.raises(SystemExit, match="还有 1 个样本没标：S001"):
        mm.seal(labels.out)
    with pytest.raises(SystemExit, match="还没封存"):
        mm.score(labels.out)
    assert not (labels.out / "sealed").exists() and not (labels.out / "report.md").exists()
    labels.sample({"sample": "S001", "response": "unsure", "outcomes": ["unsure"]})          # "can't tell" is an answer
    labels.mark({"segment": 1, "video_t": 112.0, "tap": True})                               # ... a bare tap is not
    with pytest.raises(SystemExit, match="段 1 还没点"):
        mm.seal(labels.out)


def test_the_sealed_labels_never_change(tmp_path):
    labels = folder(tmp_path)
    fill(labels, wrong=1)
    assert "## 复核后" not in report(labels)
    sealed = (labels.out / "sealed/samples_truth.csv").read_bytes()
    change = {"sample": "S001", "response": "deflect", "outcomes": ["contact"], "note": "标错了"}
    with pytest.raises(m8_label.Refused, match="封存"):
        labels.sample(change)                                   # a page opened before the seal
    labels.sample(dict(change, recheck=True))
    assert (labels.out / "sealed/samples_truth.csv").read_bytes() == sealed
    mm.score(labels.out)
    text = (labels.out / "report.md").read_text(encoding="utf-8")
    blind, after = text.split("## 复核后")
    assert "99/100" in blind and "100/100" in after
    with pytest.raises(SystemExit, match="已经封存过了"):
        mm.seal(labels.out)
    (labels.out / "sealed/samples_truth.csv").write_bytes(sealed + b"\n")
    with pytest.raises(SystemExit, match="封存的文件被改过"):
        mm.score(labels.out)


def test_the_page_is_not_sent_the_programs_answers(tmp_path):
    labels = folder(tmp_path, hards=5)
    assert labels.page()["samples"] == [] and labels.page()["sampleCount"] == 105       # the segments come first
    with pytest.raises(m8_label.Refused, match="连续段"):
        labels.sample({"sample": "S001", "response": "deflect", "outcomes": ["contact"]})
    fill(labels)
    sent = json.dumps(labels.page(), ensure_ascii=False)
    assert labels.page()["recheck"] is None and "settlement" not in sent and '"group"' not in sent and '"unit"' not in sent


def test_a_label_that_cannot_be_right_is_refused(tmp_path):
    labels = folder(tmp_path)
    good = {"segment": 1, "video_t": 110.0, "type": "melee", "response": "deflect", "outcomes": ["contact"]}
    for change, why in (({"video_t": 99.0}, "不在这一段里"), ({"type": ""}, "没选类型"), ({"response": ""}, "没选应对"),
                        ({"outcomes": []}, "没选结果"), ({"outcomes": ["contact", "damage"]}, "单独选")):
        with pytest.raises(m8_label.Refused, match=why):
            labels.mark({**good, **change})
    assert labels.rows("segments_truth") == []
    with pytest.raises(m8_label.Refused, match="一下都没记"):
        labels.finish({"segment": 1, "done": True})
    tapped = labels.mark({"segment": 1, "video_t": 110.0, "tap": True})["row"]
    assert tapped["type"] == ""                                                             # no type is assumed
    with pytest.raises(m8_label.Refused, match="还有 1 下"):
        labels.finish({"segment": 1, "done": True})
    labels.mark({**good, "mark": tapped["mark"]})
    assert labels.finish({"segment": 1, "done": True})["done"] == [1]
    labels.mark({"segment": 1, "video_t": 111.0, "tap": True})
    assert labels.done() == []                                                              # one more tap opens it again


def test_a_projectile_crossing_the_edge_is_no_error():
    units = [unit(1, 99.6, shot=True), unit(2, 105.0), unit(3, 119.2, shot=True), unit(4, 110.0), unit(5, 99.9)]
    m = mm.match_segment(SEGMENT, [mark(100.4, kind="shot"), mark(105.05)], units)
    assert [u["id"] for _, u in m["crossing"]] == [1]           # fired before the segment, arrived in it
    assert [u["id"] for _, u in m["pairs"]] == [2]
    assert m["missed"] == [] and m["edge"] == 1                 # unit 3 may arrive after the end
    assert [u["id"] for u in m["extra"]] == [4]
    assert mm.match_segment(SEGMENT, [mark(107.0)], units)["missed"]        # a slash where the program has none


def test_the_hard_classes_are_topped_up_apart():
    fight = {"recording": "v", "boss": "genichiro-ashina", "fight": 1, "video_start": 0.0, "video_end": 400.0}
    units = [unit(i, i * 1.0, "dodge" if i % 4 == 0 else "deflect") for i in range(400)]
    config = {"mode": "formal", **mm.PLAN}
    segments, key, pool = mm.draw(config, units, [fight])
    by_group = {g: [units[k["unit"]] for k in key if k["group"] == g] for g in ("random", "hard")}
    hard = [u for g in by_group.values() for u in g if u["response"] == "dodge"]
    assert len(by_group["random"]) == 100 and len(hard) == 50 and all(u["response"] == "dodge" for u in by_group["hard"])
    assert len({k["unit"] for k in key}) == len(key)
    inside = [u for u in units if segments[0]["video_start"] <= u["video_t0"] < segments[0]["video_end"]]
    assert inside and not {u["id"] for u in inside} & {k["unit"] for k in key} and len(pool) == 400 - len(inside)
    assert mm.draw(config, units, [fight])[1] == key                                        # the seed decides
    with pytest.raises(SystemExit, match="record another fight"):
        mm.draw(config, units[:90], [fight])


def test_the_formal_measurement_is_the_plans(tmp_path):
    there = {"log": __file__, "video": __file__}
    recordings = [{"name": "a", "fights": {"genichiro-ashina": [1, 2]}, **there},
                  {"name": "b", "fights": {"isshin-sword-saint": [1]}, **there}]
    config = {"mode": "formal", **mm.PLAN, "commit": mm.git("rev-parse", "HEAD"), "recordings": recordings}
    for change, why in (({"random": 60}, "random = 60"), ({"segment_s": 60}, "segment_s = 60"), ({"commit": "0"}, "frozen commit"),
                        ({"recordings": recordings[:1]}, "fights"),
                        ({"recordings": [{**recordings[0], "video": "gone.mp4"}]}, "not there: gone.mp4"), ({"segments": 1}, "one segment"), ({"mode": "x"}, "mode")):
        with pytest.raises(SystemExit, match=why):
            mm.check_config({**config, **change})
    (tmp_path / "there").mkdir()
    (tmp_path / "c.json").write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(SystemExit, match="is there already"):
        mm.prepare(tmp_path / "c.json", tmp_path / "there")


@pytest.mark.parametrize("log, slug, same, none", [
    ("companion_phase3_lightning", "genichiro-ashina", 5, 2), ("isshin_phases_lightning", "isshin-sword-saint", 38, 0),
    ("tomoe_mortal_blade", "genichiro-way-of-tomoe", 7, 0), ("owl_father_phase_change", "owl-father", 10, 0)])
def test_the_settlement_agrees_with_wolfs_animations_in_the_excerpts(log, slug, same, none):
    """Without a trace: shots in an excerpt too short to calibrate Wolf's posture."""
    result, _, _ = st.settle(DATA / f"{log}.csv.gz", st.bosses.get(slug))
    got = [st.agrees(f.hits[i], s) for f, settled in result for i, (s, _) in settled.items()]
    assert (got.count("same"), got.count("none"), got.count("different")) == (same, none, 0)
