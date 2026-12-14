"""The keys of the labelling page (m8_label.py) in a browser, against a server whose answers are held back: what a key does is
its own, in order, whatever is still on its way. Needs playwright and Chrome, and is skipped without them.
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
        self.go, self.down, self.seen = threading.Event(), False, []
        self.go.set()

    def mark(self, b):
        self.seen.append("delete" if b.get("delete") else b["video_t"])
        assert self.go.wait(10)
        if self.down:
            raise m8_label.Refused("磁盘满了")
        return super().mark(b)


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


def tap(page, at):
    page.evaluate("t => { window.T = t }", at)
    page.keyboard.press("j")


def start(page, segment=1):
    page.click(f"[data-tap='{segment}']")
    page.wait_for_function("tapping !== null")


def times(labels, segment="1"):
    return [float(r["video_t"]) for r in labels.rows("segments_truth") if r["segment"] == segment]


def settle(page):
    page.wait_for_function("waiting === 0 && !busy")


def test_backspace_undoes_the_last_tap_even_while_it_is_being_saved(held):
    labels, page = held
    start(page)
    tap(page, 105.0)
    settle(page)
    labels.go.clear()
    tap(page, 106.0)                        # its answer is held back
    page.keyboard.press("Backspace")
    labels.go.set()
    settle(page)
    assert times(labels) == [105.0] and page.evaluate("MARKS.length") == 1
    for t in (107.0, 108.0, 109.0):         # fast keys: each of its own, in order
        tap(page, t)
    page.keyboard.press("Backspace")
    page.keyboard.press("Backspace")
    tap(page, 110.0)
    settle(page)
    assert times(labels) == [105.0, 107.0, 110.0]


def test_a_tap_belongs_to_the_segment_and_the_moment_of_the_key(held):
    labels, page = held
    start(page)
    labels.go.clear()
    tap(page, 105.0)
    page.evaluate("window.T = 111.0")       # the video goes on
    page.click("[data-tap='2']")            # another segment: waits for the tap
    page.wait_for_timeout(200)
    assert page.evaluate("seg.id") == 1
    labels.go.set()
    settle(page)
    assert page.evaluate("seg.id") == 2 and times(labels) == [105.0] and times(labels, "2") == []


def test_taps_that_were_not_saved_are_named_and_can_be_saved_again(held):
    labels, page = held
    start(page)
    labels.down = True
    tap(page, 105.0)
    tap(page, 106.5)
    settle(page)
    assert "1:45.00" in page.inner_text("#unsaved") and "1:46.50" in page.inner_text("#unsaved")
    assert page.evaluate("MARKS.length") == 0 and times(labels) == []
    page.click("[data-done='1']")
    settle(page)
    assert "没有保存" in page.inner_text("#err") and labels.done() == []      # not done while they are missing
    labels.down = False
    page.click("#again")
    page.wait_for_function("MARKS.length === 2")
    settle(page)
    assert times(labels) == [105.0, 106.5] and not page.is_visible("#unsaved")
    labels.down = True                      # an undo that fails leaves the tap, and says so
    page.keyboard.press("Backspace")
    settle(page)
    assert times(labels) == [105.0, 106.5] and "没有撤销" in page.inner_text("#err")
    labels.down = False
    page.keyboard.press("Backspace")
    settle(page)
    assert times(labels) == [105.0]


def test_sealing_waits_for_the_taps_and_is_refused_while_one_is_not_saved(held):
    labels, page = held
    start(page)
    labels.down = True
    tap(page, 105.0)
    settle(page)
    page.evaluate("D.sampleCount = 0; SEG.forEach(s => DONE.add(s.id)); tab = 'finish'; render()")
    page.click("#seal")
    settle(page)
    assert "没有保存" in page.inner_text("#err") and not (labels.out / "sealed").exists()


def test_a_held_key_or_the_input_method_does_not_change_a_label(held):
    labels, page = held
    start(page)
    tap(page, 105.0)
    settle(page)
    page.click("[data-edit='1:1']")
    settle(page)
    page.keyboard.down("q")
    for _ in range(3):                      # held: the browser repeats it
        page.keyboard.down("q")
    page.keyboard.up("q")
    assert page.evaluate("picked('[name=fout]').join()") == "damage"
    page.locator("[name=ftype]").first.check()
    page.keyboard.press("1")
    composing = """document.getElementById('fnote').dispatchEvent(
        new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, isComposing: %s}))"""
    page.evaluate(composing % "true")       # Enter that ends a word of the input method
    settle(page)
    assert page.evaluate("!!editing") and labels.rows("segments_truth")[0]["response"] == ""
    page.evaluate(composing % "false")
    page.wait_for_function("!editing")
    assert labels.rows("segments_truth")[0]["response"] == "deflect"
