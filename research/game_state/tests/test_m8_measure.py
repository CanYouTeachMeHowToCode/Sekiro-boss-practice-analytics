"""The M8 measurement's tools on made-up units (m8_measure.py, m8_label.py) and on the excerpts of backend/tests/data
(m8_settlement.py). Run: python -m pytest research/game_state/tests"""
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


def unit(uid, t, response="deflect", where=("v", "genichiro-ashina", 1)):
    return {"id": uid, "recording": where[0], "boss": where[1], "fight": where[2], "animation": 3000, "numbers": [1],
            "kinds": ["attack"], "volley": 0, "video_t0": t, "video_t1": t + 0.1, "move": "招", "response": response,
            "outcomes": ["contact" if response in mm.GIVEN else "no_contact"], "flags": []}


# the plan's three fights, each 260 s long
FIGHTS = [("v", "genichiro-ashina", 1), ("v", "genichiro-ashina", 2), ("w", "isshin-sword-saint", 1)]


def folder(tmp_path, mode="formal", inferred=50):
    """A folder drawn as prepare draws it, from made-up fights: in each 100 hits, 2.5 s apart, every third of them inferred.
    Of the others the settlement confirms all but two (no trace, and one that says otherwise) and the lightning."""
    out = tmp_path / "run"
    out.mkdir()
    units, settled, fights = [], {}, []
    for n, w in enumerate(FIGHTS):
        at = n * 2000.0
        fights.append({"recording": w[0], "boss": w[1], "fight": w[2], "video_start": at, "video_end": at + 260.0})
        for i in range(100):
            u = unit(len(units), at + 5 + i * 2.5, "dodge" if i % 3 == 0 else "deflect", w)
            units.append(u)
            if u["response"] == "deflect":
                settled[str(u["id"])] = [{"settled": "deflect", "agrees": "same", "flags": [], "response": "deflect"}]
    settled["1"][0].update(settled="none", agrees="none")
    settled["2"][0].update(settled="guard", agrees="different")
    units[4]["response"] = "lightning"
    del settled["4"]
    config = {"mode": mode, **mm.PLAN, "inferred": inferred, "commit": FROZEN,
              "recordings": [{"name": "v", "video": "none.mp4", "fights": {"genichiro-ashina": [1, 2]}},
                             {"name": "w", "video": "none.mp4", "fights": {"isshin-sword-saint": [1]}}]}
    settlement = {"units": settled, "reverse": []}
    segments, key = mm.draw(config, units, fights, settlement)
    by_id = {u["id"]: u for u in units}
    samples = [{"id": k["sample"], "recording": by_id[k["unit"]]["recording"], "boss_zh": "", "fight": 1, "move": "招", "hit": "",
                "video_t0": by_id[k["unit"]]["video_t0"], "video_t1": by_id[k["unit"]]["video_t1"]} for k in key]
    files = {"units": units, "key": key, "settlement": settlement, "segments": segments, "samples": samples}
    for name, data in files.items():
        mm.save(out / f"{name}.json", data)
    mm.save(out / "manifest.json", {
        "mode": mode, "repository_commit": FROZEN, "repository_clean": True, "plan_commit": PLAN_COMMIT, "config": config,
        "units": len(units), "segments": len(segments), "samples": len(samples), "fights": fights,
        "sha256": {f"{n}.json": mm.sha256(out / f"{n}.json") for n in files}})
    return m8_label.Labels(out)


def cards(labels, group="inferred"):
    return [k["sample"] for k in mm.load(labels.out, "key") if k["group"] == group]


def fill(labels, unsure=0, wrong=0, skip=0):
    """Say what the program says, but of the inferred cards: the first `skip` not at all, then `unsure`, then `wrong`."""
    for s in labels.segments:
        labels.finish({"segment": s["id"], "done": True})
    units, mine = {u["id"]: u for u in mm.load(labels.out, "units")}, cards(labels)
    for k in mm.load(labels.out, "key"):
        n = mine.index(k["sample"]) - skip if k["sample"] in mine else 10_000
        if n >= 0:
            labels.sample({"sample": k["sample"], "response": "unsure" if n < unsure else "jump" if n < unsure + wrong else
                           units[k["unit"]]["response"]})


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


# -------------------------------------------------------------------------------------------------- what is drawn


def test_the_owner_sees_the_inferred_ones_and_what_the_settlement_does_not_confirm(tmp_path):
    labels = folder(tmp_path)
    units = {u["id"]: u for u in mm.load(labels.out, "units")}
    key = mm.load(labels.out, "key")
    drawn = {g: [units[k["unit"]] for k in key if k["group"] == g] for g in ("inferred", "check")}
    assert len(drawn["inferred"]) == 50 and {u["response"] for u in drawn["inferred"]} == {"dodge"}
    assert {u["id"] for u in drawn["check"]} == {1, 2, 4}               # no trace, another settlement, a lightning
    assert len({k["unit"] for k in key}) == len(key) == len(labels.samples)
    for s in labels.segments:                                           # 20 s of each fight, with every hit found in it
        assert abs(s["video_end"] - s["video_start"] - 20) < 0.002 and len(s["hits"]) in (7, 8)
    assert folder_draw(labels) == (labels.segments, key)                # the seed decides


def folder_draw(labels):
    config = mm.load(labels.out, "manifest")["config"]
    return mm.draw(config, mm.load(labels.out, "units"), mm.load(labels.out, "manifest")["fights"], mm.load(labels.out, "settlement"))


def test_too_few_to_draw_stops(tmp_path):
    labels = folder(tmp_path)
    config, fights = mm.load(labels.out, "manifest")["config"], mm.load(labels.out, "manifest")["fights"]
    few = [u for u in mm.load(labels.out, "units") if u["id"] < 120]
    with pytest.raises(SystemExit, match="only 41 inferred units, the plan draws 50: nothing was written"):
        mm.draw(config, few, fights, {"units": {}, "reverse": []})
    with pytest.raises(SystemExit, match="shorter than the 20 s segment"):
        mm.draw(config, few, [dict(fights[0], video_end=15.0), *fights[1:]], {"units": {}, "reverse": []})


def test_the_page_is_not_sent_the_programs_answers(tmp_path):
    labels = folder(tmp_path)
    fill(labels)
    page = labels.page()
    sent = json.dumps({k: page[k] for k in ("segments", "samples")}, ensure_ascii=False)
    assert page["recheck"] is None
    for word in ("response", "outcomes", "settle", "group", "unit", "flags", *mm.RESPONSES):
        assert word not in sent, word


# ---------------------------------------------------------------------------------------------------- the result


def test_only_the_whole_filled_fifty_gives_a_verdict(tmp_path):
    for name, args, filled, expected in (
            ("pass", {}, {"wrong": 5}, "**达标**"), ("fail", {}, {"wrong": 6}, "**未达标**"), ("five", {}, {"unsure": 5}, "**达标**"),
            ("six", {}, {"unsure": 6}, "**证据不足（能判断的不够）**"),
            ("rehearsal", {"mode": "rehearsal", "inferred": 8}, {}, "**演练，不下结论**")):
        (tmp_path / name).mkdir()
        labels = folder(tmp_path / name, **args)
        fill(labels, **filled)
        assert expected in report(labels).split("### 2.")[1].split("### 3.")[0], name
    assert mm.verdict("formal", 40, 40, 40, 40) == mm.verdict("formal", 50, 45, 45, 45) == "样本不合规，不下结论"


def test_the_two_parts_are_counted_apart(tmp_path):
    labels = folder(tmp_path)
    fill(labels, wrong=5)
    one, two, three = cards(labels, "check")
    by_card = {k["sample"]: k["unit"] for k in mm.load(labels.out, "key")}
    answers = {1: "guard", 2: "deflect", 4: "unsure"}                   # wrong, right after all, cannot tell
    for c in (one, two, three):
        labels.sample({"sample": c, "response": answers[by_card[c]]})
    text = report(labels)
    given = sum(u["response"] in mm.GIVEN for u in mm.load(labels.out, "units"))
    assert given == 198 and "一共 198 个单位。结算痕迹证实 195 个；证实不了的 3 个给你看了" in text
    assert "准确率 196/197 = 0.9949" in text and "准确率 45/50 = 0.9000" in text
    assert "| 弹开 | 197 | 195 | 1 | 1 | 0 |" in text and "| 雷反 | 1 | 0 | 0 | 0 | 1 |" in text
    assert "| 垫步 | 102 | 50 | 45 | 跳 5 | 0 |" in text and "| 跳 | 0 | 0 | 0 | 0 | 0 |" in text
    assert "估计 96.3%" in text                                          # 0.66 of 196/197 and 0.34 of 45/50


def test_the_segments_tell_what_is_missing_and_what_is_not_there(tmp_path):
    labels = folder(tmp_path)
    fill(labels)
    s = labels.segments[0]
    lo = s["video_start"]
    for t in (lo + 5.0, lo + 0.1):                                       # the second one is the edge's
        labels.mark({"segment": s["id"], "video_t": t, "answer": "missing"})
    for h, a in ((s["hits"][0], "extra"), (s["hits"][1], "unsure")):
        labels.mark({"segment": s["id"], "hit": h["n"], "video_t": h["video_t0"], "answer": a})
    rewrite(labels, "settlement", lambda x: {**x, "reverse": [{"recording": "v", "boss": "genichiro-ashina", "fight": 1,
                                                               "video_t": 50.0, "what": "狼掉血 30"}]})
    text = report(labels)
    found = sum(len(x["hits"]) for x in labels.segments)
    assert f"| {s['id']} | {len(s['hits'])} | 1 | 1 | 1 | 1 |" in text
    assert f"漏掉 1/{found}，" in text and f"多出来 1/{found}。" in text
    kinds = sorted(d["kind"] for d in mm.load(labels.out, "recheck"))
    assert kinds == sorted(["程序漏报", "程序漏报", "程序多报", "有没有看不清", "痕迹对不上"])


def test_what_differs_is_listed_and_the_recheck_never_changes_the_verdict(tmp_path):
    labels = folder(tmp_path)
    fill(labels, unsure=1, wrong=6)
    assert "## 复核后" not in report(labels)
    listed = mm.load(labels.out, "recheck")
    assert sorted(d["kind"] for d in listed) == ["应对不同"] * 6 + ["应对看不清"]
    assert set(d["kind"] for d in listed) | {"程序漏报", "程序多报", "痕迹对不上", "有没有看不清"} == set(json.loads(
        m8_label.PAGE.split("const KINDS=")[1].split(";")[0].replace("'", '"')))
    sealed = (labels.out / "sealed/samples_truth.csv").read_bytes()
    with pytest.raises(m8_label.Refused, match="封存"):
        labels.sample({"sample": cards(labels)[0], "response": "dodge"})            # a page opened before the seal
    for c in cards(labels)[:7]:
        labels.sample({"sample": c, "response": "dodge", "note": "标错了", "recheck": True})
    assert (labels.out / "sealed/samples_truth.csv").read_bytes() == sealed
    mm.score(labels.out)
    blind, after = (labels.out / "report.md").read_text(encoding="utf-8").split("## 复核后")
    assert "准确率 43/49" in blind and "**未达标**" in blind
    assert "准确率 50/50" in after and "达标**" not in after
    with pytest.raises(SystemExit, match="已经封存过了"):
        mm.seal(labels.out)
    (labels.out / "sealed/samples_truth.csv").write_bytes(sealed + b"\n")
    with pytest.raises(SystemExit, match="封存的文件被改过"):
        mm.score(labels.out)


# ------------------------------------------------------------------------------------- the seal and the versions


def test_nothing_is_sealed_or_scored_until_every_label_is_filled_in(tmp_path):
    labels = folder(tmp_path)
    fill(labels, skip=1)
    labels.finish({"segment": 2, "done": False})
    with pytest.raises(SystemExit, match=f"段 2 还没点“看完了”\n还有 1 个样本没标：{cards(labels)[0]}"):
        mm.seal(labels.out)
    with pytest.raises(SystemExit, match="还没封存"):
        mm.score(labels.out)
    assert not (labels.out / "sealed").exists() and not (labels.out / "report.md").exists()
    labels.finish({"segment": 2, "done": True})
    labels.sample({"sample": cards(labels)[0], "response": "unsure"})        # "can't tell" is an answer
    mm.seal(labels.out)


def test_a_row_in_the_tables_twice_is_not_sealed(tmp_path):
    labels = folder(tmp_path)
    fill(labels)
    s = labels.segments[0]
    labels.mark({"segment": s["id"], "video_t": s["video_start"] + 3, "answer": "missing"})
    labels.mark({"segment": s["id"], "video_t": s["video_start"] + 4, "answer": "missing"})
    rows, samples = labels.rows("segments_truth"), labels.rows("samples_truth")
    assert [r["row"] for r in rows] == ["1", "2"]
    hit = dict(rows[0], row="3", hit="1", answer="extra")
    for twice, why in (([rows[0], rows[0]], "的 1 在表里有 2 行"), ([hit, dict(hit, row="4", answer="unsure")], "的 hit 1 在表里有 2 行")):
        labels.write("segments_truth", twice)
        with pytest.raises(SystemExit, match=why):
            mm.seal(labels.out)
    labels.write("segments_truth", [rows[0], dict(rows[0], row="2")])       # two missing at the same moment are two
    labels.write("samples_truth", samples + [samples[0]])
    with pytest.raises(SystemExit, match="重复的或不认识的样本"):
        mm.seal(labels.out)
    labels.write("samples_truth", samples)
    mm.seal(labels.out)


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
    labels = folder(tmp_path, mode="rehearsal", inferred=8)
    fill(labels)
    checkout["rev-parse"] = "c" * 40
    assert "注意：计分时的代码是" in report(labels)


@pytest.mark.parametrize("name, change, why", [
    ("key", lambda k: [x for x in k if x["group"] == "check"] + [x for x in k if x["group"] == "inferred"][:49], "in 49 cards"),
    ("key", lambda k: [dict(x, unit=next(y["unit"] for y in k if y["group"] == "inferred")) if x["group"] == "inferred" else x for x in k],
     "1 different inferred units"),
    ("key", lambda k: [x for x in k if x["unit"] != 2], "the settlement does not confirm"),
    ("settlement", lambda s: {**s, "units": {k: v for k, v in s["units"].items() if k != "5"}}, "the settlement does not confirm"),
    ("segments", lambda s: s[:2], "not one segment per fight"),
    ("segments", lambda s: [dict(s[0], video_end=s[0]["video_end"] + 40)] + s[1:], "segment 1 is not 20 s"),
    ("segments", lambda s: [dict(x, hits=x["hits"][1:]) for x in s], "does not list the hits"),
    ("manifest", lambda m: {**m, "fights": [m["fights"][0], m["fights"][0], m["fights"][2]]}, "the plan says")])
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
    for change, why in (({"inferred": 30}, "inferred = 30"), ({"segment_s": 60}, "segment_s = 60"), ({"commit": "0"}, "frozen commit"),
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


# ---------------------------------------------------------------------------------------------------- the labels


def test_a_label_that_cannot_be_right_is_refused(tmp_path):
    labels = folder(tmp_path)
    s = labels.segments[0]
    h, good = s["hits"][0], {"segment": s["id"], "video_t": s["video_start"] + 3, "answer": "missing"}
    for change, why in (({"video_t": s["video_start"] - 1}, "不在这一段里"), ({"answer": "present"}, "不认识的答案"), ({"segment": 9}, "没有段 9"),
                        ({"hit": 99, "answer": "extra"}, "没有第 99 下"), ({"hit": h["n"]}, "没有第"), ({"answer": "extra"}, "没有第 ？ 下")):
        with pytest.raises(m8_label.Refused, match=why):
            labels.mark({**good, **change})
    for b, why in (({"sample": "S001"}, "没选应对"), ({"sample": "S001", "response": "unclear"}, "没选应对"), ({"sample": "S999"}, "没有样本")):
        with pytest.raises(m8_label.Refused, match=why):
            labels.sample(b)
    with pytest.raises(m8_label.Refused, match="没有段 9"):
        labels.finish({"segment": 9, "done": True})
    assert labels.rows("segments_truth") == labels.rows("samples_truth") == [] and labels.done() == []


def test_a_listed_hit_has_one_answer_and_a_moment_one_row(tmp_path):
    labels = folder(tmp_path)
    s = labels.segments[0]
    h = s["hits"][0]
    say = {"segment": s["id"], "hit": h["n"], "video_t": h["video_t0"]}
    labels.mark({**say, "answer": "extra"})
    labels.mark({**say, "answer": "unsure"})
    gone = {"segment": s["id"], "video_t": s["video_start"] + 3, "answer": "missing"}
    first = labels.mark(gone)["row"]
    assert labels.mark(gone)["row"]["row"] == first["row"]              # its answer was lost, and it was pressed again
    assert sorted((r["hit"], r["answer"]) for r in labels.rows("segments_truth")) == [("", "missing"), (str(h["n"]), "unsure")]
    labels.mark({"segment": s["id"], "row": first["row"], "delete": True})
    with pytest.raises(m8_label.Refused, match="已经不在了"):
        labels.mark({"segment": s["id"], "row": first["row"], "delete": True})


# ------------------------------------------------------------------------------------------------ the settlement


@pytest.mark.parametrize("log, slug, same, none", [
    ("companion_phase3_lightning", "genichiro-ashina", 5, 2), ("isshin_phases_lightning", "isshin-sword-saint", 39, 0),
    ("tomoe_mortal_blade", "genichiro-way-of-tomoe", 7, 0), ("owl_father_phase_change", "owl-father", 10, 0)])
def test_the_settlement_agrees_with_wolfs_animations_in_the_excerpts(log, slug, same, none):
    """Without a trace: shots in an excerpt too short to calibrate Wolf's posture."""
    result, _, _ = st.settle(DATA / f"{log}.csv.gz", st.bosses.get(slug))
    got = [st.agrees(f.hits[i], s) for f, settled in result for i, (s, _) in settled.items()]
    assert (got.count("same"), got.count("none"), got.count("different")) == (same, none, 0)
