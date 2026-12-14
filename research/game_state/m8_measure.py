"""The M8 measurement (research/failure_attribution/plan_m8.md, step 3 "测量规则", the simple plan of 2026-12-14): draw what the
owner looks at, seal the labels, score them against the frozen analysis.

Usage: python -I m8_measure.py prepare <config.json> <out dir>
       python -I m8_measure.py seal <out dir>                   (the labelling page's button does the same)
       python -I m8_measure.py score <out dir>

Three questions, each with its own answer:
  1. the responses the game gave a verdict on (GIVEN: deflect, guard, Mikiri, lightning) are checked by the traces of the
     game's settlement (m8_settlement.py), all of them; the owner is shown the ones the traces do not confirm, and every
     lightning, which leaves no trace
  2. the responses inferred from what Wolf was doing (INFERRED) are labelled by the owner, blind: `inferred` of them drawn
     at random from all in the fights
  3. whether hits are missing or too many: in a short segment of each fight the page shows the hits the program found, not
     its answers, and the owner says which are missing or not there

config.json:
    {"mode": "formal", "commit": "<the frozen commit>", "seed": 20261213, "segment_s": 20, "inferred": 50,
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
    key.json        which unit and which group (check / inferred) each card is (never served)
    settlement.json how the game settled the units, and traces with no hit behind them (never served)
    segments.json   the segments with the hits found in them: when, which move, which hit (served)
    samples.json    the cards, both groups mixed and shuffled, without the group or any answer (served)
m8_label.py serves the page; the owner's labels go to segments_truth.csv and samples_truth.csv in <out dir>.

seal checks that every segment is done and every card filled in ("can't tell" is an answer, blank is not), then keeps both
tables and the hashes as one batch in <out dir>/sealed/, once. Nothing is scored, and no answer of the program's is shown,
before that. score reads the sealed labels, writes report.md and the differences for the owner to recheck (recheck.json,
shown by the page); the labels changed in the recheck are scored apart and never change the verdict.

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

# what the plan fixes for the formal measurement (owner, 2026-12-13 and 2026-12-14)
PLAN = {"seed": 20261213, "segment_s": 20, "inferred": 50}
PLAN_FIGHTS = {"genichiro-ashina": 2, "isshin-sword-saint": 1}
PLAN_FILE = "research/failure_attribution/plan_m8.md"
NOT_THE_PLAN = "not the formal measurement of the plan, nothing was written:\n  "
UNIT_S = 0.1                    # hits of one occurrence and animation opening this close are one unit
EDGE_S = 0.25                   # a missing hit this close to a segment's edge is left out
JUDGEABLE_MIN = 45              # fewer judgeable ones of the inferred 50 and the result is "evidence insufficient"
BAR = 0.90
PAUSE_S = 120                   # a longer gap between two saves is a break, not labelling time
REAL = ("damage", "posture_break", "death", "both_recoil")
RESPONSES = ["deflect", "guard", "mikiri", "lightning", "dodge", "jump", "prosthetic", "attack", "guard_up", "none",
             "unclear"]
GIVEN = RESPONSES[:4]           # the game's own verdict
INFERRED = RESPONSES[4:]        # read from what Wolf was doing
ZH = {"deflect": "弹开", "guard": "格挡", "mikiri": "识破", "lightning": "雷反", "dodge": "垫步", "jump": "跳",
      "prosthetic": "义手忍具", "attack": "进攻", "guard_up": "举刀", "none": "没观察到应对", "unclear": "看不出来",
      "unsure": "看不清", "damage": "掉血", "posture_break": "被打崩", "death": "死亡", "both_recoil": "双方震开",
      "contact": "碰到没掉血", "no_contact": "没接触"}
BOSS_ZH = {"genichiro-ashina": "天守阁弦一郎", "isshin-sword-saint": "一心", "genichiro-way-of-tomoe": "巴流弦一郎",
           "owl-father": "义父"}
SETTLED_ZH = {"deflect": "按弹开", "guard": "按格挡", "none": "没有痕迹", "conflict": "痕迹互相矛盾"}
# the labels
LABEL_RESPONSES = (*(r for r in RESPONSES if r != "unclear"), "unsure")
SEGMENT_ANSWERS = {"missing": "程序漏了一下", "extra": "没有这一下", "unsure": "有没有这一下看不清"}
SEG_FIELDS = ["segment", "row", "video_t", "hit", "answer", "note", "updated"]     # hit: a listed one's number, or blank
SAMPLE_FIELDS = ["sample", "response", "note", "updated"]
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
                        "id": uid, "recording": rec["name"], "boss": slug, "fight": fi, "animation": g[0].animation,
                        "numbers": [h.number for h in g], "kinds": [h.kind for h in g],
                        "volley": volley[(g[0].occurrence, g[0].animation)] if any(h.kind == "bullet" for h in g) else 0,
                        "video_t0": min(h.time_s for h in g) + at, "video_t1": max(h.end_s for h in g) + at,
                        "move": "、".join(zh.get(m, m) for m in o.moves), "response": response, "outcomes": outcomes,
                        "flags": sorted({x for h in g for x in h.flags})})
                    mine = [{"number": h.number, "kind": h.kind, "response": h.response, "flags": list(h.flags),
                             "video_t": h.contact_s + at, "settled": got[i][0], "traces": got[i][1],
                             "agrees": st.agrees(h, got[i][0])} for i, h in members if i in got]
                    if mine:
                        settled[str(uid)] = mine
    return units, fight_list, {"units": settled, "reverse": back}, passed


def confirmed(unit, settlement):
    """Whether the traces of the game's settlement confirm a unit with the game's verdict: one does, and none says
    otherwise."""
    got = [x["agrees"] for x in settlement["units"].get(str(unit["id"]), [])]
    return unit["response"] in GIVEN and "same" in got and "different" not in got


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


def drawn_problems(config, fight_list, units, settlement, segments, key, samples):
    """What of a formal draw is not the plan's: three fights with a segment and all its hits each, the inferred units drawn,
    and every unit of the game's verdict that the settlement does not confirm."""
    by_id = {u["id"]: u for u in units}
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
        elif s["hits"] != listed(units, s):
            wrong.append(f"segment {s['id']} does not list the hits found in it")
    drawn = {g: [k["unit"] for k in key if k["group"] == g] for g in ("check", "inferred")}
    both = drawn["check"] + drawn["inferred"]
    if len(drawn["inferred"]) != config["inferred"] or len(set(both)) != len(both) or len(both) != len(key) or \
            any(by_id.get(i, {}).get("response") not in INFERRED for i in drawn["inferred"]):
        wrong.append(f"{len(set(drawn['inferred']))} different inferred units in {len(drawn['inferred'])} cards, the plan draws "
                     f"{config['inferred']}")
    if set(drawn["check"]) != {u["id"] for u in units if u["response"] in GIVEN and not confirmed(u, settlement)}:
        wrong.append("the cards are not the units the settlement does not confirm")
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
    wrong += drawn_problems(config, manifest["fights"], *(load(out, n) for n in ("units", "settlement", "segments", "key", "samples")))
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


# --------------------------------------------------------------------------------------------------------- prepare


def listed(units, segment):
    """The hits found in a segment, as the page shows them: when and which, no answer."""
    found = sorted((u for u in units if where(u) == where(segment) and segment["video_start"] <= u["video_t0"] < segment["video_end"]),
                   key=lambda u: u["video_t0"])
    return [{"n": n, "video_t0": round(u["video_t0"], 3), "video_t1": round(u["video_t1"], 3), "move": u["move"],
             "hit": describe(u)} for n, u in enumerate(found, 1)]


def draw(config, units, fight_list, settlement):
    """The segments and the cards' key, by the seed: one segment per fight (a rehearsal may take fewer), the inferred units
    drawn from all of them, and every unit of the game's verdict the settlement does not confirm."""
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
    pool = [u for u in units if u["response"] in INFERRED]
    if formal and len(pool) < config["inferred"]:
        raise SystemExit(f"only {len(pool)} inferred units, the plan draws {config['inferred']}: nothing was written")
    key = [{"unit": u["id"], "group": "inferred"} for u in rng.sample(pool, min(config["inferred"], len(pool)))]
    key += [{"unit": u["id"], "group": "check"} for u in units if u["response"] in GIVEN and not confirmed(u, settlement)]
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
    units, fight_list, settlement, passed = build_units(config)
    if config["mode"] == "formal":
        frozen_at = int(git("show", "-s", "--format=%ct", config["commit"]))
        if wrong := fight_problems(fight_list, passed, frozen_at):
            raise SystemExit(NOT_THE_PLAN + "\n  ".join(wrong))
    segments, key = draw(config, units, fight_list, settlement)
    by_id = {u["id"]: u for u in units}
    samples = []
    for k in key:
        u = by_id[k["unit"]]
        samples.append({"id": k["sample"], "recording": u["recording"], "boss_zh": BOSS_ZH[u["boss"]], "fight": u["fight"],
                        "video_t0": round(u["video_t0"], 3), "video_t1": round(u["video_t1"], 3), "move": u["move"],
                        "hit": describe(u)})
    if config["mode"] == "formal" and (wrong := drawn_problems(config, fight_list, units, settlement, segments, key, samples)):
        raise SystemExit(NOT_THE_PLAN + "\n  ".join(wrong))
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
        "config": config, "fights": fight_list, "passed": passed, "units": len(units), "segments": len(segments),
        "samples": len(samples), "sha256": {f"{n}.json": sha256(tmp / f"{n}.json") for n in files},
        "logs_sha256": {r["name"]: sha256(r["log"]) for r in config["recordings"]}})
    os.replace(tmp, out)
    print(f"{config['mode']}: {len(units)} units in {len(fight_list)} fights; {len(segments)} segments of "
          f"{config['segment_s']} s; {len(samples)} cards; commit {git('rev-parse', 'HEAD')[:7]}")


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


def verdict(mode, drawn, labelled, judged, right):
    """What the inferred cards say: only the plan's 50, all of them filled in, can pass or fail."""
    if mode != "formal":
        return "演练，不下结论"
    if drawn != PLAN["inferred"] or labelled != drawn:
        return "样本不合规，不下结论"
    if judged < JUDGEABLE_MIN:
        return "证据不足（能判断的不够）"
    return "达标" if right / judged >= BAR else "未达标"


def given_verdict(mode, right, checked):
    if mode != "formal":
        return "演练，不下结论"
    return "达标" if checked and right / checked >= BAR else "未达标"


def score_given(manifest, units, key, settlement, labels, lines, blind):
    """The units with the game's verdict: confirmed by the settlement, or looked at by the owner. (right, checked)."""
    by_id = {u["id"]: u for u in units}
    rows = {c: Counter() for c in GIVEN}
    for u in units:
        if u["response"] in GIVEN:
            rows[u["response"]]["all"] += 1
            rows[u["response"]]["confirmed"] += confirmed(u, settlement)
    for k in key:
        if k["group"] == "check":
            u, label = by_id[k["unit"]], labels.get(k["sample"], {}).get("response", "unsure")
            rows[u["response"]]["unsure" if label == "unsure" else "right" if label == u["response"] else "wrong"] += 1
    total = sum(rows.values(), Counter())
    right, checked = total["confirmed"] + total["right"], total["confirmed"] + total["right"] + total["wrong"]
    lines += ["### 1. 游戏有判定的应对：自动核对", "",
              f"- 三场里一共 {total['all']} 个单位。结算痕迹证实 {total['confirmed']} 个；证实不了的 {total['all'] - total['confirmed']} 个给你看了。",
              f"- 准确率 {right}/{checked} = {right / max(1, checked):.4f}。" +
              (f"**{given_verdict(manifest['mode'], right, checked)}**。" if blind else "复核不改变结论，以上面的盲标为准。"), "",
              "| 程序说是 | 一共 | 结算痕迹证实 | 你看了：对 | 你看了：不对 | 你看不清 |", "|---|---|---|---|---|---|"]
    lines += [f"| {ZH[c]} | " + " | ".join(str(rows[c][x]) for x in ("all", "confirmed", "right", "wrong", "unsure")) + " |" for c in GIVEN]
    return right, checked


def score_inferred(manifest, units, key, labels, lines, blind):
    """The inferred units the owner labelled. (right, judged)."""
    by_id = {u["id"]: u for u in units}
    cards = [(labels.get(k["sample"], {}).get("response"), by_id[k["unit"]]) for k in key if k["group"] == "inferred"]
    judged = [(r, u) for r, u in cards if r not in (None, "unsure")]
    right = sum(r == u["response"] for r, u in judged)
    lo, hi = wilson(right, len(judged))
    pool = sum(u["response"] in INFERRED for u in units)
    lines += ["", "### 2. 程序推断的应对：你盲标", "",
              f"- 三场里一共 {pool} 个单位，随机抽了 {len(cards)} 个。你能判断 {len(judged)} 个，看不清 {sum(r == 'unsure' for r, _ in cards)} 个。",
              f"- 准确率 {right}/{len(judged)} = {right / max(1, len(judged)):.4f}（不四舍五入看是否 ≥ {BAR}），Wilson 95% 区间 {lo:.3f}–{hi:.3f}。" +
              (f"**{verdict(manifest['mode'], len(cards), sum(r is not None for r, _ in cards), len(judged), right)}**。" if blind else
               "复核不改变结论，以上面的盲标为准。"), "",
              "| 程序说是 | 三场里一共 | 抽到 | 你也这么标 | 你标成别的 | 看不清 |", "|---|---|---|---|---|---|"]
    for c in INFERRED:                                  # every class, the ones with no card too
        mine = [r for r, u in cards if u["response"] == c]
        other = Counter(r for r in mine if r not in (None, "unsure", c))
        lines.append(f"| {ZH[c]} | {sum(u['response'] == c for u in units)} | {len(mine)} | {mine.count(c)} | "
                     f"{'、'.join(f'{ZH[r]} {n}' for r, n in other.most_common()) or 0} | {mine.count('unsure')} |")
    for f in manifest["fights"]:
        here = [(r, u) for r, u in judged if where(u) == where(f)]
        lines.append(("\n" if f is manifest["fights"][0] else "") +
                     f"- {f['recording']} {BOSS_ZH[f['boss']]}第 {f['fight']} 场：{sum(r == u['response'] for r, u in here)}/{len(here)}")
    return right, len(judged)


def score_segments(segments, rows, settlement, lines):
    """Missing hits and hits that are not there, in the segments; and the traces with no hit behind them, in every fight."""
    lines += ["", "### 3. 有没有漏掉或多出来", "", "| 段 | 程序找到 | 你说漏了 | 你说没有这一下 | 看不清 | 边界不计 |", "|---|---|---|---|---|---|"]
    total = Counter()
    for s in segments:
        mine = [r for r in rows if r["segment"] == str(s["id"])]
        edge = [r for r in mine if r["answer"] == "missing" and
                min(float(r["video_t"]) - s["video_start"], s["video_end"] - float(r["video_t"])) < EDGE_S]
        c = Counter(r["answer"] for r in mine)
        c["missing"] -= len(edge)
        total.update(found=len(s["hits"]), missing=c["missing"], extra=c["extra"], unsure=c["unsure"])
        lines.append(f"| {s['id']} | {len(s['hits'])} | {c['missing']} | {c['extra']} | {c['unsure']} | {len(edge)} |")
    real = total["found"] - total["extra"] + total["missing"]
    lo, hi = wilson(total["missing"], real)
    lines += ["", f"- 漏掉 {total['missing']}/{real}，Wilson 95% 区间 {lo:.1%}–{hi:.1%}；多出来 {total['extra']}/{total['found']}。"
              "不作达标条件：段短，而且你看得到程序找到了哪些，只能发现明显的问题。",
              f"- 用结算痕迹在三场里反过来查：有痕迹、但程序那里没有对应的一下，{len(settlement['reverse'])} 处" +
              ("（可能是程序漏了，也可能是忍杀、忍具造成的，已放进复核）。" if settlement["reverse"] else "。")]


def differences(units, key, segments, settlement, seg_rows, labels):
    """What is to be looked at again after the score: [{kind, where it is, the two answers}]."""
    by_id, out = {u["id"]: u for u in units}, []

    def note(kind, at, t, hit, yours, program, **ids):
        out.append({"kind": kind, "recording": at["recording"], "boss_zh": BOSS_ZH[at["boss"]], "fight": at["fight"],
                    "video_t": round(t, 3), "hit": hit, "yours": yours, "program": program, **ids})
    for k in key:
        label, u = labels.get(k["sample"], {}).get("response"), by_id[k["unit"]]
        if label == u["response"]:
            continue
        got = settlement["units"].get(str(u["id"]), [])
        trace = "；结算痕迹：" + "、".join(dict.fromkeys(SETTLED_ZH[x["settled"]] for x in got)) if got else ""
        note("应对看不清" if label == "unsure" else "应对不同", u, u["video_t0"], f"{u['move']} {describe(u)}", ZH.get(label, "没标"),
             f"{ZH[u['response']]}（{'、'.join(ZH[x] for x in u['outcomes'])}）{trace}", sample=k["sample"])
    for r in seg_rows:
        s = next(s for s in segments if str(s["id"]) == r["segment"])
        h = next((h for h in s["hits"] if str(h["n"]) == r["hit"]), None)
        note({"missing": "程序漏报", "extra": "程序多报", "unsure": "有没有看不清"}[r["answer"]], s, float(r["video_t"]),
             f"{h['move']} {h['hit']}" if h else "—", SEGMENT_ANSWERS[r["answer"]], "有这一下" if h else "没有这一下",
             segment=s["id"], row=r["row"])
    for x in settlement["reverse"]:
        note("痕迹对不上", x, x["video_t"], "—", "—", f"日志里有：{x['what']}；程序那里没有对应的一下")
    return out


def score_once(manifest, units, key, segments, settlement, seg_rows, sample_rows, title, blind=True):
    """The report's section for one set of labels, and what differs from the program's answers."""
    labels = {r["sample"]: r for r in sample_rows}
    lines = [f"## {title}", ""]
    given = score_given(manifest, units, key, settlement, labels, lines, blind)
    inferred = score_inferred(manifest, units, key, labels, lines, blind)
    if given[1] and inferred[1]:
        share = sum(u["response"] in GIVEN for u in units) / len(units)
        lines += ["", f"按三场里的比例（有判定的占 {share:.0%}）合起来，估计 {share * given[0] / given[1] + (1 - share) * inferred[0] / inferred[1]:.1%}。"
                  "一部分是自动核对，一部分是抽样，只作参考，不作达标条件。"]
    score_segments(segments, seg_rows, settlement, lines)
    differ = differences(units, key, segments, settlement, seg_rows, labels)
    lines.append("")
    if differ:
        lines += ["### 要复核的", "", "| 类型 | 哪里 | 录像 | 这一下 | 你标的 | 程序的 |", "|---|---|---|---|---|---|"]
        lines += [f"| {d['kind']} | {d.get('sample') or ('段 ' + str(d['segment']) if 'segment' in d else '整场')} | {d['recording']} "
                  f"{mmss(d['video_t'])} | {d['hit']} | {d['yours']} | {d['program']} |" for d in differ] + [""]
    return lines, differ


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
             f"{len(manifest['fights'])} 场，{manifest['units']} 个测量单位，{manifest['segments']} 段 × {manifest['config']['segment_s']} 秒，"
             f"{manifest['samples']} 个样本；{info['sealed']} 封存。", ""]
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
    flags = Counter(f for u in units for f in u["flags"])
    lines += [f"带“未知动画”标记的单位 {flags['unknown']} 个，共 {len(units)} 个单位。", ""]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    save(out / "recheck.json", differ)
    print(f"wrote {out / 'report.md'}; {len(differ)} to recheck")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    command, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if (command, len(args)) not in (("prepare", 2), ("seal", 1), ("score", 1)):
        raise SystemExit(__doc__)
    {"prepare": prepare, "seal": seal, "score": score}[command](*args)
