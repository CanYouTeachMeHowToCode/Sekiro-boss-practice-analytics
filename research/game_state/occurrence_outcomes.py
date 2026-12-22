"""How each move occurrence went, from its strikes (M8 product plan, item 6: the handover to M7). A draft for the owner's
decisions, not M7's definition: it sorts every occurrence of the logs at hand into the outcomes below, says where in a
move a failure began, and sets the candidate success rates beside M6's hit rate.

Outcomes of an occurrence, from its strikes (Fight.hits with its index), first that applies:
  failed      one of its strikes caused a failure
  punished    its strikes only hit Wolf while a posture break by another move still staggered him: attribution.merge()
              folds those into that break's failure, which is the breaking move's, so they are no failure of this move
  unverified  a strike the evidence leaves open (response unclear, a re-press nothing settled, an animation the class
              table lacks)
  handled     every strike that met Wolf was settled by the game (deflect, guard, Mikiri, lightning), none at a cost;
              split into perfect (no guard) and guarded
  met         a strike met Wolf at no cost with no verdict of the game (Isshin's phase-2 opening spin, Owl's stomp)
  avoided     no strike met Wolf, and he had stepped or jumped (inferred: the program reads his last action)
  not_reached no strike met Wolf, and he had not stepped or jumped

Usage (the research venv, from a checkout; the logs as for regress_hits.py):
    python -I occurrence_outcomes.py [--logs <list.txt>] [--exclude <text> ...] [--json <out.json>]
"""
import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import regress_hits as rh  # noqa: E402  (log_paths, content, SLUGS, REPO)

VERDICTS = {"deflect", "guard", "mikiri", "lightning"}
AVOIDS = {"dodge", "jump"}
OUTCOMES = ("failed", "punished", "unverified", "handled_perfect", "handled_guarded", "met", "avoided", "not_reached")
FIRST_PRESS = 50203000                       # the guard raised by a first press; 50203005-7 pressed again soon after


def unverified(h):
    return h.response == "unclear" or h.repress == "unsettled" or "unknown" in h.flags


def met(h):
    return "no_contact" not in h.outcomes


def roles(fight, break_with):
    """{hit index: "cause" or "punish"} for the hits linked to a failure: a hit met after a posture break of its failure
    (more than break_with after it) was taken while Wolf was staggered; every other linked hit caused it."""
    out = {}
    for f in fight.failures:
        breaks = [t for kind, t in f.events if kind == "posture_break"]
        tb = min(breaks) if breaks else None
        for i in f.hits:
            h = fight.hits[i]
            t = h.contact_s if h.contact_s is not None else h.time_s
            out[i] = "punish" if tb is not None and t > tb + break_with + 1e-6 else "cause"
    return out


def outcome(hits, role):
    """The occurrence's outcome (module docstring) from its strikes [(index, hit)] in time order."""
    if any(role.get(i) == "cause" for i, _ in hits):
        return "failed"
    if any(role.get(i) == "punish" for i, _ in hits):
        return "punished"
    if any(unverified(h) for _, h in hits):
        return "unverified"
    touched = [h for _, h in hits if met(h)]
    if touched:
        if all(h.response in VERDICTS for h in touched):
            return "handled_guarded" if any(h.response == "guard" for h in touched) else "handled_perfect"
        return "met"
    return "avoided" if any(h.response in AVOIDS for _, h in hits) else "not_reached"


def label(hits, k):
    """The page's name of the k-th strike of an occurrence: Strike n or Shot n, counted by kind (utils/hits.ts)."""
    kind = hits[k][1].kind
    n = sum(1 for _, h in hits[:k + 1] if h.kind == kind)
    return ("发" if kind == "bullet" else "下", n)


def collect(paths):
    sys.path.insert(0, str(rh.REPO / "analysis"))
    from sekiro_analysis.gamelog import VERSION, attribution, bosses, fights
    names = {}
    for slug in rh.SLUGS:
        for m in attribution._tables(bosses.get(slug)).moves:
            names[(slug, m["slug"])] = m["zh"]
    entities = {slug: set(bosses.get(slug).characters) for slug in rh.SLUGS}
    rows, seen, logs = [], set(), 0
    for p in paths:
        digest, head, ents = rh.content(p)
        if digest in seen or "t_perf" not in head:
            continue
        seen.add(digest)
        logs += 1
        for slug in rh.SLUGS:
            if not ents & entities[slug]:
                continue
            for n, f in enumerate(fights.analyze(p, slug)):
                rows.append((f"{Path(p).name}#{digest[:8]}", slug, n, f))
    return VERSION, attribution.BREAK_WITH, names, logs, rows


def study(rows, break_with, names):
    occ = []           # one dict per occurrence
    strikes = []       # one dict per strike linked to a failure as its cause, with where it fell
    guards = []        # the press behind every verdict strike
    dangling = 0       # failures with no strike that caused them
    for log, slug, n, f in rows:
        role = roles(f, break_with)
        caused = {i for i, r in role.items() if r == "cause"}
        dangling += sum(1 for x in f.failures if not set(x.hits) & caused)
        by_occ = defaultdict(list)
        for i, h in enumerate(f.hits):
            by_occ[h.occurrence].append((i, h))
        for k, o in enumerate(f.occurrences):
            hits = sorted(by_occ.get(k, []), key=lambda ih: ih[1].time_s)
            move = o.moves[0] if len(o.moves) == 1 else None
            name = names.get((slug, move), move) if move else "（招式不确定）"
            res = outcome(hits, role) if hits else "no_strike"
            d = {"log": log, "boss": slug, "fight": n, "start_s": round(o.start_s, 2), "move": move, "name": name,
                 "m6_hit": o.hit, "outcome": res, "strikes": len(hits),
                 "detail": [[round(h.time_s, 2), h.animation, h.response, list(h.outcomes), role.get(i), h.repress,
                             list(h.flags)] for i, h in hits]}
            occ.append(d)
            if res == "failed":
                first = next(j for j, (i, _) in enumerate(hits) if role.get(i) == "cause")
                h = hits[first][1]
                before = [x.response if met(x) else f"{x.response}/没碰到" for _, x in hits[:first]]
                strikes.append({**d, "at": first + 1, "label": label(hits, first), "response": h.response,
                                "outcomes": list(h.outcomes), "before": before,
                                "before_handled": bool(before) and all(
                                    (x.response in VERDICTS) or not met(x) for _, x in hits[:first])})
        for h in f.hits:
            if h.response in ("deflect", "guard") and not unverified(h):
                guards.append({"response": h.response, "press": h.press, "press_s": h.press_s,
                               "window": h.press_window, "repress": h.repress})
    return occ, strikes, guards, dangling


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "—"


def report(version, logs, rows, occ, strikes, guards, dangling, top=12):
    out = []
    w = out.append
    total = Counter(o["outcome"] for o in occ)
    w(f"分析版本 {version}；日志 {logs} 份，战斗 {len(rows)} 场，出招 {len(occ)} 次，"
      f"逐击 {sum(o['strikes'] for o in occ)} 下；没有一下也没有的出招 {total['no_strike']} 次；"
      f"找不到起因那一下的失败 {dangling} 次。")
    w("")
    w("## 出招的结果（全部）")
    w("| 结果 | 次数 | 占 |")
    w("|---|---|---|")
    for k in OUTCOMES:
        w(f"| {k} | {total[k]} | {pct(total[k], len(occ))} |")
    w("")
    w("## M6 命中 和 逐击失手")
    cross = Counter((o["m6_hit"], o["outcome"] == "failed") for o in occ)
    w("| | 逐击失手 | 不是失手 |")
    w("|---|---|---|")
    w(f"| M6 命中 | {cross[(True, True)]} | {cross[(True, False)]} |")
    w(f"| M6 没命中 | {cross[(False, True)]} | {cross[(False, False)]} |")
    odd = Counter(o["outcome"] for o in occ if o["m6_hit"] and o["outcome"] != "failed")
    w(f"M6 命中但不是失手的出招，逐击结果：{dict(odd)}")
    odd2 = Counter((o["move"] is None) for o in occ if not o["m6_hit"] and o["outcome"] == "failed")
    w(f"逐击失手但 M6 没命中：招式不确定 {odd2[True]} 次，招式确定 {odd2[False]} 次")
    w("")
    w("## 每招（出招最多的）")
    w("| Boss | 招式 | 来了 | M6 命中率 | 失手 | 完美化解 | 格挡化解 | 躲开（推断） | 没碰到 | 连带 | 待核 | 化解率（只算游戏判定） | 化解率（加上躲开） |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    per = defaultdict(Counter)
    for o in occ:
        c = per[(o["boss"], o["name"])]
        c["n"] += 1
        c["m6"] += o["m6_hit"]
        c[o["outcome"]] += 1
    for (boss, name), c in sorted(per.items(), key=lambda kv: -kv[1]["n"])[:top]:
        handled = c["handled_perfect"] + c["handled_guarded"]
        w(f"| {boss} | {name} | {c['n']} | {pct(c['m6'], c['n'])} | {c['failed']} | {c['handled_perfect']} | "
          f"{c['handled_guarded']} | {c['avoided']} | {c['not_reached']} | {c['punished']} | {c['unverified']} | "
          f"{pct(handled, handled + c['failed'])} | {pct(handled + c['avoided'], handled + c['avoided'] + c['failed'])} |")
    w("")
    w("## 失手从哪一下开始")
    at = Counter(s["at"] for s in strikes)
    many = [s for s in strikes if s["strikes"] > 1]
    w(f"失手的出招 {len(strikes)} 次；只有一下的 {len(strikes) - len(many)} 次；多下的 {len(many)} 次，其中从第 1 下就失手 "
      f"{sum(1 for s in many if s['at'] == 1)} 次，前面几下都化解或没碰到、后面才失手 "
      f"{sum(1 for s in many if s['before_handled'])} 次。")
    w(f"起因那一下在出招里的位置：{dict(sorted(at.items()))}")
    w(f"起因那一下的应对：{dict(Counter(s['response'] for s in strikes).most_common())}")
    w("")
    by_move = defaultdict(list)
    for s in many:
        by_move[(s["boss"], s["name"])].append(s)
    w("| Boss | 招式 | 多下出招里的失手 | 失手那一下 | 那一下的应对 |")
    w("|---|---|---|---|---|")
    for (boss, name), ss in sorted(by_move.items(), key=lambda kv: -len(kv[1]))[:top]:
        where = Counter(f"第 {s['label'][1]} {s['label'][0]}" for s in ss).most_common()
        resp = Counter(s["response"] for s in ss).most_common()
        w(f"| {boss} | {name} | {len(ss)} | {'、'.join(f'{k} ×{v}' for k, v in where)} | "
          f"{'、'.join(f'{k} ×{v}' for k, v in resp)} |")
    w("")
    w("## 弹开和格挡背后的按键")
    for resp in ("deflect", "guard"):
        g = [x for x in guards if x["response"] == resp]
        first = [x for x in g if x["press"] == FIRST_PRESS]
        again = [x for x in g if x["press"] not in (None, FIRST_PRESS)]
        closed = [x for x in first if x["window"] is False]
        secs = [x["press_s"] for x in first if x["press_s"] is not None]
        q = statistics.quantiles(secs, n=4) if len(secs) >= 4 else None
        w(f"- {resp} {len(g)} 下：第一次按 {len(first)}（窗口已过 {len(closed)}）、连按 {len(again)}、没有按键记录 "
          f"{sum(1 for x in g if x['press'] is None)}、同帧补按 {sum(1 for x in g if x['repress'])}；第一次按到碰到的秒数 "
          f"四分位 {[round(v, 3) for v in q] if q else '—'}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--logs", help="a local list of log paths or globs (regress_hits.py)")
    ap.add_argument("--exclude", nargs="*", default=[], help="leave out paths holding any of these texts")
    ap.add_argument("--json", help="write every occurrence and failed strike here")
    ap.add_argument("--top", type=int, default=12)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    version, break_with, names, logs, rows = collect(rh.log_paths(args.logs, args.exclude))
    occ, strikes, guards, dangling = study(rows, break_with, names)
    print(report(version, logs, rows, occ, strikes, guards, dangling, args.top))
    if args.json:
        Path(args.json).write_text(json.dumps({"analysis": version, "occurrences": occ, "failed": strikes},
                                              ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
