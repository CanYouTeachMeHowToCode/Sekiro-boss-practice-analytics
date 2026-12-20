"""A local page for checking the detected failure events with the mouse (standard library only, 127.0.0.1).

Usage: python -I review_events.py [port] [boss]   (default 8770, genichiro-ashina; then open http://127.0.0.1:<port>)

The page shows the recordings of one boss (its product slug) and that boss's moves.

For every recording in recordings.json that hud_pipeline.py has processed, the page lists the detected events
(damage, death, resurrection, posture break, Wolf's deathblow) with their thumbnail and a button that plays the
recording from two seconds before the event. The owner marks each one correct / wrong / unsure with a note, and adds the
events the detector missed (the video's current time can be used as the event time).

Reviews are written straight to research/ground_truth/annotations/<ruleset>/<boss>/<recording>/hud_events.csv:
key, type, time_s, verdict (correct / wrong / unsure / missed), note, updated. A detected event is matched to its
review by its key (type@time to 0.1 s), or failing that by type and a time within 0.3 s (1.0 s for posture breaks,
whose time moves with the detector rule), so reruns of the detector keep the reviews. An event the owner added as
missed that a later detector finds shows as confirmed, and editing it rewrites that row. The video is served with
HTTP range requests so the browser can seek.

The 招式 view lists the failures of a recording and the move behind each one: for a dev-menu recording as
failure_answers.py reads it from the overlay, for any other recording as move_match.py predicts it (with its top three
candidates as buttons). The owner marks each answer correct / wrong / unsure, picks the right product move when it is
wrong, can tick that a failure belongs to the one before (the automatic grouping split one play of a move), and can add
a note. Those reviews go to failure_moves.csv next to hud_events.csv: key (the failure's first event), time_s, proposed
(the move slug that was shown), verdict, correct_move, merge_prev, note, updated. A review whose proposed move no longer
matches the current proposal is shown as needing another look. The side panel counts the failures per move, using the
owner's corrections and merges.

A test recording of the reliability validation (recordings.json "set": "test" or "scenario", without the overlay) gets the blind
招式 view instead: the page is never sent the system's answer, its candidates or its scores, so the owner's labels are
not pulled towards them. Each failure the pipeline reported, and each failure event the owner added as missed that
no reported failure holds, is a card with its events, thumbnail and player; the owner picks the move from the list
(or "其他", or "看不出来"), ticks when the move was Floating Passage's opening two slashes without their follow-up (Two-Hit
Slash then counts too), ticks when it belongs to the failure before, and can split a card whose hits came from
different plays. The labels go to failure_truth.csv (reliability.py): one row per failure with its events, so the
answer does not depend on how the pipeline grouped the hits.
"""
import csv
import io
from collections import Counter
import json
import os
import re
import sys
import time
from datetime import datetime
from urllib.parse import unquote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import GT, TWO_SLASHES, analysis_boss, annotation_dir, boss_of, progress, recordings, video_path, work_dir  # noqa: E402

FIELDS = ["key", "type", "time_s", "verdict", "note", "updated"]
VERDICTS = {"correct", "wrong", "unsure", "missed", ""}
TYPES = {"damage", "death", "resurrection", "posture_break", "deathblow", "reversal"}   # reversal: reversal.py
MOVE_FIELDS = ["key", "time_s", "proposed", "verdict", "correct_move", "merge_prev", "note", "updated"]
MOVE_VERDICTS = {"correct", "wrong", "unsure", ""}
OTHER_MOVE = "other"
TRUTH_FIELDS = ["key", "time_s", "events", "move", "two_slashes", "merge_prev", "source", "note", "updated"]
FAILURE_TYPES = {"damage", "posture_break", "death"}
# what a blind card may carry: the failure's events and phase come from the HUD, everything about the move is left out
BLIND_KEEP = ("key", "time_s", "type", "types", "phase", "events")


BOSS = "genichiro-ashina"             # the boss whose recordings the page shows (the second argument)


def product_moves(boss="genichiro-ashina"):
    """A boss's product moves; one classified by the action that hits has them in its action table."""
    if boss != "genichiro-ashina":
        from sekiro_analysis.gamelog import attribution

        return [{"slug": m["slug"], "zh": m["zh"], "en": m["en"], "phases": sorted(m["phases"])}
                for m in attribution.tables(analysis_boss(boss)).moves]
    rows = csv.DictReader(open(GT / "semantic/genichiro_product_moveset.csv", encoding="utf-8"))
    return [{"slug": r["slug"], "zh": r["name_zh"], "en": r["name_en"], "phases": r["phases"].split("、")} for r in rows]


def review_file(rec):
    return annotation_dir(rec) / "hud_events.csv"


def moves_file(rec):
    return annotation_dir(rec) / "failure_moves.csv"


def file_label(rec):
    """The recording's file name without folder and extension (测试录像5), shown with its id on the tabs; a generated
    copy (sim_resolution.py) is named after its original and its size (测试录像13 · 1080p)."""
    if rec.get("answers_of"):
        return f"{Path(recordings()[rec['answers_of']]['file_name']).stem} · {rec['id'].rsplit('-', 1)[1]}"
    return Path(rec["file_name"]).stem


def drop_repeats(events):
    """The detected events with a repeated one kept once. The frozen detector can report one event several times at
    the same moment (测试录像10, 2026-10-22-castle-6: a death screen that flickered in was read as three, so one death
    and its resurrection each became three, with the same key). They are one real event, so they are reviewed and
    counted once (owner, 2026-10-25); `repeats` says how many times it was reported, and the report lists them."""
    count = Counter(e["key"] for e in events)
    out, seen = [], set()
    for e in events:
        if e["key"] not in seen:
            seen.add(e["key"])
            out.append(dict(e, repeats=count[e["key"]]))
    return out


def truth_file(rec):
    return annotation_dir(rec) / "failure_truth.csv"


def blind(rec):
    return rec.get("set") in ("test", "scenario") and not rec.get("overlay")


def read_csv(path):
    return list(csv.DictReader(open(path, encoding="utf-8"))) if path.exists() else []


def write_csv(path, fields, rows):
    rows.sort(key=lambda r: float(r["time_s"]))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\r\n")
    w.writeheader()
    w.writerows(rows)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(buf.getvalue(), encoding="utf-8", newline="")
    os.replace(tmp, path)


def read_reviews(rec):
    return read_csv(review_file(rec))


def write_reviews(rec, rows):
    write_csv(review_file(rec), FIELDS, rows)


TOLERANCE = {"posture_break": 1.0}     # seconds; 0.3 for the other types


def match(review, event):
    if review["key"] == event["key"]:
        return True
    tolerance = TOLERANCE.get(event["type"], 0.3)
    return review["type"] == event["type"] and abs(float(review["time_s"]) - float(event["time_s"])) <= tolerance


def page_data():
    out = []
    for rec_id, rec in recordings().items():
        events_csv = work_dir(rec_id) / "events.csv"
        if boss_of(rec) != BOSS:
            continue
        if not events_csv.exists() or rec.get("answers_of"):     # a generated copy: its answers are the original's
            continue
        events = drop_repeats(list(csv.DictReader(open(events_csv, encoding="utf-8"))))
        for e in events:
            if e["repeats"] > 1:
                e["note"] = "；".join(x for x in (e["note"], f"同一时刻报告了 {e['repeats']} 次（重复），按 1 次算") if x)
        reviews = read_reviews(rec)
        used = set()
        for e in events:
            r = next((r for i, r in enumerate(reviews) if i not in used and r["verdict"] != "missed" and match(r, e)), None)
            if r is not None:
                used.add(reviews.index(r))
            e["verdict"], e["review_note"] = (r["verdict"], r["note"]) if r else ("", "")
            e["review_key"] = r["key"] if r else e["key"]
            if r is None:
                # an event the owner added as missed, which the detector now finds: it is confirmed
                m = next((m for i, m in enumerate(reviews) if i not in used and m["verdict"] == "missed" and match(m, e)), None)
                if m is not None:
                    used.add(reviews.index(m))
                    e["verdict"], e["review_note"] = "correct", f"你补充过的漏检（{float(m['time_s']):.2f} 秒），现在已检测到"
                    e["review_key"] = m["key"]     # an edit replaces the missed row instead of adding a second one
        missed = [r for i, r in enumerate(reviews) if r["verdict"] == "missed" and i not in used]
        if blind(rec):
            out.append({**blind_data(rec_id, rec, events, missed), "recheck": recheck_items(rec, events)})
            continue
        source = "overlay" if (work_dir(rec_id) / "failure_answers.csv").exists() else "prediction"
        failures = read_csv(work_dir(rec_id) / ("failure_answers.csv" if source == "overlay" else "failure_predictions.csv"))
        done = {r["key"]: r for r in read_csv(moves_file(rec))}
        for f in failures:
            # a review follows its failure by the event it was keyed on, so a failure that later gains an earlier
            # event (a hit the detector missed before) keeps its review
            r = done.get(f["key"]) or next((done[k] for k in f["events"].split() if k in done), None)
            f["source"] = source
            f["verdict"], f["correct_move"], f["review_note"] = (r["verdict"], r["correct_move"], r["note"]) if r else ("", "", "")
            f["merge_prev"] = bool(r and r.get("merge_prev"))
            f["stale"] = bool(r and r["verdict"] and r["proposed"] != f["move"])
            f["review_key"] = r["key"] if r else f["key"]
        out.append({"id": rec_id, "file": file_label(rec), "use": rec.get("use", ""), "overlay": rec.get("overlay", False), "events": events,
                    "missed": missed, "failures": failures, "recheck": recheck_items(rec, events)})
    return {"recs": out, "moves": product_moves(BOSS), "two_slashes": sorted(TWO_SLASHES)}


def last_phase(rec):
    return analysis_boss(boss_of(rec)).phases[-1][2]


def blind_data(rec_id, rec, events, missed):
    """A test recording for the blind 招式 view: the reported failures without anything about their move, plus a card
    for each missed failure event outside them, and the owner's labels so far."""
    by_key = {e["key"]: e for e in events}
    blows = sorted(float(e["time_s"]) for e in events if e["type"] == "deathblow")
    hit = lambda e: {"key": e["key"], "type": e["type"], "time_s": e["time_s"], "linked": e.get("linked", ""),  # noqa: E731
                     "verdict": e.get("verdict", "")}
    cards = []
    for f in read_csv(work_dir(rec_id) / "failure_predictions.csv"):
        card = {k: f[k] for k in BLIND_KEEP}
        card["events"] = " ".join(dict.fromkeys(f["events"].split()))      # a repeated event once (drop_repeats)
        card["hit_list"] = [hit(by_key[k]) for k in card["events"].split() if k in by_key]
        cards.append(card)
    inside = {k for c in cards for k in c["events"].split()}
    for m in missed:
        if m["type"] in FAILURE_TYPES and m["key"] not in inside:
            t = float(m["time_s"])
            cards.append({"key": m["key"], "time_s": m["time_s"], "type": m["type"], "types": m["type"],
                          "phase": str(min(last_phase(rec), 1 + sum(b < t for b in blows))), "events": m["key"], "missed": True,
                          "hit_list": [{"key": m["key"], "type": m["type"], "time_s": m["time_s"], "linked": "",
                                        "verdict": "missed"}]})
    cards.sort(key=lambda c: float(c["time_s"]))
    return {"id": rec_id, "file": file_label(rec), "use": rec.get("use", ""), "overlay": False, "blind": True, "events": events,
            "missed": missed, "failures": cards, "truth": read_csv(truth_file(rec))}


def save_truth(rec_id, body):
    """The blind labels of one card: replaces the rows that hold any of its events."""
    rec = recordings()[rec_id]
    if not blind(rec):
        raise ValueError("not a blind test recording")
    slugs = {m["slug"] for m in product_moves(boss_of(rec))} | {OTHER_MOVE, "unsure", ""}
    card = set(body["card_events"])
    detected = {e["key"]: float(e["time_s"]) for e in drop_repeats(read_csv(work_dir(rec_id) / "events.csv"))}
    times = {k: detected.get(k, float(k.split("@")[1])) for k in card}
    rows = [r for r in read_csv(truth_file(rec)) if not set(r["events"].split()) & card]
    for new in body["rows"]:
        keys = sorted(set(new["events"]) & card, key=times.get)
        if new.get("move", "") not in slugs:
            raise ValueError("unknown move")
        if not keys or not (new.get("move") or new.get("note") or new.get("merge_prev")):
            continue
        rows.append({"key": keys[0], "time_s": f"{times[keys[0]]:.3f}", "events": " ".join(keys), "move": new.get("move", ""),
                     "two_slashes": "1" if new.get("two_slashes") else "", "merge_prev": "1" if new.get("merge_prev") else "",
                     "source": "blind review (v2)", "note": " ".join(str(new.get("note", "")).split()),
                     "updated": datetime.now().isoformat(timespec="seconds")})
    write_csv(truth_file(rec), TRUTH_FIELDS, rows)
    return {"key": sorted(card, key=times.get)[0], "rows": [r for r in rows if set(r["events"].split()) & card]}


# Version 2 of the move classification (the owner approved the action -> move table on 2026-11-11): a hit by a plain
# arrow inside another move is 普通射箭攻击 (arrow-shot), a Mikiri thrust inside another move is 危·突刺. The 版本 2 复核
# view lists every failure the owner labelled with a version-1 move that holds such an action, so the owner can say
# what really hit: the move's main content, the arrow, or the thrust. The answers go to failure_v2_recheck.csv (key,
# time_s, v1_move, v2_move, note, updated); the version-1 labels stay as they are.
V2_TABLE = GT / "semantic/genichiro_v2_actions.csv"
V2_APART = {"普通射箭攻击": "arrow-shot", "危·突刺": "perilous-thrust"}
RECHECK_FIELDS = ["key", "time_s", "v1_move", "v2_move", "note", "updated"]
SEVERITY_RANK = {"damage": 1, "posture_break": 2, "death": 3}


def recheck_file(rec):
    return annotation_dir(rec) / "failure_v2_recheck.csv"


def v2_splits():
    """Version-1 move slug -> the version-2 moves a hit labelled with it may count as instead, from the approved
    table: every version-1 move that holds an animation version 2 counts apart."""
    slug = {m["zh"]: m["slug"] for m in product_moves()}
    out = {}
    for r in read_csv(V2_TABLE):
        target = V2_APART.get(r["proposed_move"])
        if r["changed"] != "是" or target is None:
            continue
        for zh in split_move_names(r["current_moves"], slug):
            if slug[zh] != target:
                out.setdefault(slug[zh], set()).add(target)
    return out


def split_move_names(text, names):
    """The move names in a " / "-joined list. Names can contain " / " themselves (连斩（肘击横砍收尾 / 危·突刺收尾 /
    变招）), and one can start another (绝技·飞渡浮舟 and its phase-3 version), so the longest name that fits is taken
    first."""
    found, rest = [], text
    by_length = sorted(names, key=len, reverse=True)
    while rest:
        name = next((n for n in by_length
                     if rest.startswith(n) and (rest[len(n):] == "" or rest[len(n):].startswith(" / "))), None)
        if name is None:
            raise ValueError(f"unknown move name in {text!r}")
        found.append(name)
        rest = rest[len(name):].removeprefix(" / ")
    return found


def recheck_items(rec, events):
    """The failures of a recording without the overlay whose version-1 label version 2 may split."""
    if rec.get("overlay") or boss_of(rec) != "genichiro-ashina":         # version 1 and 2 are castle Genichiro's
        return []
    splits = v2_splits()
    blows = sorted(float(e["time_s"]) for e in events if e["type"] == "deathblow")
    done = {r["key"]: r for r in read_csv(recheck_file(rec))}
    items = []
    for t in read_csv(truth_file(rec)):
        options = splits.get(t["move"])
        if not options or "(v2)" in t.get("source", ""):       # labelled under version 2 already
            continue
        kinds = [k.replace("missed:", "").split("@")[0] for k in t["events"].split()]
        time = float(t["time_s"])
        d = done.get(t["key"], {})
        items.append({"key": t["key"], "time_s": t["time_s"], "type": max(kinds, key=lambda k: SEVERITY_RANK.get(k, 0)),
                      "phase": str(min(3, 1 + sum(b < time for b in blows))), "events": t["events"],
                      "v1_move": t["move"], "options": sorted(options), "v2_move": d.get("v2_move", ""),
                      "note": d.get("note", "")})
    return items


def save_recheck(rec_id, body):
    rec = recordings()[rec_id]
    item = next((i for i in recheck_items(rec, read_csv(work_dir(rec_id) / "events.csv")) if i["key"] == body["key"]), None)
    if item is None:
        raise ValueError("not a failure to recheck")
    v2_move = body.get("v2_move", "")
    if v2_move not in {item["v1_move"], "unsure", ""} | set(item["options"]):
        raise ValueError("not a version-2 choice for this failure")
    note = " ".join(str(body.get("note", "")).split())
    rows = [r for r in read_csv(recheck_file(rec)) if r["key"] != item["key"]]
    if v2_move or note:
        rows.append({"key": item["key"], "time_s": item["time_s"], "v1_move": item["v1_move"], "v2_move": v2_move,
                     "note": note, "updated": datetime.now().isoformat(timespec="seconds")})
    write_csv(recheck_file(rec), RECHECK_FIELDS, rows)
    return item["key"]


def save(rec_id, body):
    rec = recordings()[rec_id]
    verdict, kind = body.get("verdict", ""), body["type"]
    if verdict not in VERDICTS or kind not in TYPES:
        raise ValueError("bad verdict or type")
    time_s = f"{float(body['time_s']):.3f}"
    key = body.get("key") or f"{kind}@{float(time_s):.1f}"
    note = " ".join(str(body.get("note", "")).split())
    rows = [r for r in read_reviews(rec) if r["key"] != key]
    if verdict or note:
        rows.append({"key": key, "type": kind, "time_s": time_s, "verdict": verdict, "note": note,
                     "updated": datetime.now().isoformat(timespec="seconds")})
    write_reviews(rec, rows)
    return key


def save_move(rec_id, body):
    rec = recordings()[rec_id]
    verdict, correct = body.get("verdict", ""), body.get("correct_move", "")
    if verdict not in MOVE_VERDICTS:
        raise ValueError("bad verdict")
    if correct and correct not in {m["slug"] for m in product_moves()} | {OTHER_MOVE}:
        raise ValueError("unknown move")
    key, note = body["key"], " ".join(str(body.get("note", "")).split())
    merge = "1" if body.get("merge_prev") else ""
    rows = [r for r in read_csv(moves_file(rec)) if r["key"] != key]
    if verdict or note or correct or merge:
        rows.append({"key": key, "time_s": f"{float(body['time_s']):.3f}", "proposed": body.get("proposed", ""),
                     "verdict": verdict, "correct_move": correct, "merge_prev": merge, "note": note,
                     "updated": datetime.now().isoformat(timespec="seconds")})
    write_csv(moves_file(rec), MOVE_FIELDS, rows)
    return key


def overlay_rows(mins):
    """Reading a dev-menu recording's overlay (V3.1 steps, run locally): work/<id>/overlay_progress.json, written by
    the local runner's watcher, gives each step's state; shown as a bar and a table."""
    mark = {"done": "✓ 完成", "running": "▶ 进行中", "waiting": "· 等待", "failed": "✗ 出错"}
    out = []
    for rec_id in recordings():
        path = work_dir(rec_id) / "overlay_progress.json"
        if not path.exists():
            continue
        d = json.loads(path.read_text(encoding="utf-8"))
        done = all(st["status"] == "done" for st in d["steps"])
        used = (d["updated"] if done else time.time()) - d["started"]
        head = f"完成，用了 {mins(used)}" if done else ("出错，停在这一步" if d["failed"] else f"已用 {mins(used)}")
        cells = "".join(f'<tr class="{st["status"]}"><td>{i + 1}</td><td>{st["label"]}</td><td>{mark[st["status"]]}</td>'
                        f'<td>{mins(st["seconds"]) if st["status"] in ("done", "running", "failed") else ""}</td></tr>'
                        for i, st in enumerate(d["steps"]))
        out.append(f'<div class="rec"><div class="name">{rec_id}</div><div class="bar"><div style="width:'
                   f'{(1.0 if done else d["fraction"]) * 100:.1f}%"></div></div><div class="pct">{(1.0 if done else d["fraction"]):.0%}'
                   f'</div><div class="status">{head}</div><table class="steps">{cells}</table></div>')
    return "".join(out)


def progress_page():
    """The /progress view: one bar per recording that hud_pipeline.py has worked on, and the overlay reading of the
    dev-menu recordings step by step; it reloads every 3 seconds."""
    def mins(s):
        return f"{s / 60:.0f} 分钟" if s >= 90 else f"{s:.0f} 秒"
    def row(name, overall, status):
        return (f'<div class="rec"><div class="name">{name}</div><div class="bar"><div style="width:{overall * 100:.1f}%">'
                f'</div></div><div class="pct">{overall:.0%}</div><div class="status">{status}</div></div>')

    def state(p):
        overall, step, frac, used, left, done = p
        return f"完成，用了 {mins(used)}" if done else \
            f"{step} {frac:.0%} · 已用 {mins(used)}" + (f" · 预计还要 {mins(left)}" if left is not None else "")

    # the latest batch (the set of the last registered recording) is listed whole, waiting recordings too, with a bar
    # for the batch weighted by file size
    batch, rows = [], []
    last = [r for r in recordings().values() if not r.get("answers_of")][-1]      # generated copies come last
    batch_set, batch_day = last.get("set"), last["id"][:10]                       # ids start with the day added
    for rec_id, rec in recordings().items():
        p = progress(work_dir(rec_id))
        if rec.get("set") == batch_set and rec_id.startswith(batch_day):
            try:
                size = video_path(rec).stat().st_size
            except OSError:
                size = 0
            batch.append((rec_id, rec, size, p))
        elif p is not None:
            rows.append(row(rec_id, p[0], state(p)))
    body = ""
    if batch:
        total = sum(b[2] for b in batch) or 1
        overall = sum(b[2] * (b[3][0] if b[3] else 0.0) for b in batch) / total
        starts = [json.loads((work_dir(b[0]) / "progress.json").read_text(encoding="utf-8")).get("started")
                  for b in batch if b[3]]
        starts = [t for t in starts if t]
        used = time.time() - min(starts) if starts else 0.0
        n_done = sum(1 for b in batch if b[3] and b[3][5])
        if n_done == len(batch):
            head = f"全部完成，{n_done}/{len(batch)} 段"
        elif starts:
            head = f"已完成 {n_done}/{len(batch)} 段 · 已用 {mins(used)}"
            if overall > 0.03:
                head += f" · 预计还要 {mins(used * (1 - overall) / overall)}（按目前的速度和剩下的文件大小估算）"
        else:
            head = "还没开始"
        title = {"test": "测试录像（只跑一次，跑完后你盲审）", "scenario": "情景录像（跑完后你盲审）",
                 "simulation": "模拟分辨率（缩小的测试录像，用你原来的答案打分，不用你审）"}.get(batch_set, "最新一批录像")
        body += f"<h2>{title}</h2>" + \
            row("整批", overall, head).replace('class="rec"', 'class="rec total"', 1)
        for rec_id, rec, size, p in batch:
            name = f"{file_label(rec)}<br><small>{rec_id}</small>"
            body += row(name, 0.0, f"等待 · {size / 2**20:.0f} MB") if p is None else row(name, p[0], state(p))
    if batch and rows:
        body += f'<details><summary>其他录像（{len(rows)} 段）</summary>{"".join(rows)}</details>'
    elif rows or not batch:
        body += "<h2>读 HUD、跟踪 Boss、认招式</h2>" + ("".join(rows) or "<p>还没有在跑的录像。</p>")
    ovl = overlay_rows(mins)
    if ovl:
        body += "<h2>读开发者菜单叠加层（动画编号）</h2>" + ovl
    return PROGRESS.replace("__ROWS__", body)


PROGRESS = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta http-equiv="refresh" content="3">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>处理进度</title>
<style>
:root { --bg:#fbfbfa; --panel:#fff; --fg:#1f1f1e; --muted:#6b6b66; --line:#e3e2de; --ok:#1f7a4d; }
@media (prefers-color-scheme: dark) { :root { --bg:#1e1e1e; --panel:#252526; --fg:#e6e6e3; --muted:#a3a39e; --line:#3a3a3a; --ok:#5cc58f; } }
body { margin:0; padding:16px; background:var(--bg); color:var(--fg); font:14px/1.5 system-ui, "Microsoft YaHei", sans-serif; }
h1 { font-size:16px; margin:0 0 12px; }
.rec { display:grid; grid-template-columns:170px minmax(0,1fr) 48px; gap:4px 12px; align-items:center; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px 12px; margin-bottom:10px; max-width:900px; }
.name { font-variant-numeric:tabular-nums; }
.name small { color:var(--muted); }
.rec.total { border-color:var(--ok); }
details summary { cursor:pointer; color:var(--muted); margin:18px 0 8px; }
.bar { height:12px; background:var(--line); border-radius:999px; overflow:hidden; }
.bar div { height:100%; background:var(--ok); }
.pct { text-align:right; font-variant-numeric:tabular-nums; }
.status { grid-column:2 / 4; color:var(--muted); font-size:13px; }
h2 { font-size:15px; margin:18px 0 8px; }
table.steps { grid-column:1 / 4; border-collapse:collapse; font-size:13px; margin-top:4px; }
table.steps td { padding:2px 10px 2px 0; font-variant-numeric:tabular-nums; }
table.steps tr.waiting { color:var(--muted); }
table.steps tr.running { font-weight:600; }
table.steps tr.done td:nth-child(3) { color:var(--ok); }
table.steps tr.failed td:nth-child(3) { color:#b3261e; }
@media (max-width:600px) { .rec { grid-template-columns:1fr 48px; } .bar { grid-column:1 / 2; } .status { grid-column:1 / 3; } }
</style></head><body><h1>处理进度（每 3 秒刷新）</h1>__ROWS__
<p style="color:var(--muted)">读 HUD 的步骤：读 HUD → 找失败事件 → 跟踪 Boss → 提取特征 → 认招式 → 缩略图。<a href="/">回到核对页面</a></p>
</body></html>"""


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>失败事件核对</title>
<style>
:root { --bg:#fbfbfa; --panel:#fff; --fg:#1f1f1e; --muted:#6b6b66; --line:#e3e2de; --ok:#1f7a4d; --okbg:#e6f4ec; --bad:#b3261e; --badbg:#fbe9e7; --warn:#8a6100; --warnbg:#fdf3dc; --chip:#f1f0ec; }
@media (prefers-color-scheme: dark) { :root { --bg:#1e1e1e; --panel:#252526; --fg:#e6e6e3; --muted:#a3a39e; --line:#3a3a3a; --ok:#5cc58f; --okbg:#1f3a2b; --bad:#f28b82; --badbg:#3d2321; --warn:#e8c26a; --warnbg:#3a3220; --chip:#2f2f2f; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:14px/1.5 system-ui, "Microsoft YaHei", sans-serif; }
header { position:sticky; top:0; z-index:3; background:var(--bg); border-bottom:1px solid var(--line); padding:8px 16px; display:flex; flex-wrap:wrap; gap:8px 16px; align-items:center; }
h1 { font-size:16px; margin:0; }
.tabs button, .filters button { font:inherit; border:1px solid var(--line); background:var(--panel); color:var(--muted); border-radius:999px; padding:2px 12px; cursor:pointer; }
.tabs button[aria-pressed=true], .filters button[aria-pressed=true] { background:var(--fg); color:var(--bg); border-color:var(--fg); }
.counts span { margin-right:10px; font-variant-numeric:tabular-nums; }
.layout { display:grid; grid-template-columns:minmax(0,1fr) 560px; gap:16px; padding:12px 16px 40px; }
@media (max-width:1100px) { .layout { grid-template-columns:1fr; } .player { position:static !important; } }
.player { position:sticky; top:56px; align-self:start; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px; }
.player video { width:100%; border-radius:4px; background:#000; }
.player .now { font-variant-numeric:tabular-nums; color:var(--muted); margin:6px 0; }
.player form { display:grid; grid-template-columns:auto 1fr; gap:6px 8px; align-items:center; margin-top:8px; }
.player input, .player select, textarea { font:inherit; border:1px solid var(--line); border-radius:6px; padding:4px 6px; background:var(--bg); color:var(--fg); }
.card { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px 12px; margin:0 0 10px; }
.card.correct { border-left:4px solid var(--ok); } .card.wrong { border-left:4px solid var(--bad); } .card.unsure { border-left:4px solid var(--warn); }
.head { display:flex; flex-wrap:wrap; gap:6px 12px; align-items:baseline; margin-bottom:6px; }
.type { font-weight:600; } .time { font-variant-numeric:tabular-nums; }
.meta { color:var(--muted); font-size:13px; }
.card img { width:100%; border-radius:4px; cursor:zoom-in; display:block; }
.card img.big { cursor:zoom-out; }
.actions { display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; align-items:center; }
.actions button { font:inherit; padding:4px 12px; border-radius:6px; border:1px solid var(--line); background:var(--panel); color:var(--fg); cursor:pointer; }
.actions button.on.correct { background:var(--okbg); border-color:var(--ok); color:var(--ok); font-weight:600; }
.actions button.on.wrong { background:var(--badbg); border-color:var(--bad); color:var(--bad); font-weight:600; }
.actions button.on.unsure { background:var(--warnbg); border-color:var(--warn); color:var(--warn); font-weight:600; }
.actions textarea { flex:1 1 260px; min-height:34px; resize:vertical; }
.saved { font-size:12px; color:var(--muted); }
.hint { color:var(--muted); font-size:13px; margin:0 0 10px; }
.missed li { margin:4px 0; }
.answer { margin:2px 0 6px; } .answer strong { font-size:15px; }
ul.hits { margin:4px 0 8px; padding-left:18px; font-size:13px; }
.warnline { color:var(--warn); font-size:13px; margin:2px 0; }
.actions select { font:inherit; border:1px solid var(--line); border-radius:6px; padding:4px 6px; background:var(--bg); color:var(--fg); max-width:100%; }
.summary { margin-top:10px; font-size:13px; } .summary table { border-collapse:collapse; width:100%; }
.summary th, .summary td { text-align:left; padding:3px 6px; border-bottom:1px solid var(--line); font-variant-numeric:tabular-nums; }
.summary td.n, .summary th.n { text-align:right; }
.cands { display:flex; flex-wrap:wrap; gap:6px; margin:4px 0 6px; align-items:center; }
.cands button { font:inherit; font-size:13px; padding:2px 10px; border-radius:999px; border:1px solid var(--line); background:var(--chip); color:var(--fg); cursor:pointer; }
.cands button.on { border-color:var(--ok); color:var(--ok); font-weight:600; }
.merge { font-size:13px; color:var(--muted); }
</style></head><body>
<header>
  <h1>失败事件核对</h1>
  <div class="tabs" id="modes"></div>
  <div class="tabs" id="tabs"></div>
  <div class="filters" id="filters"></div>
  <div class="counts" id="counts"></div>
</header>
<div class="layout">
  <main>
    <p class="hint" id="hint"></p>
    <div id="list"></div>
  </main>
  <aside class="player">
    <video id="video" controls preload="metadata"></video>
    <div class="now" id="now"></div>
    <form id="addform">
      <label>漏掉的事件</label>
      <select id="addtype"><option value="damage">扣血</option><option value="posture_break">被打崩</option><option value="death">死亡</option><option value="deathblow">狼的忍杀</option></select>
      <label>时间（秒）</label>
      <span><input id="addtime" type="number" step="0.1" min="0" style="width:110px"> <button type="button" id="usenow">用录像当前时间</button></span>
      <label>备注</label><input id="addnote">
      <span></span><button type="submit">添加</button>
    </form>
    <ul class="missed" id="missed"></ul>
    <div class="summary" id="summary"></div>
  </aside>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('data').textContent);
const recs = DATA.recs, MOVES = DATA.moves, TWO = new Set(DATA.two_slashes);
const MOVE = Object.fromEntries(MOVES.map((m) => [m.slug, m]));
const TYPE = { damage: '扣血', death: '死亡', resurrection: '回生（不算失败）', posture_break: '被打崩', deathblow: '狼的忍杀（不算失败）', reversal: '成功的雷反（不算失败；不是成功的雷反就标错，并在同一时间补一个扣血）' };
const VERDICT = { correct: '✅ 对', wrong: '❌ 不对', unsure: '？不确定' };
const HINT = {
  events: '每个事件：看图或点"▶ 播放"从事件前 2 秒开始看录像，然后标 ✅ 对 / ❌ 不对 / ？不确定，可以写备注。点图片放大。回生和忍杀不算失败，只是方便你看清发生了什么。漏掉的事件在右边补上。',
  blind: '版本 2 测试录像，盲审：页面上没有系统的答案。先在"事件"视图核对完事件、补上漏检，再在这里给每次失败选招式（看不清就选"看不出来"）。按打中你的那一下选：别的招式前后附带的普通的箭选"普通射箭攻击"，别的招式里要识破的突刺选"危·突刺"（一阶段跳劈后续危和危·突刺两个都算对）；被跳劈本身打中，选这个阶段的"跳劈后续"。几下来自不同的出招就点"拆开"；和上一次是同一次出招就勾"和上一次算同一次失败"。你补充的漏检也在这里单独列出。点"▶ 播放"从失败前 3 秒开始看。',
  recheck: '版本 2 复核：这些失败你原来标的招式里，有版本 2 要单独算的动作。重看一下真正打中你的是什么：被招式前后附带的普通的箭射中，选"普通射箭攻击"；被别的招式里要识破的突刺打中（比如跳劈后续、连斩的收尾、完美弹开之后的突刺），选"危·突刺"；被这一招的主要内容打中，就还是原来的招。看不清选"看不出来"。你原来的标注不会改，答案另存。点"▶ 播放"从失败前 3 秒开始看。',
  moves: '每次失败：开发者菜单录像的答案是被打中那一刻弦一郎在放的动画，按你批过的 AI 链和产品招式表对出来的；其他录像的答案是自动识别的，列出前三个候选，点候选就能选。同一招连续几下、打崩和硬直中的追击、死亡和打死你的那一下已经按你的规则合并；自动识别的录像如果把同一次出招拆成了两次，在后一次勾"和上一次算同一次失败"。不对时也可以在下拉框里选正确的招式。点"▶ 播放"从失败前 3 秒开始看。',
};
const RECHECK = recs.some((r) => r.recheck && r.recheck.length);
let cur = 0, filter = '全部', mode = RECHECK && recs.some((r) => (r.recheck || []).some((i) => !i.v2_move)) ? 'recheck' : 'events';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x !== undefined) e.textContent = x; return e; };
const fmt = (s) => { s = Number(s); const m = Math.floor(s / 60); return `${m}:${(s - m * 60).toFixed(1).padStart(4, '0')}`; };
const video = document.getElementById('video');
video.addEventListener('timeupdate', () => { document.getElementById('now').textContent = `录像当前时间 ${fmt(video.currentTime)}（${video.currentTime.toFixed(2)} 秒）`; });

async function postJ(body, url) {
  const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const j = await res.json();
  if (!j.ok) throw new Error(j.error);
  return j;
}
async function post(body, url = '/api/review') { return (await postJ(body, url)).key; }
const keysOf = (f) => f.events.split(' ').filter(Boolean);
const rowsOf = (r, f) => { const ks = new Set(keysOf(f)); return r.truth.filter((t) => t.events.split(' ').some((k) => ks.has(k))); };
const labelled = (r, f) => { const rows = rowsOf(r, f).filter((t) => t.move); return !rows.length ? '' : (rows.some((t) => t.move === 'unsure') ? 'unsure' : 'correct'); };
function counts() {
  const r = recs[cur], c = { '': 0, correct: 0, wrong: 0, unsure: 0 };
  if (mode === 'recheck') {
    const allItems = recs.flatMap((x) => x.recheck || []), done = allItems.filter((i) => i.v2_move).length;
    const here = r.recheck || [];
    document.getElementById('counts').replaceChildren(el('span', '', `这段待复核 ${here.filter((i) => !i.v2_move).length}`),
      el('span', '', `全部已复核 ${done} / ${allItems.length}`));
    return;
  }
  const items = mode === 'moves' ? r.failures : r.events;
  if (mode === 'moves' && r.blind) {
    items.forEach((f) => { const v = labelled(r, f); c[v] = (c[v] || 0) + 1; });
    document.getElementById('counts').replaceChildren(el('span', '', `待标 ${c['']}`), el('span', '', `已标 ${c.correct}`), el('span', '', `看不出来 ${c.unsure}`));
    summary();
    return;
  }
  items.forEach((e) => { c[e.verdict] = (c[e.verdict] || 0) + 1; });
  const parts = [el('span', '', `待核对 ${c['']}`), el('span', '', `✅ ${c.correct}`), el('span', '', `❌ ${c.wrong}`), el('span', '', `？ ${c.unsure}`)];
  if (mode === 'events') parts.push(el('span', '', `补充 ${r.missed.length}`));
  document.getElementById('counts').replaceChildren(...parts);
  if (mode === 'moves') summary();
}
function tabs() {
  document.getElementById('modes').replaceChildren(...[['events', '事件'], ['moves', '招式']].concat(RECHECK ? [['recheck', '版本 2 复核']] : []).map(([m, label]) => {
    const b = el('button', '', label); b.setAttribute('aria-pressed', String(m === mode));
    b.onclick = () => { mode = m; filter = '全部'; render(false); }; return b;
  }));
  const shownRecs = recs.map((r, i) => [r, i]).filter(([r]) => mode === 'events' || (mode === 'recheck' ? (r.recheck || []).length : r.failures.length));
  document.getElementById('tabs').replaceChildren(...shownRecs.map(([r, i]) => { const b = el('button', '', `${r.file}（${r.id}）`); b.setAttribute('aria-pressed', String(i === cur)); b.onclick = () => { cur = i; render(true); }; return b; }));
  const f = mode === 'recheck' ? ['全部', '待复核'] : mode === 'moves' ? ['全部', '待核对', '扣血', '被打崩', '死亡', '有提示'] : ['全部', '待核对', '扣血', '被打崩', '死亡', '忍杀'];
  document.getElementById('filters').replaceChildren(...f.map((x) => { const b = el('button', '', x); b.setAttribute('aria-pressed', String(x === filter)); b.onclick = () => { filter = x; render(false); }; return b; }));
}
function card(r, e) {
  const c = el('div', 'card ' + (e.verdict || ''));
  const head = el('div', 'head');
  head.append(el('span', 'type', TYPE[e.type] || e.type), el('span', 'time', fmt(e.time_s)));
  const hp = e.type === 'posture_break' ? `躯干清空；当时血量 ${e.hp_before}`
    : e.type === 'deathblow' ? `Boss 血量清空；狼的血量 ${e.hp_before}` : `血量 ${e.hp_before} → ${e.hp_after}`;
  head.append(el('span', 'meta', hp + (e.linked ? `；由 ${e.linked} 造成` : '') + (e.note ? `；${e.note}` : '')));
  const play = el('button', '', '▶ 播放'); play.type = 'button';
  play.onclick = () => { video.currentTime = Math.max(0, Number(e.time_s) - 2); video.play(); };
  head.append(play);
  c.append(head);
  const img = el('img'); img.loading = 'lazy'; img.src = `/thumb/${encodeURIComponent(r.id)}/${encodeURIComponent(e.key)}.jpg`;
  img.onclick = () => img.classList.toggle('big');
  c.append(img);
  const acts = el('div', 'actions'), note = el('div', 'saved');
  const ta = el('textarea'); ta.placeholder = '备注（可选）'; ta.value = e.review_note || '';
  const set = async (v) => {
    e.verdict = v; note.textContent = '保存中…';
    try { e.review_key = await post({ rec: r.id, key: e.review_key, type: e.type, time_s: e.time_s, verdict: v, note: ta.value }); note.textContent = '已保存'; }
    catch (err) { note.textContent = '保存失败：' + err.message; }
    c.className = 'card ' + (v || ''); [...acts.querySelectorAll('button[data-v]')].forEach((b) => b.classList.toggle('on', b.dataset.v === v)); counts();
  };
  for (const [v, label] of Object.entries(VERDICT)) {
    const b = el('button', v + (e.verdict === v ? ' on' : ''), label); b.type = 'button'; b.dataset.v = v; b.onclick = () => set(v); acts.append(b);
  }
  const reset = el('button', '', '↺'); reset.type = 'button'; reset.title = '恢复成待核对'; reset.onclick = () => { ta.value = ''; set(''); };
  acts.append(reset, ta, note);
  let timer = null;
  ta.oninput = () => { clearTimeout(timer); timer = setTimeout(() => set(e.verdict), 1000); };
  c.append(acts);
  return c;
}
function fcard(r, f) {
  const c = el('div', 'card ' + (f.verdict || ''));
  const head = el('div', 'head');
  head.append(el('span', 'type', TYPE[f.type] || f.type), el('span', 'time', fmt(f.time_s)), el('span', 'meta', `第 ${f.phase} 阶段`));
  const play = el('button', '', '▶ 播放'); play.type = 'button';
  play.onclick = () => { video.currentTime = Math.max(0, Number(f.time_s) - 3); video.play(); };
  head.append(play);
  c.append(head);
  const ans = el('div', 'answer');
  ans.append(el('strong', '', f.move_zh || '（没有答案）'), el('span', 'meta', f.move_en ? `  ${f.move_en}` : ''));
  if (f.source === 'overlay') c.append(ans, el('div', 'meta', `目录条目 ${f.entries || '—'}；这一次出招 ${f.chain || '—'}`));
  else c.append(ans, el('div', 'meta', '自动识别的答案，请从候选里选或在下拉框里改'));
  const cands = el('div', 'cands');
  const candList = (f.candidates || '').split(' ').filter(Boolean).map((x) => x.split(':'));
  const ul = el('ul', 'hits');
  f.hits.split(' ｜ ').filter(Boolean).forEach((h) => ul.append(el('li', '', h)));
  c.append(ul);
  if (f.flags) c.append(el('div', 'warnline', '⚠ ' + f.flags));
  if (f.stale) c.append(el('div', 'warnline', '⚠ 你核对之后答案变了，请再看一次'));
  const img = el('img'); img.loading = 'lazy'; img.src = `/thumb/${encodeURIComponent(r.id)}/${encodeURIComponent(f.key)}.jpg`;
  img.onclick = () => img.classList.toggle('big');
  c.append(img);
  const acts = el('div', 'actions'), note = el('div', 'saved');
  const sel = el('select');
  const phaseMoves = MOVES.filter((m) => m.phases.includes(String(f.phase))), others = MOVES.filter((m) => !m.phases.includes(String(f.phase)));
  sel.append(new Option('选正确的招式…', ''));
  phaseMoves.forEach((m) => sel.append(new Option(m.zh, m.slug)));
  others.forEach((m) => sel.append(new Option(`${m.zh}（不在第 ${f.phase} 阶段）`, m.slug)));
  sel.append(new Option('不是这些招式里的（写在备注里）', 'other'));
  sel.value = f.correct_move || '';
  sel.hidden = f.verdict !== 'wrong';
  const ta = el('textarea'); ta.placeholder = '备注（可选）'; ta.value = f.review_note || '';
  const mlabel = el('label', 'merge'), mbox = el('input'); mbox.type = 'checkbox'; mbox.checked = !!f.merge_prev;
  mlabel.append(mbox, ' 和上一次算同一次失败');
  const chosen = () => (f.verdict === 'correct' ? f.move : (f.verdict === 'wrong' ? f.correct_move : ''));
  const paint = () => [...cands.querySelectorAll('button')].forEach((b) => b.classList.toggle('on', b.dataset.slug === chosen()));
  const set = async (v) => {
    f.verdict = v; if (v !== 'wrong') { sel.value = ''; } f.correct_move = sel.value; f.merge_prev = mbox.checked; note.textContent = '保存中…';
    try { await post({ rec: r.id, key: f.review_key, time_s: f.time_s, proposed: f.move, verdict: v, correct_move: sel.value, merge_prev: mbox.checked, note: ta.value }, '/api/move'); note.textContent = '已保存'; f.stale = false; }
    catch (err) { note.textContent = '保存失败：' + err.message; }
    sel.hidden = v !== 'wrong';
    c.className = 'card ' + (v || ''); [...acts.querySelectorAll('button[data-v]')].forEach((b) => b.classList.toggle('on', b.dataset.v === v)); paint(); counts();
  };
  for (const [slug, score] of candList) {
    const b = el('button', '', `${MOVE[slug] ? MOVE[slug].zh : slug} ${Number(score).toFixed(2)}`); b.type = 'button'; b.dataset.slug = slug;
    b.onclick = () => { if (slug === f.move) { set('correct'); } else { sel.value = slug; set('wrong'); } };
    cands.append(b);
  }
  if (candList.length) { c.insertBefore(cands, ul); paint(); }
  mbox.onchange = () => set(f.verdict);
  for (const [v, label] of Object.entries(VERDICT)) {
    const b = el('button', v + (f.verdict === v ? ' on' : ''), label); b.type = 'button'; b.dataset.v = v; b.onclick = () => set(v); acts.append(b);
  }
  const reset = el('button', '', '↺'); reset.type = 'button'; reset.title = '恢复成待核对'; reset.onclick = () => { ta.value = ''; set(''); };
  sel.onchange = () => set('wrong');
  acts.append(reset, sel, mlabel, ta, note);
  let timer = null;
  ta.oninput = () => { clearTimeout(timer); timer = setTimeout(() => set(f.verdict), 1000); };
  c.append(acts);
  return c;
}
function moveSelect(phase, value) {
  const sel = el('select');
  sel.append(new Option('选招式…', ''));
  MOVES.filter((m) => m.phases.includes(String(phase))).forEach((m) => sel.append(new Option(m.zh, m.slug)));
  MOVES.filter((m) => !m.phases.includes(String(phase))).forEach((m) => sel.append(new Option(`${m.zh}（不在第 ${phase} 阶段）`, m.slug)));
  sel.append(new Option('不是这些招式里的（写在备注里）', 'other'), new Option('看不出来', 'unsure'));
  sel.value = value || '';
  return sel;
}
const atOf = (k) => Number(k.split('@')[1]);
function bcard(r, f) {
  const c = el('div', 'card ' + labelled(r, f));
  const head = el('div', 'head');
  head.append(el('span', 'type', TYPE[f.type] || f.type), el('span', 'time', fmt(f.time_s)), el('span', 'meta', `第 ${f.phase} 阶段`));
  const play = el('button', '', '▶ 播放'); play.type = 'button';
  play.onclick = () => { video.currentTime = Math.max(0, Number(f.time_s) - 3); video.play(); };
  head.append(play);
  c.append(head);
  if (f.missed) c.append(el('div', 'warnline', '你补充的漏检：系统没有报告这次失败'));
  const ul = el('ul', 'hits');
  f.hit_list.forEach((h) => ul.append(el('li', '', `${TYPE[h.type] || h.type} ${fmt(h.time_s)}` + (h.verdict === 'wrong' ? '（你标了不对）' : (h.verdict ? '' : '（事件视图里还没核对）')))));
  c.append(ul);
  if (!f.missed) {
    const img = el('img'); img.loading = 'lazy'; img.src = `/thumb/${encodeURIComponent(r.id)}/${encodeURIComponent(f.key)}.jpg`;
    img.onclick = () => img.classList.toggle('big'); c.append(img);
  }
  const real = f.hit_list.filter((h) => h.verdict !== 'wrong');
  if (!real.length) { c.append(el('p', 'hint', '这次的事件你都标了不对，不用选招式。')); return c; }
  // a death joins the hit that killed, so the plays are the other hits (or the death alone when its hit was not seen)
  const hits = real.filter((h) => h.type !== 'death'), deaths = real.filter((h) => h.type === 'death');
  const plays = hits.length ? hits : deaths;
  // the saved labels: one row per play of a move; a play starts at the first of its hits
  const rows = rowsOf(r, f).sort((a, b) => a.time_s - b.time_s);
  const rowAt = new Map();
  for (const t of rows) {
    const first = t.events.split(' ').filter((k) => plays.some((h) => h.key === k)).sort((a, b) => atOf(a) - atOf(b))[0];
    if (first) rowAt.set(first, t);
  }
  let split = rows.length > 1;
  const starts = plays.map((h, i) => i === 0 || (split && rowAt.has(h.key)));
  const state = plays.map((h, i) => { const t = rowAt.get(h.key) || (i === 0 ? rows[0] : null) || {}; return { move: t.move || '', two: !!t.two_slashes }; });
  let merge = !!(rows[0] && rows[0].merge_prev), note = rows[0] ? rows[0].note : '';
  const box = el('div'), saved = el('div', 'saved');
  const save = async () => {
    const groups = [];
    plays.forEach((h, i) => { if (i === 0 || (split && starts[i])) groups.push({ keys: [h.key], at: i }); else groups[groups.length - 1].keys.push(h.key); });
    for (const d of (hits.length ? deaths : [])) {
      const g = groups.find((x) => x.keys.includes(d.linked)) || [...groups].reverse().find((x) => Number(plays[x.at].time_s) <= Number(d.time_s)) || groups[0];
      g.keys.push(d.key);
    }
    const out = groups.map((g, n) => ({ events: g.keys, move: state[g.at].move, two_slashes: TWO.has(state[g.at].move) && state[g.at].two,
      merge_prev: n === 0 && merge, note: n === 0 ? note : '' }));
    saved.textContent = '保存中…';
    try {
      const j = await postJ({ rec: r.id, card_events: keysOf(f), rows: out }, '/api/truth');
      const ks = new Set(keysOf(f));
      r.truth = r.truth.filter((t) => !t.events.split(' ').some((k) => ks.has(k))).concat(j.rows);
      saved.textContent = '已保存';
    } catch (err) { saved.textContent = '保存失败：' + err.message; }
    c.className = 'card ' + labelled(r, f); counts();
  };
  const pick = (i) => {
    const wrap = el('span', 'cands'), sel = moveSelect(f.phase, state[i].move);
    const two = el('label', 'merge'), tbox = el('input'); tbox.type = 'checkbox'; tbox.checked = state[i].two;
    two.append(tbox, ' 只有起手两刀、没接后续（二连横砍和飞渡浮舟都算对）');
    two.hidden = !TWO.has(state[i].move);
    sel.onchange = () => { state[i].move = sel.value; two.hidden = !TWO.has(sel.value); save(); };
    tbox.onchange = () => { state[i].two = tbox.checked; save(); };
    wrap.append(sel, two);
    return wrap;
  };
  const draw = () => {
    box.replaceChildren();
    if (!split) box.append(pick(0));
    else plays.forEach((h, i) => {
      const line = el('div', 'actions');
      line.append(el('span', 'time', `${TYPE[h.type]} ${fmt(h.time_s)}`));
      if (i > 0) {
        const l = el('label', 'merge'), b = el('input'); b.type = 'checkbox'; b.checked = !starts[i];
        l.append(b, ' 和上一下是同一次出招');
        b.onchange = () => { starts[i] = !b.checked; draw(); save(); };
        line.append(l);
      }
      if (starts[i]) line.append(pick(i));
      box.append(line);
    });
    const acts = el('div', 'actions');
    const ml = el('label', 'merge'), mb = el('input'); mb.type = 'checkbox'; mb.checked = merge;
    ml.append(mb, ' 和上一次算同一次失败');
    mb.onchange = () => { merge = mb.checked; save(); };
    acts.append(ml);
    if (plays.length > 1) {
      const sb = el('button', '', split ? '不拆了' : '拆开（这几下不是同一次出招）'); sb.type = 'button';
      sb.onclick = () => { split = !split; plays.forEach((h, i) => { starts[i] = i === 0 || split; }); draw(); save(); };
      acts.append(sb);
    }
    const ta = el('textarea'); ta.placeholder = '备注（可选）'; ta.value = note;
    let timer = null;
    ta.oninput = () => { clearTimeout(timer); timer = setTimeout(() => { note = ta.value; save(); }, 1000); };
    acts.append(ta, saved);
    box.append(acts);
  };
  draw();
  c.append(box);
  return c;
}
const OPTION = { 'arrow-shot': '普通射箭攻击（被招式前后附带的箭射中）', 'perilous-thrust': '危·突刺（被要识破的突刺打中）', unsure: '看不出来' };
function rcard(r, item) {
  const c = el('div', 'card ' + (item.v2_move ? (item.v2_move === 'unsure' ? 'unsure' : 'correct') : ''));
  const head = el('div', 'head');
  head.append(el('span', 'type', TYPE[item.type] || item.type), el('span', 'time', fmt(item.time_s)), el('span', 'meta', `第 ${item.phase} 阶段`));
  const play = el('button', '', '▶ 播放'); play.type = 'button';
  play.onclick = () => { video.currentTime = Math.max(0, Number(item.time_s) - 3); video.play(); };
  head.append(play);
  c.append(head);
  const v1 = MOVE[item.v1_move] ? MOVE[item.v1_move].zh : item.v1_move;
  c.append(el('div', 'answer', `你原来标的（版本 1）：${v1}`));
  const img = el('img'); img.loading = 'lazy'; img.src = `/thumb/${encodeURIComponent(r.id)}/${encodeURIComponent(item.key)}.jpg`;
  img.onerror = () => img.remove(); img.onclick = () => img.classList.toggle('big');
  c.append(img);
  const acts = el('div', 'cands'), saved = el('span', 'saved');
  const note = el('input'); note.placeholder = '备注（可选）'; note.value = item.note || '';
  const choices = [[item.v1_move, `还是 ${v1}（被这一招的主要内容打中）`]].concat(item.options.map((o) => [o, OPTION[o]]), [['unsure', OPTION.unsure]]);
  const paint = () => {
    c.className = 'card ' + (item.v2_move ? (item.v2_move === 'unsure' ? 'unsure' : 'correct') : '');
    acts.querySelectorAll('button[data-m]').forEach((b) => b.classList.toggle('on', b.dataset.m === item.v2_move));
  };
  const set = async (m) => {
    item.v2_move = m; item.note = note.value; paint(); saved.textContent = '保存中…';
    try { await postJ({ rec: r.id, key: item.key, v2_move: m, note: note.value }, '/api/recheck'); saved.textContent = '已保存'; counts(); }
    catch (err) { saved.textContent = '保存失败：' + err.message; }
  };
  for (const [m, label] of choices) { const b = el('button', '', label); b.type = 'button'; b.dataset.m = m; b.onclick = () => set(m); acts.append(b); }
  const reset = el('button', '', '↺'); reset.type = 'button'; reset.title = '恢复成待复核'; reset.onclick = () => { note.value = ''; set(''); };
  let timer = null;
  note.oninput = () => { clearTimeout(timer); timer = setTimeout(() => set(item.v2_move), 800); };
  const row = el('div', 'actions'); row.append(reset, note, saved);
  c.append(acts, row);
  paint();
  return c;
}
function summary() {
  const r = recs[cur], by = {}, rank = { damage: 1, posture_break: 2, death: 3 };
  const merged = [];
  if (r.blind) {
    const kind = (k) => k.replace(/^missed:/, '').split('@')[0];
    for (const t of [...r.truth].sort((a, b) => a.time_s - b.time_s)) {
      const type = t.events.split(' ').map(kind).reduce((a, b) => (rank[b] > rank[a] ? b : a), 'damage');
      if (t.merge_prev && merged.length) { const m = merged[merged.length - 1]; if (rank[type] > rank[m.type]) m.type = type; continue; }
      if (t.move) merged.push({ slug: t.move, type, zh: t.move === 'unsure' ? '看不出来' : '' });
    }
  }
  for (const f of (r.blind ? [] : r.failures)) {
    const slug = f.verdict === 'wrong' && f.correct_move ? f.correct_move : f.move;
    if (f.merge_prev && merged.length) {
      const m = merged[merged.length - 1];
      if (rank[f.type] > rank[m.type]) m.type = f.type;
      continue;
    }
    merged.push({ slug, type: f.type, zh: f.move_zh });
  }
  for (const m of merged) {
    const name = m.slug === 'other' ? '其他' : (MOVE[m.slug] ? MOVE[m.slug].zh : (m.zh || '（没有答案）'));
    const row = by[name] || (by[name] = { damage: 0, posture_break: 0, death: 0, all: 0 });
    row[m.type] += 1; row.all += 1;
  }
  const rows = Object.entries(by).sort((a, b) => b[1].all - a[1].all);
  const t = el('table'), head = el('tr');
  ['招式', '扣血', '被打崩', '死亡', '合计'].forEach((h, i) => head.append(el('th', i ? 'n' : '', h)));
  t.append(head);
  rows.forEach(([name, n]) => { const tr = el('tr'); tr.append(el('td', '', name), el('td', 'n', n.damage), el('td', 'n', n.posture_break), el('td', 'n', n.death), el('td', 'n', n.all)); t.append(tr); });
  const title = r.blind ? `按招式汇总（你标了 ${merged.length} 次失败）` : `按招式汇总（${merged.length} 次失败，核对过的按你的修改和合并算）`;
  document.getElementById('summary').replaceChildren(el('div', 'type', title), t);
}
function missed() {
  const r = recs[cur];
  document.getElementById('missed').replaceChildren(...r.missed.map((m) => {
    const li = el('li', '', `${TYPE[m.type]} ${fmt(m.time_s)}${m.note ? '：' + m.note : ''} `);
    const go = el('button', '', '▶'); go.type = 'button'; go.onclick = () => { video.currentTime = Math.max(0, Number(m.time_s) - 2); video.play(); };
    const del = el('button', '', '删除'); del.type = 'button';
    del.onclick = async () => { await post({ rec: r.id, key: m.key, type: m.type, time_s: m.time_s, verdict: '', note: '' }); r.missed = r.missed.filter((x) => x !== m); missed(); counts(); };
    li.append(go, del); return li;
  }));
}
document.getElementById('usenow').onclick = () => { document.getElementById('addtime').value = video.currentTime.toFixed(2); };
document.getElementById('addform').onsubmit = async (ev) => {
  ev.preventDefault();
  const r = recs[cur], type = document.getElementById('addtype').value, t = Number(document.getElementById('addtime').value), note = document.getElementById('addnote').value;
  if (!(t >= 0)) return;
  const key = await post({ rec: r.id, type, time_s: t, verdict: 'missed', note, key: `missed:${type}@${t.toFixed(2)}` });
  r.missed.push({ key, type, time_s: t.toFixed(3), note, verdict: 'missed' }); r.missed.sort((a, b) => a.time_s - b.time_s);
  document.getElementById('addnote').value = ''; missed(); counts();
};
function render(newRec) {
  if (mode === 'moves' && !recs[cur].failures.length) {
    const i = recs.findIndex((r) => r.failures.length);
    if (i >= 0 && i !== cur) { cur = i; newRec = true; }
  }
  if (mode === 'recheck' && !(recs[cur].recheck || []).length) {
    const i = recs.findIndex((r) => (r.recheck || []).length);
    if (i >= 0 && i !== cur) { cur = i; newRec = true; }
  }
  tabs(); counts();
  const r = recs[cur];
  if (newRec) { video.src = `/video/${encodeURIComponent(r.id)}`; }
  document.getElementById('hint').textContent = mode === 'moves' && r.blind ? HINT.blind : HINT[mode];
  document.getElementById('addform').hidden = mode !== 'events';
  document.getElementById('missed').hidden = mode !== 'events';
  document.getElementById('summary').hidden = mode !== 'moves';
  const keep = { '全部': () => true, '待复核': (e) => !e.v2_move, '待核对': (e) => (mode === 'moves' && r.blind ? !labelled(r, e) : !e.verdict), '扣血': (e) => e.type === 'damage', '被打崩': (e) => e.type === 'posture_break', '死亡': (e) => e.type === 'death' || e.type === 'resurrection', '忍杀': (e) => e.type === 'deathblow', '有提示': (e) => e.flags || e.stale }[filter];
  const items = mode === 'recheck' ? (r.recheck || []) : mode === 'moves' ? r.failures : r.events;
  const shown = items.filter(keep);
  const make = mode === 'recheck' ? (e) => rcard(r, e) : mode === 'moves' ? (r.blind ? (e) => bcard(r, e) : (e) => fcard(r, e)) : (e) => card(r, e);
  document.getElementById('list').replaceChildren(...(shown.length ? shown.map(make) : [el('p', 'hint', mode === 'moves' && !items.length ? '这个录像还没有招式答案（只有开发者菜单录像有）。' : '没有符合这个筛选的条目。')]));
  if (mode === 'events') missed();
}
render(true);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            if path == "/progress":
                return self._send(200, progress_page(), "text/html; charset=utf-8")
            if path in ("/", "/index.html"):
                payload = json.dumps(page_data(), ensure_ascii=False).replace("</", "<\\/")
                return self._send(200, PAGE.replace("__DATA__", payload), "text/html; charset=utf-8")
            m = re.fullmatch(r"/thumb/([^/]+)/([^/]+\.jpg)", path)
            if m:
                rec_id, name = unquote(m.group(1)), unquote(m.group(2))
                if rec_id not in recordings() or "/" in name or "\\" in name:
                    return self._send(404, "not found", "text/plain")
                f = work_dir(rec_id) / "thumbs" / name
                return self._send(200, f.read_bytes(), "image/jpeg") if f.exists() else self._send(404, "not found", "text/plain")
            m = re.fullmatch(r"/video/([^/]+)", path)
            if m:
                return self.video(unquote(m.group(1)))
            return self._send(404, "not found", "text/plain; charset=utf-8")
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def video(self, rec_id):
        recs = recordings()
        if rec_id not in recs:
            return self._send(404, "not found", "text/plain")
        f = video_path(recs[rec_id])
        size = f.stat().st_size
        rng = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "") or "")
        start, end = 0, size - 1
        if rng:
            if rng.group(1):
                start = int(rng.group(1))
                end = int(rng.group(2)) if rng.group(2) else size - 1
            else:
                start = size - int(rng.group(2))
        end = min(end, start + 8 * 1024 * 1024 - 1, size - 1)       # serve at most 8 MB per request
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
        handlers = {"/api/review": save, "/api/move": save_move, "/api/truth": save_truth, "/api/recheck": save_recheck}
        if self.path not in handlers:
            return self._send(404, "not found", "text/plain")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8"))
            result = handlers[self.path](body["rec"], body)
            reply = {"ok": True, **result} if isinstance(result, dict) else {"ok": True, "key": result}
            self._send(200, json.dumps(reply, ensure_ascii=False), "application/json")
        except Exception as ex:  # noqa: BLE001
            self._send(400, json.dumps({"ok": False, "error": str(ex)}, ensure_ascii=False), "application/json")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    BOSS = sys.argv[2] if len(sys.argv) > 2 else BOSS
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"失败事件核对: http://127.0.0.1:{port}  (Ctrl+C 停止)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
