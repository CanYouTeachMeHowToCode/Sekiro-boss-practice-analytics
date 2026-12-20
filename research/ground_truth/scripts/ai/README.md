# Battle AI analysis

These scripts read a boss's battle AI from the game files and work out which animations each fight can play. They were
written for castle Genichiro; Owl (Father) (Hirata Estate) is the second boss, run with `--boss owl_father` or
`--models` where a script needs it. The game files are read-only. Everything decompiled stays in a local work directory: the decompiled AI is a derivative of game code and is not committed. What is committed is the derived results.

Run every script with `python -I` in the research environment. Paths to the game come from `research/ground_truth/local.config`.

## Results

| File | What it holds |
|---|---|
| `characters/genichiro_models.json` | The six Genichiro-family model IDs and what each is: combat model, cutscene model, cutscene prop or unused shell, with the evidence. Confirmed by the project owner on 2026-10-12. |
| `characters/genichiro.json` | Every placed Genichiro (c7100 / c7110) in the game. For each placement: map, entity ID, AI script, NpcParam, the boss SpEffects that the AI checks, its health bar (event file, name ID, English and Chinese name), and its encounter. The project owner confirmed the encounters on 2026-10-11. |
| `engine/genichiro_castle_ai_reachability.csv` | One row per TAE entry of c7100 (compared with castle phases 1–2) and c7110 (castle phase 3). Columns: category (`attack` / `throw` / `bullet` / `other`), recorded occurrences per phase, whether the castle AI can request it in each phase and through which functions, why not when it cannot, which other Genichiro AI requests it, and `throw_after`: for a throw's follow-up, the catch it follows. |
| `engine/genichiro_castle_ai.md` | Flowcharts of the castle AI: the move-selection ladder, adjustments, the choice after a deflect, interrupt reactions, and the animations each option plays. |
| `characters/owl.json`, `characters/owl_models.json` | Every Owl (c5060) and bird (c5070) placement and the five Owl-family model IDs, labelled from `characters/owl_labels.json` and `owl_model_roles.json`. Confirmed by the project owner on 2026-12-01. |
| `engine/owl_father_ai_reachability.csv` | The Owl (Father) fight's version of the castle table: one row per TAE entry of c5060 (phases 1-2) and c5070 (the bird, phase 2), with `fight_` columns; animations an event plays are listed as `event <id>`. The recorded counts are the plays in the game-state log of 2026-12-02 (`observations/vanilla/owl_father/2026-12-02-log`, three fights). |
| `engine/owl_father_attack_windows.csv` | Every attack, throw, projectile and 危 window of c5060 and c5070. |
| `engine/owl_father_behaviors.csv` | What each judge of those windows does: the behavior, attack and bullet params (physical and posture damage, throw type, SpEffects, child bullets), and the two smoke bullets the events fire. |
| `engine/sword_saint_isshin_ai_reachability.csv`, `_attack_windows.csv`, `_behaviors.csv`, `_ai.md` | The same for the Sword Saint Isshin fight, Isshin himself only (c5400, his own phases 1-3, owner 2026-12-03; the Way of Tomoe Genichiro before him is its own fight). One character can have several AIs: c5400 runs 540000 in phase 1 (animation set a000) and 540010 in phases 2-3 (set a100, IDs 100000000 + n). The placements and models were confirmed by the owner on 2026-12-01; the AI mechanics were checked against the logged fights of 2026-12-04 and 2026-12-07 (`observations/vanilla/sword_saint_isshin/`), whose plays are the recorded counts. |
| `engine/owl_father_ai.md` | The Owl (Father) mechanics read from the AI, the events and the params, checked against the 2026-12-02 log (proposals until the owner confirms them), and flowcharts of AI 506000 and the bird's 507000. |
| `semantic/owl_father_actions.csv`, `semantic/owl_father_actions.md` | Owl (Father): which move each action that can hit Wolf counts for, approved by the owner on 2026-12-02 (40 actions, 20 moves), by the action that hits and the response it needs, not by AI chain. English names and the texts are settled in plan step 5. |
| `semantic/owl_father_catalog.csv`, `semantic/owl_father_catalog.md` | Owl (Father)'s AI chains: animations, triggers, damage, plays and followed steps in the logs. Evidence for the action table, not reviewed. |
| `semantic/sword_saint_isshin_actions.csv`, `.md`; `semantic/sword_saint_isshin_catalog.csv`, `.md` | Sword Saint Isshin: the action table, approved by the owner on 2026-12-07 (64 actions, 44 moves, by the action that hits), and the AI chains behind it (evidence, not reviewed). |
| `engine/sword_saint_isshin_tae_classes.csv`, `deferred/sword_saint_isshin_tae_deferred.md` | Isshin's completeness review: all 347 TAE entries of c5400 (a000 and a100) with a class; 103 can hurt, none unknown. Outside the action table it is a draft, not reviewed. |
| `engine/genichiro_tomoe_ai_reachability.csv`, `_behaviors.csv`; `semantic/genichiro_tomoe_actions.*`, `_catalog.*`; `engine/genichiro_tomoe_tae_classes.csv`, `deferred/genichiro_tomoe_tae_deferred.md` | The same for the Way of Tomoe Genichiro of the Sword Saint fight (c7110, AI 711000 with 3711500), its own fight: 42 actions approved on 2026-12-07 (castle phase-3 names, plus the Mortal Blade and the two-hit combo), and all 164 TAE entries classified (the castle's draft reused for the ones that cannot hurt). |
| `semantic/genichiro_catalog.csv`, `semantic/genichiro_catalog.md` | Draft move catalog for castle Genichiro (V3.1 M4): one entry per animation chain the castle AI can request, with its AI options, trigger, attack hits, recorded occurrences and first time seen in the 2026-10-09 recording, evidence status, and proposed family, variant and wiki candidate with their basis. The `.md` is the review sheet, in Chinese. Every entry waits for the owner's review. |

`castle_status` values:

- `recorded`: seen in the recording.
- `reachable_not_recorded`: the AI can request it, but the recording does not have it; a candidate to record next.
- `not_reachable`: the castle AI never requests it.
- `recorded_not_requested_by_ai`: seen but not requested by the AI. These are reactions the engine plays itself, such as being hit, guarding, or a deathblow.

## Pipeline

```text
game files (read-only)          scripts                                output
------------------------        -------------------------------        -----------------------------
script/m11_01_00_00.luabnd.dcx  engine/bnd_extract.py  -> <ai>_battle.lua
                                ai/lua50_decompile.py  -> <ai>_battle.txt    (local only)
                                ai/ai_moves.py         -> <ai>_moves.json    (local only)
chr/c7100|c7110.anibnd.dcx      engine/bnd_extract.py  -> <c>.tae
  + DS Anim Studio template     engine/tae_dump.py     -> <c>_tae.json       (local only)
observations/.../coverage.csv   ai/reachability.py     -> engine/genichiro_castle_ai_reachability.csv
maps, params, events, text      ai/encounters.py       -> characters/genichiro.json
chr, maps, cutscenes, events    ai/genichiro_models.py -> characters/genichiro_models.json
                                ai/ai_flowchart.py     -> engine/genichiro_castle_ai.md (with a hand-written head)
the above + occurrences.csv     ai/catalog.py          -> semantic/genichiro_catalog.csv, .md
catalog + reachability + TAE   ai/classify.py         -> engine/genichiro_castle_tae_classes.csv, semantic/genichiro_classification.md, genichiro_gap_report.md, deferred/
catalog + wiki mapping + seed  ai/decisions.py        -> semantic/genichiro_product_decisions.csv, .md
catalog + occurrences.csv      ai/chain_check.py      -> observations/vanilla/genichiro/chain_check.csv, .md
<c>_tae.json                   ai/attack_windows.py   -> engine/genichiro_attack_windows.csv
attack windows + params         ai/behaviors.py        -> engine/owl_father_behaviors.csv
decisions + catalog + seed     ai/moveset.py          -> semantic/genichiro_product_moveset.csv, .md
moveset + seed                 ai/content_review.py   -> semantic/genichiro_content_review.csv, .md
moveset + content review       ai/sync_seed.py        -> backend/seed/bosses.json (genichiro-ashina only)
```

Example, with `<work>` outside the repository:

```text
python -I research/ground_truth/scripts/engine/bnd_extract.py <game>/script/m11_01_00_00.luabnd.dcx 710000_battle.lua <work>/710000_battle.lua
python -I research/ground_truth/scripts/ai/lua50_decompile.py <work>/710000_battle.lua <work>/710000_battle.txt
python -I research/ground_truth/scripts/ai/ai_moves.py <work>/710000_battle.txt <work>/710000_moves.json
    (repeat for 711000, 710300, 711300)
python -I research/ground_truth/scripts/engine/bnd_extract.py <game>/chr/c7100.anibnd.dcx c7100.tae <work>/c7100.tae
python -I research/ground_truth/scripts/engine/tae_dump.py <work>/c7100.tae <DS Anim Studio>/Res/TAE.Template.SDT.xml <work>/c7100_tae.json
    (repeat for c7110)
python -I research/ground_truth/scripts/ai/reachability.py <work> <work> research/ground_truth/observations/vanilla/genichiro/2026-10-09-castle/coverage.csv research/ground_truth/engine/genichiro_castle_ai_reachability.csv
python -I research/ground_truth/scripts/ai/encounters.py <work> research/ground_truth/characters/genichiro.json
python -I research/ground_truth/scripts/ai/genichiro_models.py research/ground_truth/characters/genichiro_models.json
python -I research/ground_truth/scripts/ai/ai_flowchart.py <work>/710000_battle.txt "AI 710000(c7100)"
python -I research/ground_truth/scripts/ai/catalog.py <work> <work> research/ground_truth/semantic/genichiro_catalog.csv research/ground_truth/semantic/genichiro_catalog.md
python -I research/ground_truth/scripts/ai/classify.py <work> research/ground_truth/engine/genichiro_castle_tae_classes.csv research/ground_truth/semantic/genichiro_classification.md research/ground_truth/semantic/genichiro_gap_report.md research/ground_truth/deferred
python -I research/ground_truth/scripts/ai/decisions.py research/ground_truth/semantic/genichiro_product_decisions.csv research/ground_truth/semantic/genichiro_product_decisions.md
python -I research/ground_truth/scripts/ai/chain_check.py research/ground_truth/observations/vanilla/genichiro/chain_check.csv research/ground_truth/observations/vanilla/genichiro/chain_check.md
python -I research/ground_truth/scripts/ai/attack_windows.py <work> research/ground_truth/engine/genichiro_attack_windows.csv
python -I research/ground_truth/scripts/ai/moveset.py research/ground_truth/semantic/genichiro_product_moveset.csv research/ground_truth/semantic/genichiro_product_moveset.md
python -I research/ground_truth/scripts/ai/content_review.py research/ground_truth/semantic/genichiro_content_review.csv research/ground_truth/semantic/genichiro_content_review.md
python -I research/ground_truth/scripts/ai/sync_seed.py            # --check only reports whether the seed is up to date
```

Owl (Father), with `<owl>` outside the repository (the AI scripts are in m10_00_00_00.luabnd.dcx):

```text
python -I research/ground_truth/scripts/engine/bnd_extract.py <game>/script/m10_00_00_00.luabnd.dcx 506000_battle.lua <owl>/506000_battle.lua
python -I research/ground_truth/scripts/ai/lua50_decompile.py <owl>/506000_battle.lua <owl>/506000_battle.txt
python -I research/ground_truth/scripts/ai/ai_moves.py <owl>/506000_battle.txt <owl>/506000_moves.json
    (repeat for 506001, 506300, 507000, 507300; for 507000 and 507300 add the decompiled logic script as a third argument: the bird answers AI command 30 there)
python -I research/ground_truth/scripts/engine/bnd_extract.py <game>/chr/c5060.anibnd.dcx c5060.tae <owl>/c5060.tae
python -I research/ground_truth/scripts/engine/tae_dump.py <owl>/c5060.tae <DS Anim Studio>/Res/TAE.Template.SDT.xml <owl>/c5060_tae.json
    (repeat for c5070)
python -I research/ground_truth/scripts/log/log_observation.py owl_father <fights.csv> research/ground_truth/observations/vanilla/owl_father/2026-12-02-log
python -I research/ground_truth/scripts/ai/reachability.py --boss owl_father <owl> <owl> research/ground_truth/engine/owl_father_ai_reachability.csv research/ground_truth/observations/vanilla/owl_father/2026-12-02-log/coverage.csv
python -I research/ground_truth/scripts/ai/attack_windows.py <owl> research/ground_truth/engine/owl_father_attack_windows.csv --models c5060,c5070
python -I research/ground_truth/scripts/ai/behaviors.py research/ground_truth/engine/owl_father_attack_windows.csv research/ground_truth/engine/owl_father_behaviors.csv --npc c5060=50601010,c5070=50700000 --events c5060:990,c5070:100
python -I research/ground_truth/scripts/ai/ai_flowchart.py <owl>/506000_battle.txt "AI 506000(c5060 义父)"
python -I research/ground_truth/scripts/ai/boss_catalog.py owl_father <owl> research/ground_truth/semantic/owl_father_catalog.csv research/ground_truth/semantic/owl_father_catalog.md
python -I research/ground_truth/scripts/ai/boss_actions.py owl_father research/ground_truth/semantic/owl_father_actions.csv research/ground_truth/semantic/owl_father_actions.md
python -I research/ground_truth/scripts/ai/catalog_review.py 8765 owl_father
python -I research/ground_truth/scripts/ai/boss_moveset.py owl_father review research/ground_truth/semantic/owl_father_moveset.csv research/ground_truth/semantic/owl_father_moveset.md
python -I research/ground_truth/scripts/ai/boss_moveset.py owl_father seed research/ground_truth/semantic/owl_father_moveset.csv   # --check only reports
python -I research/ground_truth/scripts/ai/boss_classify.py owl_father <owl> research/ground_truth/engine/owl_father_tae_classes.csv research/ground_truth/deferred/owl_father_tae_deferred.md
```

Sword Saint Isshin (AI scripts in m11_02_00_00.luabnd.dcx: 540000, 540010, 540300, 540310; 543000 in m11_01_00_00), with `<isshin>` outside the repository:

```text
python -I research/ground_truth/scripts/log/log_observation.py sword_saint_isshin <fights.csv> research/ground_truth/observations/vanilla/sword_saint_isshin/<date>-log
python -I research/ground_truth/scripts/log/log_observation.py genichiro_tomoe <fights.csv> research/ground_truth/observations/vanilla/genichiro_tomoe/<date>-log
python -I research/ground_truth/scripts/ai/reachability.py --boss sword_saint_isshin <isshin> <isshin> research/ground_truth/engine/sword_saint_isshin_ai_reachability.csv research/ground_truth/observations/vanilla/sword_saint_isshin/2026-12-04-log/coverage.csv research/ground_truth/observations/vanilla/sword_saint_isshin/2026-12-07-log/coverage.csv
python -I research/ground_truth/scripts/ai/attack_windows.py <isshin> research/ground_truth/engine/sword_saint_isshin_attack_windows.csv --models c5400
python -I research/ground_truth/scripts/ai/behaviors.py research/ground_truth/engine/sword_saint_isshin_attack_windows.csv research/ground_truth/engine/sword_saint_isshin_behaviors.csv --npc c5400=54000000
python -I research/ground_truth/scripts/ai/boss_catalog.py sword_saint_isshin <isshin> research/ground_truth/semantic/sword_saint_isshin_catalog.csv research/ground_truth/semantic/sword_saint_isshin_catalog.md
python -I research/ground_truth/scripts/ai/boss_actions.py sword_saint_isshin research/ground_truth/semantic/sword_saint_isshin_actions.csv research/ground_truth/semantic/sword_saint_isshin_actions.md
python -I research/ground_truth/scripts/ai/boss_classify.py sword_saint_isshin <isshin> research/ground_truth/engine/sword_saint_isshin_tae_classes.csv research/ground_truth/deferred/sword_saint_isshin_tae_deferred.md
# the Way of Tomoe Genichiro (c7110, AI 711000 with 3711500); <castle> holds 711000_moves.json, c7110_tae.json and the related AIs
python -I research/ground_truth/scripts/ai/reachability.py --boss genichiro_tomoe <castle> <castle> research/ground_truth/engine/genichiro_tomoe_ai_reachability.csv research/ground_truth/observations/vanilla/genichiro_tomoe/2026-12-07-log/coverage.csv
python -I research/ground_truth/scripts/ai/behaviors.py <the header and c7110 rows of engine/genichiro_attack_windows.csv> research/ground_truth/engine/genichiro_tomoe_behaviors.csv --npc c7110=71101000
python -I research/ground_truth/scripts/ai/boss_catalog.py genichiro_tomoe <castle> research/ground_truth/semantic/genichiro_tomoe_catalog.csv research/ground_truth/semantic/genichiro_tomoe_catalog.md
python -I research/ground_truth/scripts/ai/boss_actions.py genichiro_tomoe research/ground_truth/semantic/genichiro_tomoe_actions.csv research/ground_truth/semantic/genichiro_tomoe_actions.md
python -I research/ground_truth/scripts/ai/boss_classify.py genichiro_tomoe <castle> research/ground_truth/engine/genichiro_tomoe_tae_classes.csv research/ground_truth/deferred/genichiro_tomoe_tae_deferred.md
# step 5: the site's movesets (the Way of Tomoe Genichiro is a boss of its own; write his seed first, it takes Isshin's old phase-1 rows)
python -I research/ground_truth/scripts/ai/boss_moveset.py genichiro_tomoe review research/ground_truth/semantic/genichiro_tomoe_moveset.csv research/ground_truth/semantic/genichiro_tomoe_moveset.md
python -I research/ground_truth/scripts/ai/boss_moveset.py sword_saint_isshin review research/ground_truth/semantic/sword_saint_isshin_moveset.csv research/ground_truth/semantic/sword_saint_isshin_moveset.md
python -I research/ground_truth/scripts/ai/catalog_review.py 8765 sword_saint_isshin_moveset   # or genichiro_tomoe_moveset
python -I research/ground_truth/scripts/ai/boss_moveset.py genichiro_tomoe seed research/ground_truth/semantic/genichiro_tomoe_moveset.csv
python -I research/ground_truth/scripts/ai/boss_moveset.py sword_saint_isshin seed research/ground_truth/semantic/sword_saint_isshin_moveset.csv
```

The placements and models: see `characters/README.md`.

## Scripts

| Script | What it does |
|---|---|
| `lua50_decompile.py` | Decompiles stripped Lua 5.0 bytecode (FromSoftware AI scripts) into readable pseudo-Lua: registers become r0, r1, …; single-use temporaries are inlined; if / elseif / else are rebuilt where the jumps allow. |
| `ai_moves.py` | For each function of a battle goal, lists the animation IDs it requests (`AddSubGoal`, also as `5202 + r6`), and whether Activate / Kengeki_Activate ever weights it or something calls it. Also lists the IDs that appear only as cooldown keys. |
| `reachability.py` | The castle result table, or with `--boss owl_father` the Owl (Father) one. The fight-specific rules it applies on top of `ai_moves.py`, each read from the decompiled scripts and the event scripts, are listed in its docstring. |
| `behaviors.py` | For each judge of `attack_windows.py`'s table: the BehaviorParam row (from the NpcParam's behavior variation), and the AtkParam_Npc or Bullet row behind it, child bullets followed. Field names come from a param editor's Sekiro layouts on this machine (`scripts/engine/param_layout.py`, `param_layouts_dir` in local.config); the layouts are never committed. |
| `encounters.py` | Finds every c7100 / c7110 placement (or, with `--models`, another boss's models, labelled from a `--labels` file) and what it is wired to (maps, params, events, text). |
| `catalog.py` | Drafts the castle move catalog. Options that request the same chain are merged; the castle's fixed SpEffects (200050, never 3711500) prune the chain text. Triggers, families and wiki candidates are written in the script with their evidence, as proposals. |
| `boss_catalog.py` | Lists the AI chains of a boss after castle Genichiro (`semantic/<boss>_catalog.csv`, `.md`): chains from the battle AI, damage from the params, plays and followed steps from the game-state logs. Triggers in words and wiki candidates come from `catalog_data/<boss>.py`, as proposals. |
| `boss_moveset.py` | The site's moveset of such a boss, rebuilt from the approved action table: `review` writes the sheet the owner reviews (`semantic/<boss>_moveset.csv`, `.md`, one row per move with the texts before and after), `seed` writes the approved moves into `backend/seed/bosses.json`. Types, texts and dropped moves are in `catalog_data/<boss>_product.py`. Also moves a boss's rows to a new boss and renumbers its phases (Sword Saint Isshin and the Way of Tomoe Genichiro, 2026-12-07); the options are in its docstring. |
| `boss_classify.py` | The completeness review of such a boss: every TAE entry of its characters with a class, a confidence and the basis (`engine/<boss>_tae_classes.csv`); the entries outside the action table are a draft in `deferred/`, not reviewed. Rules for animations that cannot hurt are in `catalog_data/<boss>.py`. |
| `boss_actions.py` | The action → move table of such a boss (`semantic/<boss>_actions.csv`, `.md`), one row per animation that can hit Wolf, with the owner's marks kept on regeneration. Rules, moves and proposals come from `catalog_data/<boss>.py`. |
| `catalog_review.py` | A local review page (standard library only, 127.0.0.1): ✅ / ❌ buttons and a reason box per row, written straight into the 审核 / 理由 cells of the sheet's `.md` and the review columns of its CSV. Sheets: `catalog` (default), `classification` (with a confidence filter), `decisions` (with a strength-of-evidence filter) and `content`. Open it in VS Code with Simple Browser. |
| `classify.py` | Sorts every TAE entry into the completeness classes (CLAUDE.md section 31), with a confidence and the evidence. The entries the owner reviews (castle AI can request them, attack or projectile) go to `engine/genichiro_castle_tae_classes.csv` and the review sheet `semantic/genichiro_classification.md`; the others to `deferred/`. Also writes the gap report `semantic/genichiro_gap_report.md`. |
| `throws.py` | The throws (version 5, owner-confirmed 2026-11-27): the catch the AI requests and the follow-up the game plays when it connects (c7100 3020 → 4100, c7110 3009 → 4110). A follow-up's damage is the TAE event `Throw Atk`, which V3.1 did not count, and no AI requests it, so the completeness review had left 4100 and 4110 unknown. `reachability.py` makes a follow-up reachable where its catch is, `catalog.py` continues the catch's chain with `[抓中: follow-up]` and lists it under `throw_anims`, `classify.py` counts `Throw Atk` as able to hurt the player. |
| `attack_windows.py` | Every attack, throw (`Throw Atk`), projectile and 危 window of c7100 and c7110 with its time inside the animation and, for attacks, its hit number as `catalog.py` counts hits. Used by the V4 failure attribution to tell which animation was hitting when Wolf lost HP. |
| `chain_check.py` | Checks the catalog's AI chains against the order of animations in every castle recording. Each chain becomes, per phase, its possible first and last animations and every allowed step. Each observed transition is then classed: a chain step, a visible interrupt, an option start (Act, Kengeki after a visible clash, Parry, Damaged), or a mismatch. Also lists cut chains, phase openers, what follows 8604 / 8704, and the chain steps never recorded. |
| `sync_seed.py` | Writes the owner's step-8 decisions into the product seed: rewrites only `genichiro-ashina` in `backend/seed/bosses.json` from the moveset and the approved content review. Refuses while any content row is undecided. Slugs are kept so attempts keep their moves; a dropped move needs a migration. |
| `content_review.py` | The checklist of the product's Genichiro move texts: one row per proposed change of one field of one move (with its evidence and a bilingual draft), one keep row per move without a proposal, and the move types of the new moves. Review sheet `content` in `catalog_review.py`. |
| `moveset.py` | Turns the owner-reviewed decision table into the product's Genichiro moveset: which decision rows make each product move (written out in RESOLVE), its phases, names (the owner's, with proposed typo fixes) and catalog entries. Checks that every decision row and every catalog move is placed and that only the moves the owner removed disappear. |
| `decisions.py` | Plan step 8 (V3.1 M6): the decision table from the approved catalog to the product's Genichiro moves. Section A: each of the 22 product moves with its candidate catalog entries, a strength (强 / 中 / 弱) and the evidence, written in the script. Section B: the catalog moves no product move covers yet, grouped by identical attack and projectile animations. Every move whose Chinese name has no wiki source gets a 招式名称 cell for the owner's name. Checks that every catalog move lands in a row; keeps the owner's review and names on regeneration. |
| `genichiro_models.py` | Identifies the six Genichiro-family model IDs (or, with `--models`, another family's, roles from a `--roles` file) from their archives (FLVER materials and bones, TAE entries, animations), map placements, cutscene references and the events that play those cutscenes. Writes `characters/genichiro_models.json`. |
| `memory_bosses.py` | Lists every boss that drops a Memory: Memory item → item lot → defeat flag (common event 300) → the event that tests the boss → map part → model, AI. Writes `characters/memory_bosses.csv`. |
| `ai_flowchart.py` | Draws one battle goal as Mermaid flowcharts and Markdown trees. |
| `params.py`, `emevd.py` | Minimal readers for PARAM tables and event scripts (EMEVD). |

## Validation

The method was checked against the 2026-10-09 recording. Every recorded attack and bullet animation is reachable by the castle AI in the phase where it was recorded:

- phases 1–2: 22 of 22 attack, 6 of 6 bullet;
- phase 3: 16 of 16 attack, 4 of 4 bullet.

The two phase-2-only requests (3017 and 3067) agree with the recording: 3067 occurs 0 times in phase 1 and 4 times in phase 2.

## Limits

- "Reachable" means some condition lets the AI request the animation. It says nothing about how often.
- Most SpEffect, timer and counter numbers in the conditions have no known meaning yet.
- Reactions the engine plays itself (hit, guard, deathblow) are not in the AI scripts.
