"""The M8 measurement (research/failure_attribution/plan_m8.md, step 3 "测量规则" and step 4's second round, owner 2026-12-16):
draw what the owner looks at, seal the labels, score them against the frozen analysis.

Usage: python -I m8_measure.py prepare <config.json> <out dir>
       python -I m8_measure.py seal <out dir>                   (the labelling page's button does the same)
       python -I m8_measure.py score <out dir>

The second round goes by the log (owner, 2026-12-16: the log can be the ground truth). Two saves, each its own recording and
log (PLAN_SAVES: the main save without Kuro's Charm, and one with it). What is told apart, each with its own answer:
  A. the automatic check of every hit of the fights, nothing drawn (m8_settlement.scan()): none of MUST_BE_NONE: an
     animation of Wolf's the class table does not have (unknown), evidence against a verdict of the game (conflict), an
     action the independent recount reads otherwise (again), one hit with verdicts of two kinds (unclear: Hit.response;
     counted from the hits themselves, held against the open items and against the fights' number of hits, so an item
     missing from the list cannot pass; owner, 2026-12-17); every other open item of priority 1-4 explained from the
     log; the responses the game gave a verdict on (GIVEN) graded by what else the log says of them, the ones it has
     nothing for listed. Part of the verdict. Not a failure of the recognition, counted apart: a unit of several hits
     the recognition named differently (a card, mixed()), and the owner's "can't tell"
  B. whether hits are missing or too many: in a segment of each fight the page shows the hits the program found, not its
     answers, and the owner says which are missing or not there; each mark explained from the log. Part of the verdict
  C. the responses inferred from what Wolf was doing (INFERRED), labelled by the owner, blind: `inferred` of them drawn at
     random from all in the fights (CARDED: none whose answer is unclear), with every verdict of the game the log has
     nothing for, or something against, and one
     it supports per fight (so the owner cannot tell what a card is). A diagnosis, no pass mark: each difference is
     looked up in the log
  what is left open (A, B and C's differences) is listed by what it would change, at most REVIEW clips of it shown to
  the owner after the score. Claude looks each item to explain up in the log and writes the answer in explained.csv
  (item, answer: right when the program is, wrong when it is not, why); the verdict (verdict()) is passed when A finds
  none of MUST_BE_NONE and every item to explain is right, failed when any is wrong, and waits until all are.

config.json:
    {"mode": "formal", "commit": "<the frozen commit>", "seed": 20261213, "segment_s": 20, "inferred": 30,
     "recordings": [{"name": "...", "save": "main" or "charm", "log": "<fights_*.csv>", "video": "<mp4>",
                     "status": "<status_*.jsonl>", "binding": "<recording_*.json>",
                     "offset": <t_unix - video time, from measure_prep.py offset>, "fights": {"genichiro-ashina": [1]},
                     "skipped": {"genichiro-ashina": {"3": "why"}}}]}
    status, binding: what record_session.py wrote while the game ran (plan item 30): the game's state read beside the log
    (game_status.py) and the record that binds the two (one recording ID, their SHA-256, their clock). A formal run needs
    both, and checks them when it is prepared, sealed and scored.
    fights: the boss's fights in the log that are measured, by their number in it (measure_prep.py checks).
    skipped: earlier fights that are left out, each with its reason (a broken recording or log, shorter than a segment);
    a formal run refuses to pass over one without it.
    mode "formal" is held to the plan (PLAN, PLAN_SAVES: the first ones after the freeze, each once, each fight's state as
    read in its own time the state of its recording's save, SAVE_STATE; never Wolf's posture maximum, which Yashariku's
    Sugar halves) and to a clean checkout of `commit`, when it is prepared, sealed and scored; "rehearsal" may be smaller
    (a "segments" count too), may lack the state, says so in the report and never gives a verdict.
    A fight whose state cannot be read, or is not its save's, stops a formal prepare (状态待核) and is never moved to
    another save or left out by the tool: the owner decides, and a fight left out goes into "skipped" with the reason.

prepare writes a new <out dir> (never into an existing one):
    manifest.json   the versions, the mode, the config, the numbers drawn and the SHA-256 of the files below and of the
                    inputs (each recording's log, state and binding), checked again by seal and score
    units.json      every measurement unit with the program's answer (never served to the labelling page)
    key.json        which unit and which group (inferred / check / control) each card is (never served)
    evidence.json   the evidence of each unit, and everything left open (never served before the score)
    segments.json   the segments with the hits found in them: when, which move, which hit (served)
    samples.json    the cards, mixed and shuffled, without the group or any answer (served once the segments are done)
m8_label.py serves the page; the owner's labels go to segments_truth.csv and samples_truth.csv in <out dir>.

seal checks that every segment is done and every card filled in ("can't tell" is an answer, blank is not), then keeps both
tables and the hashes as one batch in <out dir>/sealed/, once. Nothing is scored, and no answer of the program's is shown,
before that. score reads the sealed labels, writes report.md and the clips for the owner to look at (review.json, shown by
the page). What the owner says of them goes to review_truth.csv, and another score puts it in the report; the sealed labels
and the verdict stay. Every note the owner wrote (on a card, a segment mark or a review) is shown with its clip and listed in
the report, for Claude to answer one by one before any conclusion (owner, 2026-12-16). explained.csv is Claude's, read by
every score; the sealed labels never change.

A measurement unit is one hit of the program (Fight.hits), or several of one occurrence and animation whose windows open
within UNIT_S of each other (a blade and the shockwave it throws two frames later), which the video cannot tell apart.
"""
import csv
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "analysis"))
sys.path.insert(0, str(HERE))
from sekiro_analysis.gamelog import attribution as fa, bosses, fights  # noqa: E402

# what the plan fixes for the formal measurement (owner, 2026-12-13 and 2026-12-14; the second round 2026-12-16)
PLAN = {"seed": 20261213, "segment_s": 20, "inferred": 30}
# the saves and their fights: the main save without Kuro's Charm, and one with it, which has only castle Genichiro
PLAN_SAVES = {"main": {"genichiro-ashina": 1, "isshin-sword-saint": 2}, "charm": {"genichiro-ashina": 3}}
PLAN_FIGHTS = dict(sum((Counter(v) for v in PLAN_SAVES.values()), Counter()))
# A: none of these at all, anywhere in the fights (unknown: an animation of Wolf's not in the class table; unclear: one hit
# with verdicts of two kinds, Hit.response; owner, 2026-12-17); the other open items of priority 1-4, and B's marks, are
# explained
MUST_BE_NONE = ("unknown", "conflict", "again", "unclear")
TO_EXPLAIN_OWN = ("missing", "extra")
EXPLAINED_FIELDS = ["item", "answer", "why"]
EXPLAINED_ANSWERS = {"right": "程序对", "wrong": "程序错"}
PLAN_FILE = "research/failure_attribution/plan_m8.md"
NOT_THE_PLAN = "not the formal measurement of the plan, nothing was written:\n  "
UNIT_S = 0.1                    # hits of one occurrence and animation opening this close are one unit
EDGE_S = 0.25                   # a missing hit this close to a segment's edge is left out
REVIEW = 7                      # at most this many clips are shown after the score
ONE_CLIP_S = 1.5                # what is open this close together is looked at in one clip
REAL = ("damage", "posture_break", "death", "both_recoil")
# the plan's saves as the game state reads them (game_status.py; live 2026-12-18): Kuro's Charm given (8610), the Demon
# Bell on (8600), and the difficulty effects on the boss of 心中的战场 (castle Genichiro, Isshin: the 7950 block)
SAVE_STATE = {"main": {"charmless": True, "bell": True, "difficulty": [7951, 7955]},
              "charm": {"charmless": False, "bell": False, "difficulty": [7950, 7954]}}
BINDING_SLACK_S = 20            # the state file runs from this long after the log starts to this long before it ends
RESPONSES = ["deflect", "guard", "mikiri", "lightning", "dodge", "jump", "prosthetic", "combat_art", "attack", "guard_up",
             "none", "unclear"]
GIVEN = RESPONSES[:4]           # the game's own verdict
INFERRED = RESPONSES[4:]        # read from what Wolf was doing
# the inferred cards are drawn from units with these answers and hits that all agree (drawable()): not "unclear", which is
# A's (a hit with verdicts of two kinds), and no unit whose hits the recognition named differently (mixed()), whatever
# answer unit_answer() gave it, so the merging takes none of the `inferred` places (owner, 2026-12-17)
CARDED = [r for r in INFERRED if r != "unclear"]
ZH = {"deflect": "弹开", "guard": "格挡", "mikiri": "识破", "lightning": "雷反", "dodge": "垫步", "jump": "跳",
      "prosthetic": "义手忍具", "combat_art": "战技", "attack": "进攻", "guard_up": "举刀没挡到", "none": "没观察到应对", "unclear": "看不出来",
      "unsure": "看不清", "damage": "掉血", "posture_break": "被打崩", "death": "死亡", "both_recoil": "双方震开",
      "contact": "碰到没掉血", "no_contact": "没接触"}
BOSS_ZH = {"genichiro-ashina": "天守阁弦一郎", "isshin-sword-saint": "一心", "genichiro-way-of-tomoe": "巴流弦一郎",
           "owl-father": "义父"}
GRADES = {"strong": "强证据", "weak": "弱证据", "none": "没有痕迹", "conflict": "矛盾"}
# what the owner's own labels leave open, beside m8_settlement.KINDS: code -> (priority, name, question, what it changes)
OWN_KINDS = {
    "missing": (1, "你说漏了一下", "再看一次：Boss 真的打了这一下吗？", "程序可能漏了一下"),
    "blind": (2, "你和程序不同", "再看一次：程序说得对吗？", "影响推断部分的准确率"),
    "extra": (2, "你说没有这一下", "再看一次：Boss 真的没有打这一下吗？", "程序可能多算了一下"),
    "against": (4, "你和有强证据的判定不同", "再看一次：程序说得对吗？", "日志里两种以上的记录都支持程序"),
}
REVIEW_ANSWERS = {"right": "程序对", "wrong": "程序不对", "unsure": "看不出来"}
# the labels
LABEL_RESPONSES = (*(r for r in RESPONSES if r != "unclear"), "unsure")
SEGMENT_ANSWERS = {"missing": "程序漏了一下", "extra": "没有这一下", "unsure": "有没有这一下看不清"}
SEG_FIELDS = ["segment", "row", "video_t", "hit", "answer", "note", "updated"]     # hit: a listed one's number, or blank
SAMPLE_FIELDS = ["sample", "response", "note", "updated"]
REVIEW_FIELDS = ["item", "answer", "note", "updated"]
TIMING_FIELDS = ["time", "stage", "id", "seconds", "plays", "slow", "unsure"]
TABLES = {"segments_truth": SEG_FIELDS, "samples_truth": SAMPLE_FIELDS}


def git(*args):
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True).stdout.strip()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(out, name):
    return json.loads((Path(out) / f"{name}.json").read_text(encoding="utf-8"))


def save(path, data):
    """Written beside it and moved in place, so a file is never left half written."""
    tmp = Path(f"{path}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def read_csv(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ----------------------------------------------------------------------------- the inputs: log, state and their binding


def read_status(path):
    """(header, [snapshot]) of a state file (game_status.py watch): the header record, then one snapshot a line."""
    header, rows = None, []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("type") == "header":
                header = header or r
            else:
                rows.append(r)
    return header, rows


def log_times(log):
    """The first and last t_perf of a log."""
    first = last = None
    with fights.open_log(log) as fh:
        for r in csv.DictReader(fh):
            first = first if first is not None else float(r["t_perf"])
            last = float(r["t_perf"])
    return first, last


def binding_problems(rec):
    """What is wrong with how a recording's log and state are bound (record_session.py): the binding's recording ID in
    the state file's header, both files' SHA-256 as written when the recording ended, the game version, and the state
    covering the log's time on the same clock. A state file of another recording, a log or state cut short or changed
    afterwards, all show here."""
    name = rec["name"]
    if not rec.get("binding") or not rec.get("status"):
        return [f"{name}: no state file or binding (record_session.py writes both)"]
    try:
        b = json.loads(Path(rec["binding"]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"{name}: the binding cannot be read ({e})"]
    wrong = [f"{name}: the {kind} is not the one the recording wrote (changed, cut short or another)"
             for kind, path in (("csv", rec["log"]), ("status", rec["status"])) if b.get(kind, {}).get("sha256") != sha256(path)]
    if not b.get("version_ok"):
        wrong.append(f"{name}: recorded on another game version")
    try:
        header, rows = read_status(rec["status"])
    except (OSError, ValueError) as e:
        return wrong + [f"{name}: the state file cannot be read ({e})"]
    if not header or header.get("recording_id") != b.get("recording_id"):
        wrong.append(f"{name}: the state file is not this recording's (ID {header and header.get('recording_id')} against "
                     f"{b.get('recording_id')})")
    first, last = log_times(rec["log"])
    times = [r["t_perf"] for r in rows]
    if not times or first is None or times[0] > first + BINDING_SLACK_S or times[-1] < last - BINDING_SLACK_S:
        wrong.append(f"{name}: the state does not cover the log's time")
    return wrong


def input_hashes(config):
    """{recording: {"log", "status", "binding": SHA-256 or None}}: what prepare read, checked again by seal and score."""
    return {r["name"]: {k: sha256(r[k]) if r.get(k) else None for k in ("log", "status", "binding")} for r in config["recordings"]}


def check_inputs(manifest):
    """The inputs prepare read are still the same files (seal, score). Stops and changes nothing otherwise."""
    if "inputs_sha256" not in manifest:
        if manifest["mode"] == "formal":
            raise SystemExit("manifest.json has no SHA-256 of the inputs: not prepared by this version")
        return
    by_name = {r["name"]: r for r in manifest["config"]["recordings"]}
    changed = []
    for name, hashes in manifest["inputs_sha256"].items():
        for kind, h in hashes.items():
            path = by_name[name].get(kind)
            if h and (not path or not Path(path).exists() or sha256(path) != h):
                changed.append(f"{name} {kind}")
    if changed:
        raise SystemExit("输入文件和准备时的不一样，已停下：" + "、".join(changed))


def fight_state(rows, lo, hi, entities, save):
    """What the state file says of a fight (its snapshots from lo to hi, t_perf): {"verdict": "verified" or "unverified",
    "why", "charmless", "bell", "difficulty", "flowing_water", "ng", "readings"}. Verified when Wolf's charm and bell were
    read at least once, the same every time, and are the save's (SAVE_STATE), and the boss's difficulty effects too; a
    reading that is unknown counts for nothing either way (plan item 30). The boss's difficulty is taken again from the raw
    effects by game_status.difficulty_of(), not from the file's conclusion."""
    import game_status as gs
    want = SAVE_STATE.get(save)
    wolf = {(r["charmless_active"], r["demon_bell_active"]) for r in rows if lo <= r["t_perf"] <= hi
            and r["charmless_active"] is not None and r["demon_bell_active"] is not None}
    boss = {tuple(pair) for r in rows if lo <= r["t_perf"] <= hi for b in r.get("bosses") or []
            if b["entity"] in entities and b.get("effects") is not None and b.get("seen_s", 0) >= gs.SETTLE_S
            and (pair := gs.difficulty_of(b["entity"], b["effects"])[0])}
    fw = {r["flowing_water_effect"] for r in rows if lo <= r["t_perf"] <= hi and r.get("flowing_water_effect") is not None}
    ng = {r["ng_cycle"] for r in rows if lo <= r["t_perf"] <= hi and r.get("ng_cycle") is not None}
    why = []
    if want is None:
        why.append(f"没有存档 {save!r} 的状态")
    if not wolf:
        why.append("狼的交符、钟鬼一次都没读到")
    elif len(wolf) > 1:
        why.append(f"狼的交符、钟鬼前后不一致：{sorted(wolf)}")
    elif want and wolf != {(want["charmless"], want["bell"])}:
        why.append(f"狼读到交符 {next(iter(wolf))[0]}、钟鬼 {next(iter(wolf))[1]}，不是 {save} 存档")
    if not boss:
        why.append("Boss 的难度效果一次都没读到")
    elif len(boss) > 1 or (want and boss != {tuple(want["difficulty"])}):
        why.append(f"Boss 的难度效果是 {sorted(boss)}，{save} 存档应为 {want and want['difficulty']}")
    # how the readings cover the fight: the first one after its start, and the longest stretch with none (plan item 30)
    wolf_t = [r["t_perf"] for r in rows if lo <= r["t_perf"] <= hi and r["charmless_active"] is not None]
    boss_t = [r["t_perf"] for r in rows if lo <= r["t_perf"] <= hi for b in r.get("bosses") or []
              if b["entity"] in entities and b.get("effects") is not None and b.get("seen_s", 0) >= gs.SETTLE_S
              and gs.difficulty_of(b["entity"], b["effects"])[0]]

    def cover(times):
        if not times:
            return None, None
        return round(times[0] - lo, 2), round(max(b - a for a, b in zip([lo, *times], [*times, hi])), 2)
    (wolf_first, wolf_gap), (boss_first, boss_gap) = cover(wolf_t), cover(boss_t)
    return {"verdict": "unverified" if why else "verified", "why": why,
            "charmless": sorted(x[0] for x in wolf), "bell": sorted(x[1] for x in wolf), "difficulty": sorted(boss),
            "flowing_water": sorted(fw), "ng": sorted(ng), "readings": sum(lo <= r["t_perf"] <= hi for r in rows),
            "wolf_first_s": wolf_first, "wolf_gap_s": wolf_gap, "boss_first_s": boss_first, "boss_gap_s": boss_gap}


# -------------------------------------------------------------------------------------------------------- the units


def shift_of(rec):
    """Video time minus log time: the log's first t_unix minus the recording's offset (t_unix - video time)."""
    with fights.open_log(rec["log"]) as fh:
        first = next(csv.DictReader(fh))
    return float(first["t_unix"]) - rec["offset"]


def unit_answer(members):
    """The program's answer for a unit: the members' response when they agree; otherwise the one that met Wolf, or
    "unclear" when several did with different responses; with none that met him, the earliest member's. The outcomes of
    the members that met him, or no_contact."""
    met = [h for h in members if h.contact_s is not None]
    responses = {h.response for h in members}
    if len(responses) == 1:
        response = members[0].response
    elif met:
        rs = {h.response for h in met}
        response = rs.pop() if len(rs) == 1 else "unclear"
    else:
        response = members[0].response
    outs = set()
    for h in met:
        outs |= set(h.outcomes)
    if outs & set(REAL):
        outs -= {"contact", "no_contact"}
    return response, sorted(outs) if outs else ["no_contact"]


def group_hits(hits):
    """The hits of a fight as measurement units: [[(index, hit), ...]], in time order."""
    groups = []
    for i, h in sorted(enumerate(hits), key=lambda x: x[1].time_s):
        g = groups[-1] if groups else None
        if g and g[0][1].occurrence == h.occurrence and g[0][1].animation == h.animation and \
                h.time_s - g[0][1].time_s <= UNIT_S:
            g.append((i, h))
        else:
            groups.append([(i, h)])
    return groups


def build_units(config):
    """(units, fights, evidence, the fights of the same bosses that were not chosen) of the config's recordings. evidence:
    {"units": {unit: its members' evidence}, "open": what is left open, with the units it is about}."""
    import m8_settlement as st
    units, fight_list, members_of, left_open, passed = [], [], {}, [], []
    for rec in config["recordings"]:
        shift = shift_of(rec)
        t0 = log_times(rec["log"])[0]                             # the log's clock: its fights' times count from it
        status = read_status(rec["status"])[1] if rec.get("status") else None
        all_bosses = {slug: [] for slug in PLAN_FIGHTS} if config["mode"] == "formal" else {}      # to see a fight left out
        for slug, wanted in {**all_bosses, **rec["fights"]}.items():
            boss = bosses.get(slug)
            zh = {m["slug"]: m["zh"] for m in fa.tables(boss).moves}
            result, log, scales = st.read(rec["log"], boss)
            if bad := [n for n in wanted if not 1 <= n <= len(result)]:
                raise SystemExit(f"{rec['name']}: {slug} has {len(result)} fights, no number {bad}")
            for n, (f, _, _) in enumerate(result, 1):
                if n not in wanted:
                    start = f.start_s + shift + rec["offset"]
                    passed.append({"recording": rec["name"], "boss": slug, "fight": n, "unix_start": start,
                                   "unix_end": start + f.duration_s, "reason": rec.get("skipped", {}).get(slug, {}).get(str(n))})
            for fi in wanted:
                f, found, anomalies = result[fi - 1]
                at = f.start_s + shift                                    # the fight's start in the video
                place = {"recording": rec["name"], "boss": slug, "fight": fi}
                state = fight_state(status, t0 + f.start_s, t0 + f.start_s + f.duration_s, set(boss.characters),
                                    rec.get("save")) if status is not None else {"verdict": "unverified", "why": ["没有状态文件"]}
                fight_list.append({**place, "save": rec.get("save"), "video_start": at, "video_end": at + f.duration_s,
                                   "posture_scale": scales[fi - 1], "state": state,
                                   "hits": len(f.hits), "unclear_hits": [round(h.time_s + at, 3) for h in f.hits if h.response == "unclear"],
                                   "unix_start": at + rec["offset"], "unix_end": at + f.duration_s + rec["offset"]})
                volley = Counter((h.occurrence, h.animation) for h in f.hits if h.kind == "bullet")
                last, unit_of = st.last_actions(log, f), {}
                for members in group_hits(f.hits):
                    g = [h for _, h in members]
                    o = f.occurrences[g[0].occurrence]
                    response, outcomes = unit_answer(g)
                    uid = len(units)
                    unit_of.update({i: uid for i, _ in members})
                    blades = [h for h in g if h.kind != "bullet"]
                    span = None if blades else st.flight(log, f, g[0])
                    what, age, _ = last.get(members[0][0], (None, None, None))
                    units.append({
                        "id": uid, **place, "occurrence": g[0].occurrence, "animation": g[0].animation,
                        "numbers": [h.number for h in g], "kinds": [h.kind for h in g],
                        "volley": volley[(g[0].occurrence, g[0].animation)] if len(blades) < len(g) else 0,
                        "video_t0": min(h.time_s for h in blades or g) + at, "video_t1": max(h.end_s for h in blades or g) + at,
                        "fired": not blades, "arrives": g[0].time_s + at + span[1] if span else None,
                        "move": "、".join(zh.get(m, m) for m in o.moves), "response": response, "outcomes": outcomes,
                        "hit_responses": [h.response for h in g],
                        # the program says none because the last action was too long ago: the log tells that, not the eye
                        "expired": what if response == "none" and what and age > st.responses.LEADS[what] - st.FRAME else None,
                        "facts": st.facts(log, f, g[0]), "flags": sorted({x for h in g for x in h.flags})})
                    members_of[str(uid)] = [{**found[i], "number": f.hits[i].number} for i, _ in members if i in found]
                left_open += [{"code": a["code"], **place, "video_t": a["t"] + at, "what": a["what"],
                               "units": sorted({unit_of[i] for i in a["hits"]})} for a in anomalies]
    return units, fight_list, {"units": members_of, "open": left_open}, passed


def grade_of(unit, evidence):
    """The evidence's grade of a unit with the game's verdict: against it when anything is; "none" when a member that is a
    deflect pressed in the frame of its hit has no independent support of its own, whatever another member has (plan item
    30: its own posture decided it and does not count); otherwise its best member's."""
    records = evidence["units"].get(str(unit["id"]), [])
    got = {x["grade"] for x in records}
    if "conflict" in got:
        return "conflict"
    if any(x.get("repress") and x["grade"] not in ("strong", "weak") for x in records):
        return "none"
    return next((g for g in ("strong", "weak") if g in got), "none")


def supported(unit, evidence):
    return grade_of(unit, evidence) in ("strong", "weak")


def describe(u):
    kind = {"attack": "刀", "bullet": "射击"}
    parts = "、".join(str(n) for n in u["numbers"])
    kinds = "+".join(dict.fromkeys(kind[k] for k in u["kinds"]))
    anim = f"a100_{u['animation'] % 100_000_000:06d}" if u["animation"] >= 100_000_000 else str(u["animation"])
    more = f"，这次出招一共射 {u['volley']} 下" if u.get("volley", 0) > 1 else ""
    return f"{anim} 第 {parts} 下（{kinds}{more}）"


def where(x):
    return (x["recording"], x["boss"], x["fight"])


# ------------------------------------------------------------------------------------------------------- the plan


def plan_problems(config):
    """What of a formal config is not the plan's."""
    wrong = [f"{k} = {config.get(k)}, the plan says {v}" for k, v in PLAN.items() if config.get(k) != v]
    count = {save: Counter() for save in PLAN_SAVES}
    for r in config["recordings"]:
        if r.get("save") not in PLAN_SAVES:
            wrong.append(f"{r['name']}: save {r.get('save')!r}, the plan's saves are {', '.join(PLAN_SAVES)}")
            continue
        for slug, ns in r["fights"].items():
            count[r["save"]][slug] += len(ns)
            if len(set(ns)) != len(ns):
                wrong.append(f"{r['name']}: a fight of {slug} is listed twice, {ns}")
    for save, want in PLAN_SAVES.items():
        if dict(+count[save]) != want:
            wrong.append(f"the {save} save's fights {dict(+count[save])}, the plan says {want}")
    if "segments" in config:
        wrong.append('every fight gets one segment; remove "segments"')
    return wrong


def unsupported(units, evidence):
    """The game's verdicts the log has nothing for, or something against: every one becomes a card."""
    return [u["id"] for u in units if u["response"] in GIVEN and not supported(u, evidence)]


def checkout_problems(commit):
    """Whether the code that runs is the frozen commit, plan included, with nothing changed."""
    wrong = []
    if git("rev-parse", "HEAD") != commit:
        wrong.append(f"the checkout is at {git('rev-parse', 'HEAD')[:10]}, the frozen commit is {str(commit)[:10]}")
    if git("status", "--porcelain"):
        wrong.append("the checkout has changes that are not committed")
    return wrong


def overlap(a, b):
    """Whether two fights are the same one, from two logs of it: they happened at the same time."""
    return a["unix_start"] < b["unix_end"] and b["unix_start"] < a["unix_end"]


def fight_problems(fight_list, passed, frozen_at):
    """What is wrong with the fights of a formal run once the logs are read: each a battle of its own, after the freeze, and
    the first ones of its boss, an earlier one left out only with its reason."""
    name = lambda f: f"{f['recording']} {f['boss']} {f['fight']}"
    wrong = [f"{name(a)} and {name(b)} are the same fight" for i, a in enumerate(fight_list) for b in fight_list[:i] if overlap(a, b)]
    wrong += [f"{name(f)} was fought before the freeze" for f in fight_list if f["unix_start"] < frozen_at]
    wrong += [f"{name(f)} 状态待核（{f.get('save')} 存档）：{'；'.join(f.get('state', {}).get('why') or ['没有读状态'])}"
              for f in fight_list if f.get("state", {}).get("verdict") != "verified"]
    for p in passed:
        mine = [f for f in fight_list if f["boss"] == p["boss"]]
        if frozen_at <= p["unix_start"] < max((f["unix_start"] for f in mine), default=0) and not p["reason"] and \
                not any(overlap(p, f) for f in mine):
            wrong.append(f"{name(p)} came earlier and is left out without a reason (\"skipped\")")
    return wrong


def drawn_problems(config, fight_list, units, evidence, segments, key, samples):
    """What of a formal draw is not the plan's: each save's fights with a segment and all its hits each, the inferred units drawn,
    every verdict of the game the log does not support, and one it does per fight."""
    by_id = {u["id"]: u for u in units}
    wrong = []
    per_save = {}
    for f in fight_list:
        per_save.setdefault(f.get("save"), Counter())[f["boss"]] += 1
    if {k: dict(v) for k, v in per_save.items()} != PLAN_SAVES or len({where(f) for f in fight_list}) != len(fight_list):
        wrong.append(f"the fights are {[(f.get('save'), *where(f)) for f in fight_list]}, the plan says {PLAN_SAVES}")
    if sorted(where(s) for s in segments) != sorted(where(f) for f in fight_list):
        wrong.append("not one segment per fight")
    for s in segments:
        f = next((f for f in fight_list if where(f) == where(s)), None)
        if abs(s["video_end"] - s["video_start"] - config["segment_s"]) > 0.002 or \
                (f and not f["video_start"] - 0.001 <= s["video_start"] < s["video_end"] <= f["video_end"] + 0.001):
            wrong.append(f"segment {s['id']} is not {config['segment_s']} s of its fight")
        elif s["hits"] != listed(units, s):
            wrong.append(f"segment {s['id']} does not list the hits found in it")
    drawn = {g: [k["unit"] for k in key if k["group"] == g] for g in ("inferred", "check", "control")}
    both = sum(drawn.values(), [])
    if len(drawn["inferred"]) != config["inferred"] or len(set(both)) != len(both) or len(both) != len(key) or \
            any(not drawable(by_id[i]) if i in by_id else True for i in drawn["inferred"]):
        wrong.append(f"{len(set(drawn['inferred']))} different inferred units in {len(drawn['inferred'])} cards, the plan draws "
                     f"{config['inferred']}")
    if sorted(drawn["check"]) != unsupported(units, evidence):
        wrong.append("the cards are not every verdict of the game the log does not support")
    if sorted(where(by_id[i]) for i in drawn["control"] if i in by_id and supported(by_id[i], evidence)) != sorted(
            where(f) for f in fight_list if any(where(u) == where(f) and u["response"] in GIVEN and supported(u, evidence) for u in units)):
        wrong.append("the cards are not one supported verdict of the game per fight")
    if sorted(k["sample"] for k in key) != sorted(s["id"] for s in samples) or len({s["id"] for s in samples}) != len(samples):
        wrong.append("the sample cards are not the key's")
    return wrong


def check_formal(out, manifest):
    """Before a formal run is sealed or scored: still the frozen code and plan, and still the plan's draw. Stops and leaves
    everything as it is; a rehearsal is not held to this."""
    if manifest["mode"] != "formal":
        return
    config = manifest["config"]
    wrong = plan_problems(config) + checkout_problems(config.get("commit"))
    if manifest["repository_commit"] != config.get("commit") or not manifest["repository_clean"]:
        wrong.append("the samples were not drawn by the frozen commit")
    wrong += [p for r in config["recordings"] for p in binding_problems(r)]
    if manifest["plan_commit"] != git("log", "-1", "--format=%H", "--", PLAN_FILE):
        wrong.append("the plan is not the one the samples were drawn under")
    wrong += drawn_problems(config, manifest["fights"], *(load(out, n) for n in ("units", "evidence", "segments", "key", "samples")))
    if wrong:
        raise SystemExit("和冻结的正式测量对不上，已停下，什么都没有改：\n  " + "\n  ".join(wrong))


def check_config(config):
    """Refuse a formal measurement that is not the plan's, before anything is analysed."""
    if config.get("mode") not in ("formal", "rehearsal"):
        raise SystemExit('config: "mode" must be "formal" or "rehearsal"')
    names = [r["name"] for r in config["recordings"]]
    if len(set(names)) != len(names):
        raise SystemExit("config: two recordings have the same name")
    if gone := [p for r in config["recordings"] for k in ("log", "video", "status", "binding") if (p := r.get(k)) and not Path(p).exists()]:
        raise SystemExit(f"config: not there: {', '.join(gone)}")
    if config["mode"] == "rehearsal":
        return
    wrong = plan_problems(config) + checkout_problems(config.get("commit"))
    wrong += [p for r in config["recordings"] for p in binding_problems(r)]
    same = Counter(sha256(r["log"]) for r in config["recordings"])
    if max(same.values()) > 1:
        wrong.append("two recordings have the same log")
    if wrong:
        raise SystemExit(NOT_THE_PLAN + "\n  ".join(wrong))


# --------------------------------------------------------------------------------------------------------- prepare


def listed(units, segment):
    """The hits found in a segment, as the page shows them: when and which, no answer."""
    found = sorted((u for u in units if where(u) == where(segment) and segment["video_start"] <= u["video_t0"] < segment["video_end"]),
                   key=lambda u: u["video_t0"])
    return [{"n": n, **shown(u)} for n, u in enumerate(found, 1)]


def shown(u):
    """What the page may say of a hit: which one it is and when its blade is out, or when it was fired and, by distance and
    speed, when it arrives (whether it met Wolf or not)."""
    return {"video_t0": round(u["video_t0"], 3), "video_t1": round(u["video_t1"], 3), "fired": u["fired"],
            "arrives": u["arrives"] and round(u["arrives"], 3), "move": u["move"], "hit": describe(u)}


def draw(config, units, fight_list, evidence):
    """The segments and the cards' key, by the seed: one segment per fight (a rehearsal may take fewer), the inferred units
    drawn from all of them, every verdict of the game the log does not support, and one it does per fight."""
    rng = random.Random(config["seed"])
    length, formal = config["segment_s"], config["mode"] == "formal"
    chosen = [f for f in fight_list if f["video_end"] - f["video_start"] > length]
    if formal and len(chosen) < len(fight_list):
        raise SystemExit(f"a fight is shorter than the {length} s segment: nothing was written")
    if config.get("segments", len(chosen)) < len(chosen):
        chosen = rng.sample(chosen, config["segments"])
    segments = []
    for f in chosen:
        start = rng.uniform(f["video_start"], f["video_end"] - length)
        s = {"id": len(segments) + 1, "recording": f["recording"], "boss": f["boss"], "fight": f["fight"],
             "boss_zh": BOSS_ZH[f["boss"]], "video_start": round(start, 3), "video_end": round(start + length, 3)}
        segments.append({**s, "hits": listed(units, s)})
    pool = [u for u in units if drawable(u)]
    if formal and len(pool) < config["inferred"]:
        raise SystemExit(f"only {len(pool)} inferred units, the plan draws {config['inferred']}: nothing was written")
    key = [{"unit": u["id"], "group": "inferred"} for u in rng.sample(pool, min(config["inferred"], len(pool)))]
    key += [{"unit": i, "group": "check"} for i in unsupported(units, evidence)]
    pools = [[u["id"] for u in units if where(u) == where(f) and u["response"] in GIVEN and supported(u, evidence)] for f in fight_list]
    key += [{"unit": rng.choice(pool), "group": "control"} for pool in pools if pool]
    rng.shuffle(key)
    for i, k in enumerate(key, 1):
        k["sample"] = f"S{i:03d}"
    return segments, key


def prepare(config_path, out):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    out = Path(out)
    if out.exists():
        raise SystemExit(f"{out} is there already; prepare only writes a new folder")
    check_config(config)
    units, fight_list, evidence, passed = build_units(config)
    if config["mode"] == "formal":
        frozen_at = int(git("show", "-s", "--format=%ct", config["commit"]))
        if wrong := fight_problems(fight_list, passed, frozen_at):
            raise SystemExit(NOT_THE_PLAN + "\n  ".join(wrong))
    segments, key = draw(config, units, fight_list, evidence)
    by_id = {u["id"]: u for u in units}
    samples = []
    for k in key:
        u = by_id[k["unit"]]
        samples.append({"id": k["sample"], "recording": u["recording"], "boss_zh": BOSS_ZH[u["boss"]], "fight": u["fight"],
                        **shown(u)})
    if config["mode"] == "formal" and (wrong := drawn_problems(config, fight_list, units, evidence, segments, key, samples)):
        raise SystemExit(NOT_THE_PLAN + "\n  ".join(wrong))
    tmp = Path(f"{out}.tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    files = {"units": units, "key": key, "evidence": evidence, "segments": segments, "samples": samples}
    for name, data in files.items():
        save(tmp / f"{name}.json", data)
    save(tmp / "manifest.json", {
        "mode": config["mode"], "prepared": datetime.now().isoformat(timespec="seconds"),
        "repository_commit": git("rev-parse", "HEAD"), "repository_clean": not git("status", "--porcelain"),
        "plan_commit": git("log", "-1", "--format=%H", "--", PLAN_FILE),
        "config": config, "fights": fight_list, "passed": passed, "units": len(units), "segments": len(segments),
        "samples": len(samples), "sha256": {f"{n}.json": sha256(tmp / f"{n}.json") for n in files},
        "inputs_sha256": input_hashes(config)})
    os.replace(tmp, out)
    print(f"{config['mode']}: {len(units)} units in {len(fight_list)} fights; {len(segments)} segments of "
          f"{config['segment_s']} s; {len(samples)} cards ({config['inferred']} inferred and {len(samples) - config['inferred']} "
          f"others), and at most {REVIEW} clips after the score; commit {git('rev-parse', 'HEAD')[:7]}")


# ------------------------------------------------------------------------------------------------- labels and the seal


def segment_problem(row, segments):
    """What is wrong with a row of segments_truth, or None."""
    seg = next((s for s in segments if str(s["id"]) == row["segment"]), None)
    if seg is None:
        return f"没有段 {row['segment']}"
    if row["answer"] not in SEGMENT_ANSWERS:
        return f"不认识的答案 {row['answer']}"
    if (row["answer"] == "missing") == bool(row["hit"]) or (row["hit"] and int(row["hit"]) not in {h["n"] for h in seg["hits"]}):
        return f"没有第 {row['hit'] or '？'} 下"
    if not seg["video_start"] <= float(row["video_t"]) <= seg["video_end"]:
        return "时刻不在这一段里"
    return None


def missing(out):
    """Everything that keeps the labels from being sealed, in the owner's words."""
    out = Path(out)
    segments, samples = load(out, "segments"), load(out, "samples")
    done = load(out, "segments_state")["done"] if (out / "segments_state.json").exists() else []
    problems = [f"段 {s['id']} 还没点“看完了”" for s in segments if s["id"] not in done]
    marks = read_csv(out / "segments_truth.csv")
    twice = Counter((r["segment"], r["row"]) for r in marks) + Counter((r["segment"], f"hit {r['hit']}") for r in marks if r["hit"])
    problems += [f"段 {s} 的 {x} 在表里有 {n} 行" for (s, x), n in twice.items() if n > 1]
    problems += [f"段 {r['segment']}：{p}" for r in marks if (p := segment_problem(r, segments))]
    rows = read_csv(out / "samples_truth.csv")
    labels = {r["sample"]: r for r in rows}
    ids = {s["id"] for s in samples}
    if len(labels) != len(rows) or set(labels) - ids:
        problems.append("样本表里有重复的或不认识的样本")
    if blank := sorted(i for i in ids if labels.get(i, {}).get("response") not in LABEL_RESPONSES):
        problems.append(f"还有 {len(blank)} 个样本没标：{'、'.join(blank[:8])}{'…' if len(blank) > 8 else ''}")
    return problems


def check_files(out, manifest):
    changed = [n for n, h in manifest["sha256"].items() if not (Path(out) / n).exists() or sha256(Path(out) / n) != h]
    if changed:
        raise SystemExit(f"changed since prepare: {', '.join(changed)}")


def seal(out):
    """Keep both tables as one batch in sealed/ (written beside it and renamed), once. Raises SystemExit when anything
    is missing, when they are sealed already, or when the prepared files changed."""
    out = Path(out)
    if (out / "sealed").exists():
        raise SystemExit("已经封存过了")
    manifest = load(out, "manifest")
    check_files(out, manifest)
    check_inputs(manifest)
    check_formal(out, manifest)
    if problems := missing(out):
        raise SystemExit("还不能封存：\n" + "\n".join(problems))
    tmp = out / "sealed.tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    for name, fields in TABLES.items():
        src = out / f"{name}.csv"
        if src.exists():
            shutil.copyfile(src, tmp / src.name)
        else:                                           # segments with nothing missing or too many
            (tmp / src.name).write_text(",".join(fields) + "\n", encoding="utf-8")
    for name in ("segments_state.json", "manifest.json", "timing.csv"):
        if (out / name).exists():
            shutil.copyfile(out / name, tmp / name)
    save(tmp / "seal.json", {"sealed": datetime.now().isoformat(timespec="seconds"),
                             "sha256": {p.name: sha256(p) for p in sorted(tmp.iterdir())}})
    os.replace(tmp, out / "sealed")


def check_seal(out):
    folder = Path(out) / "sealed"
    if not folder.exists():
        raise SystemExit("还没封存，不能计分（先 seal，或在标注页点“封存”）")
    info = json.loads((folder / "seal.json").read_text(encoding="utf-8"))
    if changed := [n for n, h in info["sha256"].items() if not (folder / n).exists() or sha256(folder / n) != h]:
        raise SystemExit(f"封存的文件被改过：{', '.join(changed)}")
    if sha256(folder / "manifest.json") != sha256(Path(out) / "manifest.json"):
        raise SystemExit("manifest.json 和封存时的不一样")
    return info


# ---------------------------------------------------------------------------------------------------------- scoring


def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (c - r) / d), min(1.0, (c + r) / d))


def mmss(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def to_explain(found):
    """The open items the verdict needs explained from the log: A's of priority 1-4 other than MUST_BE_NONE, and the hits
    the owner marked missing or not there in B."""
    import m8_settlement as st
    return [x for x in found if x["code"] in TO_EXPLAIN_OWN or
            (x["code"] in st.KINDS and x["priority"] <= 4 and x["code"] not in MUST_BE_NONE)]


def read_explained(out, found):
    """explained.csv, Claude's answers from the log: {item: row}. An item that is not open or an answer that is not one of
    EXPLAINED_ANSWERS stops the score."""
    rows, known = read_csv(Path(out) / "explained.csv"), {x["item"] for x in found}
    if bad := [r.get("item") for r in rows if r.get("item") not in known or r.get("answer") not in EXPLAINED_ANSWERS]:
        raise SystemExit(f"explained.csv: not an open item, or not right / wrong: {', '.join(map(str, bad))}")
    if len({r["item"] for r in rows}) != len(rows):
        raise SystemExit("explained.csv: an item is there twice")
    return {r["item"]: r for r in rows}


def mixed(u):
    """A unit of several hits the recognition named differently, none of them unclear (a shockwave "none" and the blade that
    met him "dodge", say): the card's one answer cannot be each hit's, so it is counted apart, is no failure of the
    recognition and is never an inferred card (owner, 2026-12-17)."""
    rs = u.get("hit_responses", [u["response"]])
    return "unclear" not in rs and len(set(rs)) > 1


def drawable(u):
    """Whether a unit can be one of the inferred cards: an inferred answer other than unclear, and not mixed()."""
    return u["response"] in CARDED and not mixed(u)


def hit_counts(manifest, units, found):
    """What A counts from the hits themselves, not from the open items: {"hits": the fights' hits, "held": the hits the
    units hold, "unclear": the video times of the hits whose own response is unclear, "listed": the unclear items of the
    open list, "mixed": the units mixed() names, "problems": what does not add up}."""
    fs = manifest["fights"]
    out = {"hits": sum(f.get("hits", 0) for f in fs), "held": sum(len(u["numbers"]) for u in units),
           "unclear": sorted(t for f in fs for t in f.get("unclear_hits", [])),
           "listed": sum(x["code"] == "unclear" for x in found), "mixed": [u["id"] for u in units if mixed(u)]}
    held_unclear = sum(r == "unclear" for u in units for r in u.get("hit_responses", []))
    out["problems"] = [f"各场一共 {out['hits']} 下，测量单位里有 {out['held']} 下"] if out["hits"] != out["held"] else []
    if not len(out["unclear"]) == held_unclear == out["listed"]:
        out["problems"].append(f"认不出来的一下：各场 {len(out['unclear'])}，测量单位里 {held_unclear}，待查清单 {out['listed']}")
    return out


def verdict(mode, auto, explain, explained, counts=None):
    """The second round's (owner, 2026-12-16): failed when A finds any of MUST_BE_NONE (a hit whose own response is unclear
    counted from the hits, whatever the list says), or an item to explain turns out to be the program's error; no verdict
    when the hits and the list do not add up (counts["problems"]); passed when every item to explain is the program's
    right answer; until then it waits."""
    if mode != "formal":
        return "演练，不下结论"
    if counts and counts["unclear"]:
        return "未达标"
    if counts and counts["problems"]:
        return "逐击数据和待查清单对不上，不下结论"
    if auto or any(explained.get(x["item"], {}).get("answer") == "wrong" for x in explain):
        return "未达标"
    pending = sum(explained.get(x["item"], {}).get("answer") != "right" for x in explain)
    return f"待逐个解释（还有 {pending} 处）" if pending else "达标"


def score_auto(found, explain, explained, counts, units, key, labels, lines):
    """A: what the automatic check of every hit of the fights found; then what is counted apart and is no failure."""
    import m8_settlement as st
    count = Counter(x["code"] for x in found)
    mine = [x for x in explain if x["code"] not in TO_EXPLAIN_OWN]
    done = Counter(explained.get(x["item"], {}).get("answer") for x in mine)
    said = {"unknown": "没见过的狼动画（动作表没收录）", "conflict": "痕迹和识别矛盾", "again": "重算的动作和识别不同"}
    lines += ["### A. 自动核对：每场每一下都查，不抽样", "", "| 要求 | 结果 |", "|---|---|"]
    lines += [f"| {said[c]}：必须是 0 | {count[c]}{'' if not count[c] else '，不通过'} |" for c in ("unknown", "conflict", "again")]
    n = len(counts["unclear"])
    lines += [f"| 逐击认不出来（同一下有两种判定，这一下的应对是“看不出来”）：必须是 0 | 按逐击数据 {n} 下，待查清单 {counts['listed']} 处"
              f"{'，不通过' if n else ''} |",
              f"| 逐击数量核对 | 各场一共 {counts['hits']} 下，测量单位里 {counts['held']} 下"
              f"{'' if not counts['problems'] else '；' + '；'.join(counts['problems']) + '，不下结论'} |",
              f"| 其余 1–4 级待查项：逐个对日志查明 | {len(mine)} 处：程序对 {done['right']}，程序错 {done['wrong']}，"
              f"还没查 {len(mine) - done['right'] - done['wrong']} |", ""]
    by_id = {u["id"]: u for u in units}
    unsure = sum(labels.get(k["sample"], {}).get("response") == "unsure" for k in key)
    shown = sum(by_id[k["unit"]]["id"] in counts["mixed"] for k in key)
    lines += ["单独统计，不算逐击识别失败：", "",
              f"- 合成一个测量单位的几下，程序各自认出了不同的应对：{len(counts['mixed'])} 个单位。一张卡只能答一个应对，"
              f"它们不抽成推断卡，不占 C 的 {PLAN['inferred']} 张" + (f"（却有 {shown} 张抽到了，抽样不对）" if shown else "") + "。",
              f"- 你标“看不清”的卡片：{unsure} 张。", ""]


def score_given(units, key, evidence, labels, lines):
    """The units with the game's verdict: how much the log has for each besides Wolf's animation, and what the owner said of
    the few that were cards. No accuracy, no pass mark."""
    rows, cards, by_id = {c: Counter() for c in GIVEN}, Counter(), {u["id"]: u for u in units}
    for u in units:
        if u["response"] in GIVEN:
            rows[u["response"]][grade_of(u, evidence)] += 1
    for k in key:
        if k["group"] != "inferred":
            label, u = labels.get(k["sample"], {}).get("response"), by_id[k["unit"]]
            cards["unsure" if label == "unsure" else "same" if label == u["response"] else "other"] += 1
    total = sum((sum(r.values()) for r in rows.values()))
    lines += ["#### 游戏有判定的应对：日志里的旁证", "",
              "不算准确率：旁证和识别来自同一份日志，一致只说明日志自己说得通，不等于有人看过。矛盾的算在上表里，没有痕迹的都列在第 4 节。", "",
              "| 程序说是 | 一共 | " + " | ".join(GRADES.values()) + " |", "|---|---|---|---|---|---|"]
    lines += [f"| {ZH[c]} | {sum(rows[c].values())} | " + " | ".join(str(rows[c][g]) for g in GRADES) + " |" for c in GIVEN]
    seen = sum(cards.values())
    lines += ["", "强证据：两种以上独立的记录都只支持这个应对。弱证据：只有一种记录，或者分不清是它还是另一种。", "",
              f"人工看了 {seen} 个：一致 {cards['same']}，不一致 {cards['other']}，看不清 {cards['unsure']}。其余 {total - seen} 个没有人看过。"]


def score_states(manifest, lines):
    """Each fight's state as the game state read it (fight_state()), and its posture scale."""
    import m8_settlement as st
    yes = {True: "是", False: "否"}

    def listed(values, say=str):
        return "、".join(say(x) for x in values) or "—"
    lines += ["### 各场的存档状态（游戏内读取）", "",
              "| 场次 | 存档 | 核验 | 交符 | 钟鬼 | Boss 难度效果 | 流水效果 | 周目 | 首个可信读数（狼 / Boss，开场后秒） | 最长无读数（狼 / Boss，秒） | 本场架势刻度 |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for f in manifest["fights"]:
        s = f.get("state") or {}
        checked = "已核验" if s.get("verdict") == "verified" else "待核：" + "；".join(s.get("why") or ["没有读状态"])
        scale = f"{f['posture_scale']:.3f}" if f.get("posture_scale") else f"不足 {st.CALIBRATE} 次合格弹开，本场不校准"
        lines.append(f"| {f['recording']} {BOSS_ZH[f['boss']]}第 {f['fight']} 场 | {f.get('save')} | {checked} | "
                     f"{listed(s.get('charmless', []), yes.get)} | {listed(s.get('bell', []), yes.get)} | "
                     f"{listed(s.get('difficulty', []), lambda d: '+'.join(map(str, d)))} | "
                     f"{listed(s.get('flowing_water', []), yes.get)} | {listed(s.get('ng', []))} | "
                     f"{s.get('wolf_first_s', '—')} / {s.get('boss_first_s', '—')} | {s.get('wolf_gap_s', '—')} / {s.get('boss_gap_s', '—')} | {scale} |")
    lines.append("")


def score_candidates(units, evidence, lines):
    """Every deflect pressed in the frame of its hit (plan item 30): how the analysis settled it, what independent evidence
    the log has (Wolf's own posture does not count: it decided it), and whether it is a check card. None is left out,
    whatever its answer."""
    basis = {"posture": "狼的架势（本场刻度）", "hp": "掉血", "unsettled": "没有依据，保留弹开动画", "other": "别的规则先定了"}
    rows = []
    for u in units:
        for rec in evidence["units"].get(str(u["id"]), []):
            if rec.get("repress"):
                r = rec["repress"]
                rows.append((u, rec, r))
    n = Counter("已核验" if rec["grade"] in ("strong", "weak") else "矛盾" if rec["grade"] == "conflict" else "未核验"
                for _, rec, _ in rows)
    lines += ["", "#### 同帧补按候选（全部列出，不论有没有改判）", "",
              f"一共 {len(rows)} 个：有独立旁证 {n['已核验']}，矛盾 {n['矛盾']}，没有独立旁证 {n['未核验']}（进必查卡）。"
              "狼的架势和掉血已经用来结算这一下，不再算旁证；箭没有 Boss 那边的痕迹，通常只能是未核验。", "",
              "| 时刻（录像） | 场次 | 招式 | 程序答案 | 结算依据 | 独立旁证 | 狼的架势（已用） | 按键到接触 | 前后最长帧间隔 |",
              "|---|---|---|---|---|---|---|---|---|"]
    for u, rec, r in rows:
        used = rec.get("used", {})
        raw = used.get("wolf_posture_raw", {})
        lines.append(f"| {mmss(u['video_t0'])} | {u['recording']} {BOSS_ZH[u['boss']]}第 {u['fight']} 场 | {describe(u)} | "
                     f"{ZH.get(u['response'], u['response'])} | {basis.get(r['basis'], r['basis'])} | "
                     f"{'；'.join(f'{k} {v}' for k, v in rec['says'].items()) or '没有'}（{GRADES[rec['grade']]}） | "
                     f"扣 {raw.get('lost')}，剩 {raw.get('left')} | {r.get('press_s')} 秒 | {r.get('frame_gap_s')} 秒 |")


def agrees(label, unit):
    """Whether the owner's answer is the program's. "None" because the last action was too long ago agrees with naming that
    action: how long ago it was is the log's to tell, not the eye's."""
    return label == unit["response"] or (unit["expired"] is not None and label == unit["expired"])


def score_inferred(manifest, units, key, labels, lines, reviewed):
    """The inferred units the owner labelled. reviewed: the units of which the owner said afterwards that the program was
    right: told beside, never in the verdict."""
    by_id = {u["id"]: u for u in units}
    every = [(labels.get(k["sample"], {}).get("response"), by_id[k["unit"]]) for k in key if k["group"] == "inferred"]
    apart = [(r, u) for r, u in every if not drawable(u)]      # never drawn (drawable()); counted apart if they were
    cards = [(r, u) for r, u in every if drawable(u)]
    judged = [(r, u) for r, u in cards if r not in (None, "unsure")]
    right = sum(agrees(r, u) for r, u in judged)
    late = sum(agrees(r, u) and r != u["response"] for r, u in judged)
    lo, hi = wilson(right, len(judged))
    pool, fights_n = sum(drawable(u) for u in units), len(manifest["fights"])
    unsure = sum(r == "unsure" for r, _ in cards)
    lines += ["", "### C. 盲标：程序推断的应对（诊断，不作门槛）", "",
              f"- {fights_n} 场里可抽的推断单位一共 {pool} 个（不含记成看不出来的、几下应对不同的），随机抽了 {len(every)} 个：一致 {right}，不同 {len(judged) - right}，看不清 {unsure}"
              + (f"；另有 {len(apart)} 张的单位程序记成“看不出来”（逐击认不出来的算在 A；几下应对不同的单独统计，其中你标的是某一下的应对 "
                 f"{sum(r in u.get('hit_responses', []) for r, u in apart)} 张），不算一致也不算不同" if apart else "") + "。",
              f"- 一致率 {right}/{len(judged)} = {right / max(1, len(judged)):.4f}，Wilson 95% 区间 {lo:.3f}–{hi:.3f}，"
              "只描述这几场，不能推到别的玩家或 Boss。每处不同都对日志查原因（第 4 节“你和程序不同”）。",
              f"- 一致里有 {late} 个，你标的是那个动作，程序因为隔得太久记成“没观察到应对”：隔了多久由日志算，算一致。"]
    wrong_then = sum(u["id"] in reviewed for r, u in judged if not agrees(r, u))
    if wrong_then:
        lines.append(f"- 复核后你说 {wrong_then} 个是当时标错了，那样是 {right + wrong_then}/{len(judged)}。上面的数不变。")
    lines += ["", "| 程序说是 | 一共 | 抽到 | 一致 | 你标成别的 | 看不清 |", "|---|---|---|---|---|---|"]
    for c in INFERRED:                                  # every class, the ones with no card too
        mine = [(r, u) for r, u in cards if u["response"] == c]
        other = Counter(r for r, u in mine if r not in (None, "unsure") and not agrees(r, u))
        lines.append(f"| {ZH[c]} | {sum(u['response'] == c for u in units)} | {len(mine)} | "
                     f"{sum(r is not None and agrees(r, u) for r, u in mine)} | "
                     f"{'、'.join(f'{ZH[r]} {n}' for r, n in other.most_common()) or 0} | {sum(r == 'unsure' for r, _ in mine)} |")
    for f in manifest["fights"]:
        here = [(r, u) for r, u in judged if where(u) == where(f)]
        lines.append(("\n" if f is manifest["fights"][0] else "") +
                     f"- {f['recording']} {BOSS_ZH[f['boss']]}第 {f['fight']} 场：{sum(agrees(r, u) for r, u in here)}/{len(here)}")


def score_segments(segments, rows, explain, explained, lines):
    """B: missing hits and hits that are not there, in the segments. One the owner was not sure of is not counted as there.
    Each hit marked missing or not there is explained from the log."""
    lines += ["", "### B. 录像段：有没有漏掉或多出来", "", "| 段 | 程序找到 | 你确认有 | 你说没有 | 看不清 | 你说漏了 | 边界不计 |", "|---|---|---|---|---|---|---|"]
    total = Counter()
    for s in segments:
        mine = [r for r in rows if r["segment"] == str(s["id"])]
        edge = [r for r in mine if r["answer"] == "missing" and
                min(float(r["video_t"]) - s["video_start"], s["video_end"] - float(r["video_t"])) < EDGE_S]
        c = Counter(r["answer"] for r in mine)
        c["missing"] -= len(edge)
        c["there"] = len(s["hits"]) - c["extra"] - c["unsure"]
        total.update(c)
        lines.append(f"| {s['id']} | {len(s['hits'])} | {c['there']} | {c['extra']} | {c['unsure']} | {c['missing']} | {len(edge)} |")
    real = total["there"] + total["missing"]
    if real:
        lo, hi = wilson(total["missing"], real)
        lines += ["", f"- 漏掉 {total['missing']}/{real}（确认有的加上漏掉的，看不清的 {total['unsure']} 下不算在内），Wilson 95% 区间 {lo:.1%}–{hi:.1%}。"]
    else:
        lines += ["", "- 没有一下能确认，证据不足。"]
    marks = [x for x in explain if x["code"] in TO_EXPLAIN_OWN]
    done = Counter(explained.get(x["item"], {}).get("answer") for x in marks)
    lines.append(f"- 你标的漏了或没有的 {len(marks)} 处，逐个对日志查明：程序对 {done['right']}，程序错 {done['wrong']}，"
                 f"还没查 {len(marks) - done['right'] - done['wrong']}。")
    lines.append("- 段短，金框又有提示作用：这里没发现问题，也不能说明整场没有漏；整场的由 A 查。")


def items(units, key, segments, evidence, seg_rows, labels):
    """Everything left open, the gravest first: [{"item" (a name that does not change), "code", "priority", "name",
    "question", "effect", where and when, "hit", "yours", "note" (the owner's, on the card or mark), "program", "facts"}]."""
    import m8_settlement as st
    kinds, by_id, out = {**st.KINDS, **OWN_KINDS}, {u["id"]: u for u in units}, []

    def add(item, code, at, t, about, what="", yours="", note=""):
        p, name, question, effect = kinds[code]
        first = about[0] if about else None
        out.append({
            "item": item, "code": code, "priority": p, "name": name, "question": question, "effect": effect,
            "recording": at["recording"], "boss": at["boss"], "boss_zh": BOSS_ZH[at["boss"]], "fight": at["fight"],
            "video_t": round(t, 3), "units": [u["id"] for u in about], "occurrence": first["occurrence"] if first else None,
            "hit": "；".join(f"{u['move']} {describe(u)}" for u in about) or "—", "what": what, "yours": yours,
            "note": note.strip(),
            "program": "；".join(f"{ZH[u['response']]}（{'、'.join(ZH[x] for x in u['outcomes'])}）" for u in about) or "没有这一下",
            "facts": first["facts"] if first else ""})
    for n, a in enumerate(evidence["open"], 1):
        add(f"A{n}", a["code"], a, a["video_t"], [by_id[i] for i in a["units"]], a["what"])
    for k in key:
        label, u = labels.get(k["sample"], {}).get("response"), by_id[k["unit"]]
        if label not in (None, "unsure") and not agrees(label, u) and u["response"] != "unclear":
            sure = u["response"] in GIVEN and grade_of(u, evidence) == "strong"
            add(k["sample"], "against" if sure else "blind", u, u["video_t0"], [u], yours=ZH[label],
                note=labels[k["sample"]].get("note", ""))
    for r in seg_rows:
        if r["answer"] in ("missing", "extra"):
            s = next(s for s in segments if str(s["id"]) == r["segment"])
            h = next((h for h in s["hits"] if str(h["n"]) == r["hit"]), None)
            about = [u for u in units if h and where(u) == where(s) and round(u["video_t0"], 3) == h["video_t0"]][:1]
            t = float(r["video_t"])
            by = min(s["hits"], key=lambda h: abs(h["video_t0"] - t), default=None) if not h else None
            add(f"P{r['segment']}-{r['row']}", r["answer"], s, t, about, yours=SEGMENT_ANSWERS[r["answer"]],
                what=f"程序离这里最近的是第 {by['n']} 下，{by['video_t0'] - t:+.2f} 秒" if by else "", note=r.get("note", ""))
    return sorted(out, key=lambda x: (x["priority"], list(kinds).index(x["code"]), x["recording"], x["video_t"]))


def clips(found):
    """The open items worth a person's look, in clips: those of one play, or close together, share one replay. At most
    REVIEW clips, the gravest first; an item without a question is the log's to answer, not a person's."""
    out = []
    for x in found:
        if not x["question"] or x["priority"] > 4:
            continue
        near = next((c for c in out if where(c) == where(x) and (
            abs(c["items"][0]["video_t"] - x["video_t"]) <= ONE_CLIP_S or
            (x["occurrence"] is not None and any(y["occurrence"] == x["occurrence"] for y in c["items"])))), None)
        if near:
            near["items"].append(x)
        elif len(out) < REVIEW:
            out.append({"id": f"R{len(out) + 1}", "recording": x["recording"], "boss": x["boss"], "fight": x["fight"], "items": [x]})
    for c in out:
        ts = [x["video_t"] for x in c["items"]]
        c.update(video_start=min(ts) - 2, video_end=max(ts) + 1.2)
    return out


def score_open(found, shown_clips, answers, explained, lines):
    """Everything left open, by kind: how much of it was looked at, and what the rest could change; the ones the verdict
    needs explained, and what the log said of each."""
    import m8_settlement as st
    kinds = {**st.KINDS, **OWN_KINDS}
    asked = {x["item"] for c in shown_clips for x in c["items"]}
    lines += ["", "### 4. 还没有定论的地方", "", "全部由程序扫出来，加上你和程序不同的。没看过、没查过的就是没核实，不算对。"
              "“日志里查明”是 Claude 对日志查的（explained.csv），“复核”是你看片段说的。", "",
              "| 优先级 | 是什么 | 一共 | 程序对 | 程序不对 | 看不出来 | 没看过 | 会影响什么 |", "|---|---|---|---|---|---|---|---|"]
    open_high = Counter()
    for code in sorted({x["code"] for x in found}, key=lambda c: (kinds[c][0], list(kinds).index(c))):
        mine = [x for x in found if x["code"] == code]
        c = Counter(answers.get(x["item"], {}).get("answer") for x in mine)
        p, name, _, effect = kinds[code]
        lines.append(f"| {p} | {name} | {len(mine)} | {c['right']} | {c['wrong']} | {c['unsure']} | {c[None]} | {effect} |")
        if p <= 3 and c[None] + c["unsure"]:
            open_high[name] += c[None] + c["unsure"]
    if not found:
        lines.append("| — | 没有 | 0 | 0 | 0 | 0 | 0 | — |")
    lines += ["", f"给你看的 {len(shown_clips)} 段里有 {len(asked)} 处，其余 {len(found) - len(asked)} 处只记录。"]
    open_high = Counter({k: n for k, n in open_high.items()})
    for x in found:                                 # what the log settled is not open
        if x["priority"] <= 3 and explained.get(x["item"]) and answers.get(x["item"], {}).get("answer") in (None, "unsure"):
            open_high[x["name"]] -= 1
    open_high = +open_high
    if open_high:
        lines.append(f"**优先级 1–3 还有 {sum(open_high.values())} 处没有核实**（{'、'.join(f'{k} {n}' for k, n in open_high.items())}）："
                     "相关的那几下，M8 的应对和 M7 的建议都只能记成未知。")
    else:
        lines.append("优先级 1–3 的都核实过了，或者没有。")
    if found:
        lines += ["", "| 编号 | 优先级 | 是什么 | 录像 | 这一下 | 程序的 | 你说的 | 你的备注 | 日志里（秒，相对这一下） | 日志里查明 | 复核 |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
        lines += [f"| {x['item']} | {x['priority']} | {x['name']}{'：' + x['what'] if x['what'] else ''} | {x['recording']} {mmss(x['video_t'])} | "
                  f"{x['hit']} | {x['program']} | {x['yours'] or '—'} | {cell(x['note']) or '—'} | {x['facts'] or '—'} | "
                  f"{explained_cell(explained.get(x['item']))} | "
                  f"{REVIEW_ANSWERS.get(answers.get(x['item'], {}).get('answer'), '没看过')} |" for x in found]


def explained_cell(row):
    return f"{EXPLAINED_ANSWERS[row['answer']]}：{cell(row.get('why'))}" if row else "—"


def cell(text):
    """Text for one cell of a markdown table: one line, its bars kept."""
    return " ".join(str(text or "").split()).replace("|", "\\|")


def score_notes(units, key, labels, seg_rows, answers, lines):
    """Every note the owner wrote: on a card (whether the program agreed or not), a segment mark or a review. Claude answers
    each one before any conclusion (owner, 2026-12-16: S046's note asked for Wolf's animation IDs, and was missed)."""
    by_id, rows = {u["id"]: u for u in units}, []
    for k in key:
        lab = labels.get(k["sample"], {})
        if lab.get("note", "").strip():
            u, said = by_id[k["unit"]], lab.get("response")
            how = "看不清" if said in (None, "", "unsure") else "一致" if agrees(said, u) else "不同"
            rows.append((k["sample"], f"{u['move']} {describe(u)}", f"你标{ZH.get(said, '空')}，程序{ZH[u['response']]}（{how}）", lab["note"]))
    for r in seg_rows:
        if r.get("note", "").strip():
            rows.append((f"P{r['segment']}-{r['row']}", f"段 {r['segment']}，{mmss(float(r['video_t']))}",
                         SEGMENT_ANSWERS.get(r["answer"], r["answer"]), r["note"]))
    for item, a in sorted(answers.items()):
        if a.get("note", "").strip():
            rows.append((item, "复核", REVIEW_ANSWERS.get(a["answer"], a["answer"]), a["note"]))
    lines += ["", "### 5. 你写的备注", ""]
    if not rows:
        lines.append("- 没有。")
        return
    lines += [f"{len(rows)} 条。Claude 计分后先逐条回应，再下结论。", "", "| 编号 | 这一下 | 当时 | 备注 |", "|---|---|---|---|"]
    lines += [f"| {i} | {h} | {s} | {cell(n)} |" for i, h, s, n in rows]


def score_time(rows, lines):
    """How long the owner took, by the page's own clock, for planning the formal run."""
    if not rows:
        return
    took = {"segment": Counter(), "card": Counter()}        # one looked at twice took both times
    for r in rows:
        took[r["stage"]][r["id"]] += float(r["seconds"])
    lines += ["", "### 6. 用时", ""]
    if took["segment"]:
        lines.append(f"- 录像段 {len(took['segment'])} 段，共 {sum(took['segment'].values()):.0f} 秒。")
    if took["card"]:
        each, cards = sorted(took["card"].values()), [r for r in rows if r["stage"] == "card"]
        lines.append(f"- 样本 {len(each)} 张，共 {sum(each):.0f} 秒，中位数 {each[len(each) // 2]:.0f} 秒；"
                     f"最慢的是 {'、'.join(f'{i}（{t:.0f} 秒）' for i, t in took['card'].most_common(2))}。")
        lines.append(f"- 慢放 {sum(int(r['slow']) for r in cards)} 次，重播 {sum(max(0, int(r['plays']) - 1) for r in cards)} 次，"
                     f"看不清 {len({r['id'] for r in cards if r['unsure'] == '1'})} 张。")


def score(out):
    out = Path(out)
    manifest = load(out, "manifest")
    check_files(out, manifest)
    check_inputs(manifest)
    info = check_seal(out)
    check_formal(out, manifest)
    units, key, segments, evidence = (load(out, n) for n in ("units", "key", "segments", "evidence"))
    here, dirty = git("rev-parse", "HEAD"), git("status", "--porcelain")
    lines = ["# M8 测量结果" + ("" if manifest["mode"] == "formal" else "（演练，成绩不算数）"), "",
             f"代码 `{manifest['repository_commit'][:10]}`，测量规则 `{manifest['plan_commit'][:10]}`，种子 {manifest['config']['seed']}；"
             f"{len(manifest['fights'])} 场，{manifest['units']} 个测量单位，{manifest['segments']} 段 × {manifest['config']['segment_s']} 秒，"
             f"{manifest['samples']} 个样本；{info['sealed']} 封存。", ""]
    if here != manifest["repository_commit"] or dirty or not manifest["repository_clean"]:
        lines += [f"**注意：计分时的代码是 `{here[:10]}`{'（有未提交的改动）' if dirty else ''}，抽样时是 "
                  f"`{manifest['repository_commit'][:10]}`{'' if manifest['repository_clean'] else '（有未提交的改动）'}。**", ""]
    seg_rows, sample_rows = (read_csv(out / "sealed" / f"{n}.csv") for n in TABLES)
    labels = {r["sample"]: r for r in sample_rows}
    found = items(units, key, segments, evidence, seg_rows, labels)
    chosen = clips(found)
    answers = {r["item"]: r for r in read_csv(out / "review_truth.csv")}
    explained, explain = read_explained(out, found), to_explain(found)
    auto = [x for x in found if x["code"] in MUST_BE_NONE]
    counts = hit_counts(manifest, units, found)
    reviewed = {x["units"][0] for x in found if x["code"] in ("blind", "against") and answers.get(x["item"], {}).get("answer") == "right"}
    lines += [f"**结论：{verdict(manifest['mode'], auto, explain, explained, counts)}**", "",
              "达标的条件（你定，2026-12-16、12-17）：A 自动核对里“必须是 0”的四项都是 0（逐击认不出来按逐击数据数，并和待查清单、"
              "各场的一下数对得上），A 其余 1–4 级待查项和 B 里你标的每一处，对日志查明都是程序对；有一处是程序错就未达标。C 只作诊断。", ""]
    score_states(manifest, lines)
    score_auto(found, explain, explained, counts, units, key, labels, lines)
    score_given(units, key, evidence, labels, lines)
    score_candidates(units, evidence, lines)
    score_segments(segments, seg_rows, explain, explained, lines)
    score_inferred(manifest, units, key, labels, lines, reviewed)
    score_open(found, chosen, answers, explained, lines)
    score_notes(units, key, labels, seg_rows, answers, lines)
    score_time(read_csv(out / "sealed" / "timing.csv"), lines)
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    save(out / "review.json", chosen)
    print(f"wrote {out / 'report.md'}; {len(found)} open, {len(chosen)} clips to look at")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    command, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if (command, len(args)) not in (("prepare", 2), ("seal", 1), ("score", 1)):
        raise SystemExit(__doc__)
    {"prepare": prepare, "seal": seal, "score": score}[command](*args)
