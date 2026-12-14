"""The M8 measurement's tools on made-up units (m8_measure.py, m8_label.py) and on the excerpts of backend/tests/data
(m8_settlement.py). Run: python -m pytest research/game_state/tests"""
import csv
import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "research/game_state"))
import m8_label  # noqa: E402
import m8_measure as mm  # noqa: E402
import m8_settlement as st  # noqa: E402

DATA = REPO / "backend/tests/data"
FROZEN, PLAN_COMMIT, FROZEN_AT = "a" * 40, "b" * 40, 1_000


@pytest.fixture(autouse=True)
def checkout(monkeypatch):
    """The checkout the tools see: the frozen commit, nothing changed. A test changes what it returns."""
    state = {"rev-parse": FROZEN, "status": "", "log": PLAN_COMMIT, "show": str(FROZEN_AT)}
    monkeypatch.setattr(mm, "git", lambda command, *rest: state[command])
    return state


def unit(uid, t, response="deflect", shot=False, occurrence=None, outcomes=("contact",), where=("v", "genichiro-ashina", 1)):
    return {"id": uid, "recording": where[0], "boss": where[1], "fight": where[2],
            "occurrence": uid if occurrence is None else occurrence, "animation": 3000, "numbers": [1],
            "kinds": ["bullet" if shot else "attack"], "volley": 1 if shot else 0, "video_t0": t, "video_t1": t + 0.1,
            "melee": [] if shot else [[t, t + 0.1]], "shots": [t] if shot else [], "move": "招", "response": response,
            "outcomes": list(outcomes), "flags": []}


def mark(t, response="deflect", kind="melee", uncertain=False, outcomes="contact", number="1"):
    return {"mark": number, "video_t": t, "type": kind, "response": response, "outcomes": outcomes, "uncertain": uncertain}


SEGMENT = {"id": 1, "recording": "v", "boss": "genichiro-ashina", "fight": 1, "video_start": 100.0, "video_end": 120.0}
# the plan's three fights: (recording, boss, number), each 1000 s long with its segment at 100-120 s
FIGHTS = [("v", "genichiro-ashina", 1), ("v", "genichiro-ashina", 2), ("w", "isshin-sword-saint", 1)]


def folder(tmp_path, mode="formal", randoms=100, hards=0):
    """A prepared folder: the three fights, a segment with one unit in each, and `randoms` + `hards` samples."""
    out = tmp_path / "run"
    out.mkdir()
    at = {w: i * 2000.0 for i, w in enumerate(FIGHTS)}
    place = lambda w: {"recording": w[0], "boss": w[1], "fight": w[2]}
    units = [unit(i, at[w] + 110.0, where=w) for i, w in enumerate(FIGHTS)]
    for i in range(randoms + hards):
        w = FIGHTS[i % 3]
        units.append(unit(3 + i, at[w] + 200.0 + i, "dodge" if i >= randoms else "deflect", where=w))
    key = [{"unit": 3 + i, "group": "random" if i < randoms else "hard", "sample": f"S{i + 1:03d}"} for i in range(randoms + hards)]
    files = {"units": units, "key": key,
             "segments": [{"id": i + 1, **place(w), "boss_zh": mm.BOSS_ZH[w[1]], "video_start": at[w] + 100.0,
                           "video_end": at[w] + 120.0} for i, w in enumerate(FIGHTS)],
             "samples": [{"id": k["sample"], "recording": units[k["unit"]]["recording"], "boss_zh": "", "fight": 1, "move": "招",
                          "video_t0": units[k["unit"]]["video_t0"], "video_t1": units[k["unit"]]["video_t1"], "hit": ""}
                         for k in key],
             "settlement": {"units": {}, "reverse": []}}
    for name, data in files.items():
        mm.save(out / f"{name}.json", data)
    config = {"mode": mode, **mm.PLAN, "random": randoms, "commit": FROZEN,
              "recordings": [{"name": "v", "video": "none.mp4", "fights": {"genichiro-ashina": [1, 2]}},
                             {"name": "w", "video": "none.mp4", "fights": {"isshin-sword-saint": [1]}}]}
    mm.save(out / "manifest.json", {
        "mode": mode, "repository_commit": FROZEN, "repository_clean": True, "plan_commit": PLAN_COMMIT, "config": config,
        "units": len(units), "pool": len(key), "segments": 3, "samples": len(key),
        "fights": [{**place(w), "video_start": at[w], "video_end": at[w] + 1000.0} for w in FIGHTS],
        "sha256": {f"{n}.json": mm.sha256(out / f"{n}.json") for n in files}})
    return m8_label.Labels(out)


def fill(labels, unsure=0, skip=0, wrong=0):
    """Label everything as the program does, but the first `skip` samples not at all, then `unsure`, then `wrong` ones."""
    for s in labels.segments:
        labels.mark({"segment": s["id"], "video_t": s["video_start"] + 10.05, "type": "melee", "response": "deflect",
                     "outcomes": ["contact"]})
        labels.finish({"segment": s["id"], "done": True})
    units = {u["id"]: u for u in mm.load(labels.out, "units")}
    for n, k in enumerate(mm.load(labels.out, "key")[skip:]):
        response = "unsure" if n < unsure else "jump" if n < unsure + wrong else units[k["unit"]]["response"]
        labels.sample({"sample": k["sample"], "response": response, "outcomes": ["contact"]})


def report(labels):
    mm.seal(labels.out)
    mm.score(labels.out)
    return (labels.out / "report.md").read_text(encoding="utf-8")


def rewrite(labels, name, change):
    """Change a prepared file and the manifest with it, as a wrong prepare would have written them."""
    data = change(mm.load(labels.out, name))
    mm.save(labels.out / f"{name}.json", data)
    if name != "manifest":
        manifest = mm.load(labels.out, "manifest")
        manifest["sha256"][f"{name}.json"] = mm.sha256(labels.out / f"{name}.json")
        mm.save(labels.out / "manifest.json", manifest)


# ------------------------------------------------------------------------------------------------ the result


def test_only_the_whole_filled_hundred_gives_a_verdict(tmp_path):
    for name, args, filled, expected in (
            ("pass", {}, {"wrong": 10}, "**达标**"), ("fail", {}, {"wrong": 11}, "**未达标**"),
            ("ten", {}, {"unsure": 10}, "**达标**"), ("eleven", {}, {"unsure": 11}, "**证据不足（能判断的不够）**"),
            ("rehearsal", {"mode": "rehearsal", "randoms": 18}, {}, "**演练，不下结论**")):
        (tmp_path / name).mkdir()
        labels = folder(tmp_path / name, **args)
        fill(labels, **filled)
        assert expected in report(labels), name
    assert mm.verdict("formal", 60, 60, 60, 60) == mm.verdict("formal", 100, 90, 90, 90) == "样本不合规，不下结论"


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


def test_the_sealed_labels_and_the_verdict_never_change(tmp_path):
    labels = folder(tmp_path)
    fill(labels, wrong=11)
    assert "## 复核后" not in report(labels)
    sealed = (labels.out / "sealed/samples_truth.csv").read_bytes()
    change = {"response": "deflect", "outcomes": ["contact"], "note": "标错了"}
    with pytest.raises(m8_label.Refused, match="封存"):
        labels.sample({"sample": "S001", **change})             # a page opened before the seal
    for i in range(1, 12):
        labels.sample({"sample": f"S{i:03d}", "recheck": True, **change})
    assert (labels.out / "sealed/samples_truth.csv").read_bytes() == sealed
    mm.score(labels.out)
    blind, after = (labels.out / "report.md").read_text(encoding="utf-8").split("## 复核后")
    assert "89/100" in blind and "**未达标**" in blind
    assert "100/100" in after and "达标**" not in after         # right after the recheck, but the verdict stays the blind one's
    with pytest.raises(SystemExit, match="已经封存过了"):
        mm.seal(labels.out)
    (labels.out / "sealed/samples_truth.csv").write_bytes(sealed + b"\n")
    with pytest.raises(SystemExit, match="封存的文件被改过"):
        mm.score(labels.out)


# ------------------------------------------------------------------------------------- the seal and the versions


def test_a_hit_or_a_sample_in_the_table_twice_is_not_sealed(tmp_path):
    labels = folder(tmp_path)
    fill(labels)
    path = labels.out / "segments_truth.csv"
    rows, good = labels.rows("segments_truth"), path.read_bytes()
    labels.write("segments_truth", rows + [rows[0]])
    with pytest.raises(SystemExit, match="段 1 的第 1 下在表里有 2 行"):
        mm.seal(labels.out)
    labels.write("segments_truth", rows + [dict(rows[0], mark="2")])        # two hits at the same moment are two hits
    samples = labels.rows("samples_truth")
    labels.write("samples_truth", samples + [samples[0]])
    with pytest.raises(SystemExit, match="重复的或不认识的样本"):
        mm.seal(labels.out)
    labels.write("samples_truth", samples)
    mm.seal(labels.out)
    assert len(mm.read_csv(labels.out / "sealed/segments_truth.csv")) == 4 and path.read_bytes() != good


def test_a_seal_that_was_interrupted_can_be_done_again(tmp_path, monkeypatch):
    labels = folder(tmp_path)
    fill(labels)
    real, stops = os.replace, {"sealed": 1, "seal.json": 1}

    def replace(src, dst):
        if stops.pop(Path(dst).name, None):
            raise OSError("the machine stopped")
        return real(src, dst)
    monkeypatch.setattr(mm.os, "replace", replace)
    for _ in range(2):                                          # while the batch is written, and as it is put in place
        with pytest.raises(OSError):
            mm.seal(labels.out)
        assert not (labels.out / "sealed").exists()
        with pytest.raises(SystemExit, match="还没封存"):
            mm.score(labels.out)
    mm.seal(labels.out)
    assert mm.check_seal(labels.out)["sha256"].keys() >= {"segments_truth.csv", "samples_truth.csv", "manifest.json"}


@pytest.mark.parametrize("change, why", [
    ({"rev-parse": "c" * 40}, "the frozen commit is"), ({"status": " M x.py"}, "not committed"), ({"log": "c" * 40}, "the plan is not")])
def test_a_formal_run_is_sealed_and_scored_by_the_frozen_code_alone(tmp_path, checkout, change, why):
    labels = folder(tmp_path)
    fill(labels)
    same = dict(checkout)
    checkout.update(change)
    with pytest.raises(SystemExit, match=why):
        mm.seal(labels.out)
    assert not (labels.out / "sealed").exists()
    checkout.update(same)
    mm.seal(labels.out)
    sealed = {p.name: p.read_bytes() for p in (labels.out / "sealed").iterdir()}
    checkout.update(change)
    with pytest.raises(SystemExit, match=why):
        mm.score(labels.out)
    assert not (labels.out / "report.md").exists()
    assert {p.name: p.read_bytes() for p in (labels.out / "sealed").iterdir()} == sealed


def test_a_rehearsal_may_be_scored_by_other_code(tmp_path, checkout):
    labels = folder(tmp_path, mode="rehearsal", randoms=18)
    fill(labels)
    checkout["rev-parse"] = "c" * 40
    assert "注意：计分时的代码是" in report(labels)


@pytest.mark.parametrize("name, change, why", [
    ("key", lambda k: k[:-1] + [dict(k[-1], unit=k[0]["unit"])], "99 different units"),
    ("key", lambda k: [dict(k[0], unit=0)] + k[1:], "a sample lies in a segment"),
    ("segments", lambda s: s[:2], "not one segment per fight"),
    ("segments", lambda s: [dict(s[0], video_end=s[0]["video_end"] + 40)] + s[1:], "segment 1 is not 20 s"),
    ("manifest", lambda m: {**m, "fights": [m["fights"][0], *m["fights"][:1], m["fights"][2]]}, "the plan says")])
def test_a_formal_draw_that_is_not_the_plans_is_not_sealed(tmp_path, name, change, why):
    labels = folder(tmp_path)
    rewrite(labels, name, change)
    with pytest.raises(SystemExit, match=why):
        mm.seal(labels.out)


# ---------------------------------------------------------------------------------------------------- the fights


def test_the_formal_measurement_is_the_plans(tmp_path):
    log = {n: tmp_path / f"{n}.csv" for n in "ab"}
    for n, p in log.items():
        p.write_text(n, encoding="utf-8")
    recordings = [{"name": "a", "log": str(log["a"]), "video": __file__, "fights": {"genichiro-ashina": [1, 2]}},
                  {"name": "b", "log": str(log["b"]), "video": __file__, "fights": {"isshin-sword-saint": [1]}}]
    config = {"mode": "formal", **mm.PLAN, "commit": FROZEN, "recordings": recordings}
    mm.check_config(config)
    twice = {**recordings[0], "fights": {"genichiro-ashina": [1, 1, 2]}}
    one = {**recordings[0], "fights": {"genichiro-ashina": [1]}}
    for change, why in (({"random": 60}, "random = 60"), ({"segment_s": 60}, "segment_s = 60"), ({"commit": "0"}, "frozen commit"),
                        ({"recordings": recordings[:1]}, "fights"), ({"segments": 1}, "one segment"), ({"mode": "x"}, "mode"),
                        ({"recordings": [{**recordings[0], "video": "gone.mp4"}]}, "not there: gone.mp4"),
                        ({"recordings": [twice, recordings[1]]}, "listed twice"),
                        ({"recordings": [one, {**one, "name": "copy"}, recordings[1]]}, "the same log")):
        with pytest.raises(SystemExit, match=why):
            mm.check_config({**config, **change})
    (tmp_path / "there").mkdir()
    (tmp_path / "c.json").write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(SystemExit, match="is there already"):
        mm.prepare(tmp_path / "c.json", tmp_path / "there")


def test_a_formal_run_takes_the_first_fights_after_the_freeze_each_once():
    def fight(start, number, recording="a", boss="genichiro-ashina", **more):
        return {"recording": recording, "boss": boss, "fight": number, "unix_start": start, "unix_end": start + 300.0, **more}
    chosen = [fight(2000, 1), fight(3000, 2), fight(2400, 1, "b", "isshin-sword-saint")]
    check = lambda fights, passed=(): mm.fight_problems(fights, list(passed), FROZEN_AT)
    assert check(chosen) == []
    assert "the same fight" in check([chosen[0], fight(2000.4, 1, "another log of it"), chosen[2]])[0]
    assert "before the freeze" in check([fight(900, 1), *chosen[1:]])[0]
    left_out = fight(2350, 3, reason=None)                          # a lost fight in between, say
    assert "left out without a reason" in check([chosen[0], fight(3000, 4), chosen[2]], [left_out])[0]
    assert check([chosen[0], fight(3000, 4), chosen[2]], [{**left_out, "reason": "录像损坏"}]) == []
    assert check(chosen, [fight(900, 9, reason=None), fight(4000, 5, reason=None), fight(2000.4, 1, "copy", reason=None)]) == []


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


# ---------------------------------------------------------------------------------------------------- the labels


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


def test_a_tap_saved_again_is_one_hit(tmp_path):
    """Its answer was lost on the way; a tap pressed twice at one moment stays two."""
    labels = folder(tmp_path)
    tapped = {"segment": 1, "video_t": 110.0, "tap": True}
    first = labels.mark(tapped)["row"]
    assert labels.mark({**tapped, "again": True})["row"] == first and len(labels.rows("segments_truth")) == 1
    assert labels.mark({**tapped, "video_t": 111.0, "again": True})["row"]["mark"] == "2"
    assert labels.mark(tapped)["row"]["mark"] == "3"


# ------------------------------------------------------------------------------------- matching and the recheck


def test_a_projectile_crossing_the_edge_is_no_error():
    units = [unit(1, 99.6, shot=True), unit(2, 105.0), unit(3, 119.2, shot=True), unit(4, 110.0), unit(5, 99.9)]
    m = mm.match_segment(SEGMENT, [mark(100.4, kind="shot"), mark(105.05)], units)
    assert [u["id"] for _, u in m["crossing"]] == [1]           # fired before the segment, arrived in it
    assert [u["id"] for _, u in m["pairs"]] == [2]
    assert m["missed"] == [] and m["edge"] == 1                 # unit 3 may arrive after the end
    assert [u["id"] for u in m["extra"]] == [4]
    assert mm.match_segment(SEGMENT, [mark(107.0)], units)["missed"]        # a slash where the program has none


def test_everything_that_differs_or_was_not_clear_is_listed_for_the_recheck(tmp_path):
    labels = folder(tmp_path)
    lo = labels.segments[0]["video_start"]
    units = mm.load(labels.out, "units")
    extra = [unit(1000 + i, lo + t) for i, t in enumerate((2.0, 4.0, 6.0, 8.0, 14.0))]
    rewrite(labels, "units", lambda _: units + extra)
    seen = ((2.05, "deflect", "damage", 0), (4.05, "deflect", "unsure", 0), (6.05, "unsure", "unsure", 0), (8.05, "deflect", "contact", 1),
            (10.05, "jump", "no_contact", 0), (12.0, "deflect", "contact", 1), (16.0, "guard", "damage", 0))
    for t, response, outcome, uncertain in seen:
        labels.mark({"segment": 1, "video_t": lo + t, "type": "melee", "response": response, "outcomes": [outcome],
                     "uncertain": bool(uncertain)})
    labels.finish({"segment": 1, "done": True})
    for s in labels.segments[1:]:
        labels.mark({"segment": s["id"], "video_t": s["video_start"] + 10.0, "type": "melee", "response": "deflect",
                     "outcomes": ["contact"]})
        labels.finish({"segment": s["id"], "done": True})
    odd = {"S001": ("jump", "no_contact"), "S002": ("deflect", "damage"), "S003": ("unsure", "unsure"), "S004": ("deflect", "unsure")}
    for s in mm.load(labels.out, "samples"):
        response, outcome = odd.get(s["id"], ("deflect", "contact"))
        labels.sample({"sample": s["id"], "response": response, "outcomes": [outcome]})
    text = report(labels)
    listed = mm.load(labels.out, "recheck")
    kinds = {d.get("sample") or round(d["video_t"] - lo, 2): d["kind"] for d in listed}
    assert kinds == {"S001": "应对不同", "S002": "只有结果不同", "S003": "应对看不清", "S004": "结果看不清",
                     2.05: "只有结果不同", 4.05: "结果看不清", 6.05: "应对看不清", 8.05: "不确定有没有", 10.05: "应对不同",
                     12.0: "不确定有没有", 14.0: "程序多报", 16.0: "程序漏报"}
    assert "98/99" in text                                      # listing them changes no figure: S003 is not judged
    assert set(d["kind"] for d in listed) <= set(json.loads(
        m8_label.PAGE.split("const KINDS=")[1].split(";")[0].replace("'", '"')))


# ------------------------------------------------------------------------------------------------ the settlement


@pytest.mark.parametrize("log, slug, same, none", [
    ("companion_phase3_lightning", "genichiro-ashina", 5, 2), ("isshin_phases_lightning", "isshin-sword-saint", 38, 0),
    ("tomoe_mortal_blade", "genichiro-way-of-tomoe", 7, 0), ("owl_father_phase_change", "owl-father", 10, 0)])
def test_the_settlement_agrees_with_wolfs_animations_in_the_excerpts(log, slug, same, none):
    """Without a trace: shots in an excerpt too short to calibrate Wolf's posture."""
    result, _, _ = st.settle(DATA / f"{log}.csv.gz", st.bosses.get(slug))
    got = [st.agrees(f.hits[i], s) for f, settled in result for i, (s, _) in settled.items()]
    assert (got.count("same"), got.count("none"), got.count("different")) == (same, none, 0)


def test_the_tables_are_plain_csv(tmp_path):
    labels = folder(tmp_path)
    labels.mark({"segment": 1, "video_t": 110.0, "type": "melee", "response": "deflect", "outcomes": ["damage", "posture_break"],
                 "note": "逗号,引号\"和换行\n都在"})
    with open(labels.out / "segments_truth.csv", encoding="utf-8", newline="") as fh:
        (row,) = csv.DictReader(fh)
    assert row["note"] == "逗号,引号\"和换行\n都在" and row["outcomes"] == "damage posture_break"
