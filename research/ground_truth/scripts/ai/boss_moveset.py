"""The site's moveset of a boss, rebuilt from the owner-approved action table: the review sheet, and the seed.

Usage: python -I boss_moveset.py <boss> review <out.csv> <out.md>     the sheet the owner reviews, one row per move
       python -I boss_moveset.py <boss> seed <moveset.csv> [--check]  write the approved moves into backend/seed/bosses.json

Reads catalog_data/<boss>.py (names), catalog_data/<boss>_product.py (types, texts, what is dropped), the approved
semantic/<boss>_actions.csv (moves and phases) and the seed. Only this boss is rewritten in the seed; its name, location,
source and phase names stay. Every row must be approved (通过) before the seed is written.

- A move that stays keeps its slug, so its attempts stay. RENAMED names the old row a new slug takes over (the Alembic
  migration renames it); a dropped move's attempts are moved by the migration.
- A Chinese name that changed gets name_zh_source "translation".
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
SLUGS = {"owl_father": "owl-father"}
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
seed_text = SEED.read_text(encoding="utf-8")
seed = json.loads(seed_text)
boss = next(b for b in seed if b["id"] == SLUGS[BOSS])
site = {}
for p in boss["phases"]:
    for m in p["moves"]:
        site.setdefault(m["id"], m)


def status(mark):
    return "不通过" if "❌" in mark else "通过" if "✅" in mark else "待审核"


def proposed():
    """slug -> (the new seed entry, its phases, {field: (en, zh, why)} of what changed, the site's old entry)"""
    phases = {}
    for r in csv.DictReader(open(GT / f"semantic/{D.SLUG}_actions.csv", encoding="utf-8")):
        if r["owner_review"] != "通过":
            raise SystemExit(f"{r['key']} is not approved")
        phases.setdefault(r["move_slug"], set()).update(int(x) for x in r["phases"].split("、"))
    out = {}
    for slug, (zh, en, _, _) in D.MOVES.items():
        old = site.get(P.RENAMED.get(slug, slug)) if slug not in site or slug in P.RENAMED else site[slug]
        carried = None if slug in P.RENAMED else old                  # a renamed row's old texts are not this move's
        m = {k: None for k in KEYS} | (dict(carried) if carried else {})
        m["id"] = slug
        if carried is None or zh != carried["name_zh"]:
            m["name_zh_source"], m["name_zh_source_url"] = "translation", None
        m["name"], m["name_zh"] = en, zh
        m["move_type"] = P.TYPES.get(slug) or m["move_type"]
        if not m["move_type"]:
            raise SystemExit(f"{slug} has no type")
        changed = P.TEXTS.get(slug, {})
        for f, (e, z, _) in changed.items():
            m[f], m[f"{f}_zh"] = e, z
        if slug in P.SOURCES:
            m["source_name"], m["source_url"] = P.SOURCES[slug]
        out[slug] = (m, sorted(phases[slug]), changed, carried)
    return out


moves = proposed()

if MODE == "review":
    out_csv, out_md = sys.argv[3:5]
    if not set(P.DROPPED) <= set(site):
        raise SystemExit("the seed already has the new moveset; the sheet shows the change from the old one and is kept as it was")
    kept = {}
    if Path(out_md).exists():
        for ln in open(out_md, encoding="utf-8").read().splitlines():
            m = re.match(r"^\| ([a-z0-9-]+) \|([^|]*)\|([^|]*)\|", ln)
            if m:
                kept[m[1]] = (m[2].strip() or "☐", "" if m[3].strip() in ("", "—") else m[3].strip())
    rows = []
    for slug, (m, phs, changed, old) in moves.items():
        parts, evidence = [], []
        if old is None:
            parts.append(("状态", "新增" + (f";接收旧招 {site[P.RENAMED[slug]]['name_zh']} 的手动记录" if slug in P.RENAMED else "")))
        elif (old["name_zh"], old["name"]) != (m["name_zh"], m["name"]):
            parts.append(("原名", f"{old['name_zh']} / {old['name']}"))
        if old is not None and old["move_type"] != m["move_type"]:
            parts.append(("原类型", old["move_type"]))
        for f in FIELDS:
            before = old and old[f]
            if f in changed:
                e, z, why = changed[f]
                parts.append((f"{FIELD_ZH[f]}(改前)", f"{old[f + '_zh']} / {old[f]}" if before else "没有"))
                parts.append((f"{FIELD_ZH[f]}(改后)", f"{z} / {e}" if e else "删掉"))
                evidence.append(f"{FIELD_ZH[f]}:{why}")
            elif before:
                parts.append((f"{FIELD_ZH[f]}(不变)", f"{old[f + '_zh']} / {old[f]}"))
        if slug in P.SOURCES:
            evidence.append(f"来源改成 {P.SOURCES[slug][0]}")
        mark, reason = kept.get(slug, ("☐", ""))
        rows.append({"key": slug, "character": next(iter(D.CHARACTERS)), "kind": "新增" if old is None else "保留",
                     "name_zh": m["name_zh"], "name_en": m["name"], "move_type": m["move_type"],
                     "phases": "、".join(map(str, phs)), "parts": json.dumps(parts, ensure_ascii=False),
                     "evidence": ";".join(evidence), "owner_review": status(mark), "owner_reason": reason, "mark": mark})
    for slug, what in P.DROPPED.items():
        mark, reason = kept.get(slug, ("☐", ""))
        rows.append({"key": slug, "character": next(iter(D.CHARACTERS)), "kind": "删掉", "name_zh": site[slug]["name_zh"],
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
          f"由 `scripts/ai/boss_moveset.py` 生成。招式、名字和阶段来自你批准的动作表 `{D.SLUG}_actions.md`;文字规则是你定的(2026-12-02):"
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
    print(len(rows), "rows:", sum(r["kind"] == "保留" for r in rows), "kept,", sum(r["kind"] == "新增" for r in rows), "new,",
          len(P.DROPPED), "dropped;", sum(r["owner_review"] == "通过" for r in rows), "approved")
else:
    table = list(csv.DictReader(open(sys.argv[3], encoding="utf-8")))
    pending = [r["key"] for r in table if r["owner_review"] != "通过"]
    if pending:
        raise SystemExit(f"not approved, decide these first: {', '.join(pending)}")
    if {r["key"] for r in table} != set(moves) | set(P.DROPPED):
        raise SystemExit("the sheet and catalog_data differ: run `review` again")
    for p in boss["phases"]:
        n = p["phase_number"]
        wanted = [s for s, (_, phs, _, _) in moves.items() if n in phs]
        order = [m["id"] for m in p["moves"] if m["id"] in wanted]
        order += [s for s in wanted if s not in order]
        p["moves"] = [{k: moves[s][0][k] for k in KEYS} for s in order]
    out = json.dumps(seed, indent=2, ensure_ascii=False) + "\n"
    sys.stdout.reconfigure(encoding="utf-8")
    if "--check" in sys.argv:
        print("seed is up to date" if out == seed_text else "seed would change")
        sys.exit(0 if out == seed_text else 1)
    SEED.write_text(out, encoding="utf-8", newline="\n")
    print(f"{SLUGS[BOSS]}: {len(moves)} moves; " + "; ".join(f"phase {p['phase_number']}: {len(p['moves'])}" for p in boss["phases"]))
