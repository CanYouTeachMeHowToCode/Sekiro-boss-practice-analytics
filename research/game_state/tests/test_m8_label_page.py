"""The labelling page (m8_label.py) in a browser, against a server whose answers are held back: what a key does is its own,
in order, whatever is still on its way. Needs playwright and Chrome, and is skipped without them.
Run: python -m pytest research/game_state/tests/test_m8_label_page.py"""
import threading
from http.server import ThreadingHTTPServer

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
from test_m8_measure import cards, checkout, fill, folder, rewrite  # noqa: E402, F401  (checkout: the tools' view of the repository)
import m8_label  # noqa: E402
import m8_measure as mm  # noqa: E402

# the video stands at window.T and plays while window.PLAYING; no recording is needed
VIDEO = """window.T = 0; window.PLAYING = false;
Object.defineProperty(v, 'currentTime', {get: () => window.T, set: x => { window.T = x }});
Object.defineProperty(v, 'paused', {get: () => !window.PLAYING});
v.play = () => { window.PLAYING = true; v.dispatchEvent(new Event('play')) }; v.pause = () => { window.PLAYING = false };"""


class Held(m8_label.Labels):
    """Labels whose saves wait for `go`, and fail while `down`."""

    def __init__(self, out):
        super().__init__(out)
        self.go, self.down = threading.Event(), False
        self.go.set()

    def open(self):
        assert self.go.wait(10)
        if self.down:
            raise m8_label.Refused("磁盘满了")
        super().open()


class Page:
    """A browser on the page of a folder."""

    def __init__(self, labels, browser):
        handler = type("Handler", (m8_label.Handler,), {"labels": labels})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.page = browser.new_page()
        self.page.on("dialog", lambda d: d.accept())
        self.load()

    def load(self):
        self.page.goto(f"http://127.0.0.1:{self.server.server_port}/")
        self.page.evaluate(VIDEO)


@pytest.fixture
def browser():
    with sync_api.sync_playwright() as pw:
        it = pw.chromium.launch(channel="chrome")
        yield it
        it.close()


@pytest.fixture
def held(tmp_path, browser):
    labels = Held(folder(tmp_path, mode="rehearsal", inferred=5).out)
    it = Page(labels, browser)
    yield labels, it.page
    labels.go.set()
    it.server.shutdown()


def settle(page):
    page.wait_for_function("waiting === 0 && !busy")


def at(page, t):
    """The video at t, and the page drawn for it."""
    page.evaluate("t => { window.T = t }", t)
    page.evaluate("() => new Promise(f => requestAnimationFrame(() => requestAnimationFrame(f)))")


def click(page, what):
    page.click(what)
    settle(page)


def test_every_hit_found_flashes_as_it_comes_and_only_then(held):
    labels, page = held
    click(page, "[data-seg='1:0.5']")
    first, second = labels.segments[0]["hits"][:2]
    at(page, first["video_t0"] - 0.05)
    assert not page.get_attribute("#screen", "class")
    at(page, first["video_t0"] + 0.02)
    assert page.get_attribute("#screen", "class") == "hit" and page.inner_text("#cue") == "第 1 下"
    assert page.get_attribute("tr.lit", "data-hit") == "1"
    at(page, first["video_t1"] + 0.3)
    assert not page.get_attribute("#screen", "class") and page.locator("tr.lit").count() == 0
    at(page, second["video_t0"] + 0.02)
    assert page.inner_text("#cue") == "第 2 下"


def test_a_segment_is_timed_however_it_is_played(held):
    """The rehearsal of 2026-12-14 was played by the space bar, and its time was lost."""
    labels, page = held
    page.keyboard.press(" ")
    page.wait_for_timeout(250)
    click(page, "[data-done='1']")
    (row,) = labels.rows("timing")
    assert (row["stage"], row["id"]) == ("segment", "1") and float(row["seconds"]) >= 0.2


def test_a_missing_hit_belongs_to_the_segment_and_the_moment_of_the_key(held):
    labels, page = held
    click(page, "[data-seg='1:0.5']")
    lo, at_key = labels.segments[0]["video_start"], []
    labels.go.clear()
    for t in (3.0, 3.4, 4.1):                   # faster than the server answers: none is dropped
        at(page, lo + t)
        page.keyboard.press("j")
        at_key.append(round(lo + t, 3))
    page.click("[data-seg='2:0.5']")            # another segment waits for them
    page.wait_for_timeout(200)
    assert page.evaluate("seg.id") == 1
    labels.go.set()
    settle(page)
    assert page.evaluate("seg.id") == 2
    assert [(r["segment"], float(r["video_t"]), r["answer"]) for r in labels.rows("segments_truth")] == [("1", t, "missing") for t in at_key]
    at(page, lo)                                # not in segment 2: nothing is noted, and the page says so
    page.keyboard.press("j")
    settle(page)
    assert "没记" in page.inner_text("#flash") and len(labels.rows("segments_truth")) == 3


def test_what_was_not_saved_is_named_and_the_page_does_not_show_it(held):
    labels, page = held
    click(page, "[data-seg='1:0.5']")
    t = labels.segments[0]["video_start"] + 5
    at(page, t)
    labels.down = True
    page.keyboard.press("j")
    settle(page)
    assert f"没有保存“漏了一下 {page.evaluate('t => fmt(t)', t)}”：磁盘满了" in page.inner_text("#err") and page.evaluate("MARKS.length") == 0
    click(page, "[data-say='1:1:extra']")
    click(page, "[data-done='1']")
    assert "没有保存" in page.inner_text("#err") and page.evaluate("MARKS.length + DONE.size") == 0
    labels.down = False
    click(page, "[data-say='1:1:extra']")
    click(page, "[data-say='1:1:unsure']")      # another answer takes its place
    assert [(r["hit"], r["answer"]) for r in labels.rows("segments_truth")] == [("1", "unsure")]
    click(page, "[data-say='1:1:unsure']")      # and the same one again takes it back
    assert labels.rows("segments_truth") == [] and page.inner_text("#err") == ""


def finish_segments(labels, page):
    for s in labels.segments:
        click(page, f"[data-done='{s['id']}']")


def test_the_cards_come_after_the_segments_one_key_and_enter_each(held):
    labels, page = held
    click(page, "[data-tab='samples']")
    assert "先把录像段看完" in page.inner_text("#body") and page.evaluate("SAM.length") == 0
    assert labels.samples[0]["id"] not in page.content()
    click(page, "[data-tab='segs']")
    finish_segments(labels, page)
    click(page, "[data-tab='samples']")
    assert page.evaluate("[v.playbackRate, clock.plays, clock.slow]") == [1, 1, 0]          # once, at its own speed
    assert page.locator("[name=fresp]:checked").count() == 0                                # nothing filled in
    page.evaluate("window.T = stopAt + 1")
    page.wait_for_function("v.paused")
    page.wait_for_timeout(100)
    assert page.evaluate("clock.plays") == 1                                                # and no more unless asked
    page.keyboard.press("Enter")                # nothing chosen: not saved, and the card stays
    settle(page)
    ids = [s["id"] for s in labels.samples]
    assert "没选应对" in page.inner_text("#err") and labels.rows("samples_truth") == [] and page.evaluate("cur") == ids[0]
    for k in "sre":
        page.keyboard.press(k)
    assert page.evaluate("[clock.plays, clock.slow]") == [4, 1]
    for n in range(len(ids)):
        assert page.evaluate("cur") == ids[n]
        page.keyboard.press("56="[n % 3])        # 5 dodge, 6 jump, = can't tell (12 answers)
        page.keyboard.press("Enter")
        settle(page)
    rows = labels.rows("samples_truth")
    assert [r["sample"] for r in rows] == ids and [r["response"] for r in rows[:3]] == ["dodge", "jump", "unsure"]
    took = [r for r in labels.rows("timing") if r["stage"] == "card"]
    assert (took[0]["plays"], took[0]["slow"], took[2]["unsure"]) == ("4", "1", "1") and float(took[0]["seconds"]) > 0
    assert page.evaluate("tab") == "finish"


def test_a_card_that_was_not_saved_stays_with_its_answer(held):
    labels, page = held
    finish_segments(labels, page)
    click(page, "[data-tab='samples']")
    labels.down = True
    page.keyboard.press("5")
    page.keyboard.press("Enter")
    settle(page)
    assert page.evaluate("cur") == labels.samples[0]["id"] and page.evaluate("document.querySelector('[name=fresp]:checked').value") == "dodge"
    labels.down = False
    page.keyboard.press("Enter")
    settle(page)
    assert page.evaluate("cur") == labels.samples[1]["id"] and page.locator("[name=fresp]:checked").count() == 0
    assert [r["response"] for r in labels.rows("samples_truth")] == ["dodge"]


def test_enter_that_ends_a_word_of_the_input_method_saves_nothing(held):
    labels, page = held
    finish_segments(labels, page)
    click(page, "[data-tab='samples']")
    page.keyboard.press("5")
    enter = """document.getElementById('fnote').dispatchEvent(
        new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, isComposing: %s}))"""
    page.evaluate(enter % "true")
    settle(page)
    assert labels.rows("samples_truth") == []
    page.evaluate(enter % "false")
    page.wait_for_function("Object.keys(LAB).length === 1")
    assert labels.rows("samples_truth")[0]["response"] == "dodge"


def test_a_shot_is_shown_fired_and_then_arriving(tmp_path, browser):
    labels = folder(tmp_path, mode="rehearsal", inferred=5)
    first = labels.samples[0]["id"]
    rewrite(labels, "samples", lambda ss: [dict(s, fired=True, arrives=s["video_t0"] + 0.4) if s["id"] == first else s for s in ss])
    labels = m8_label.Labels(labels.out)
    for s in labels.segments:
        labels.finish({"segment": s["id"], "done": True})
    it = Page(labels, browser)
    page, t0 = it.page, labels.samples[0]["video_t0"]
    click(page, "[data-tab='samples']")
    seen = []
    for t in (t0 + 0.05, t0 + 0.25, t0 + 0.45):
        at(page, t)
        seen.append((page.get_attribute("#screen", "class"), page.inner_text("#cue") if page.get_attribute("#screen", "class") else ""))
    assert seen == [("dim", "射出"), ("", ""), ("hit", "到达：就是这一下")]
    assert "不表示打中了你" in page.inner_text("#body") and "相对到达 +0.05" in page.inner_text("#rel")
    it.server.shutdown()


def test_the_clips_are_shown_after_the_score_and_never_before(tmp_path, browser):
    labels = folder(tmp_path, mode="rehearsal", inferred=5, left_open=[
        {"code": "conflict", "video_t": 10.0, "units": [2], "what": "Boss 的反应 9700（格挡）"}, {"code": "volley", "video_t": 10.4, "units": [2]}])
    it = Page(labels, browser)
    page = it.page
    assert "9700" not in page.content() and "conflict" not in page.evaluate("JSON.stringify(D)")
    fill(labels)
    it.load()
    click(page, "[data-tab='finish']")
    with page.expect_navigation():
        page.click("#seal")
    page.wait_for_selector(".red")
    assert "已封存" in page.inner_text("#body") and "9700" not in page.content()
    mm.score(labels.out)
    it.load()
    assert page.evaluate("tab") == "review" and "9700" in page.inner_text("#body")
    assert page.locator("[data-clip]").count() == 2 and page.locator("[data-at]").count() == 2       # one clip, two questions
    click(page, "[data-answer='A1:wrong']")
    click(page, "[data-answer='A2:unsure']")
    assert [(r["item"], r["answer"]) for r in labels.rows("review_truth")] == [("A1", "wrong"), ("A2", "unsure")]
    it.server.shutdown()


def test_a_review_shows_the_owners_note_and_keeps_one_of_its_own(tmp_path, browser):
    """The formal run of 2026-12-16 (owner): a clip shows the note written on its card; a note of the review is kept with
    its answer, whether written before the answer (and the clip played in between) or after it."""
    labels = folder(tmp_path, mode="rehearsal", inferred=5)
    fill(labels, wrong=1)
    card = cards(labels)[0]
    labels.sample({"sample": card, "response": "jump", "note": "要查 <b>动作</b> id"})
    mm.seal(labels.out)
    mm.score(labels.out)
    it = Page(labels, browser)
    page, box = it.page, f"[data-rnote='{card}']"
    assert "你当时的备注：要查 <b>动作</b> id" in page.inner_text("#body")
    page.fill(box, "应该是格挡")
    click(page, "[data-clip='R1:1']")                                    # played again: the page is drawn anew
    assert page.input_value(box) == "应该是格挡"
    click(page, f"[data-answer='{card}:wrong']")
    assert [(r["answer"], r["note"]) for r in labels.rows("review_truth")] == [("wrong", "应该是格挡")]
    page.fill(box, "应该是格挡（掉血）")
    page.press(box, "Tab")
    settle(page)
    assert [(r["answer"], r["note"]) for r in labels.rows("review_truth")] == [("wrong", "应该是格挡（掉血）")]
    it.server.shutdown()
