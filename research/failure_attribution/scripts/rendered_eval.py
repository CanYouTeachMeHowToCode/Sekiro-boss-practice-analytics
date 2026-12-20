"""Plan B (2026-11-29): do references rendered from the game files recognise moves in real fights?

Usage: python -I rendered_eval.py <rendered|both> <worker index> <worker count>
       then: python -I reliability.py report --set development --predictions failure_predictions_<set>.csv

Predicts every development recording that has the owner's answers, leaving its own references out as
move_match.py predict does, with one of two reference sets:
    rendered   only the synthetic recordings of research/ground_truth/scripts/render/render_refs.py
    both       version 5's references plus the rendered ones
The merge windows are version 5's (from the dev-menu references): hand-over points inside a rendered chain are
estimated, so they say nothing about how far apart one play's hits land. Writes work/<id>/failure_predictions_
render_only.csv or _v5_render.csv; failure_predictions.csv and the version-4/5 comparison files are left alone.

A rendered reference is labelled with the product move of its catalog entry for each phase of its character (c7100:
phases 1 and 2, c7110: phase 3), through failure_answers.moves_of_hit, so the version-2 rules apply (plain arrows,
Mikiri thrusts).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import GT, recordings, work_dir  # noqa: E402
from failure_answers import MOVES, moves_of_hit, read  # noqa: E402
from move_match import Rec, references, settings  # noqa: E402
from sekiro_analysis import moves as mm  # noqa: E402


def _render_dir():
    """render_dir of research/ground_truth/local.config, as scripts/render/common.py reads it (both modules are
    called common, so it is not imported)."""
    import configparser
    cfg = configparser.ConfigParser()
    cfg.read(GT / "local.config", encoding="utf-8")
    default = Path.home() / ".sekiro-research" / "render"
    return Path(cfg["paths"].get("render_dir", str(default))) if cfg.has_section("paths") else default


RENDER = _render_dir()

PHASES = {"c7100": (1, 2), "c7110": (3,)}
OUT_NAME = {"rendered": "failure_predictions_render_only.csv", "both": "failure_predictions_v5_render.csv"}


def rendered_refs(st):
    refs = []
    for d in sorted((RENDER / "refs").iterdir()):
        if not (d / "boss_feats_small14.npy").exists():
            continue
        rec = mm.Rec(d, st["model"], st["part"], st["trend"])
        meta = json.loads((d / "refs.json").read_text(encoding="utf-8"))
        for r in meta["refs"]:
            slugs, phase = [], PHASES[r["char"]][0]
            for ph in PHASES[r["char"]]:
                for m in moves_of_hit(r["char"], r["anim"], [r["entry"]], ph, None)[0]:
                    if m["slug"] not in slugs:
                        slugs.append(m["slug"])
            if slugs:
                refs.append({"rec": rec, "anim": r["anim"], "hit": r["hit"], "kind": r["kind"], "t": r["t"],
                             "phase": phase, "moves": slugs, "play": None})
    return refs


def main():
    which, w, nw = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    st, recs = settings(), recordings()
    rend = rendered_refs(st)
    print(f"{len(rend)} rendered references", flush=True)
    ids = [i for i, r in recs.items() if r.get("set") == "development"]
    for rec_id in ids[w::nw]:
        if not (work_dir(rec_id) / "boss_feats_small14.npy").exists():
            continue
        q = Rec(rec_id, recs[rec_id], st["model"], st["part"], st["trend"])
        v5, gaps = references(recs, st, rec_id)
        refs = rend if which == "rendered" else v5 + rend
        rows = mm.predict_rows(q, read(work_dir(rec_id) / "events.csv"), refs, gaps, MOVES, st)
        mm.write_rows(rows, work_dir(rec_id) / OUT_NAME[which])
        print(f"{rec_id}: {len(rows)} failures, {len(refs)} references", flush=True)


if __name__ == "__main__":
    main()
