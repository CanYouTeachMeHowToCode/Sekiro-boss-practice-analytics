"""The site's moveset of a boss, rebuilt from the owner-approved action table: the review sheet, and the seed.

Usage: python -I boss_moveset.py <boss> review <out.csv> <out.md>     the sheet the owner reviews, one row per move
       python -I boss_moveset.py <boss> seed <moveset.csv> [--check]  write the approved moves into backend/seed/bosses.json

Reads catalog_data/<boss>.py (names), catalog_data/<boss>_product.py (types, texts, what is dropped), the approved
semantic/<boss>_actions.csv (moves and phases) and the seed. Only this boss is rewritten in the seed; its name, location
and source stay. Every row must be approved (通过) before the seed is written.

- A move that stays keeps its slug, so its attempts stay. RENAMED names the old row a new slug takes over (the Alembic
  migration renames it); with KEEP_TEXTS the new move keeps that row's texts (Isshin), without it not (Owl). A dropped
  move's attempts are moved by the migration; MOVED_OUT lists rows that go to another boss.
- Optional, for a boss whose phases or rows change place (Sword Saint Isshin and the Way of Tomoe Genichiro, 2026-12-07):
  PHASES (number -> English and Chinese name: the boss's phases afterwards), OLD_PHASE (new phase -> the old one, for the
  order), OLD_BOSS (the boss whose rows are the old ones), BOSS_ENTRY and INSERT_BEFORE (a boss the seed does not have
  yet), COPY (slug -> (boss, slug) whose texts, type and source it starts from), SEED_AFTER (a boss whose seed must be
  written first).
- A Chinese name that changed gets name_zh_source "translation". A move whose texts come from another boss's page names
  that page as its source; a move that has no text, or whose source is its boss's, has none.
- In each phase, moves already listed keep their order; moves new to the phase follow, in the table's order.
The owner's marks are read back from the .md and kept on regeneration, by slug.
"""
import csv
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GT = HERE.parent.parent
SEED = GT.parent.parent / "backend/seed/bosses.json"
SLUGS = {"owl_father": "owl-father", "sword_saint_isshin": "isshin-sword-saint", "genichiro_tomoe": "genichiro-way-of-tomoe"}
FIELDS = ("description", "telegraph", "counter", "common_mistakes")
FIELD_ZH = {"description": "描述", "telegraph": "前摇", "counter": "应对", "common_mistakes": "常见失误"}
KEYS = ["id", "name", "name_zh", "name_zh_source", "name_zh_source_url", "move_type", "description", "description_zh",
        "telegraph", "telegraph_zh", "counter", "counter_zh", "common_mistakes", "common_mistakes_zh", "source_name",
        "source_url"]
HEAD = "| 招式 | 审核 | 理由 |"

if len(sys.argv) < 4 or sys.argv[1] not in SLUGS or sys.argv[2] not in ("review", "seed"):
    raise SystemExit(__doc__)
BOSS, MODE = sys.argv[1:3]


def module(name):
    spec = importlib.util.spec_from_file_location(name, HERE / "catalog_data" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


D, P = module(BOSS), module(f"{BOSS}_product")
RENAMED, KEEP_TEXTS, COPY = P.RENAMED, getattr(P, "KEEP_TEXTS", False), getattr(P, "COPY", {})
MOVED_OUT, WHY_RENAMED = getattr(P, "MOVED_OUT", {}), getattr(P, "WHY_RENAMED", {})
seed_text = SEED.read_text(encoding="utf-8")
seed = json.loads(seed_text)
by_id = {b["id"]: b for b in seed}
boss = by_id.get(SLUGS[BOSS])


def rows_of(b):
    out = {}
    for p in (b or {}).get("phases", []):
        for m in p["moves"]:
            out.setdefault(m["id"], m)
    return out


own = rows_of(boss)
site = {**rows_of(by_id.get(getattr(P, "OLD_BOSS", SLUGS[BOSS]))), **own}   # the old rows, and this boss's rows


def status(mark):
    return "不通过" if "❌" in mark else "通过" if "✅" in mark else "待审核"


def copied(slug):
    """The row a COPY move starts from, with the page its texts come from as its source."""
    b, s = COPY[slug]
    r = dict(rows_of(by_id[b])[s])
    if r["source_name"] is None:
        r["source_name"], r["source_url"] = by_id[b]["source_name"], by_id[b]["source_url"]
    return r


def proposed():
    """slug -> (the new seed entry, its phases, {field: (en, zh, why)} of what changed, the entry its texts start from,
    the site's old entry)"""
    phases = {}
    for r in csv.DictReader(open(GT / f"semantic/{D.SLUG}_actions.csv", encoding="utf-8")):
        if r["owner_review"] != "通过":
            raise SystemExit(f"{r['key']} is not approved")
        phases.setdefault(r["move_slug"], set()).update(int(x) for x in r["phases"].split("、"))
    out = {}
    for slug, (zh, en, _, _) in D.MOVES.items():
        old = site.get(RENAMED.get(slug, slug)) if slug not in site or slug in RENAMED else site[slug]
        if slug in RENAMED and old is None and KEEP_TEXTS:
            old = own.get(slug)                                       # already seeded: the row has the new slug
        if slug in COPY:
            carried = copied(slug)
        else:
            carried = None if slug in RENAMED and not KEEP_TEXTS else old   # Owl: a renamed row's old texts are not this move's
        m = {k: None for k in KEYS} | (dict(carried) if carried else {})
        m["id"] = slug
        named = old if slug in RENAMED or slug in site else carried        # the row whose name source it keeps
        if named is None or zh != named["name_zh"]:
            m["name_zh_source"], m["name_zh_source_url"] = "translation", None
        else:
            m["name_zh_source"], m["name_zh_source_url"] = named["name_zh_source"], named["name_zh_source_url"]
        m["name"], m["name_zh"] = en, zh
        m["move_type"] = P.TYPES.get(slug) or m["move_type"]
        if not m["move_type"]:
            raise SystemExit(f"{slug} has no type")
        changed = P.TEXTS.get(slug, {})
        for f, (e, z, _) in changed.items():
            m[f], m[f"{f}_zh"] = e, z
        if slug in P.SOURCES:
            m["source_name"], m["source_url"] = P.SOURCES[slug]
        if COPY or getattr(P, "OLD_BOSS", None):
            home = (getattr(P, "BOSS_ENTRY", None) or boss)
            if not any(m[f] for f in FIELDS) or (m["source_name"], m["source_url"]) == (home["source_name"], home["source_url"]):
                m["source_name"], m["source_url"] = None, None
        out[slug] = (m, sorted(phases[slug]), changed, carried, old)
    return out


moves = proposed()

if MODE == "review":
    out_csv, out_md = sys.argv[3:5]
    if not set(P.DROPPED) | set(MOVED_OUT) <= set(site) or (RENAMED and not set(RENAMED.values()) & set(site)):
        raise SystemExit("the seed already has the new moveset; the sheet shows the change from the old one and is kept as it was")
    kept = {}
    if Path(out_md).exists():
        for ln in open(out_md, encoding="utf-8").read().splitlines():
            m = re.match(r"^\| ([a-z0-9-]+) \|([^|]*)\|([^|]*)\|", ln)
            if m:
                kept[m[1]] = (m[2].strip() or "☐", "" if m[3].strip() in ("", "—") else m[3].strip())
    rows = []
    for slug, (m, phs, changed, carried, old) in moves.items():
        old = old if KEEP_TEXTS else carried               # Owl: the sheet shows a renamed move as new
        parts, evidence = [], []
        if slug in COPY:
            b, s2 = COPY[slug]
            parts.append(("文字", f"沿用 {by_id[b]['name_zh']} 的“{rows_of(by_id[b])[s2]['name_zh']}”"))
        if old is None:
            parts.append(("状态", "新增" + (f";接收旧招 {site[RENAMED[slug]]['name_zh']} 的手动记录" if slug in RENAMED else "")))
        elif (old["name_zh"], old["name"]) != (m["name_zh"], m["name"]):
            parts.append(("原名", f"{old['name_zh']} / {old['name']}"))
        if slug in RENAMED and old is not None and KEEP_TEXTS:
            parts.append(("接收", f"网站原来的“{old['name_zh']}”({RENAMED[slug]})这一行和它的手动记录"))
        base = carried
        if base is not None and base["move_type"] != m["move_type"]:
            parts.append(("原类型", base["move_type"]))
        for f in FIELDS:
            before = base and base[f]
            if f in changed:
                e, z, why = changed[f]
                parts.append((f"{FIELD_ZH[f]}(改前)", f"{base[f + '_zh']} / {base[f]}" if before else "没有"))
                parts.append((f"{FIELD_ZH[f]}(改后)", f"{z} / {e}" if e else "删掉"))
                evidence.append(f"{FIELD_ZH[f]}:{why}")
            elif before:
                parts.append((f"{FIELD_ZH[f]}(不变)", f"{base[f + '_zh']} / {base[f]}"))
        if slug in P.SOURCES:
            evidence.append(f"来源改成 {P.SOURCES[slug][0]}")
        if slug in WHY_RENAMED:
            evidence.insert(0, WHY_RENAMED[slug])
        mark, reason = kept.get(slug, ("☐", ""))
        kind = "新增" if old is None else "改名" if slug in RENAMED and KEEP_TEXTS else "保留"
        rows.append({"key": slug, "character": next(iter(D.CHARACTERS)), "kind": kind,
                     "name_zh": m["name_zh"], "name_en": m["name"], "move_type": m["move_type"],
                     "phases": "、".join(map(str, phs)), "parts": json.dumps(parts, ensure_ascii=False),
                     "evidence": ";".join(evidence), "owner_review": status(mark), "owner_reason": reason, "mark": mark})
    for slug, what in [*P.DROPPED.items(), *MOVED_OUT.items()]:
        mark, reason = kept.get(slug, ("☐", ""))
        rows.append({"key": slug, "character": next(iter(D.CHARACTERS)), "kind": "删掉" if slug in P.DROPPED else "搬走",
                     "name_zh": site[slug]["name_zh"],
                     "name_en": site[slug]["name"], "move_type": "", "phases": "", "parts": "[]", "evidence": what,
                     "owner_review": status(mark), "owner_reason": reason, "mark": mark})
    cols = [k for k in rows[0] if k != "mark"]
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows({k: r[k] for k in cols} for r in rows)

    def cell(x):
        return (str(x) or "—").replace("|", "｜").replace("\n", " ")
    chars = list(D.CHARACTERS)
    md = [f"# {D.TITLE}:网站招式表(第 5 步,待你审核)", "",
          f"由 `scripts/ai/boss_moveset.py` 生成。招式、名字和阶段来自你批准的动作表 `{D.SLUG}_actions.md`;文字规则是你定的({getattr(P, 'RULES_DATE', '2026-12-02')}):"
          "保留的招只改和新定义冲突的地方,你定过的应对写进去,标“建议”的不写。", "",
          f"审核:`python -I research/ground_truth/scripts/ai/catalog_review.py 8765 {BOSS}_moveset`。全部通过后,"
          f"`boss_moveset.py {BOSS} seed` 才会写进 `backend/seed/bosses.json`。", "",
          "| | 合计 | |", "|---|---|---|", f"| 行数 | {len(rows)} | 0 |"]
    for st, mk in (("通过", "✅"), ("不通过", "❌"), ("待审核", "☐")):
        md.append(f"| 审核 {mk} {st} | {sum(r['owner_review'] == st for r in rows)} | 0 |")
    md += ["", HEAD + " 中文名 | 英文名 | 类型 | 阶段 | 内容 | 依据 |", "|---" * 9 + "|"]
    for r in rows:
        body = "<br>".join(f"**{k}** {cell(v)}" for k, v in json.loads(r["parts"]))
        md.append(f"| {r['key']} | {r['mark']} | {r['owner_reason']} | {cell(r['name_zh'])} | {cell(r['name_en'])} | "
                  f"{r['kind']} {cell(r['move_type'])} | {cell(r['phases'])} | {body or '—'} | {cell(r['evidence'])} |")
    open(out_md, "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
    sys.stdout.reconfigure(encoding="utf-8")
    print(len(rows), "rows:", sum(r["kind"] == "保留" for r in rows), "kept,", sum(r["kind"] == "改名" for r in rows), "renamed,",
          sum(r["kind"] == "新增" for r in rows), "new,", len(P.DROPPED), "dropped,", len(MOVED_OUT), "moved out;",
          sum(r["owner_review"] == "通过" for r in rows), "approved")
else:
    table = list(csv.DictReader(open(sys.argv[3], encoding="utf-8")))
    pending = [r["key"] for r in table if r["owner_review"] != "通过"]
    if pending:
        raise SystemExit(f"not approved, decide these first: {', '.join(pending)}")
    if {r["key"] for r in table} != set(moves) | set(P.DROPPED) | set(MOVED_OUT):
        raise SystemExit("the sheet and catalog_data differ: run `review` again")
    after = getattr(P, "SEED_AFTER", None)
    if after and after not in by_id:
        raise SystemExit(f"write the seed of {after} first: it takes texts from this boss's old rows")
    if boss is None:
        boss = dict(P.BOSS_ENTRY, phases=[])
        seed.insert(next(i for i, b in enumerate(seed) if b["id"] == P.INSERT_BEFORE), boss)
    old_phases = {p["phase_number"]: p for p in boss["phases"]}
    new_slug = {v: k for k, v in RENAMED.items()}
    names = getattr(P, "PHASES", {n: (p["name"], p["name_zh"]) for n, p in old_phases.items()})
    # the old phase each new one was, until the seed has the new phases (a later change keeps each phase's own order)
    renumbered = all(old_phases.get(n, {}).get("name") == en for n, (en, _) in names.items())
    old_phase = {} if renumbered else getattr(P, "OLD_PHASE", {})
    phases = []
    for n, (en, zh) in names.items():
        p = {"phase_number": n, "name": en, "name_zh": zh, "moves": []}
        wanted = [s for s, (_, phs, *_) in moves.items() if n in phs]
        before = old_phases.get(old_phase.get(n, n), {"moves": []})["moves"]
        order = [m["id"] if m["id"] in moves else new_slug.get(m["id"], m["id"]) for m in before]   # an old slug a new move
        order = [s for s in dict.fromkeys(order) if s in wanted]                                  # has kept stays
        order += [s for s in wanted if s not in order]
        p["moves"] = [{k: moves[s][0][k] for k in KEYS} for s in order]
        phases.append(p)
    boss["phases"] = phases
    out = json.dumps(seed, indent=2, ensure_ascii=False) + "\n"
    sys.stdout.reconfigure(encoding="utf-8")
    if "--check" in sys.argv:
        print("seed is up to date" if out == seed_text else "seed would change")
        sys.exit(0 if out == seed_text else 1)
    SEED.write_text(out, encoding="utf-8", newline="\n")
    print(f"{SLUGS[BOSS]}: {len(moves)} moves; " + "; ".join(f"phase {p['phase_number']}: {len(p['moves'])}" for p in boss["phases"]))
