"""The M8 measurement (research/failure_attribution/plan_m8.md, step 3 "测量规则"): prepare the blind samples, then score
the owner's labels against the frozen analysis.

Usage: python -I m8_measure.py prepare <config.json> <out dir>
       python -I m8_measure.py score <out dir>

config.json:
    {"seed": 20261213, "segments": 3, "random": 100, "rare": {"guard": 15, "mikiri": 15, "jump": 15, "dodge": 15,
     "lightning": 15},
     "recordings": [{"name": "...", "log": "<fights_*.csv>", "video": "<mp4>", "offset": <t_unix - video time, from
                     measure_prep.py offset>, "bosses": ["genichiro-ashina"]}]}

prepare writes into <out dir>:
    manifest.json   the versions (the repository's commit, the plan's last commit), the seed and the config
    units.json      every measurement unit with the program's answer (never served to the labelling page)
    key.json        which unit and which group (random / rare) each sample is (never served)
    segments.json   the continuous segments: recording, fight, video start and end (served)
    samples.json    the sample cards, random and rare mixed and shuffled: recording, video time, boss, fight, move and
                    which hit, without the group or any answer (served)
m8_label.py serves the page; the owner's labels go to segments_truth.csv and samples_truth.csv in <out dir>.

score writes report.md: on its first run it keeps the labels as *_blind.csv (the blind labels, never changed); later runs
score both the blind labels and the current (rechecked) ones.

A measurement unit is one hit of the program (Fight.hits), or several of one occurrence and animation whose windows open
within UNIT_S of each other (a blade and the shockwave it throws two frames later), which the video cannot tell apart.
"""
import csv
import json
import math
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "analysis"))
from sekiro_analysis.gamelog import attribution as fa, bosses, fights  # noqa: E402

UNIT_S = 0.1                    # hits of one occurrence and animation opening this close are one unit
SEGMENT_S = 60.0
MELEE_SLACK = 0.25              # a mark matches a melee unit from this long before its window to this long after it
SHOT_BEFORE, SHOT_AFTER = 0.1, fa.BULLET_FLIGHT     # ... a projectile unit from before its shot to after it
EDGE_S = 0.25                   # unmatched marks and units this close to a segment's edge are left out
JUDGEABLE_MIN = 90              # of the random 100: fewer judgeable ones and the result is "evidence insufficient"
BAR = 0.90
REAL = ("damage", "posture_break", "death", "both_recoil")
RESPONSES = ["deflect", "guard", "mikiri", "lightning", "dodge", "jump", "prosthetic", "attack", "guard_up", "none",
             "unclear"]
ZH = {"deflect": "弹开", "guard": "格挡", "mikiri": "识破", "lightning": "雷反", "dodge": "垫步", "jump": "跳",
      "prosthetic": "义手忍具", "attack": "进攻", "guard_up": "举刀", "none": "没观察到应对", "unclear": "看不出来",
      "damage": "掉血", "posture_break": "被打崩", "death": "死亡", "both_recoil": "双方震开", "contact": "碰到没掉血",
      "no_contact": "没接触"}
BOSS_ZH = {"genichiro-ashina": "天守阁弦一郎", "isshin-sword-saint": "一心", "genichiro-way-of-tomoe": "巴流弦一郎",
           "owl-father": "义父"}


def git(*args):
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True).stdout.strip()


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


def build_units(config):
    units, fight_list = [], []
    for rec in config["recordings"]:
        shift = shift_of(rec)
        for slug in rec["bosses"]:
            boss = bosses.get(slug)
            zh = {m["slug"]: m["zh"] for m in fa.tables(boss).moves}
            for fi, f in enumerate(fights.analyze(rec["log"], boss), 1):
                fight_list.append({"recording": rec["name"], "boss": slug, "fight": fi,
                                   "video_start": f.start_s + shift, "video_end": f.start_s + f.duration_s + shift})
                groups = []
                for h in sorted(f.hits, key=lambda h: h.time_s):
                    g = groups[-1] if groups else None
                    if g and g[0].occurrence == h.occurrence and g[0].animation == h.animation and \
                            h.time_s - g[0].time_s <= UNIT_S:
                        g.append(h)
                    else:
                        groups.append([h])
                for g in groups:
                    o = f.occurrences[g[0].occurrence]
                    response, outcomes = unit_answer(g)
                    units.append({
                        "id": len(units), "recording": rec["name"], "boss": slug, "fight": fi,
                        "occurrence": g[0].occurrence, "animation": g[0].animation,
                        "numbers": [h.number for h in g], "kinds": [h.kind for h in g],
                        "video_t0": min(h.time_s for h in g) + f.start_s + shift,
                        "video_t1": max(h.end_s for h in g) + f.start_s + shift,
                        "melee": [[h.time_s + f.start_s + shift, h.end_s + f.start_s + shift] for h in g if h.kind != "bullet"],
                        "shots": [h.time_s + f.start_s + shift for h in g if h.kind == "bullet"],
                        "move": "、".join(zh.get(m, m) for m in o.moves), "response": response, "outcomes": outcomes,
                        "flags": sorted({x for h in g for x in h.flags})})
    return units, fight_list


def describe(u):
    kind = {"attack": "刀", "bullet": "射击"}
    parts = "、".join(str(n) for n in u["numbers"])
    kinds = "+".join(dict.fromkeys(kind[k] for k in u["kinds"]))
    anim = f"a100_{u['animation'] % 100_000_000:06d}" if u["animation"] >= 100_000_000 else str(u["animation"])
    return f"{anim} 第 {parts} 下（{kinds}）"


def prepare(config_path, out):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    units, fight_list = build_units(config)
    rng = random.Random(config["seed"])
    eligible = [f for f in fight_list if f["video_end"] - f["video_start"] > SEGMENT_S]
    chosen = eligible if config["segments"] >= len(eligible) else rng.sample(eligible, config["segments"])
    segments = []
    for f in chosen:
        start = rng.uniform(f["video_start"], f["video_end"] - SEGMENT_S)
        segments.append({"id": len(segments) + 1, "recording": f["recording"], "boss": f["boss"], "fight": f["fight"],
                         "boss_zh": BOSS_ZH[f["boss"]], "video_start": round(start, 3),
                         "video_end": round(start + SEGMENT_S, 3)})
    in_segment = {u["id"] for u in units for s in segments if u["recording"] == s["recording"] and
                  s["video_start"] <= u["video_t0"] < s["video_end"]}
    pool = [u for u in units if u["id"] not in in_segment]
    picked = rng.sample(pool, min(config["random"], len(pool)))
    key = [{"unit": u["id"], "group": "random"} for u in picked]
    taken = {u["id"] for u in picked}
    for cls, n in config.get("rare", {}).items():
        have = sum(1 for u in picked if u["response"] == cls)
        more = [u for u in pool if u["response"] == cls and u["id"] not in taken]
        extra = rng.sample(more, min(max(0, n - have), len(more)))
        key += [{"unit": u["id"], "group": f"rare:{cls}"} for u in extra]
        taken |= {u["id"] for u in extra}
    rng.shuffle(key)
    by_id = {u["id"]: u for u in units}
    samples = []
    for i, k in enumerate(key, 1):
        u = by_id[k["unit"]]
        k["sample"] = f"S{i:03d}"
        samples.append({"id": k["sample"], "recording": u["recording"], "boss_zh": BOSS_ZH[u["boss"]], "fight": u["fight"],
                        "video_t0": round(u["video_t0"], 3), "video_t1": round(u["video_t1"], 3), "move": u["move"],
                        "hit": describe(u)})
    manifest = {"repository_commit": git("rev-parse", "HEAD"),
                "plan_commit": git("log", "-1", "--format=%H", "--", "research/failure_attribution/plan_m8.md"),
                "seed": config["seed"], "config": config, "units": len(units), "segments": len(segments),
                "samples": len(samples), "groups": dict(Counter(k["group"] for k in key))}
    for name, data in (("manifest", manifest), ("units", units), ("key", key), ("segments", segments),
                       ("samples", samples)):
        (out / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(units)} units; {len(segments)} segments ({sum(1 for _ in in_segment)} units in them); "
          f"{len(samples)} samples {manifest['groups']}; commit {manifest['repository_commit'][:7]}")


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


def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - r) / d, (c + r) / d)


def read_csv(path):
    return list(csv.DictReader(open(path, encoding="utf-8"))) if path.exists() else []


def score_once(out, segments, units, key, seg_rows, sample_rows, title):
    by_id = {u["id"]: u for u in units}
    lines = [f"## {title}", ""]
    confusion = Counter()
    seen_units = set()
    # segments
    lines += ["### 连续段", "", "| 段 | 你标的 | 程序的 | 对上 | 漏报 | 多报 | 重复 | 不确定有没有 | 边界不计 | 时间差中位数 | 对上的应对准确率 |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in segments:
        marks = sorted(({"video_t": float(r["video_t"]), "type": r["type"], "response": r["response"],
                         "outcomes": r["outcomes"], "uncertain": r["uncertain"] == "1"}
                        for r in seg_rows if r["segment"] == str(s["id"])), key=lambda x: x["video_t"])
        us = sorted((u for u in units if u["recording"] == s["recording"] and
                     s["video_start"] <= u["video_t0"] < s["video_end"]), key=lambda u: u["video_t0"])
        pairs = match(marks, us)
        pm, pu = {i for i, _ in pairs}, {j for _, j in pairs}
        edge = lambda t: t - s["video_start"] < EDGE_S or s["video_end"] - t < EDGE_S
        uncertain = [i for i, mk in enumerate(marks) if mk["uncertain"]]
        missed = [i for i, mk in enumerate(marks) if i not in pm and not mk["uncertain"] and not edge(mk["video_t"])]
        extra = [j for j, u in enumerate(us) if j not in pu and not edge(u["video_t0"])]
        dup = [j for j in extra if any(us[k]["occurrence"] == us[j]["occurrence"] and
                                       abs(us[k]["video_t0"] - us[j]["video_t0"]) <= MELEE_SLACK for k in pu)]
        edge_n = sum(1 for i, mk in enumerate(marks) if i not in pm and edge(mk["video_t"])) + \
            sum(1 for j, u in enumerate(us) if j not in pu and edge(u["video_t0"]))
        good = [(i, j) for i, j in pairs if not marks[i]["uncertain"]]
        judged = [(i, j) for i, j in good if marks[i]["response"] not in ("unsure", "")]
        right = sum(1 for i, j in judged if marks[i]["response"] == us[j]["response"])
        for i, j in judged:
            confusion[(marks[i]["response"], us[j]["response"])] += 1
            seen_units.add(us[j]["id"])
        diffs = sorted(abs(marks[i]["video_t"] - us[j]["video_t0"]) for i, j in pairs)
        med = f"{diffs[len(diffs) // 2]:.2f} 秒" if diffs else "—"
        lines.append(f"| {s['id']} | {len(marks)} | {len(us)} | {len(pairs)} | {len(missed)} | {len(extra) - len(dup)} | "
                     f"{len(dup)} | {len(uncertain)} | {edge_n} | {med} | {right}/{len(judged)} |")
    lines.append("")
    # samples
    labels = {r["sample"]: r for r in sample_rows}
    groups = {k["sample"]: k for k in key}
    rand = [k for k in key if k["group"] == "random"]
    judged, wrong = [], []
    for k in rand:
        r = labels.get(k["sample"])
        if not r or r["response"] == "unsure":
            continue
        u = by_id[k["unit"]]
        judged.append((k, r, u))
        if u["id"] not in seen_units:
            confusion[(r["response"], u["response"])] += 1
            seen_units.add(u["id"])
    right = [x for x in judged if x[1]["response"] == x[2]["response"]]
    unlabeled = sum(1 for k in rand if k["sample"] not in labels)
    unsure = sum(1 for k in rand if labels.get(k["sample"], {}).get("response") == "unsure")
    lo, hi = wilson(len(right), len(judged))
    acc = len(right) / len(judged) if judged else 0.0
    need = min(JUDGEABLE_MIN, math.ceil(len(rand) * JUDGEABLE_MIN / 100))
    verdict = "证据不足（能判断的不够）" if len(judged) < need else ("达标" if acc >= BAR else "未达标")
    lines += ["### 随机样本（达标条件）", "",
              f"- 抽了 {len(rand)} 个；你能判断的 {len(judged)} 个，看不清 {unsure} 个，还没标 {unlabeled} 个（至少要 {need} 个能判断）。",
              f"- 应对准确率：{len(right)}/{len(judged)} = {acc:.4f}（不四舍五入看是否 ≥ {BAR}），Wilson 95% 区间 {lo:.3f}–{hi:.3f}。**{verdict}**。"]
    out_judged = [(k, r, u) for k, r, u in judged if r["outcomes"] != "unsure"]
    out_right = sum(1 for k, r, u in out_judged if sorted(x for x in r["outcomes"].split() if x) == u["outcomes"])
    lines.append(f"- 结果准确率（完整集合）：{out_right}/{len(out_judged)}。")
    wrongs = [(k, r, u) for k, r, u in judged if r["response"] != u["response"]]
    if wrongs:
        lines += ["", "不一致的：", "", "| 样本 | 录像 | 招式 | 你标的 | 程序的 | 程序的结果 | 你标的结果 | 注 |", "|---|---|---|---|---|---|---|---|"]
        for k, r, u in wrongs:
            lines.append(f"| {k['sample']} | {mmss(u['video_t0'])} | {u['move']} {describe(u)} | {ZH.get(r['response'], r['response'])} | "
                         f"{ZH[u['response']]} | {'、'.join(ZH[x] for x in u['outcomes'])} | "
                         f"{'、'.join(ZH.get(x, x) for x in r['outcomes'].split())} | {r.get('note', '')} |")
    lines.append("")
    # rare
    lines += ["### 稀有类（只报精确率）", "", "| 类 | 程序说是这一类的 | 你也标这一类 | 看不清 |", "|---|---|---|---|"]
    for cls in RESPONSES:
        ks = [k for k in key if by_id[k["unit"]]["response"] == cls and labels.get(k["sample"])]
        if not ks or not any(k["group"].startswith("rare") for k in key if by_id[k["unit"]]["response"] == cls):
            continue
        same = sum(1 for k in ks if labels[k["sample"]]["response"] == cls)
        uns = sum(1 for k in ks if labels[k["sample"]]["response"] == "unsure")
        lines.append(f"| {ZH[cls]} | {len(ks)} | {same} | {uns} |")
    lines.append("")
    # confusion
    lines += ["### 混淆矩阵（行：你标的；列：程序的；随机样本和连续段里对上的，同一单位只算一次）", ""]
    cols = [c for c in RESPONSES if any(c == p for (_, p) in confusion)]
    rows_ = [c for c in RESPONSES if any(c == t for (t, _) in confusion)]
    lines += ["| 你 \\ 程序 | " + " | ".join(ZH[c] for c in cols) + " |", "|---|" + "---|" * len(cols)]
    for t in rows_:
        lines.append(f"| {ZH[t]} | " + " | ".join(str(confusion.get((t, p), "")) for p in cols) + " |")
    lines.append("")
    flags = Counter(x for u in units for x in u["flags"])
    lines += [f"程序说\"看不出来\"的单位：{sum(1 for u in units if u['response'] == 'unclear')}；"
              f"带\"未知动画\"标记的单位：{flags.get('unknown', 0)}（全部 {len(units)} 个单位）。", ""]
    return lines


def mmss(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def score(out):
    out = Path(out)
    load = lambda name: json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
    manifest, units, key, segments = load("manifest"), load("units"), load("key"), load("segments")
    for name in ("segments_truth", "samples_truth"):
        blind = out / f"{name}_blind.csv"
        if not blind.exists() and (out / f"{name}.csv").exists():
            blind.write_bytes((out / f"{name}.csv").read_bytes())
    lines = ["# M8 测量结果", "",
             f"代码 `{manifest['repository_commit'][:10]}`，测量规则 `{manifest['plan_commit'][:10]}`，种子 {manifest['seed']}；"
             f"{manifest['units']} 个测量单位，{manifest['segments']} 段，{manifest['samples']} 个样本 {manifest['groups']}。", ""]
    lines += score_once(out, segments, units, key, read_csv(out / "segments_truth_blind.csv"),
                        read_csv(out / "samples_truth_blind.csv"), "盲标")
    if (out / "segments_truth.csv").exists() or (out / "samples_truth.csv").exists():
        lines += score_once(out, segments, units, key, read_csv(out / "segments_truth.csv"),
                            read_csv(out / "samples_truth.csv"), "复核后")
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("wrote", out / "report.md")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 3 or sys.argv[1] not in ("prepare", "score"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "prepare":
        prepare(sys.argv[2], sys.argv[3])
    else:
        score(sys.argv[2])
