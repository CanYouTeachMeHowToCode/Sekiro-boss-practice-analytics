"""The move part of the step 3 measurement (companion plan, 2026-11-30): a local page where the owner ticks a random
sample of the move occurrences the frozen analysis reported, and of the plays it judged cut before their damage window.

Usage: python -I tick_page.py serve <log.csv> <recording id> <offset> [port]     (default 8771; http://127.0.0.1:<port>)
       python -I tick_page.py report <recording id>

<offset> as review_export.py: the log's t_unix minus the video's time. The analysis is log_answers.py at the frozen
version, unchanged (move_occurrences: an occurrence is one play of a product move that reached a damage window; a play
stopped before its first damage window is cut). The sample is drawn once, with random.Random(SEED), N_OCC occurrences
and N_CUT cut plays over the whole recording, and kept in occurrence_sample.csv in the recording's annotation folder,
so a restart shows the same cards. The owner's ticks go to occurrence_ticks.csv beside it.

This page shows the program's answers, so it is used only after the blind failure labels are done.

Each occurrence card says which move the program counted and when its first damage window began; the owner answers
对 (Genichiro did that move and it reached its attack), 招式不对 (with the right move), 没有出这一招, or 看不出来.
Each cut card says which move the play would have been and how far it got before it stopped; the owner answers
对 (it stopped before it could hit), 错 (it did come out), or 看不出来.

report: occurrences right / ticked (看不出来 left out), right when the program named one move, and cut plays that
really stopped, each with a 95% Wilson interval (reliability.rate).
"""
import csv
import io
import json
import os
import random
import re
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "failure_attribution/scripts"))
import log_answers as la  # noqa: E402
from common import BOSSES, analysis_boss, annotation_dir, boss_of, recordings, video_path  # noqa: E402
from review_events import product_moves  # noqa: E402
from reliability import rate  # noqa: E402

fa = la.fa
SEED, N_OCC, N_CUT = 20261130, 40, 20
SAMPLE_FIELDS = ["card", "kind", "fight", "phase", "character", "start_s", "end_s", "anims", "moves", "move_zh",
                 "first_damage_s", "reached_s", "window_s"]
TICK_FIELDS = ["card", "kind", "verdict", "correct_move", "note", "updated"]
VERDICTS = {"occ": {"right", "wrong_move", "no_move", "unsure"}, "cut": {"right", "came_out", "unsure"}}


def v2_names(boss):
    """(character, animation) -> the product move the version-2 table (or the boss's action table) gives it, for naming a
    cut play."""
    if boss.actions:
        zh = {m["slug"]: m["zh"] for m in fa.tables(boss).moves}
        return {k: zh[slug] for k, slug in fa.tables(boss).action.items()}
    out = {}
    path = la.REPO / "research/ground_truth/semantic/genichiro_v2_actions.csv"
    for r in csv.DictReader(open(path, encoding="utf-8")):
        out[(r["character"], int(r["anim"]))] = r["proposed_move"] or r["current_moves"]
    return out


def draw(log, offset, slug):
    """All occurrences and cut plays of the log in video time, then the sample."""
    first = next(csv.DictReader(open(log, encoding="utf-8")))
    base = float(first["t_unix"]) - offset
    boss = analysis_boss(slug)
    frames = la.read_frames(log, boss)
    names, zh = v2_names(boss), {m["slug"]: m["zh"] for m in fa.tables(boss).moves}
    occs, cuts = [], []
    for n, f in enumerate(la.split_fights(frames, boss), 1):
        sub = frames[f["start"]:f["end"]]
        if len(sub) < 60 or not any(b for _, _, b in sub):
            continue
        ov = la.LogOverlay(f"{Path(log).stem}-fight-{n}", sub, boss)
        rows = fa.merge(la.wolf_events(frames, ov, f["start"], f["end"]), boss)
        out, cut = la.move_occurrences(ov, rows)
        for o in out:
            occs.append({"kind": "occ", "fight": n, "phase": o["phase"], "character": o["char"],
                         "start_s": f"{base + o['start']:.3f}", "end_s": f"{base + o['end']:.3f}",
                         "anims": " ".join(map(str, o["anims"])), "moves": " ".join(o["moves"]),
                         "move_zh": " / ".join(zh.get(m, m) for m in o["moves"]),
                         "first_damage_s": f"{base + o['first']:.3f}", "reached_s": "", "window_s": ""})
        for p in cut:
            wins = [w for w in fa.tables(boss).windows.get((p["char"], p["id"]), ()) if w[0] in la.DAMAGE]
            cuts.append({"kind": "cut", "fight": n, "phase": p["phase"], "character": p["char"],
                         "start_s": f"{base + p['st']:.3f}", "end_s": f"{base + p['et']:.3f}", "anims": str(p["id"]),
                         "moves": "", "move_zh": names.get((p["char"], p["id"]), ""), "first_damage_s": "",
                         "reached_s": f"{p['last']:.2f}", "window_s": f"{min(w[2] for w in wins):.2f}" if wins else ""})
    rnd = random.Random(SEED)
    pick = sorted(rnd.sample(range(len(occs)), min(N_OCC, len(occs)))), sorted(rnd.sample(range(len(cuts)), min(N_CUT, len(cuts))))
    sample = [occs[i] for i in pick[0]] + [cuts[i] for i in pick[1]]
    sample.sort(key=lambda r: float(r["start_s"]))
    for k, r in enumerate(sample, 1):
        r["card"] = f"c{k:02d}"
    return sample, len(occs), len(cuts)


def read_csv(path):
    return list(csv.DictReader(open(path, encoding="utf-8"))) if path.exists() else []


def write_csv(path, fields, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\r\n")
    w.writeheader()
    w.writerows(rows)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(buf.getvalue(), encoding="utf-8", newline="")
    os.replace(tmp, path)


PAGE = r"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>出招打勾</title><style>
:root{--bg:#f6f5f2;--fg:#1d1d1b;--muted:#6b6a66;--card:#fff;--line:#dcdad4;--accent:#9b2c2c;--ok:#2f6f3e}
@media (prefers-color-scheme: dark){:root{--bg:#161615;--fg:#ecebe7;--muted:#a3a29d;--card:#22221f;--line:#3a3935;--accent:#e07a6a;--ok:#7cc28b}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif}
header{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line);padding:8px 16px}
video{width:100%;max-height:52vh;background:#000;display:block}
#status{color:var(--muted);font-size:13px;margin-top:4px}
main{max-width:980px;margin:0 auto;padding:12px 16px 80px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin:10px 0}
.card.done{border-left:4px solid var(--ok)} .card.now{outline:2px solid var(--accent)}
.claim{font-size:16px;margin:4px 0 8px} .meta{color:var(--muted);font-size:13px}
button{font:inherit;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg);cursor:pointer;margin:2px 4px 2px 0}
button.sel{background:var(--accent);color:#fff;border-color:var(--accent)}
select,input{font:inherit;padding:3px 6px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg)}
input.note{width:min(100%,420px)}
</style></head><body>
<header><video id="v" controls preload="metadata" src="/video"></video>
<div id="status"></div></header><main id="list"></main>
<script>
const D = __DATA__;
const v = document.getElementById('v'); let stopAt = null, cur = null;
v.addEventListener('timeupdate', () => { if (stopAt !== null && v.currentTime >= stopAt) { v.pause(); stopAt = null; } });
const el = (t, a = {}, ...kids) => { const e = document.createElement(t); Object.assign(e, a); kids.forEach(k => e.append(k)); return e; };
const fmt = s => { s = +s; const m = Math.floor(s / 60); return `${m}:${(s - 60 * m).toFixed(1).padStart(4, '0')}`; };
const OPTS = {occ: [['right', '对'], ['wrong_move', '招式不对'], ['no_move', '没有出这一招'], ['unsure', '看不出来']],
              cut: [['right', '对，没打出来'], ['came_out', '错，打出来了'], ['unsure', '看不出来']]};
function status() {
  const n = D.cards.length, d = D.cards.filter(c => D.ticks[c.card] && D.ticks[c.card].verdict).length;
  document.getElementById('status').textContent = `已打勾 ${d} / ${n}（出招 ${D.cards.filter(c => c.kind === 'occ').length} 张，被判打断 ${D.cards.filter(c => c.kind === 'cut').length} 张）。点"播放"从这一招前 1 秒播到后 1 秒。`;
}
async function save(c, patch) {
  const t = Object.assign({card: c.card, kind: c.kind, verdict: '', correct_move: '', note: ''}, D.ticks[c.card] || {}, patch);
  const r = await fetch('/api/tick', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(t)});
  if (!r.ok) { alert('没存上：' + await r.text()); return; }
  D.ticks[c.card] = t; render(); status();
}
function card(c) {
  const t = D.ticks[c.card] || {};
  const claim = c.kind === 'occ'
    ? `程序：${D.boss}出了「${c.move_zh}」，出到了攻击判定（${fmt(c.first_damage_s)} 起可以打中你）`
    : `程序：${D.boss}开始出「${c.move_zh || '动画 ' + c.anims}」，播到 ${c.reached_s} 秒就停了，没到攻击判定（${c.window_s} 秒才开始），不算出招`;
  const box = el('div', {className: 'card' + (t.verdict ? ' done' : '') + (cur === c.card ? ' now' : '')});
  const play = el('button', {textContent: '播放', onclick: () => { cur = c.card; v.currentTime = Math.max(0, +c.start_s - 1); stopAt = +c.end_s + 1; v.play(); render(); }});
  box.append(el('div', {className: 'meta', textContent: `${c.card} · 第 ${c.fight} 场 · 第 ${c.phase} 阶段 · ${fmt(c.start_s)}–${fmt(c.end_s)} · 动画 ${c.anims}`}),
             el('div', {className: 'claim', textContent: claim}), play);
  OPTS[c.kind].forEach(([k, label]) => box.append(el('button', {textContent: label, className: t.verdict === k ? 'sel' : '', onclick: () => save(c, {verdict: k})})));
  if (c.kind === 'occ' && t.verdict === 'wrong_move') {
    const s = el('select', {onchange: () => save(c, {correct_move: s.value})}, el('option', {value: '', textContent: '选对的招式…'}));
    D.moves.forEach(m => s.append(el('option', {value: m.slug, textContent: m.zh, selected: t.correct_move === m.slug})));
    s.append(el('option', {value: 'other', textContent: '其他', selected: t.correct_move === 'other'}));
    box.append(el('div', {}, s));
  }
  const note = el('input', {className: 'note', placeholder: '备注（可不填）', value: t.note || ''});
  note.addEventListener('change', () => save(c, {note: note.value}));
  box.append(el('div', {}, note));
  return box;
}
function render() { const l = document.getElementById('list'); l.replaceChildren(...D.cards.map(card)); }
render(); status();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    rec, cards, ticks_path, video, slug = None, None, None, None, None

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            if self.path.split("?")[0] in ("/", "/index.html"):
                ticks = {t["card"]: t for t in read_csv(self.ticks_path)}
                data = {"cards": self.cards, "ticks": ticks, "boss": BOSSES[self.slug][1],
                        "moves": [{"slug": m["slug"], "zh": m["zh"]} for m in product_moves(self.slug)]}
                payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
                return self._send(200, PAGE.replace("__DATA__", payload), "text/html; charset=utf-8")
            if self.path.split("?")[0] == "/video":
                return self.video_range()
            return self._send(404, "not found", "text/plain")
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def video_range(self):
        f = self.video
        size = f.stat().st_size
        rng = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "") or "")
        start, end = 0, size - 1
        if rng:
            if rng.group(1):
                start = int(rng.group(1))
                end = int(rng.group(2)) if rng.group(2) else size - 1
            else:
                start = size - int(rng.group(2))
        end = min(end, start + 8 * 1024 * 1024 - 1, size - 1)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1024 * 1024, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_POST(self):
        if self.path != "/api/tick":
            return self._send(404, "not found", "text/plain")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8"))
            card = next((c for c in self.cards if c["card"] == body.get("card")), None)
            if card is None or body.get("verdict", "") not in VERDICTS[card["kind"]] | {""}:
                raise ValueError("unknown card or answer")
            slugs = {m["slug"] for m in product_moves(self.slug)} | {"other", ""}
            if body.get("correct_move", "") not in slugs:
                raise ValueError("unknown move")
            rows = [t for t in read_csv(self.ticks_path) if t["card"] != card["card"]]
            rows.append({"card": card["card"], "kind": card["kind"], "verdict": body.get("verdict", ""),
                         "correct_move": body.get("correct_move", "") if body.get("verdict") == "wrong_move" else "",
                         "note": " ".join(str(body.get("note", "")).split()),
                         "updated": datetime.now().isoformat(timespec="seconds")})
            rows.sort(key=lambda t: t["card"])
            write_csv(self.ticks_path, TICK_FIELDS, rows)
            self._send(200, json.dumps({"ok": True}), "application/json")
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            self._send(400, str(e), "text/plain; charset=utf-8")


def serve(log, rec_id, offset, port):
    rec = recordings()[rec_id]
    folder = annotation_dir(rec)
    sample_path = folder / "occurrence_sample.csv"
    if sample_path.exists():
        cards = read_csv(sample_path)
        print(f"{len(cards)} cards from {sample_path}")
    else:
        cards, n_occ, n_cut = draw(log, offset, boss_of(rec))
        write_csv(sample_path, SAMPLE_FIELDS, cards)
        print(f"drew {len(cards)} cards (seed {SEED}) from {n_occ} occurrences and {n_cut} cut plays -> {sample_path}")
    Handler.slug = boss_of(rec)
    Handler.rec, Handler.cards, Handler.ticks_path, Handler.video = rec, cards, folder / "occurrence_ticks.csv", video_path(rec)
    print(f"http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


def report(rec_id):
    sys.stdout.reconfigure(encoding="utf-8")
    folder = annotation_dir(recordings()[rec_id])
    cards = {c["card"]: c for c in read_csv(folder / "occurrence_sample.csv")}
    ticks = [t for t in read_csv(folder / "occurrence_ticks.csv") if t["verdict"]]
    occ = [t for t in ticks if t["kind"] == "occ" and t["verdict"] != "unsure"]
    sure = [t for t in occ if len(cards[t["card"]]["moves"].split()) == 1]
    cut = [t for t in ticks if t["kind"] == "cut" and t["verdict"] != "unsure"]
    n_occ = sum(c["kind"] == "occ" for c in cards.values())
    n_cut = sum(c["kind"] == "cut" for c in cards.values())
    print(f"ticked {len(ticks)} of {len(cards)} cards; 看不出来 {sum(t['verdict'] == 'unsure' for t in ticks)}")
    print(f"occurrences right: {rate(sum(t['verdict'] == 'right' for t in occ), len(occ))} (of {n_occ} drawn)")
    print(f"  when the program named one move: {rate(sum(t['verdict'] == 'right' for t in sure), len(sure))}")
    print(f"cut plays that really stopped: {rate(sum(t['verdict'] == 'right' for t in cut), len(cut))} (of {n_cut} drawn)")
    for t in ticks:
        if t["verdict"] not in ("right",):
            c = cards[t["card"]]
            print(f"  {t['card']} {c['kind']} {c['start_s']} s {c['move_zh'] or c['anims']}: {t['verdict']} "
                  f"{t['correct_move']} {t['note']}")


if __name__ == "__main__":
    if sys.argv[1] == "serve":
        serve(Path(sys.argv[2]), sys.argv[3], float(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 8771)
    elif sys.argv[1] == "report":
        report(sys.argv[2])
