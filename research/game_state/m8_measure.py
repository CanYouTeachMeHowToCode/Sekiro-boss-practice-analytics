"""The M8 measurement (research/failure_attribution/plan_m8.md, step 3 "测量规则"): prepare the blind samples, seal the
owner's labels, score them against the frozen analysis.

Usage: python -I m8_measure.py prepare <config.json> <out dir>
       python -I m8_measure.py seal <out dir>                   (the labelling page's button does the same)
       python -I m8_measure.py score <out dir>

config.json:
    {"mode": "formal", "commit": "<the frozen commit>", "seed": 20261213, "segment_s": 20, "random": 100,
     "hard_total": 50,
     "recordings": [{"name": "...", "log": "<fights_*.csv>", "video": "<mp4>", "offset": <t_unix - video time, from
                     measure_prep.py offset>, "fights": {"genichiro-ashina": [1, 2]},
                     "skipped": {"genichiro-ashina": {"3": "why"}}}]}
    fights: the boss's fights in the log that are measured, by their number in it (measure_prep.py checks).
    skipped: earlier fights that are left out, each with its reason (a broken recording or log, shorter than a segment);
    a formal run refuses to pass over one without it.
    mode "formal" is held to the plan (PLAN, PLAN_FIGHTS: the first ones after the freeze, each once) and to a clean checkout
    of `commit`, when it is prepared, sealed and scored; "rehearsal" may be smaller (a "segments" count too), says so in the
    report and never gives a verdict.

prepare writes a new <out dir> (never into an existing one):
    manifest.json   the versions, the mode, the config, the numbers drawn and the SHA-256 of the files below and the logs
    units.json      every measurement unit with the program's answer (never served to the labelling page)
    key.json        which unit and which group (random / hard) each sample is (never served)
    settlement.json how the game settled the units, and traces with no hit behind them (m8_settlement.py; never served)
    segments.json   the continuous segments: recording, fight, video start and end (served)
    samples.json    the sample cards, random and hard mixed and shuffled, without the group or any answer (served once
                    every segment is marked done)
m8_label.py serves the page; the owner's labels go to segments_truth.csv and samples_truth.csv in <out dir>.

seal checks that every segment is done and every mark and sample filled in ("can't tell" is an answer, blank is not), then
keeps both tables and the hashes as one batch in <out dir>/sealed/, once. Nothing is scored, and nothing of the program's is
shown, before that. score reads the sealed labels, writes report.md and the differences for the owner to recheck
(recheck.json, shown by the page); the labels changed in the recheck are scored apart and never change the verdict.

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

# what the plan fixes for the formal measurement (owner, 2026-12-13)
PLAN = {"seed": 20261213, "segment_s": 20, "random": 100, "hard_total": 50}
PLAN_FIGHTS = {"genichiro-ashina": 2, "isshin-sword-saint": 1}
PLAN_FILE = "research/failure_attribution/plan_m8.md"
NOT_THE_PLAN = "not the formal measurement of the plan, nothing was written:\n  "
UNIT_S = 0.1                    # hits of one occurrence and animation opening this close are one unit
MELEE_SLACK = 0.25              # a mark matches a melee unit from this long before its window to this long after it
SHOT_BEFORE, SHOT_AFTER = 0.1, fa.BULLET_FLIGHT     # ... a projectile unit from before its shot to after it
EDGE_S = 0.25                   # unmatched marks and units this close to a segment's edge are left out
JUDGEABLE_MIN = 90              # fewer judgeable ones of the random 100 and the result is "evidence insufficient"
BAR = 0.90
PAUSE_S = 120                   # a longer gap between two saves is a break, not labelling time
REAL = ("damage", "posture_break", "death", "both_recoil")
RESPONSES = ["deflect", "guard", "mikiri", "lightning", "dodge", "jump", "prosthetic", "attack", "guard_up", "none",
             "unclear"]
HARD = [r for r in RESPONSES if r not in ("deflect", "guard", "mikiri", "lightning")]   # no verdict of the game behind it
ZH = {"deflect": "弹开", "guard": "格挡", "mikiri": "识破", "lightning": "雷反", "dodge": "垫步", "jump": "跳",
      "prosthetic": "义手忍具", "attack": "进攻", "guard_up": "举刀", "none": "没观察到应对", "unclear": "看不出来",
      "unsure": "看不清", "damage": "掉血", "posture_break": "被打崩", "death": "死亡", "both_recoil": "双方震开",
      "contact": "碰到没掉血", "no_contact": "没接触"}
BOSS_ZH = {"genichiro-ashina": "天守阁弦一郎", "isshin-sword-saint": "一心", "genichiro-way-of-tomoe": "巴流弦一郎",
           "owl-father": "义父"}
SETTLED_ZH = {"deflect": "按弹开", "guard": "按格挡", "none": "没有痕迹", "conflict": "痕迹互相矛盾"}
# the labels
TYPES = ("melee", "shot", "both", "unsure")
LABEL_RESPONSES = (*(r for r in RESPONSES if r != "unclear"), "unsure")
LABEL_OUTCOMES = (*REAL, "contact", "no_contact", "unsure")
ALONE = ("contact", "no_contact", "unsure")         # an outcome that excludes the others
SEG_FIELDS = ["segment", "mark", "video_t", "type", "response", "outcomes", "uncertain", "note", "updated"]
SAMPLE_FIELDS = ["sample", "response", "outcomes", "note", "updated"]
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


# -------------------------------------------------------------------------------------------------------- prepare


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
    """(units, fights, settlement, the fights of the same bosses that were not chosen) of the config's recordings."""
    import m8_settlement as st
    units, fight_list, settled, back, passed = [], [], {}, [], []
    for rec in config["recordings"]:
        shift = shift_of(rec)
        all_bosses = {slug: [] for slug in PLAN_FIGHTS} if config["mode"] == "formal" else {}      # to see a fight left out
        for slug, wanted in {**all_bosses, **rec["fights"]}.items():
            boss = bosses.get(slug)
            zh = {m["slug"]: m["zh"] for m in fa.tables(boss).moves}
            result, log, scale = st.settle(rec["log"], boss)
            if bad := [n for n in wanted if not 1 <= n <= len(result)]:
                raise SystemExit(f"{rec['name']}: {slug} has {len(result)} fights, no number {bad}")
            for n, (f, _) in enumerate(result, 1):
                if n not in wanted:
                    start = f.start_s + shift + rec["offset"]
                    passed.append({"recording": rec["name"], "boss": slug, "fight": n, "unix_start": start,
                                   "unix_end": start + f.duration_s, "reason": rec.get("skipped", {}).get(slug, {}).get(str(n))})
            for fi in wanted:
                f, got = result[fi - 1]
                at = f.start_s + shift                                    # the fight's start in the video
                fight_list.append({"recording": rec["name"], "boss": slug, "fight": fi, "video_start": at,
                                   "video_end": at + f.duration_s, "posture_scale": scale, "unix_start": at + rec["offset"],
                                   "unix_end": at + f.duration_s + rec["offset"]})
                back += [{"recording": rec["name"], "boss": slug, "fight": fi, "video_t": t + at, "what": what}
                         for t, what in st.reverse(log, f)]
                volley = Counter((h.occurrence, h.animation) for h in f.hits if h.kind == "bullet")
                for members in group_hits(f.hits):
                    g = [h for _, h in members]
                    o = f.occurrences[g[0].occurrence]
                    response, outcomes = unit_answer(g)
                    uid = len(units)
                    units.append({
                        "id": uid, "recording": rec["name"], "boss": slug, "fight": fi,
                        "occurrence": g[0].occurrence, "animation": g[0].animation,
                        "numbers": [h.number for h in g], "kinds": [h.kind for h in g],
                        "volley": volley[(g[0].occurrence, g[0].animation)] if any(h.kind == "bullet" for h in g) else 0,
                        "video_t0": min(h.time_s for h in g) + at, "video_t1": max(h.end_s for h in g) + at,
                        "melee": [[h.time_s + at, h.end_s + at] for h in g if h.kind != "bullet"],
                        "shots": [h.time_s + at for h in g if h.kind == "bullet"],
                        "move": "、".join(zh.get(m, m) for m in o.moves), "response": response, "outcomes": outcomes,
                        "flags": sorted({x for h in g for x in h.flags})})
                    mine = [{"number": h.number, "kind": h.kind, "response": h.response, "flags": list(h.flags),
                             "video_t": h.contact_s + at, "settled": got[i][0], "traces": got[i][1],
                             "agrees": st.agrees(h, got[i][0])} for i, h in members if i in got]
                    if mine:
                        settled[str(uid)] = mine
    return units, fight_list, {"units": settled, "reverse": back}, passed


def describe(u):
    kind = {"attack": "刀", "bullet": "射击"}
    parts = "、".join(str(n) for n in u["numbers"])
    kinds = "+".join(dict.fromkeys(kind[k] for k in u["kinds"]))
    anim = f"a100_{u['animation'] % 100_000_000:06d}" if u["animation"] >= 100_000_000 else str(u["animation"])
    more = f"，这次出招一共射 {u['volley']} 下" if u.get("volley", 0) > 1 else ""
    return f"{anim} 第 {parts} 下（{kinds}{more}）"


def plan_problems(config):
    """What of a formal config is not the plan's."""
    wrong = [f"{k} = {config.get(k)}, the plan says {v}" for k, v in PLAN.items() if config.get(k) != v]
    count = Counter()
    for r in config["recordings"]:
        for slug, ns in r["fights"].items():
            count[slug] += len(ns)
            if len(set(ns)) != len(ns):
                wrong.append(f"{r['name']}: a fight of {slug} is listed twice, {ns}")
    if dict(count) != PLAN_FIGHTS:
        wrong.append(f"fights {dict(count)}, the plan says {PLAN_FIGHTS}")
    if "segments" in config:
        wrong.append('every fight gets one segment; remove "segments"')
    return wrong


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
    for p in passed:
        mine = [f for f in fight_list if f["boss"] == p["boss"]]
        if frozen_at <= p["unix_start"] < max((f["unix_start"] for f in mine), default=0) and not p["reason"] and \
                not any(overlap(p, f) for f in mine):
            wrong.append(f"{name(p)} came earlier and is left out without a reason (\"skipped\")")
    return wrong


def drawn_problems(config, fight_list, units, segments, key, samples):
    """What of a formal draw is not the plan's: three fights with a segment each, 100 different random units outside them,
    the hard ones topped up."""
    by_id = {u["id"]: u for u in units}
    where = lambda x: (x["recording"], x["boss"], x["fight"])
    wrong = []
    if dict(Counter(f["boss"] for f in fight_list)) != PLAN_FIGHTS or len({where(f) for f in fight_list}) != len(fight_list):
        wrong.append(f"the fights are {[where(f) for f in fight_list]}, the plan says {PLAN_FIGHTS}")
    if sorted(where(s) for s in segments) != sorted(where(f) for f in fight_list):
        wrong.append("not one segment per fight")
    for s in segments:
        f = next((f for f in fight_list if where(f) == where(s)), None)
        if abs(s["video_end"] - s["video_start"] - config["segment_s"]) > 0.002 or \
                (f and not f["video_start"] - 0.001 <= s["video_start"] < s["video_end"] <= f["video_end"] + 0.001):
            wrong.append(f"segment {s['id']} is not {config['segment_s']} s of its fight")
    groups = {g: [k["unit"] for k in key if k["group"] == g] for g in ("random", "hard")}
    picked = groups["random"] + groups["hard"]
    if len(groups["random"]) != config["random"] or len(set(picked)) != len(picked) or len(picked) != len(key) or \
            set(picked) - set(by_id):
        wrong.append(f"{len(groups['random'])} random samples, {len(set(picked))} different units of {len(key)}; the plan draws "
                     f"{config['random']} and each once")
    elif any(by_id[i]["recording"] == s["recording"] and s["video_start"] <= by_id[i]["video_t0"] < s["video_end"]
             for i in picked for s in segments):
        wrong.append("a sample lies in a segment")
    elif any(by_id[i]["response"] not in HARD for i in groups["hard"]):
        wrong.append("a topped-up sample is not of a hard class")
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
    if manifest["plan_commit"] != git("log", "-1", "--format=%H", "--", PLAN_FILE):
        wrong.append("the plan is not the one the samples were drawn under")
    wrong += drawn_problems(config, manifest["fights"], *(load(out, n) for n in ("units", "segments", "key", "samples")))
    if wrong:
        raise SystemExit("和冻结的正式测量对不上，已停下，什么都没有改：\n  " + "\n  ".join(wrong))


def check_config(config):
    """Refuse a formal measurement that is not the plan's, before anything is analysed."""
    if config.get("mode") not in ("formal", "rehearsal"):
        raise SystemExit('config: "mode" must be "formal" or "rehearsal"')
    names = [r["name"] for r in config["recordings"]]
    if len(set(names)) != len(names):
        raise SystemExit("config: two recordings have the same name")
    if gone := [p for r in config["recordings"] for p in (r["log"], r["video"]) if not Path(p).exists()]:
        raise SystemExit(f"config: not there: {', '.join(gone)}")
    if config["mode"] == "rehearsal":
        return
    wrong = plan_problems(config) + checkout_problems(config.get("commit"))
    same = Counter(sha256(r["log"]) for r in config["recordings"])
    if max(same.values()) > 1:
        wrong.append("two recordings have the same log")
    if wrong:
        raise SystemExit(NOT_THE_PLAN + "\n  ".join(wrong))


def draw(config, units, fight_list):
    """The segments and the samples' key, by the seed: one segment per fight (a rehearsal may take fewer), the random
    units outside them, and hard ones on top until the samples hold hard_total of them (fewer when there are no more)."""
    rng = random.Random(config["seed"])
    length = config["segment_s"]
    chosen = [f for f in fight_list if f["video_end"] - f["video_start"] > length]
    formal = config["mode"] == "formal"
    if formal and len(chosen) < len(fight_list):
        raise SystemExit(f"a fight is shorter than the {length} s segment")
    if config.get("segments", len(chosen)) < len(chosen):
        chosen = rng.sample(chosen, config["segments"])
    segments = []
    for f in chosen:
        start = rng.uniform(f["video_start"], f["video_end"] - length)
        segments.append({"id": len(segments) + 1, "recording": f["recording"], "boss": f["boss"], "fight": f["fight"],
                         "boss_zh": BOSS_ZH[f["boss"]], "video_start": round(start, 3), "video_end": round(start + length, 3)})
    pool = [u for u in units if not any(u["recording"] == s["recording"] and
                                        s["video_start"] <= u["video_t0"] < s["video_end"] for s in segments)]
    if formal and len(pool) < config["random"]:
        raise SystemExit(f"only {len(pool)} units outside the segments, the plan draws {config['random']}: nothing was "
                         "written; record another fight")
    picked = rng.sample(pool, min(config["random"], len(pool)))
    taken = {u["id"] for u in picked}
    rest = [u for u in pool if u["id"] not in taken and u["response"] in HARD]
    short = max(0, config["hard_total"] - sum(u["response"] in HARD for u in picked))
    extra = rng.sample(rest, min(short, len(rest)))
    key = [{"unit": u["id"], "group": "random"} for u in picked] + [{"unit": u["id"], "group": "hard"} for u in extra]
    rng.shuffle(key)
    for i, k in enumerate(key, 1):
        k["sample"] = f"S{i:03d}"
    return segments, key, pool


def prepare(config_path, out):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    out = Path(out)
    if out.exists():
        raise SystemExit(f"{out} is there already; prepare only writes a new folder")
    check_config(config)
    units, fight_list, settlement, passed = build_units(config)
    if config["mode"] == "formal":
        frozen_at = int(git("show", "-s", "--format=%ct", config["commit"]))
        if wrong := fight_problems(fight_list, passed, frozen_at):
            raise SystemExit(NOT_THE_PLAN + "\n  ".join(wrong))
    segments, key, pool = draw(config, units, fight_list)
    by_id = {u["id"]: u for u in units}
    samples = []
    for k in key:
        u = by_id[k["unit"]]
        samples.append({"id": k["sample"], "recording": u["recording"], "boss_zh": BOSS_ZH[u["boss"]], "fight": u["fight"],
                        "video_t0": round(u["video_t0"], 3), "video_t1": round(u["video_t1"], 3), "move": u["move"],
                        "hit": describe(u)})
    if config["mode"] == "formal" and (wrong := drawn_problems(config, fight_list, units, segments, key, samples)):
        raise SystemExit(NOT_THE_PLAN + "\n  ".join(wrong))
    groups = Counter(k["group"] for k in key)
    tmp = Path(f"{out}.tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    files = {"units": units, "key": key, "settlement": settlement, "segments": segments, "samples": samples}
    for name, data in files.items():
        save(tmp / f"{name}.json", data)
    save(tmp / "manifest.json", {
        "mode": config["mode"], "prepared": datetime.now().isoformat(timespec="seconds"),
        "repository_commit": git("rev-parse", "HEAD"), "repository_clean": not git("status", "--porcelain"),
        "plan_commit": git("log", "-1", "--format=%H", "--", PLAN_FILE),
        "config": config, "fights": fight_list, "passed": passed, "units": len(units), "pool": len(pool),
        "pool_hard": sum(u["response"] in HARD for u in pool), "segments": len(segments), "samples": len(samples),
        "groups": dict(groups), "sha256": {f"{n}.json": sha256(tmp / f"{n}.json") for n in files},
        "logs_sha256": {r["name"]: sha256(r["log"]) for r in config["recordings"]}})
    os.replace(tmp, out)
    print(f"{config['mode']}: {len(units)} units in {len(fight_list)} fights; {len(segments)} segments of "
          f"{config['segment_s']} s; {len(samples)} samples; commit {git('rev-parse', 'HEAD')[:7]}")


# ------------------------------------------------------------------------------------------------- labels and the seal


def label_problem(row, with_type=False):
    """What is missing or wrong in a mark's or a sample's labels, or None."""
    outs = row["outcomes"].split()
    if with_type and row["type"] not in TYPES:
        return "没选类型"
    if row["response"] not in LABEL_RESPONSES:
        return "没选应对"
    if not outs:
        return "没选结果"
    if any(o not in LABEL_OUTCOMES for o in outs):
        return f"不认识的结果 {row['outcomes']}"
    if len(outs) > 1 and any(o in ALONE for o in outs):
        return "“碰到没掉血”“没接触”“看不清”只能单独选"
    return None


def place_problem(row, segments):
    """Whether a mark is in its segment: what is wrong, or None."""
    seg = next((s for s in segments if str(s["id"]) == row["segment"]), None)
    if seg is None:
        return f"没有段 {row['segment']}"
    if not seg["video_start"] <= float(row["video_t"]) <= seg["video_end"]:
        return "时刻不在这一段里"
    return None


def missing(out):
    """Everything that keeps the labels from being sealed, in the owner's words."""
    out = Path(out)
    segments, samples = load(out, "segments"), load(out, "samples")
    done = load(out, "segments_state")["done"] if (out / "segments_state.json").exists() else []
    problems = [f"段 {s['id']} 还没点“这一段标完了”" for s in segments if s["id"] not in done]
    marks = read_csv(out / "segments_truth.csv")
    for (s, m), n in Counter((r["segment"], r["mark"]) for r in marks).items():
        if n > 1:
            problems.append(f"段 {s} 的第 {m} 下在表里有 {n} 行")
    for r in marks:
        if p := place_problem(r, segments) or label_problem(r, with_type=True):
            problems.append(f"段 {r['segment']} 第 {r['mark']} 下：{p}")
    rows = read_csv(out / "samples_truth.csv")
    labels = {r["sample"]: r for r in rows}
    ids = {s["id"] for s in samples}
    if len(labels) != len(rows) or set(labels) - ids:
        problems.append("样本表里有重复的或不认识的样本")
    if blank := sorted(ids - set(labels)):
        problems.append(f"还有 {len(blank)} 个样本没标：{'、'.join(blank[:8])}{'…' if len(blank) > 8 else ''}")
    return problems + [f"样本 {i}：{p}" for i, r in sorted(labels.items()) if (p := label_problem(r))]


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
        else:                                           # segments in which nothing came
            (tmp / src.name).write_text(",".join(fields) + "\n", encoding="utf-8")
    for name in ("segments_state.json", "manifest.json", "activity.csv"):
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


def compatible(mark, u):
    """Whether a mark (its video time and type) can be unit u, and how far it is from it (0 inside its window)."""
    t, kind = mark["video_t"], mark["type"] or "unsure"
    costs = []
    if kind in ("melee", "both", "unsure"):
        for a, b in u["melee"]:
            if a - MELEE_SLACK <= t <= b + MELEE_SLACK:
                costs.append(max(0.0, a - t) + max(0.0, t - b))
    if kind in ("shot", "both", "unsure"):
        for s in u["shots"]:
            if s - SHOT_BEFORE <= t <= s + SHOT_AFTER:
                costs.append(abs(t - s))
    return min(costs) if costs else None


def match(marks, units):
    """One to one, in time order (no crossing): the most pairs, then the smallest total time difference, then the
    earlier units. Responses and outcomes are never looked at. Returns [(mark index, unit index)]."""
    n, m = len(marks), len(units)
    best = [[(0, 0.0, 0)] * (m + 1) for _ in range(n + 1)]
    move = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            options = [(best[i - 1][j], "skip mark"), (best[i][j - 1], "skip unit")]
            c = compatible(marks[i - 1], units[j - 1])
            if c is not None:
                p, cost, idx = best[i - 1][j - 1]
                options.append(((p + 1, cost + c, idx + j), "pair"))
            score, how = max(options, key=lambda o: (o[0][0], -round(o[0][1], 6), -o[0][2]))
            best[i][j], move[i][j] = score, how
    pairs, i, j = [], n, m
    while i and j:
        how = move[i][j]
        if how == "pair":
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif how == "skip mark":
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def same_fight(u, f):
    return (u["recording"], u["boss"], u["fight"]) == (f["recording"], f["boss"], f["fight"])


def match_segment(segment, marks, units):
    """The marks of a segment against the program's units. A projectile fired before the segment can arrive in it, and one
    fired in it can arrive after it: the units around the segment can be matched too (`crossing`), and an unmatched one
    fired up to SHOT_AFTER before the end is an edge's. Returns lists of (mark, unit), marks and units."""
    lo, hi = segment["video_start"], segment["video_end"]
    marks = sorted(marks, key=lambda x: x["video_t"])
    near = sorted((u for u in units if same_fight(u, segment) and lo - SHOT_AFTER <= u["video_t0"] < hi + MELEE_SLACK),
                  key=lambda u: u["video_t0"])
    inside = [lo <= u["video_t0"] < hi for u in near]
    pairs = match(marks, near)
    pm, pu = {i for i, _ in pairs}, {j for _, j in pairs}
    out = {"pairs": [(marks[i], near[j]) for i, j in pairs if inside[j]],
           "crossing": [(marks[i], near[j]) for i, j in pairs if not inside[j]],
           "missed": [], "extra": [], "repeated": [], "edge": 0, "uncertain": sum(m["uncertain"] for m in marks),
           "doubtful": [m for i, m in enumerate(marks) if i not in pm and m["uncertain"]],
           "units": [u for u, x in zip(near, inside) if x]}
    for i, m in enumerate(marks):
        if i not in pm and not m["uncertain"]:
            if m["video_t"] - lo < EDGE_S or hi - m["video_t"] < EDGE_S:
                out["edge"] += 1
            else:
                out["missed"].append(m)
    for j, u in enumerate(near):
        if j in pu or not inside[j]:
            continue
        if u["video_t0"] - lo < EDGE_S or hi - u["video_t0"] < (SHOT_AFTER if u["shots"] and not u["melee"] else EDGE_S):
            out["edge"] += 1
        elif any(near[k]["occurrence"] == u["occurrence"] and abs(near[k]["video_t0"] - u["video_t0"]) <= MELEE_SLACK
                 for k in pu):
            out["repeated"].append(u)
        else:
            out["extra"].append(u)
    return out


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


def zh_outcomes(outs):
    return "、".join(ZH.get(x, x) for x in outs)


def answer(response, outcomes):
    return f"{ZH.get(response, '没标')}｜{zh_outcomes(outcomes)}"


def verdict(mode, drawn, labelled, judged, right):
    """What the random sample says: only the plan's 100, all of them filled in, can pass or fail."""
    if mode != "formal":
        return "演练，不下结论"
    if drawn != PLAN["random"] or labelled != drawn:
        return "样本不合规，不下结论"
    if judged < JUDGEABLE_MIN:
        return "证据不足（能判断的不够）"
    return "达标" if right / judged >= BAR else "未达标"


def is_judged(row):
    return bool(row) and row["response"] not in ("", "unsure")


def difference(row, unit):
    """What of a label is to be looked at again next to the program's answer, or None: another response, another set of
    outcomes, or what the owner could not tell."""
    if not is_judged(row):
        return "应对看不清"
    if row["response"] != unit["response"]:
        return "应对不同"
    if row["outcomes"] == "unsure":
        return "结果看不清"
    return "只有结果不同" if sorted(row["outcomes"].split()) != unit["outcomes"] else None


def score_samples(manifest, units, key, labels, lines, note, blind):
    """The main result (the random samples) and the diagnosis (the hard classes). Returns the judged random ones. Only the
    blind labels give a verdict."""
    by_id = {u["id"]: u for u in units}
    rand = [k for k in key if k["group"] == "random"]
    judged = [(labels[k["sample"]], by_id[k["unit"]]) for k in rand if is_judged(labels.get(k["sample"]))]
    right = sum(r["response"] == u["response"] for r, u in judged)
    filled = sum(1 for k in rand if k["sample"] in labels)
    lo, hi = wilson(right, len(judged))
    acc = right / len(judged) if judged else 0.0
    sure_out = [(r, u) for r, u in judged if r["outcomes"] != "unsure"]
    same = sum(1 for r, u in sure_out if sorted(r["outcomes"].split()) == u["outcomes"])
    lines += ["### 主成绩：随机样本", "",
              f"- 从连续段以外的 {manifest['pool']} 个测量单位里抽了 {len(rand)} 个（{len(rand) / max(1, manifest['pool']):.0%}）；"
              f"你能判断的 {len(judged)} 个，看不清 {filled - len(judged)} 个，没标 {len(rand) - filled} 个。",
              f"- 应对准确率：{right}/{len(judged)} = {acc:.4f}（不四舍五入看是否 ≥ {BAR}），Wilson 95% 区间 {lo:.3f}–{hi:.3f}。"
              + (f"**{verdict(manifest['mode'], len(rand), filled, len(judged), right)}**。" if blind else
                 "复核不改变结论，以上面的盲标为准。"),
              f"- 结果准确率（完整集合，不作达标条件）：{same}/{len(sure_out)}。", "",
              "| 哪一场 | 能判断 | 对 | 看不清 |", "|---|---|---|---|"]
    for f in manifest["fights"]:
        here = [(r, u) for r, u in judged if same_fight(u, f)]
        blur = sum(1 for k in rand if k["sample"] in labels and not is_judged(labels[k["sample"]]) and
                   same_fight(by_id[k["unit"]], f))
        lines.append(f"| {f['recording']} {BOSS_ZH[f['boss']]}第 {f['fight']} 场 | {len(here)} | "
                     f"{sum(r['response'] == u['response'] for r, u in here)} | {blur} |")

    hard = [k for k in key if by_id[k["unit"]]["response"] in HARD]
    added = sum(k["group"] == "hard" for k in key)
    hard_judged = [k for k in hard if is_judged(labels.get(k["sample"]))]
    hard_right = sum(labels[k["sample"]]["response"] == by_id[k["unit"]]["response"] for k in hard_judged)
    lo, hi = wilson(hard_right, len(hard_judged))
    want = manifest["config"]["hard_total"]
    lines += ["", "### 诊断：困难类（游戏没有给判定的应对，不计入主成绩）", "",
              f"- 程序说是困难类的样本共 {len(hard)} 个：随机样本里本来就有 {len(hard) - added} 个，补抽 {added} 个"
              + ("" if len(hard) >= want else f"（目标 {want} 个，池子里只有这些）") + "。",
              f"- 准确率 {hard_right}/{len(hard_judged)}，Wilson 95% 区间 {lo:.3f}–{hi:.3f}，只用来找问题。", "",
              "| 程序说是 | 随机：能判断 | 随机：你也这么标 | 补抽：能判断 | 补抽：你也这么标 | 看不清 |", "|---|---|---|---|---|---|"]
    for cls in RESPONSES:                               # every class, the ones with no sample too
        row, blur = [], 0
        for group in ("random", "hard"):
            got = [labels[k["sample"]] for k in key if k["group"] == group and by_id[k["unit"]]["response"] == cls
                   and k["sample"] in labels]
            blur += sum(not is_judged(r) for r in got)
            row += [sum(is_judged(r) for r in got), sum(r["response"] == cls for r in got)]
        lines.append(f"| {ZH[cls]}{'（困难类）' if cls in HARD else ''} | " + " | ".join(map(str, row)) + f" | {blur} |")

    for k in key:
        r, u = labels.get(k["sample"]), by_id[k["unit"]]
        if r and (kind := difference(r, u)):
            note(kind, u, u["video_t0"], answer(r["response"], r["outcomes"].split()), answer(u["response"], u["outcomes"]),
                 sample=k["sample"], group="随机" if k["group"] == "random" else "补抽")
    return judged


def score_segments(units, segments, rows, lines, note):
    """The continuous segments. Returns the judged (mark, unit) pairs."""
    lines += ["", "### 连续段", "",
              "| 段 | 你标的 | 程序的 | 对上 | 漏报 | 多报 | 重复 | 跨边界 | 不确定有没有 | 边界不计 | 时间差中位数 | 对上的应对准确率 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    total, all_judged = Counter(), []
    for s in segments:
        marks = [{"mark": r["mark"], "video_t": float(r["video_t"]), "type": r["type"], "response": r["response"],
                  "outcomes": r["outcomes"], "uncertain": r["uncertain"] == "1"}
                 for r in rows if r["segment"] == str(s["id"])]
        m = match_segment(s, marks, units)
        judged = [(a, u) for a, u in m["pairs"] if not a["uncertain"] and is_judged(a)]
        all_judged += judged
        ok = sum(a["response"] == u["response"] for a, u in judged)
        here = {"group": "连续段", "segment": s["id"]}
        for a, u in m["pairs"]:
            if kind := "不确定有没有" if a["uncertain"] else difference(a, u):
                note(kind, u, a["video_t"], answer(a["response"], a["outcomes"].split()),
                     answer(u["response"], u["outcomes"]), mark=a["mark"], **here)
        for kind, alone in (("程序漏报", m["missed"]), ("不确定有没有", m["doubtful"])):
            for a in alone:
                note(kind, s, a["video_t"], answer(a["response"], a["outcomes"].split()), "没有这一下", mark=a["mark"], **here)
        for kind, us in (("程序多报", m["extra"]), ("程序重复", m["repeated"])):
            for u in us:
                note(kind, u, u["video_t0"], "没标这一下", answer(u["response"], u["outcomes"]), **here)
        diffs = sorted(abs(a["video_t"] - u["video_t0"]) for a, u in m["pairs"])
        med = f"{diffs[len(diffs) // 2]:.2f} 秒" if diffs else "—"
        total.update(found=sum(not a["uncertain"] for a, _ in m["pairs"]), missed=len(m["missed"]),
                     extra=len(m["extra"]) + len(m["repeated"]), right=ok, judged=len(judged))
        lines.append(f"| {s['id']} | {len(marks)} | {len(m['units'])} | {len(m['pairs'])} | {len(m['missed'])} | "
                     f"{len(m['extra'])} | {len(m['repeated'])} | {len(m['crossing'])} | {m['uncertain']} | {m['edge']} | {med} | "
                     f"{ok}/{len(judged)} |")
    real, mine = total["found"] + total["missed"], total["found"] + total["extra"]
    lo, hi = wilson(total["missed"], real)
    lines += ["", f"- 漏报 {total['missed']}/{real}，Wilson 95% 区间 {lo:.1%}–{hi:.1%}；多报和重复 {total['extra']}/{mine}。"
              "段短，只能发现明显的问题；超过 10% 要写明原因。",
              f"- 对上的应对准确率合计 {total['right']}/{total['judged']}，不作达标条件。", ""]
    return all_judged


def score_once(manifest, units, key, segments, settlement, seg_rows, sample_rows, title, blind=True):
    """The report's section for one set of labels, and what differs from the program's answers."""
    lines, differ = [f"## {title}", ""], []
    labels = {r["sample"]: r for r in sample_rows}
    by_id = {u["id"]: u for u in units}

    def note(kind, at, t, yours, program, **ids):
        unit = at if "move" in at else None             # a segment when the program has no unit there
        got = settlement["units"].get(str(unit["id"]), []) if unit else []
        differ.append({"kind": kind, "recording": at["recording"], "boss_zh": BOSS_ZH[at["boss"]], "fight": at["fight"],
                       "video_t": round(t, 3), "hit": f"{unit['move']} {describe(unit)}" if unit else "—", "yours": yours,
                       "program": program, "settlement": "、".join(dict.fromkeys(SETTLED_ZH[x["settled"]] for x in got)) or "—",
                       **ids})
    judged = score_samples(manifest, units, key, labels, lines, note, blind)
    judged += score_segments(units, segments, seg_rows, lines, note)
    confusion = Counter()
    for r, u in {u["id"]: (r, u) for r, u in reversed(judged)}.values():        # a unit counts once
        confusion[(r["response"], u["response"])] += 1
    cols = [c for c in RESPONSES if any(c == p for (_, p) in confusion)]
    lines += ["### 混淆矩阵（行：你标的；列：程序的；随机样本和连续段里对上的，同一单位只算一次）", "",
              "| 你 \\ 程序 | " + " | ".join(ZH[c] for c in cols) + " |", "|---|" + "---|" * len(cols)]
    for t in [c for c in RESPONSES if any(c == x for (x, _) in confusion)]:
        lines.append(f"| {ZH[t]} | " + " | ".join(str(confusion.get((t, p), "")) for p in cols) + " |")

    against = Counter()                                 # the owner's labels against the game's settlement
    for k in key:
        label = labels.get(k["sample"], {}).get("response")
        for x in settlement["units"].get(str(by_id[k["unit"]]["id"]), []):
            if label in ("deflect", "mikiri", "guard") and x["settled"] in ("deflect", "guard"):
                against["guard" if label == "guard" else "deflect", x["settled"]] += 1
    lines += ["", "你在样本里标的弹开、识破、格挡，和结算痕迹对照（只算有痕迹的）："
              f"一致 {against['deflect', 'deflect'] + against['guard', 'guard']}，"
              f"你标弹开或识破、游戏按格挡 {against['deflect', 'guard']}，你标格挡、游戏按弹开 {against['guard', 'deflect']}。", ""]
    if differ:
        lines += ["### 不一致的和看不清的", "", "| 哪里 | 类型 | 录像 | 这一下 | 你标的 | 程序的 | 结算痕迹 |", "|---|---|---|---|---|---|---|"]
        for d in differ:
            where = d.get("sample") or f"段 {d['segment']}" + (f" 第 {d['mark']} 下" if "mark" in d else "")
            lines.append(f"| {d['group']} {where} | {d['kind']} | {d['recording']} {mmss(d['video_t'])} | {d['hit']} | "
                         f"{d['yours']} | {d['program']} | {d['settlement']} |")
        lines.append("")
    return lines, differ


def settlement_section(units, settlement):
    """The automatic reference over every unit of the fights, apart from the owner's labels."""
    by_id = {str(u["id"]): u for u in units}
    count, odd = Counter(), []
    for uid, got in settlement["units"].items():
        for x in got:
            name = "repress" if "repress" in x["flags"] else x["response"]
            count[(name, "飞行物" if x["kind"] == "bullet" else "近身", x["agrees"])] += 1
            if x["agrees"] == "different":
                odd.append((by_id[uid], x))
    zh = {**ZH, "repress": "格挡（补按）"}
    lines = ["## 自动参照：结算痕迹（全部弹开、格挡、识破，不只样本）", "",
             "程序从狼的动画认应对；这里用日志里另外三样东西核对游戏最后按什么结算：Boss 的架势、Boss 的反应动画、狼扣的架势。"
             "和你的人工成绩分开看，识别算法没有用它。", "", "| 程序的应对 | | 一致 | 没有痕迹 | 不一致 |", "|---|---|---|---|---|"]
    for name in ("deflect", "guard", "repress", "mikiri"):
        for kind in ("近身", "飞行物"):
            c = [count[(name, kind, x)] for x in ("same", "none", "different")]
            if sum(c):
                lines.append(f"| {zh[name]} | {kind} | {c[0]} | {c[1]} | {c[2]} |")
    lines.append("")
    if odd:
        lines += ["不一致的：", ""] + [f"- {u['recording']} {mmss(x['video_t'])}：{u['move']} {describe(u)}，程序说{ZH[x['response']]}，"
                                  f"痕迹：{SETTLED_ZH[x['settled']]}（{x['traces']}）" for u, x in odd] + [""]
    back = settlement["reverse"]
    lines += [f"反过来查：有痕迹、但程序那里没有对应的一下，{len(back)} 处" +
              ("（可能是程序漏了，也可能是忍杀、忍具造成的，要逐个看）。" if back else "。"), ""]
    lines += [f"- {x['recording']} {mmss(x['video_t'])}：{x['what']}" for x in back] + [""]
    flags = Counter(f for u in units for f in u["flags"])
    return lines + [f"程序说“看不出来”的单位 {sum(u['response'] == 'unclear' for u in units)} 个，带“未知动画”标记的 "
                    f"{flags['unknown']} 个，共 {len(units)} 个单位。", ""]


def spent(rows):
    """Minutes of labelling per stage: the gaps between saves, breaks left out."""
    out, prev = Counter(), None
    for r in rows:
        t = datetime.fromisoformat(r["time"])
        if prev is not None and (t - prev).total_seconds() <= PAUSE_S:
            out[r["stage"]] += (t - prev).total_seconds() / 60
        prev = t
    return out


def score(out):
    out = Path(out)
    manifest = load(out, "manifest")
    check_files(out, manifest)
    info = check_seal(out)
    check_formal(out, manifest)
    units, key, segments, settlement = (load(out, n) for n in ("units", "key", "segments", "settlement"))
    here, dirty = git("rev-parse", "HEAD"), git("status", "--porcelain")
    lines = ["# M8 测量结果" + ("" if manifest["mode"] == "formal" else "（演练，成绩不算数）"), "",
             f"代码 `{manifest['repository_commit'][:10]}`，测量规则 `{manifest['plan_commit'][:10]}`，种子 {manifest['config']['seed']}；"
             f"{manifest['units']} 个测量单位，{manifest['segments']} 段 × {manifest['config']['segment_s']} 秒，{manifest['samples']} 个样本；"
             f"{info['sealed']} 封存。", ""]
    if here != manifest["repository_commit"] or dirty or not manifest["repository_clean"]:
        lines += [f"**注意：计分时的代码是 `{here[:10]}`{'（有未提交的改动）' if dirty else ''}，抽样时是 "
                  f"`{manifest['repository_commit'][:10]}`{'' if manifest['repository_clean'] else '（有未提交的改动）'}。**", ""]
    minutes = spent(read_csv(out / "sealed" / "activity.csv"))
    if minutes:
        lines += [f"标注用时（间隔超过 {PAUSE_S // 60} 分钟的不算）：连续段 {minutes['segments']:.0f} 分钟，样本 {minutes['samples']:.0f} 分钟。", ""]
    blind = [read_csv(out / "sealed" / f"{n}.csv") for n in TABLES]
    part, differ = score_once(manifest, units, key, segments, settlement, *blind, "盲标")
    lines += part
    now = [read_csv(out / f"{n}.csv") for n in TABLES]
    if [[dict(r, updated="") for r in t] for t in now] != [[dict(r, updated="") for r in t] for t in blind]:
        lines += score_once(manifest, units, key, segments, settlement, *now, "复核后", blind=False)[0]
    lines += settlement_section(units, settlement)
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    save(out / "recheck.json", differ)
    print(f"wrote {out / 'report.md'}; {len(differ)} differences to recheck")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    command, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if (command, len(args)) not in (("prepare", 2), ("seal", 1), ("score", 1)):
        raise SystemExit(__doc__)
    {"prepare": prepare, "seal": seal, "score": score}[command](*args)
