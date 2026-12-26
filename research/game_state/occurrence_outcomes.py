"""M7 handover. Study occurrences from M8 hits, retaining the raw facts, the
separate M6 hit counts and the evidence for each M7 decision. Research only.
By default read the four public fixtures. Never include unreleased blind sets.
Usage: python -I occurrence_outcomes.py [--logs <list.txt>] [--exclude <text> ...] [--json <out.json>] [--audit-presses]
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

sys.path.insert(0, str(rh.REPO / "analysis"))
from sekiro_analysis.gamelog.m7_rules import (  # noqa: E402  (the rules m7-e-v1, shared with the site)
    OUTCOMES, assess_met, failure_detail, focus, label, outcome, position_counts,
    rate_allowed, rate_counts, roles, unverified,
)

# The guard raise behind a deflect or a guard (Hit.press: an animation of responses.PRESSES, wolf_presses.csv, as
# press_before() picks it), by its animation alone: no intent is read into it (owner, 2026-12-22). The classes do not
# overlap. first and reraise both open the full 0.2 s window and are taken together for timing, counted apart;
# repeated (pressed again soon after: windows 0.1, 0.067 s, then none) is the only penalized class; followup (299060,
# pressed within 0.3 s of a deflect or guard) is a protected follow-up press, never counted as repeated.
PRESS_CLASSES = {
    "first": {50203000},                                    # StandToDeflectGuard
    "reraise": {50203002},                                  # StandToDeflectGuard1Reverse
    "repeated": {50203005, 50203006, 50203007},             # StandToDeflectGuard2-4
    "followup": {299060},                                   # AddHardDeflectGuard
    "after_hit": {50206200, 50206201, 50206202, 50206203},  # StandHitToDeflectGuard, StandDeflectGuardFromDamage_B/L/R
    "moving": {50203001, 50203100, 50203300, 50203400},     # from a sprint, crouching, falling, from the grapple
    "umbrella": {76405010, 76405011, 76405012, 76405060, 76421000, 76421040},   # the Loaded Umbrella's guard starts
}
PRESS_KINDS = (*PRESS_CLASSES, "none", "unknown")
FULL_WINDOW = ("first", "reraise")


def press_kind(press):
    """The class of a guard raise (PRESS_KINDS): none without one, unknown for an animation PRESS_CLASSES lacks."""
    if press is None:
        return "none"
    return next((k for k, anims in PRESS_CLASSES.items() if press in anims), "unknown")


def presses(hits):
    """The press records of the deflects and guards the game settled (unverified ones left out)."""
    return [{"response": h.response, "press": h.press, "press_s": h.press_s, "window": h.press_window,
             "repress": h.repress} for h in hits if h.response in ("deflect", "guard") and not unverified(h)]


def press_counts(records):
    """Press records counted by PRESS_KINDS (they add up to total), with the animations of each class; for the full
    0.2 s window (FULL_WINDOW), the raises whose window had closed by class and the seconds from the press; and the
    presses in the hit's frame (repress: a cross-count over every class)."""
    kinds = Counter(press_kind(r["press"]) for r in records)
    ids = defaultdict(Counter)
    for r in records:
        if r["press"] is not None:
            ids[press_kind(r["press"])][r["press"]] += 1
    full = [r for r in records if press_kind(r["press"]) in FULL_WINDOW]
    return {"total": len(records), "kinds": {k: kinds[k] for k in PRESS_KINDS},
            "ids": {k: dict(v) for k, v in ids.items()}, "unknown_ids": dict(ids.get("unknown", {})),
            "closed": {k: sum(1 for r in full if press_kind(r["press"]) == k and r["window"] is False) for k in FULL_WINDOW},
            "full_window_s": [r["press_s"] for r in full if r["press_s"] is not None],
            "repress": sum(1 for r in records if r["repress"])}


def missing_guard(timeline, t, rs):
    """The last relevant *observed* event, never an inference about holding the button."""
    for ts, anim in reversed(timeline):
        if ts > t + rs.FRAME / 2:
            continue
        if anim in rs.RELEASES:
            return "release"
        if anim in rs.PRESSES:
            return "outside_lookback" if ts <= t - rs.PRESS_LOOKBACK else "mismatch"
    return "no_raise_observed"


def audit_presses(path, boss, analyzed, audit):
    """Replay only anomalies on the same fight's raw clock. Do not classify an
    ambiguous frame by proximity or overwrite the settled M8 verdict."""
    from sekiro_analysis.gamelog import fights, responses as rs

    def relevant(h):
        if unverified(h):
            return False
        if h.response == "guard":
            return h.press is None
        return h.response == "deflect" and h.press_window is False and press_kind(h.press) in FULL_WINDOW

    selected = [(f, [h for h in f.hits if relevant(h)]) for f in analyzed]
    if not any(hits for _, hits in selected):
        return
    frames = fights.read_frames(path, boss)
    spans = defaultdict(list)
    for span in fights.split_fights(frames, boss):
        start, end = span["start"], span["end"]
        spans[round(frames[start][0], 3)].append((start, end))
    for f, hits in selected:
        if not hits:
            continue
        candidates = spans[f.start_s]
        clock = defaultdict(list)
        if len(candidates) == 1:
            start, end = candidates[0]
            for i in range(start, end):
                t = frames[i][0]
                clock[round(t - frames[start][0], 3)].append(t)
            timeline = rs.wolf_timeline(frames, start, end, layers=True)
            times = [ts for ts, _ in timeline]
        for h in hits:
            record = {"response": h.response, "kind": press_kind(h.press), "reason": "unmatched_frame"}
            audit.append(record)
            if len(clock[h.contact_s]) != 1:
                continue
            t = clock[h.contact_s][0]
            press, _ = rs.press_before(timeline, times, t)
            if press is None and h.press is None:
                record["reason"] = missing_guard(timeline, t, rs)
            elif (press and press[0] == h.press and press[2] is False
                  and round(t - press[1], 3) == h.press_s):
                elapsed = t - press[1]
                upper = rs.PRESSES[h.press][1] + rs.FRAME
                record.update(reason="closed", elapsed_ms=round(elapsed * 1000, 4),
                              over_ms=round((elapsed - upper) * 1000, 4))
            else:
                record["reason"] = "mismatch"


def audit_text(records):
    lines = ["## 按键复核（仅作诊断）", ""]

    def span(values):
        lo, hi = min(values), max(values)
        return f"{lo:g}–{hi:g}" if lo != hi else f"{lo:g}"

    for kind, title in zip(FULL_WINDOW, ("首次举刀", "再举刀")):
        group = [r for r in records if r["kind"] == kind]
        matched = [r for r in group if r["reason"] == "closed"]
        lines.append(f"{title}窗口外弹开 {len(group)} 下，能按原时钟复核 {len(matched)} 下。")
        if matched:
            elapsed = [r["elapsed_ms"] for r in matched]
            over = [r["over_ms"] for r in matched]
            lines.append(f"间隔 {span(elapsed)} 毫秒，超过含一帧余量的上限 "
                         f"{span(over)} 毫秒。")
    missing = [r for r in records if r["response"] == "guard"]
    reasons = {"release": "最近是松开", "outside_lookback": "最近举刀超出回溯范围",
               "no_raise_observed": "本场此前未见举刀", "mismatch": "复核不符", "unmatched_frame": "无法定位接触帧"}
    counts = breakdown(Counter(reasons[r["reason"]] for r in missing))
    lines.append(f"无按键记录的格挡 {len(missing)} 下。" + (counts if missing else ""))
    return "\n".join(lines)


def collect(paths, audit=None):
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
            analyzed = fights.analyze(p, slug)
            if audit is not None:
                audit_presses(p, bosses.get(slug), analyzed, audit)
            for n, f in enumerate(analyzed):
                rows.append((f"{Path(p).name}#{digest[:8]}", slug, n, f))
    return VERSION, attribution.BREAK_WITH, names, logs, rows


def study(rows, break_with, names):
    occ = []           # one dict per occurrence
    strikes = []       # one per failed occurrence, including all its causes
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
            res = outcome(hits, role)
            evaluation, evidence = assess_met(slug, move, hits) if res == "met" else (res, [])
            d = {"log": log, "boss": slug, "fight": n, "start_s": round(o.start_s, 2), "move": move, "name": name,
                 "m6_hit": o.hit, "outcome": res, "m7": evaluation, "met_hits": evidence, "strikes": len(hits),
                 "detail": [[round(h.time_s, 2), h.animation, h.response, list(h.outcomes), role.get(i), h.repress,
                             list(h.flags)] for i, h in hits]}
            occ.append(d)
            if res == "failed":
                strikes.append({**d, **failure_detail(hits, role)})
        guards += presses(f.hits)
    return occ, strikes, guards, dangling


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "—"


def rate_text(counts):
    a, b = rate_counts(counts)
    return f"{100 * a / b:.1f}%" if rate_allowed(counts) else "—"


def where(key):
    return f"第 {key[1]} {key[0]}" if key else "位置待核"


def response_text(strike):
    if strike["source"] == "unverified":
        return "待核"
    note = "（推断）" if strike["source"] == "inferred" else "（判定）"
    names = {"deflect": "弹开", "guard": "格挡", "mikiri": "识破", "lightning": "雷反", "dodge": "垫步",
             "jump": "跳", "attack": "进攻", "guard_up": "举刀", "none": "未观察到应对",
             "prosthetic": "义手忍具", "combat_art": "战技"}
    return names.get(strike["response"], strike["response"]) + note


def breakdown(counter):
    return "、".join(f"{key} ×{n}" for key, n in counter.most_common()) or "—"


def summary(occ, strikes):
    """Machine-readable counts. A display name need not be unique, and an
    unidentified move cannot receive a rate or a position recommendation."""
    groups, failed = defaultdict(list), defaultdict(list)
    for o in occ:
        groups[o["boss"], o["move"]].append(o)
    for s in strikes:
        failed[s["boss"], s["move"]].append(s)

    def tally(items):
        c = Counter(o["m7"] for o in items)
        a, b = rate_counts(c)
        return {"n": len(items), "m6": sum(o["m6_hit"] for o in items), "counts": c,
                "success": a, "denominator": b, "rate": a / b if rate_allowed(c) else None}

    moves = []
    for key, items in groups.items():
        boss, move = key
        ss = failed[key]
        stats = tally(items)
        if not move:
            stats["rate"] = None
        positions = position_counts(ss)
        chosen = focus(positions, len(ss)) if move and any(s["strikes"] > 1 for s in ss) else None
        moves.append({"boss": boss, "move": move, "name": items[0]["name"], **stats,
                      "positions": [{"label": label, "count": count} for label, count in positions.most_common()],
                      "unknown_positions": len(ss) - sum(positions.values()),
                      "focus": chosen, "focus_count": positions[chosen] if chosen else 0,
                      "responses": Counter(f"{where(s['label'])} {response_text(s)}" for s in ss)})
    changed = sum(s["at"] is not None and s["at"] != min(c["at"] for c in s["causes"]) for s in strikes)
    return {"rule": "m7-e-v1", "all": tally(occ), "moves": sorted(moves, key=lambda x: -x["n"]),
            "first_changed": changed, "unknown_positions": sum(s["at"] is None for s in strikes),
            "multiple_causes": sum(len(s["causes"]) > 1 for s in strikes),
            "before_handled": sum(s["before_handled"] for s in strikes)}


def report(version, logs, rows, occ, strikes, guards, dangling, top=12):
    out = []
    w = out.append
    total = Counter(o["outcome"] for o in occ)
    w(f"分析版本 {version}，日志 {logs} 份，战斗 {len(rows)} 场，出招 {len(occ)} 次，"
      f"逐击 {sum(o['strikes'] for o in occ)} 下。无逐击的出招 {total['no_strike']} 次，"
      f"找不到起因那一下的失败 {dangling} 次。")
    w("")
    w("## 按 M8 事实归类（应用方案 E 前）")
    w("")
    w("| 结果 | 次数 | 占 |")
    w("|---|---|---|")
    for k in OUTCOMES:
        w(f"| {k} | {total[k]} | {pct(total[k], len(occ))} |")
    w("")
    w("## M6 命中与逐击失手")
    w("")
    cross = Counter((o["m6_hit"], o["outcome"] == "failed") for o in occ)
    w("| | 逐击失手 | 不是失手 |")
    w("|---|---|---|")
    w(f"| M6 命中 | {cross[(True, True)]} | {cross[(True, False)]} |")
    w(f"| M6 没命中 | {cross[(False, True)]} | {cross[(False, False)]} |")
    odd = Counter(o["outcome"] for o in occ if o["m6_hit"] and o["outcome"] != "failed")
    odd2 = Counter((o["move"] is None) for o in occ if not o["m6_hit"] and o["outcome"] == "failed")
    w("")
    if odd:
        w(f"M6 命中但未失手的出招共 {sum(odd.values())} 次，分别为 {breakdown(odd)}。")
    if odd2:
        w(f"逐击失手但 M6 没命中的出招中，招式不确定 {odd2[True]} 次，招式确定 {odd2[False]} 次。")
    if not odd and not odd2:
        w("M6 命中与逐击失手逐条一致。")
    w("")
    stats = summary(occ, strikes)
    overall = stats["all"]
    c = overall["counts"]
    w("## M7 化解率（含推断的躲开）")
    w("")
    fraction = f"{overall['success']}/{overall['denominator']}" if overall["denominator"] else "—"
    w(f"合计 {fraction}，化解率 {rate_text(c)}。成功含完美 {c['handled_perfect']}、格挡 {c['handled_guarded']}、"
      f"躲开（推断）{c['avoided']}。分母另计失手 {c['failed']}、未化解 {c['unhandled']}。")
    w(f"分母排除无代价接触 {c['neutral']}、接触证据不足 {c['met_unknown']}、没碰到 {c['not_reached']}、"
      f"连带 {c['punished']}、待核 {c['unverified']}、无逐击 {c['no_strike']}。")
    w("无判定接触按该击设计参数分类，实际躯干损失未知。成功加失手不足 5 次或招式不确定时不报该招化解率。")
    w("")
    w("| Boss | 招式 | 来了 | M6 命中（率） | 完美 | 格挡 | 躲开（推断） | 失手 | 未化解 | 无代价 | 证据不足 | 没碰到 | 连带 | 待核 | 无逐击 | 化解率 |")
    w("|" + "---|" * 16)
    for m in stats["moves"][:top]:
        c = m["counts"]
        rate = rate_text(c) if m["rate"] is not None else "—"
        w(f"| {m['boss']} | {m['name']} | {m['n']} | {m['m6']}（{pct(m['m6'], m['n']) if m['move'] else '—'}）| "
          f"{c['handled_perfect']} | {c['handled_guarded']} | "
          f"{c['avoided']} | {c['failed']} | {c['unhandled']} | {c['neutral']} | {c['met_unknown']} | "
          f"{c['not_reached']} | {c['punished']} | {c['unverified']} | {c['no_strike']} | {rate} |")
    w("")
    w("## 失手从哪一下开始")
    w("")
    at = Counter(s["at"] for s in strikes if s["at"] is not None)
    many = [s for s in strikes if s["strikes"] > 1]
    w(f"失手的出招 {len(strikes)} 次，其中多下出招 {len(many)} 次，有多个起因 {stats['multiple_causes']} 次。"
      f"改按接触时间后，首因位置变化 {stats['first_changed']} 次。")
    w(f"首因之前有可核对的击次，且都已化解或没有接触，共 {stats['before_handled']} 次。")
    w(f"按实际接触选首因。按出招顺序的总序分布 {dict(sorted(at.items()))}，位置待核 {stats['unknown_positions']} 次。")
    w(f"刀和射击分别编号，{breakdown(Counter(where(s['label']) for s in strikes))}。")
    w("同一招至少失手 5 次且同一位置严格过半才提示集中位置。每次失手只计一次，JSON 保留全部起因。")
    w("")
    w("| Boss | 招式 | 全部失手 | 首因位置和应对 | 集中位置 |")
    w("|---|---|---|---|---|")
    for m in sorted(stats["moves"], key=lambda m: -m["counts"]["failed"])[:top]:
        n = m["counts"]["failed"]
        if not n:
            break
        note = f"多在{where(m['focus'])}（{m['focus_count']}/{n}）" if m["focus"] else "—"
        w(f"| {m['boss']} | {m['name']} | {n} | {breakdown(m['responses'])} | {note} |")
    w("")
    w("## 弹开和格挡背后的按键")
    w("")
    names = {"first": "首次举刀", "reraise": "再举刀", "repeated": "连按（有惩罚）", "followup": "追按（受保护）",
             "after_hit": "受击后举刀", "moving": "移动中举刀", "umbrella": "伞", "none": "无记录", "unknown": "表里没有"}
    w("按举刀动画分类，不推断意图。各类互斥，合计等于总下数。只有 50203005–50203007 算连按，299060 是受保护的追按。"
      "首次举刀和再举刀都有完整的 0.2 秒窗口，时机合在一起看，次数分开数。同帧补按是跨各类的交叉统计。")
    w("")
    for resp in ("deflect", "guard"):
        c = press_counts([x for x in guards if x["response"] == resp])
        parts = []
        for k in PRESS_KINDS:
            n = c["kinds"][k]
            if not n and k not in ("first", "repeated", "none"):
                continue
            ids = c["ids"].get(k, {})
            detail = f"（{'、'.join(f'{a} ×{m}' for a, m in sorted(ids.items(), key=lambda kv: (-kv[1], kv[0])))}）" \
                if len(ids) > 1 or k == "unknown" else ""
            parts.append(f"{names[k]} {n}{detail}")
        q = statistics.quantiles(c["full_window_s"], n=4) if len(c["full_window_s"]) >= 4 else None
        w(f"- {resp} {c['total']} 下，{'、'.join(parts)}。同帧补按 {c['repress']}。完整窗口（首次 + 再举刀）"
          f"{c['kinds']['first'] + c['kinds']['reraise']} 下，窗口已过 首次 {c['closed']['first']}、再举刀 "
          f"{c['closed']['reraise']}，按下到碰到的秒数四分位 {[round(v, 3) for v in q] if q else '—'}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--logs", help="add a local list of paths or globs to the public excerpts (deduplicated)")
    ap.add_argument("--exclude", nargs="*", default=[], help="leave out paths holding any of these texts")
    ap.add_argument("--json", help="write local details, including log identifiers, causes and summary")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--audit-presses", action="store_true", help="check window outliers and missing guards on the original frame clock")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    audit = [] if args.audit_presses else None
    version, break_with, names, logs, rows = collect(rh.log_paths(args.logs, args.exclude), audit=audit)
    occ, strikes, guards, dangling = study(rows, break_with, names)
    print(report(version, logs, rows, occ, strikes, guards, dangling, args.top))
    if audit is not None:
        print()
        print(audit_text(audit))
    if args.json:
        result = {"analysis": version, "m7": summary(occ, strikes), "occurrences": occ, "failed": strikes,
                  "logs": logs, "fights": len(rows), "dangling": dangling,
                  "presses": {r: press_counts([g for g in guards if g["response"] == r]) for r in ("deflect", "guard")}}
        if audit is not None:
            result["press_audit"] = audit
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
