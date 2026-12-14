"""The labelling page (m8_label.py) in a browser, against a server whose answers are held back: what a key does is its own,
in order, whatever is still on its way. Needs playwright and Chrome, and is skipped without them.
Run: python -m pytest research/game_state/tests/test_m8_label_page.py"""
import threading
from http.server import ThreadingHTTPServer

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
from test_m8_measure import checkout, folder  # noqa: E402, F401  (checkout: the tools' view of the repository)
import m8_label  # noqa: E402

# the video stands at window.T and plays while window.PLAYING; no recording is needed
VIDEO = """window.T = 0; window.PLAYING = false;
Object.defineProperty(v, 'currentTime', {get: () => window.T, set: x => { window.T = x }});
Object.defineProperty(v, 'paused', {get: () => !window.PLAYING});
v.play = () => { window.PLAYING = true }; v.pause = () => { window.PLAYING = false };"""


class Held(m8_label.Labels):
    """Labels whose saves wait for `go`, and fail while `down`."""

    def __init__(self, out):
        super().__init__(out)
        self.go, self.down = threading.Event(), False
        self.go.set()

    def check_stage(self, body):
        assert self.go.wait(10)
        if self.down:
            raise m8_label.Refused("磁盘满了")
        super().check_stage(body)


@pytest.fixture
def held(tmp_path):
    labels = Held(folder(tmp_path).out)
    handler = type("Handler", (m8_label.Handler,), {"labels": labels})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_api.sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.on("dialog", lambda d: d.accept())
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.evaluate(VIDEO)
        yield labels, page
        labels.go.set()
        browser.close()
    server.shutdown()


def settle(page):
    page.wait_for_function("waiting === 0 && !busy")


def at(page, t):
    page.evaluate("t => { window.T = t }", t)
    page.wait_for_timeout(60)                   # a frame or two of the page


def play(page, n=1):
    page.click(f"[data-seg='{n}:0.5']")
    settle(page)


def test_every_hit_found_flashes_as_it_comes_and_only_then(held):
    labels, page = held
    play(page)
    s = labels.segments[0]
    first, second = s["hits"][:2]
    at(page, first["video_t0"] - 0.05)
    assert not page.get_attribute("#screen", "class")
    at(page, first["video_t0"] + 0.02)
    assert page.get_attribute("#screen", "class") == "hit" and page.inner_text("#cue") == "第 1 下"
    assert page.get_attribute("tr.lit", "data-hit") == "1:1"
    at(page, first["video_t1"] + 0.3)
    assert not page.get_attribute("#screen", "class") and page.locator("tr.lit").count() == 0
    at(page, second["video_t0"] + 0.02)
    assert page.inner_text("#cue") == "第 2 下"


def test_a_missing_hit_belongs_to_the_segment_and_the_moment_of_the_key(held):
    labels, page = held
    play(page)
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
    play(page)
    t = labels.segments[0]["video_start"] + 5
    at(page, t)
    labels.down = True
    page.keyboard.press("j")
    settle(page)
    assert f"没有保存“漏了一下 {page.evaluate('t => fmt(t)', t)}”：磁盘满了" in page.inner_text("#err") and page.evaluate("MARKS.length") == 0
    page.click("[data-say='1:1:extra']")
    settle(page)
    page.click("[data-done='1']")
    settle(page)
    assert "没有保存" in page.inner_text("#err") and page.evaluate("MARKS.length + DONE.size") == 0
    labels.down = False
    page.click("[data-say='1:1:extra']")
    settle(page)
    page.click("[data-say='1:1:unsure']")       # another answer takes its place
    settle(page)
    assert [(r["hit"], r["answer"]) for r in labels.rows("segments_truth")] == [("1", "unsure")]
    page.click("[data-say='1:1:unsure']")       # and the same one again takes it back
    settle(page)
    assert labels.rows("segments_truth") == [] and page.inner_text("#err") == ""


def test_the_cards_are_one_key_and_enter_each_and_then_sealed(held):
    labels, page = held
    for n in (1, 2, 3):
        page.click(f"[data-done='{n}']")
        settle(page)
    page.click("[data-tab='samples']")
    settle(page)
    page.keyboard.press("Enter")                # nothing chosen
    settle(page)
    assert "没选应对" in page.inner_text("#err") and labels.rows("samples_truth") == []
    ids = [s["id"] for s in labels.samples]
    for n in range(len(ids)):
        assert page.evaluate("cur") == ids[n]
        page.keyboard.press("56-"[n % 3])
        page.keyboard.press("Enter")
        settle(page)
    rows = labels.rows("samples_truth")
    assert [r["sample"] for r in rows] == ids and [r["response"] for r in rows[:3]] == ["dodge", "jump", "unsure"]
    assert page.evaluate("tab") == "finish"
    with page.expect_navigation():
        page.click("#seal")
    page.wait_for_selector(".red")
    assert (labels.out / "sealed/seal.json").exists() and "已经封存" in page.inner_text("#body")


def test_enter_that_ends_a_word_of_the_input_method_saves_nothing(held):
    labels, page = held
    page.click("[data-tab='samples']")
    settle(page)
    page.keyboard.press("5")
    enter = """document.getElementById('fnote').dispatchEvent(
        new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, isComposing: %s}))"""
    page.evaluate(enter % "true")
    settle(page)
    assert labels.rows("samples_truth") == []
    page.evaluate(enter % "false")
    page.wait_for_function("Object.keys(LAB).length === 1")
    assert labels.rows("samples_truth")[0]["response"] == "dodge"
