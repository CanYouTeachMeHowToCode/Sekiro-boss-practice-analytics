"""The M8 measurement's sampling, sealing and report on made-up units (m8_measure.py, m8_label.py).
Run: python -m pytest research/game_state/tests"""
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

FROZEN, PLAN_COMMIT, FROZEN_AT = "a" * 40, "b" * 40, 1_000


@pytest.fixture(autouse=True)
def checkout(monkeypatch):
    """The checkout the tools see: the frozen commit, nothing changed. A test changes what it returns."""
    state = {"rev-parse": FROZEN, "status": "", "log": PLAN_COMMIT, "show": str(FROZEN_AT)}
    monkeypatch.setattr(mm, "git", lambda command, *rest: state[command])
    return state


def unit(uid, t, response="deflect", where=("v", "genichiro-ashina", 1), **more):
    return {"id": uid, "recording": where[0], "boss": where[1], "fight": where[2], "occurrence": uid, "animation": 3000,
            "numbers": [1], "kinds": ["attack"], "volley": 0, "video_t0": t, "video_t1": t + 0.1, "fired": False, "arrives": None,
            "move": "招", "response": response, "outcomes": ["contact" if response in mm.GIVEN else "no_contact"],
            "hit_responses": [response], "expired": None, "facts": "-0.10 垫步", "flags": [], **more}


def recording(where, name, save, rid=None, t=(100.0, 700.0), state=None):
    """A recording's log, state file and binding as record_session.py writes them: the log's clock from t[0] to t[1], the
    state read every 10 s in that time (the save's, or `state`), one recording ID in both. Returns its config entry."""
    where.mkdir(parents=True, exist_ok=True)
    rid = rid or f"rid-{name}"
    log, status, binding = where / f"fights_{name}.csv", where / f"status_{name}.jsonl", where / f"recording_{name}.json"
    log.write_text("t_perf,t_unix,who\n" + "".join(f"{x},{x + 1e9},wolf\n" for x in t), encoding="utf-8")
    want = state or mm.SAVE_STATE[save]
    snaps = [{"type": "header", "recording_id": rid}] + [
        {"t_perf": t[0] + k, "charmless_active": want["charmless"], "demon_bell_active": want["bell"], "flowing_water_effect": True,
         "ng_cycle": 7, "bosses": [{"entity": 1110800, "seen_s": 5.0, "effects": [5325, *want["difficulty"]],
                                    "difficulty_effects": want["difficulty"]}]}
        for k in range(0, int(t[1] - t[0]) + 1, 10)]
    status.write_text("".join(json.dumps(x) + "\n" for x in snaps), encoding="utf-8")
    binding.write_text(json.dumps({"recording_id": rid, "version_ok": True, "csv": {"sha256": mm.sha256(log)},
                                   "status": {"sha256": mm.sha256(status)}}), encoding="utf-8")
    return {"name": name, "save": save, "log": str(log), "status": str(status), "binding": str(binding), "video": __file__}


VERIFIED = {"verdict": "verified", "why": [], "charmless": [True], "bell": [True], "difficulty": [[7951, 7955]]}

# the plan's six fights, each 260 s long: the main save's (recording m) and the charm save's (recording c)
FIGHTS = [("m", "genichiro-ashina", 1), ("m", "isshin-sword-saint", 1), ("m", "isshin-sword-saint", 2),
          ("c", "genichiro-ashina", 1), ("c", "genichiro-ashina", 2), ("c", "genichiro-ashina", 3)]
SAVE_OF = {"m": "main", "c": "charm"}
GRADE = {"says": {}, "values": {}, "number": 1}


def folder(tmp_path, mode="formal", inferred=30, left_open=(), unclear=(), mixed=(), resolved=(), listed=True):
    """A folder drawn as prepare draws it, from made-up fights: in each 100 hits, 2.5 s apart, every third of them inferred.
    The log supports the others but two: unit 1 (nothing for it) and unit 2 (something against it). unclear: units of one
    hit whose own response is unclear (verdicts of two kinds), in the open list when `listed`; mixed: units of two hits
    the recognition named a deflect and a guard. Units below 100 are the first fight's."""
    out = tmp_path / "run"
    out.mkdir()
    units, found, fights = [], {}, []
    for n, w in enumerate(FIGHTS):
        at = n * 2000.0
        fights.append({"recording": w[0], "boss": w[1], "fight": w[2], "save": SAVE_OF[w[0]], "state": VERIFIED,
                       "posture_scale": 4.0, "video_start": at, "video_end": at + 260.0})
        for i in range(100):
            u = unit(len(units), at + 5 + i * 2.5, "dodge" if i % 3 == 0 else "deflect", w)
            units.append(u)
            if u["response"] == "deflect":
                found[str(u["id"])] = [{**GRADE, "grade": "strong"}]
    units[4]["response"] = "lightning"
    units[4]["hit_responses"] = ["lightning"]
    for i in unclear:
        units[i].update(response="unclear", hit_responses=["unclear"], outcomes=["contact"])
    for i in mixed:
        units[i].update(response="unclear", hit_responses=["deflect", "guard"], numbers=[1, 2], kinds=["attack", "attack"])
    for i in resolved:                  # a shockwave "none" and the blade that met him "dodge": the unit's answer is "dodge"
        units[i].update(response="dodge", hit_responses=["none", "dodge"], numbers=[1, 2], kinds=["bullet", "attack"])
    for f in fights:
        mine = [u for u in units if mm.where(u) == mm.where(f)]
        f["hits"] = sum(len(u["numbers"]) for u in mine)
        f["unclear_hits"] = [u["video_t0"] for u in mine if "unclear" in u["hit_responses"]]
    left_open = [*left_open, *({"code": "unclear", "video_t": units[i]["video_t0"], "units": [i]} for i in unclear if listed)]
    found["1"], found["2"], found["4"] = [{**GRADE, "grade": "none"}], [{**GRADE, "grade": "conflict"}], [{**GRADE, "grade": "weak"}]
    config = {"mode": mode, **mm.PLAN, "inferred": inferred, "commit": FROZEN,
              "recordings": [{**recording(tmp_path / "inputs", "m", "main"),
                              "fights": {"genichiro-ashina": [1], "isshin-sword-saint": [1, 2]}},
                             {**recording(tmp_path / "inputs", "c", "charm"), "fights": {"genichiro-ashina": [1, 2, 3]}}]}
    evidence = {"units": found, "open": [{"recording": "m", "boss": "genichiro-ashina", "fight": 1, "what": "", **a} for a in left_open]}
    segments, key = mm.draw(config, units, fights, evidence)
    by_id = {u["id"]: u for u in units}
    samples = [{"id": k["sample"], "recording": by_id[k["unit"]]["recording"], "boss_zh": "", "fight": 1,
                **mm.shown(by_id[k["unit"]])} for k in key]
    files = {"units": units, "key": key, "evidence": evidence, "segments": segments, "samples": samples}
    for name, data in files.items():
        mm.save(out / f"{name}.json", data)
    mm.save(out / "manifest.json", {
        "mode": mode, "repository_commit": FROZEN, "repository_clean": True, "plan_commit": PLAN_COMMIT, "config": config,
        "units": len(units), "segments": len(segments), "samples": len(samples), "fights": fights,
        "sha256": {f"{n}.json": mm.sha256(out / f"{n}.json") for n in files}, "inputs_sha256": mm.input_hashes(config)})
    return m8_label.Labels(out)


def cards(labels, group="inferred"):
    return [k["sample"] for k in mm.load(labels.out, "key") if k["group"] == group]


def unit_of(labels, sample):
    return next(k["unit"] for k in mm.load(labels.out, "key") if k["sample"] == sample)


def fill(labels, unsure=0, wrong=0, skip=0, answers=None):
    """Say what the program says, but of the inferred cards: the first `skip` not at all, then `unsure`, then `wrong`.
    answers: {unit: another answer} for the other cards."""
    for s in labels.segments:
        labels.finish({"segment": s["id"], "done": True, "timing": {"seconds": 40, "plays": 1, "slow": 1}})
    units, mine = {u["id"]: u for u in mm.load(labels.out, "units")}, cards(labels)
    for k in mm.load(labels.out, "key"):
        n = mine.index(k["sample"]) - skip if k["sample"] in mine else 10_000
        if n >= 0:
            said = units[k["unit"]]["response"] if units[k["unit"]]["response"] != "unclear" else units[k["unit"]]["hit_responses"][0]
            labels.sample({"sample": k["sample"], "response": "unsure" if n < unsure else "jump" if n < unsure + wrong else
                           (answers or {}).get(k["unit"], said), "timing": {"seconds": 10 + n % 3, "plays": 1}})


def report(labels):
    mm.seal(labels.out)
    mm.score(labels.out)
    return (labels.out / "report.md").read_text(encoding="utf-8")


def explain(labels, answers):
    """Claude's answers from the log: {item: right / wrong}, then the score again."""
    with open(labels.out / "explained.csv", "w", encoding="utf-8", newline="") as fh:
        fh.write("item,answer,why\n" + "".join(f"{i},{a},日志里查过\n" for i, a in answers.items()))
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


def test_the_cards_are_thirty_inferred_all_the_log_does_not_support_and_one_it_does_per_fight(tmp_path):
    labels = folder(tmp_path)
    units, evidence = {u["id"]: u for u in mm.load(labels.out, "units")}, mm.load(labels.out, "evidence")
    inferred, check, control = ({unit_of(labels, c) for c in cards(labels, g)} for g in ("inferred", "check", "control"))
    assert len(inferred) == 30 and {units[i]["response"] for i in inferred} == {"dodge"} and check == {1, 2}
    assert sorted(mm.where(units[i]) for i in control) == sorted(FIGHTS)
    assert all(units[i]["response"] in mm.GIVEN and mm.supported(units[i], evidence) for i in control)
    assert len(labels.samples) == 38
    config, fights = (mm.load(labels.out, "manifest")[k] for k in ("config", "fights"))
    assert mm.draw(config, list(units.values()), fights, evidence) == (labels.segments, mm.load(labels.out, "key"))      # the seed decides
    for s in labels.segments:                                            # 20 s of each fight, with every hit found in it
        assert abs(s["video_end"] - s["video_start"] - 20) < 0.002 and len(s["hits"]) in (7, 8)


def test_too_few_to_draw_stops(tmp_path):
    labels = folder(tmp_path)
    config, fights = mm.load(labels.out, "manifest")["config"], mm.load(labels.out, "manifest")["fights"]
    few = [u for u in mm.load(labels.out, "units") if u["id"] < 80]
    with pytest.raises(SystemExit, match="only 27 inferred units, the plan draws 30: nothing was written"):
        mm.draw(config, few, fights, {"units": {}, "open": []})
    with pytest.raises(SystemExit, match="shorter than the 20 s segment"):
        mm.draw(config, few, [dict(fights[0], video_end=15.0), *fights[1:]], {"units": {}, "open": []})


def test_the_page_is_sent_no_answer_and_no_card_before_its_time(tmp_path):
    labels = folder(tmp_path, left_open=[{"code": "conflict", "video_t": 10.0, "units": [2]}])
    for s in labels.segments[:-1]:
        labels.finish({"segment": s["id"], "done": True})
    page = labels.page()
    assert page["samples"] == [] and page["cards"] == 38 and page["clips"] is None
    with pytest.raises(m8_label.Refused, match="先把录像段看完"):
        labels.sample({"sample": "S001", "response": "dodge"})
    assert len(labels.finish({"segment": labels.segments[-1]["id"], "done": True})["samples"]) == 38
    sent = json.dumps({k: v for k, v in labels.page().items() if k != "cards"}, ensure_ascii=False)
    for word in ("response", "outcomes", "evidence", "grade", "group", "control", "conflict", "facts", "expired", *mm.RESPONSES, *mm.GRADES.values()):
        assert word not in sent, word
    with pytest.raises(m8_label.Refused, match="没有要复核的"):
        labels.review({"item": "A1", "answer": "right"})                # nothing open is told before the seal and the score


# ---------------------------------------------------------------------------------------------------- the result


def test_the_verdict_is_a_and_b_and_c_is_only_a_diagnosis(tmp_path):
    """The second round (owner, 2026-12-16): none of MUST_BE_NONE anywhere, and every other open item of priority 1-4 and
    every hit marked missing or not there explained from the log as the program's right answer. The blind cards do not
    count: 6 of 30 the owner labelled otherwise still pass."""
    for name, args, open_, filled, expected in (
            ("pass", {}, [], {"wrong": 6, "unsure": 3}, "**结论：达标**"),
            ("unknown", {}, [{"code": "unknown", "video_t": 30.0, "units": [10]}], {}, "**结论：未达标**"),
            ("again", {}, [{"code": "again", "video_t": 30.0, "units": [9]}], {}, "**结论：未达标**"),
            ("event", {}, [{"code": "event", "video_t": 30.0, "units": []}], {}, "**结论：待逐个解释（还有 1 处）**"),
            ("quiet", {}, [{"code": "none", "video_t": 7.5, "units": [1]}], {}, "**结论：达标**"),
            ("rehearsal", {"mode": "rehearsal", "inferred": 8}, [], {}, "**结论：演练，不下结论**")):
        (tmp_path / name).mkdir()
        labels = folder(tmp_path / name, left_open=open_, **args)
        fill(labels, **filled)
        text = report(labels)
        assert expected in text.split("### A.")[0], name
        assert text.count("达标**") == (expected in ("**结论：达标**", "**结论：未达标**")), name      # the only verdict
    assert "一致 21，不同 6，看不清 3" in (tmp_path / "pass/run/report.md").read_text(encoding="utf-8")
    labels = m8_label.Labels(tmp_path / "event/run")
    assert "**结论：达标**" in explain(labels, {"A1": "right"}) and "| 1 | 失败没对上哪一下 |" in explain(labels, {"A1": "right"})
    text = explain(labels, {"A1": "wrong"})
    assert "**结论：未达标**" in text and "程序错：日志里查过" in text
    for bad in ({"A9": "right"}, {"A1": "maybe"}):
        with pytest.raises(SystemExit, match="explained.csv"):
            explain(labels, bad)


def test_a_hit_marked_missing_waits_for_the_log(tmp_path):
    labels = folder(tmp_path)
    fill(labels)
    s = labels.segments[0]
    labels.mark({"segment": s["id"], "video_t": s["video_start"] + 5, "answer": "missing"})
    text = report(labels)
    assert "**结论：待逐个解释（还有 1 处）**" in text and "你标的漏了或没有的 1 处，逐个对日志查明：程序对 0，程序错 0，还没查 1" in text
    assert "**结论：达标**" in explain(labels, {"P1-1": "right"})       # the log: no attack of his there
    assert "**结论：未达标**" in explain(labels, {"P1-1": "wrong"})     # the log: one the program missed


def test_the_games_verdicts_are_counted_by_evidence_and_never_pass(tmp_path):
    """The owner may disagree with every card of them and the report has no accuracy to hide it in."""
    labels = folder(tmp_path)
    fill(labels, answers={1: "guard", 2: "unsure"})
    text = report(labels)
    part = text.split("#### 游戏有判定的应对")[1].split("### B.")[0]
    assert "| 弹开 | 395 | 393 | 0 | 1 | 1 |" in part and "| 雷反 | 1 | 0 | 1 | 0 | 0 |" in part
    assert "人工看了 8 个：一致 6，不一致 1，看不清 1。其余 388 个没有人看过" in part
    assert "%" not in part and "达标**" not in part and "合起来" not in text


def test_naming_the_action_the_log_calls_too_old_agrees(tmp_path):
    labels = folder(tmp_path)
    first, second = cards(labels)[:2]
    ids = {unit_of(labels, first), unit_of(labels, second)}
    rewrite(labels, "units", lambda us: [dict(u, response="none", expired="dodge") if u["id"] in ids else u for u in us])
    fill(labels)                                                    # says "none" of both
    labels.sample({"sample": first, "response": "dodge"})           # he saw the step; 0.43 s ago is the log's to tell
    text = report(labels)
    assert "一致 30，不同 0" in text and "一致里有 1 个，你标的是那个动作" in text
    assert "| 没观察到应对 | 2 | 2 | 2 | 0 | 0 |" in text


def test_a_hit_the_owner_could_not_see_is_not_counted_as_there(tmp_path):
    labels = folder(tmp_path)
    fill(labels)
    s = labels.segments[0]
    for h, a in ((s["hits"][0], "extra"), (s["hits"][1], "unsure")):
        labels.mark({"segment": s["id"], "hit": h["n"], "video_t": h["video_t0"], "answer": a})
    for t in (5.0, 0.1):                                                # the second one is the edge's
        labels.mark({"segment": s["id"], "video_t": s["video_start"] + t, "answer": "missing"})
    text = report(labels)
    n, found = len(s["hits"]), sum(len(x["hits"]) for x in labels.segments)
    assert f"| {s['id']} | {n} | {n - 2} | 1 | 1 | 1 | 1 |" in text
    assert f"漏掉 1/{found - 1}（确认有的加上漏掉的，看不清的 1 下不算在内）" in text
    lines = []
    mm.score_segments([dict(s, hits=s["hits"][:1])], [{"segment": "1", "row": "1", "video_t": "0", "hit": "1", "answer": "unsure"}],
                      [], {}, lines)
    assert "证据不足" in "".join(lines)                                  # nothing to divide by


# ------------------------------------------------------------------------------------------------- what is left open


def test_evidence_against_an_answer_is_open_even_when_the_owner_agrees_with_it(tmp_path):
    labels = folder(tmp_path, left_open=[{"code": "conflict", "video_t": 10.0, "units": [2], "what": "Boss 的反应 9700（格挡）"}])
    fill(labels)                                                        # the owner says deflect, as the program does
    text = report(labels)
    assert [x["item"] for c in mm.load(labels.out, "review") for x in c["items"]] == ["A1"]
    assert "**优先级 1–3 还有 1 处没有核实**（痕迹和识别矛盾 1）" in text and "只能记成未知" in text
    labels.review({"item": "A1", "answer": "unsure"})
    mm.score(labels.out)
    assert "还有 1 处没有核实" in (labels.out / "report.md").read_text(encoding="utf-8")        # not telling settles nothing
    labels.review({"item": "A1", "answer": "right"})
    mm.score(labels.out)
    assert "优先级 1–3 的都核实过了" in (labels.out / "report.md").read_text(encoding="utf-8")


def test_at_most_seven_clips_the_gravest_first_and_the_rest_not_settled(tmp_path):
    units_at = {i: 5 + i * 2.5 for i in range(100)}
    far = [{"code": "unknown", "video_t": units_at[i], "units": [i]} for i in range(9, 69, 6)]              # ten, priority 4
    grave = [{"code": "event", "video_t": 200.0, "units": []}, {"code": "volley", "video_t": 150.0, "units": [58]},
             {"code": "conflict", "video_t": 150.9, "units": [58]}]                                         # two in one play
    quiet = [{"code": "none", "video_t": 7.5, "units": [1]}, {"code": "limit", "video_t": 12.5, "units": [3]}]
    labels = folder(tmp_path, left_open=far + grave + quiet)
    fill(labels)
    text = report(labels)
    shown = mm.load(labels.out, "review")
    assert len(shown) == 7 and [x["code"] for x in shown[0]["items"]] == ["event"]
    assert [x["code"] for x in shown[1]["items"]] == ["conflict", "volley"]         # one replay, each with its own time and answer
    assert {x["code"] for c in shown[2:] for x in c["items"]} == {"unknown"}
    assert shown[1]["video_start"] == pytest.approx(148.0) and shown[1]["video_end"] == pytest.approx(152.1)
    assert "| 4 | 没见过的狼动画 | 10 | 0 | 0 | 0 | 10 |" in text and "| 5 | 没有任何痕迹 | 1 |" in text
    assert "给你看的 7 段里有 8 处，其余 7 处只记录" in text


def test_the_owners_own_differences_are_open_and_the_blind_count_stays(tmp_path):
    labels = folder(tmp_path)
    fill(labels, wrong=6)
    labels.mark({"segment": 1, "video_t": labels.segments[0]["video_start"] + 5, "answer": "missing"})
    assert "**结论：待逐个解释（还有 1 处）**" in report(labels)
    codes = [x["code"] for c in mm.load(labels.out, "review") for x in c["items"]]
    assert codes[0] == "missing" and set(codes[1:]) == {"blind"}        # a missing hit first
    assert "程序离这里最近的是第" in mm.load(labels.out, "review")[0]["items"][0]["what"]
    sealed = {p.name: p.read_bytes() for p in (labels.out / "sealed").iterdir()}
    for c in mm.load(labels.out, "review"):
        for x in c["items"]:
            labels.review({"item": x["item"], "answer": "right"})
    with pytest.raises(m8_label.Refused, match="封存"):
        labels.sample({"sample": cards(labels)[0], "response": "dodge"})
    with pytest.raises(m8_label.Refused, match="封存"):
        labels.mark({"segment": 1, "video_t": 10.0, "answer": "missing"})
    mm.score(labels.out)
    text = (labels.out / "report.md").read_text(encoding="utf-8")
    assert "一致率 24/30 = 0.8000" in text and "**结论：待逐个解释（还有 1 处）**" in text and "是当时标错了，那样是 30/30。上面的数不变" in text
    assert {p.name: p.read_bytes() for p in (labels.out / "sealed").iterdir()} == sealed


def test_a_difference_the_log_answers_twice_over_waits_behind_the_others(tmp_path):
    labels = folder(tmp_path, mode="rehearsal", inferred=8)
    one = unit_of(labels, cards(labels, "control")[0])
    fill(labels, wrong=1, answers={one: "jump"})
    report(labels)
    assert [x["code"] for c in mm.load(labels.out, "review") for x in c["items"]] == ["blind", "against"]


def test_the_report_tells_how_long_it_took(tmp_path):
    labels = folder(tmp_path, mode="rehearsal", inferred=8)
    fill(labels, unsure=1)
    labels.sample({"sample": cards(labels)[1], "response": "dodge", "timing": {"seconds": 90, "plays": 3, "slow": 2}})
    text = report(labels)
    assert "录像段 6 段，共 240 秒" in text and "样本 16 张" in text
    assert f"最慢的是 {cards(labels)[1]}（101 秒）" in text and "慢放 2 次，重播 2 次，看不清 1 张" in text


def test_every_note_goes_with_its_clip_and_into_the_report(tmp_path):
    """The formal run of 2026-12-16 (owner): the notes were only in samples_truth.csv, and one that asked for Wolf's animation
    IDs was missed. A note goes with its clip and into the report, an agreeing card's too; a review takes a note of its own."""
    labels = folder(tmp_path, mode="rehearsal", inferred=8)
    fill(labels, wrong=1)
    wrong, same = cards(labels)[0], cards(labels)[3]
    units = {u["id"]: u for u in mm.load(labels.out, "units")}
    labels.sample({"sample": wrong, "response": "jump", "note": "看起来在走 | 要查动作 id"})
    labels.sample({"sample": same, "response": units[unit_of(labels, same)]["response"], "note": " 这一下是突刺 "})
    text = report(labels)
    assert [x["note"] for c in mm.load(labels.out, "review") for x in c["items"] if x["item"] == wrong] == ["看起来在走 | 要查动作 id"]
    assert "### 5. 你写的备注" in text and "2 条。" in text and "### 6. 用时" in text
    assert "看起来在走 \\| 要查动作 id" in text and "（不同）" in text and "| 这一下是突刺 |" in text and "（一致）" in text
    labels.review({"item": wrong, "answer": "wrong", "note": "应该是格挡"})
    mm.score(labels.out)
    text = (labels.out / "report.md").read_text(encoding="utf-8")
    assert "3 条。" in text and f"| {wrong} | 复核 | 程序不对 | 应该是格挡 |" in text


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
    with pytest.raises(SystemExit, match="已经封存过了"):
        mm.seal(labels.out)
    (labels.out / "sealed/samples_truth.csv").write_bytes(b"")
    with pytest.raises(SystemExit, match="封存的文件被改过"):
        mm.score(labels.out)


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
        labels.write("segments_truth", mm.SEG_FIELDS, twice)
        with pytest.raises(SystemExit, match=why):
            mm.seal(labels.out)
    labels.write("segments_truth", mm.SEG_FIELDS, [rows[0], dict(rows[0], row="2")])       # two missing at one moment are two
    labels.write("samples_truth", mm.SAMPLE_FIELDS, samples + [samples[0]])
    with pytest.raises(SystemExit, match="重复的或不认识的样本"):
        mm.seal(labels.out)
    labels.write("samples_truth", mm.SAMPLE_FIELDS, samples)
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
    assert mm.check_seal(labels.out)["sha256"].keys() >= {"segments_truth.csv", "samples_truth.csv", "manifest.json", "timing.csv"}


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
    ("key", lambda k: [x for x in k if x["group"] == "check"] + [x for x in k if x["group"] == "inferred"][:29], "in 29 cards"),
    ("key", lambda k: [dict(x, unit=next(y["unit"] for y in k if y["group"] == "inferred")) if x["group"] == "inferred" else x for x in k],
     "1 different inferred units"),
    ("key", lambda k: [x for x in k if x["unit"] != 2], "the log does not support"),
    ("units", lambda us: [dict(u, response="unclear", hit_responses=["dodge", "jump"]) if u["response"] == "dodge" else u
                          for u in us], "inferred units in"),          # a drawn card whose unit is mixed
    ("key", lambda k: [x for x in k if x["group"] != "control"], "one supported verdict of the game per fight"),
    ("evidence", lambda e: {**e, "units": {k: v for k, v in e["units"].items() if k != "5"}}, "the log does not support"),
    ("segments", lambda s: s[:2], "not one segment per fight"),
    ("segments", lambda s: [dict(s[0], video_end=s[0]["video_end"] + 40)] + s[1:], "segment 1 is not 20 s"),
    ("segments", lambda s: [dict(x, hits=x["hits"][1:]) for x in s], "does not list the hits"),
    ("manifest", lambda m: {**m, "fights": [m["fights"][0], *m["fights"][:5]]}, "the plan says"),
    ("manifest", lambda m: {**m, "fights": [dict(f, save="charm") for f in m["fights"]]}, "the plan says")])
def test_a_formal_draw_that_is_not_the_plans_is_not_sealed(tmp_path, name, change, why):
    labels = folder(tmp_path)
    rewrite(labels, name, change)
    with pytest.raises(SystemExit, match=why):
        mm.seal(labels.out)


# ---------------------------------------------------------------------------------------------------- the fights


def test_the_formal_measurement_is_the_plans(tmp_path):
    recordings = [{**recording(tmp_path, "a", "main"), "fights": {"genichiro-ashina": [1], "isshin-sword-saint": [1, 2]}},
                  {**recording(tmp_path, "b", "charm", t=(900.0, 1500.0)), "fights": {"genichiro-ashina": [1, 2, 3]}}]
    config = {"mode": "formal", **mm.PLAN, "commit": FROZEN, "recordings": recordings}
    mm.check_config(config)
    assert mm.PLAN_FIGHTS == {"genichiro-ashina": 4, "isshin-sword-saint": 2}
    twice = {**recordings[0], "fights": {"genichiro-ashina": [1, 1], "isshin-sword-saint": [1, 2]}}
    isshin = {**recordings[0], "fights": {"isshin-sword-saint": [1, 2]}}
    castle = {**recordings[0], "name": "copy", "fights": {"genichiro-ashina": [1]}}
    for change, why in (({"inferred": 50}, "inferred = 50"), ({"segment_s": 60}, "segment_s = 60"), ({"commit": "0"}, "frozen commit"),
                        ({"recordings": recordings[:1]}, "the charm save's fights {}"), ({"segments": 1}, "one segment"),
                        ({"mode": "x"}, "mode"), ({"recordings": [{**recordings[0], "video": "gone.mp4"}]}, "not there: gone.mp4"),
                        ({"recordings": [twice, recordings[1]]}, "listed twice"),
                        ({"recordings": [{**recordings[0], "save": "x"}, recordings[1]]}, "save 'x'"),
                        ({"recordings": [{**recordings[1], "save": "main"}, recordings[0]]}, "the charm save's fights"),
                        ({"recordings": [isshin, castle, recordings[1]]}, "the same log"),
                        ({"recordings": [{**recordings[0], "status": recordings[1]["status"]}, recordings[1]]}, "not this recording's"),
                        ({"recordings": [{**recordings[0], "binding": None}, recordings[1]]}, "no state file or binding")):
        with pytest.raises(SystemExit, match=why):
            mm.check_config({**config, **change})
    (tmp_path / "there").mkdir()
    (tmp_path / "c.json").write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(SystemExit, match="is there already"):
        mm.prepare(tmp_path / "c.json", tmp_path / "there")


def test_a_formal_run_takes_the_first_fights_after_the_freeze_each_once():
    def fight(start, number, recording="a", boss="genichiro-ashina", **more):
        return {"recording": recording, "boss": boss, "fight": number, "unix_start": start, "unix_end": start + 300.0, **more}
    chosen = [fight(2000, 1, state=VERIFIED), fight(3000, 2, state=VERIFIED), fight(2400, 1, "b", "isshin-sword-saint", state=VERIFIED)]
    check = lambda fights, passed=(): mm.fight_problems(fights, list(passed), FROZEN_AT)
    assert check(chosen) == []
    assert "the same fight" in check([chosen[0], fight(2000.4, 1, "another log of it", state=VERIFIED), chosen[2]])[0]
    assert "before the freeze" in check([fight(900, 1, state=VERIFIED), *chosen[1:]])[0]
    left_out = fight(2350, 3, reason=None)                          # a lost fight in between, say
    assert "left out without a reason" in check([chosen[0], fight(3000, 4, state=VERIFIED), chosen[2]], [left_out])[0]
    assert check([chosen[0], fight(3000, 4, state=VERIFIED), chosen[2]], [{**left_out, "reason": "录像损坏"}]) == []
    assert check(chosen, [fight(900, 9, reason=None), fight(4000, 5, reason=None), fight(2000.4, 1, "copy", reason=None)]) == []
    # each fight's state, read in its own time, is its save's: Wolf's posture maximum plays no part (plan item 30)
    unread = {"verdict": "unverified", "why": ["狼的交符、钟鬼一次都没读到"]}
    assert "状态待核" in check([dict(chosen[0], save="main", state=unread), *chosen[1:]])[0]
    assert "没有读状态" in check([{k: v for k, v in chosen[0].items() if k != "state"}, *chosen[1:]])[0]


# ---------------------------------------------------------------------------------------------------- the labels


def test_a_label_that_cannot_be_right_is_refused(tmp_path):
    labels = folder(tmp_path)
    s = labels.segments[0]
    h, good = s["hits"][0], {"segment": s["id"], "video_t": s["video_start"] + 3, "answer": "missing"}
    for change, why in (({"video_t": s["video_start"] - 1}, "不在这一段里"), ({"answer": "present"}, "不认识的答案"), ({"segment": 9}, "没有段 9"),
                        ({"hit": 99, "answer": "extra"}, "没有第 99 下"), ({"hit": h["n"]}, "没有第"), ({"answer": "extra"}, "没有第 ？ 下")):
        with pytest.raises(m8_label.Refused, match=why):
            labels.mark({**good, **change})
    with pytest.raises(m8_label.Refused, match="没有段 9"):
        labels.finish({"segment": 9, "done": True})
    assert labels.rows("segments_truth") == [] and labels.done() == []
    for x in labels.segments:
        labels.finish({"segment": x["id"], "done": True})
    for b, why in (({"sample": "S001"}, "没选应对"), ({"sample": "S001", "response": "unclear"}, "没选应对"), ({"sample": "S999"}, "没有样本")):
        with pytest.raises(m8_label.Refused, match=why):
            labels.sample(b)
    assert labels.rows("samples_truth") == []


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


def test_every_kind_of_open_item_has_its_words():
    for code, (priority, name, question, effect) in {**st.KINDS, **mm.OWN_KINDS}.items():
        assert 1 <= priority <= 5 and name and effect and (question or priority == 5), code


# ------------------------------------------------------------------------------------- one hit the recognition cannot tell


def test_one_hit_with_a_deflect_and_a_guard_fails_the_round(tmp_path):
    """Owner, 2026-12-17: a hit whose own response is unclear (a deflect at 0.70 s and a guard at 0.75 s fell to it, so the
    recognition says "看不出来"; test_m8_settlement has that hit) must be none in the second round. Everything else passes (no other open item, no
    mark, every card as the program says): the round fails, whether the open list has it or not; counted from the hits."""
    for name, args, expected in (("clean", {}, "**结论：达标**"),
                                 ("listed", {"unclear": [10]}, "**结论：未达标**"),
                                 ("missing from the list", {"unclear": [10], "listed": False}, "**结论：未达标**")):
        (tmp_path / name).mkdir()
        labels = folder(tmp_path / name, **args)
        fill(labels)
        text = report(labels)
        assert expected in text.split("### A.")[0], name
        if args:
            assert "| 逐击认不出来（同一下有两种判定，这一下的应对是“看不出来”）：必须是 0 | 按逐击数据 1 下，待查清单 " \
                   f"{1 if args.get('listed', True) else 0} 处，不通过 |" in text, name
    assert "| 逐击认不出来（同一下有两种判定，这一下的应对是“看不出来”）：必须是 0 | 按逐击数据 0 下，待查清单 0 处 |" in \
           (tmp_path / "clean/run/report.md").read_text(encoding="utf-8")


def test_an_unclear_item_with_no_such_hit_or_hits_that_do_not_add_up_give_no_verdict(tmp_path):
    labels = folder(tmp_path, left_open=[{"code": "unclear", "video_t": 30.0, "units": [10]}])    # listed, not in the hits
    fill(labels)
    text = report(labels)
    assert "**结论：逐击数据和待查清单对不上，不下结论**" in text and "认不出来的一下：各场 0，测量单位里 0，待查清单 1" in text
    (tmp_path / "two").mkdir()
    other = folder(tmp_path / "two")
    rewrite(other, "manifest", lambda m: {**m, "fights": [dict(m["fights"][0], hits=99), *m["fights"][1:]]})
    fill(other)
    text = report(other)
    assert "**结论：逐击数据和待查清单对不上，不下结论**" in text and "各场一共 599 下，测量单位里 600 下" in text


def test_a_card_of_hits_named_differently_and_cant_tell_are_counted_apart(tmp_path):
    """Two recognised hits in one unit, a deflect and a guard: the card's one answer cannot be both. Counted apart, no
    failure of the recognition; such a unit is never drawn, so the inferred cards stay 30 that can be judged (owner,
    2026-12-17); the round still passes. "Can't tell" is listed too."""
    labels = folder(tmp_path, mixed=list(range(0, 100, 3)))           # the first fight's 34 inferred units
    units = {u["id"]: u for u in mm.load(labels.out, "units")}
    drawn = [unit_of(labels, c) for c in cards(labels)]
    assert len(drawn) == 30 and all(units[i]["response"] in mm.CARDED for i in drawn) and not [i for i in drawn if i < 100]
    fill(labels, unsure=2)
    text = report(labels)
    assert "**结论：达标**" in text
    assert "合成一个测量单位的几下，程序各自认出了不同的应对：34 个单位。一张卡只能答一个应对，它们不抽成推断卡，不占 C 的 30 张。" in text
    assert "你标“看不清”的卡片：2 张" in text and "随机抽了 30 个：一致 28，不同 0，看不清 2。" in text and "另有" not in text
    assert not [x for c in mm.load(labels.out, "review") for x in c["items"] if x["code"] == "blind"]
    (tmp_path / "one").mkdir()
    one = folder(tmp_path / "one", unclear=[0])                     # an inferred unit, now a hit A fails on: no card either
    assert 0 not in [unit_of(one, c) for c in cards(one)] and len(cards(one)) == 30
    # merged hits named differently, the unit's answer one of theirs (the 2026-12-17 rehearsal's Isshin 3045): every
    # inferred unit so; none is drawn, and a formal draw stops
    every = [u for u in range(600) if u % 100 % 3 == 0]
    (tmp_path / "met").mkdir()
    met = folder(tmp_path / "met", mode="rehearsal", resolved=every)
    assert cards(met) == []
    fill(met)
    assert "合成一个测量单位的几下，程序各自认出了不同的应对：204 个单位" in report(met)
    (tmp_path / "formal").mkdir()
    with pytest.raises(SystemExit, match="only 0 inferred units, the plan draws 30"):
        folder(tmp_path / "formal", resolved=every)


# ------------------------------------------------------------------------------------------- plan item 30 (2026-12-19)


def test_each_fights_state_is_read_in_its_own_time_and_unknown_counts_for_nothing():
    """fight_state(): verified only with Wolf's charm and bell read, the same throughout and the save's, and the boss's
    difficulty effects the save's; an unknown reading (a load) counts for neither. Yashariku's Sugar changes none of it."""
    def snap(t, charm=True, bell=True, diff=(7951, 7955)):
        return {"t_perf": t, "charmless_active": charm, "demon_bell_active": bell, "flowing_water_effect": True, "ng_cycle": 7,
                "bosses": [{"entity": 1110800, "seen_s": 5.0, "effects": [5325, *(diff or (7040, 7540, 7903))],
                            "difficulty_effects": list(diff) if diff else None}]}
    rows = [snap(10), snap(20, charm=None, bell=None, diff=None), snap(30)]
    ok = mm.fight_state(rows, 0, 40, {1110800, 1110801}, "main")
    assert ok["verdict"] == "verified" and ok["difficulty"] == [(7951, 7955)] and ok["readings"] == 3
    assert (ok["wolf_first_s"], ok["wolf_gap_s"], ok["boss_first_s"], ok["boss_gap_s"]) == (10, 20, 10, 20)
    assert mm.fight_state(rows, 0, 40, {1110800}, "charm")["verdict"] == "unverified"                  # another save's state
    assert "一次都没读到" in mm.fight_state([snap(20, None, None, None)], 0, 40, {1110800}, "main")["why"][0]
    assert "前后不一致" in mm.fight_state([snap(10), snap(30, bell=False)], 0, 40, {1110800}, "main")["why"][0]
    assert mm.fight_state(rows, 50, 90, {1110800}, "main")["verdict"] == "unverified"                  # nothing in its time
    placeholder = [snap(10, diff=None), snap(11, diff=(7951, 7955))]                                     # [] read as unknown
    assert mm.fight_state(placeholder, 0, 40, {1110800}, "main")["verdict"] == "verified"
    # a file of an earlier rule concluded [7903] from the placeholder: the raw effects are read again, not its conclusion
    early = snap(12)
    early["bosses"] = [{"entity": 1110801, "seen_s": 1.2, "effects": [5325, 7041, 7541, 7903], "difficulty_effects": [7903]}]
    assert mm.fight_state([early, snap(13)], 0, 40, {1110800, 1110801}, "main")["difficulty"] == [(7951, 7955)]


def test_a_state_file_or_log_that_is_not_the_recordings_is_found(tmp_path):
    """binding_problems() (plan item 30): another recording's state, a log or state changed or cut short after it was
    recorded, another game version, a state that does not cover the log."""
    a, b = recording(tmp_path / "a", "a", "main"), recording(tmp_path / "b", "b", "charm", t=(900.0, 1500.0))
    assert mm.binding_problems(a) == []
    assert any("not this recording's" in p for p in mm.binding_problems({**a, "status": b["status"]}))
    for kind in ("log", "status"):
        bad = recording(tmp_path / f"cut-{kind}", "x", "main")
        Path(bad[kind]).write_text(Path(bad[kind]).read_text(encoding="utf-8")[:-40], encoding="utf-8")
        assert any("not the one the recording wrote" in p for p in mm.binding_problems(bad))
    other = recording(tmp_path / "v", "v", "main")
    data = json.loads(Path(other["binding"]).read_text(encoding="utf-8"))
    Path(other["binding"]).write_text(json.dumps({**data, "version_ok": False}), encoding="utf-8")
    assert any("another game version" in p for p in mm.binding_problems(other))
    short = recording(tmp_path / "s", "s", "main")
    rows = Path(short["status"]).read_text(encoding="utf-8").splitlines()[:5]       # the state stops early
    Path(short["status"]).write_text("\n".join(rows) + "\n", encoding="utf-8")
    data = json.loads(Path(short["binding"]).read_text(encoding="utf-8"))
    Path(short["binding"]).write_text(json.dumps({**data, "status": {"sha256": mm.sha256(short["status"])}}), encoding="utf-8")
    assert any("does not cover the log's time" in p for p in mm.binding_problems(short))


@pytest.mark.parametrize("kind", ["log", "status", "binding"])
def test_an_input_changed_after_prepare_stops_the_seal_and_the_score(tmp_path, kind):
    labels = folder(tmp_path)
    fill(labels)
    path = Path(mm.load(labels.out, "manifest")["config"]["recordings"][0][kind])
    keep = path.read_bytes()
    path.write_bytes(keep + b" ")
    with pytest.raises(SystemExit, match="输入文件和准备时的不一样"):
        mm.seal(labels.out)
    path.write_bytes(keep)
    mm.seal(labels.out)
    path.write_bytes(keep + b" ")
    with pytest.raises(SystemExit, match="输入文件和准备时的不一样"):
        mm.score(labels.out)
    assert not (labels.out / "report.md").exists()


def test_a_deflect_pressed_in_the_frame_of_its_hit_needs_support_of_its_own(tmp_path):
    """Plan item 30: Wolf's posture decided it, so it does not support it; another member's strong evidence cannot cover
    it either. It becomes a check card, and the report lists every such hit, settled or not."""
    u = unit(7, 10.0, numbers=[1, 2], kinds=["attack", "attack"], hit_responses=["deflect", "deflect"])
    strong = {**GRADE, "grade": "strong"}
    lone = {**GRADE, "grade": "none", "repress": {"basis": "posture", "press_s": 0.0, "frame_gap_s": 0.017}}
    assert mm.grade_of(u, {"units": {"7": [strong, lone]}}) == "none"
    assert mm.unsupported([u], {"units": {"7": [strong, lone]}}) == [7]
    assert mm.grade_of(u, {"units": {"7": [strong, {**lone, "grade": "weak"}]}}) == "strong"
    assert mm.grade_of(u, {"units": {"7": [strong, {**strong, "grade": "conflict"}]}}) == "conflict"
    labels = folder(tmp_path)
    evidence = mm.load(labels.out, "evidence")
    first = next(k for k, v in evidence["units"].items() if v and v[0]["grade"] == "strong")
    evidence["units"][first] = [{**v, "repress": {"basis": "unsettled", "press_s": 0.0, "frame_gap_s": 0.018},
                                 "used": {"wolf_posture_raw": {"lost": 11, "left": 300}}} for v in evidence["units"][first]]
    rewrite(labels, "evidence", lambda _: evidence)
    text = mm.load(labels.out, "evidence")
    assert text["units"][first][0]["repress"]["basis"] == "unsettled"
    lines = []
    mm.score_candidates(mm.load(labels.out, "units"), text, lines)
    out = "\n".join(lines)
    assert "一共 1 个" in out and "没有依据，保留弹开动画" in out and "扣 11，剩 300" in out
