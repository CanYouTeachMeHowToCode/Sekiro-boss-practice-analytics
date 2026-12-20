# Ground truth research

Workspace for V3.1, Combat Ground Truth. See ROADMAP.md and CLAUDE.md (sections 18–36) for the plan.

It is kept separate from the production application: nothing here is read by the backend or the frontend, and nothing here changes the production database.

## Rules

- **The project owner decides what is ground truth.** Tools and Claude gather evidence, compare sources and propose; they never mark a semantic move, an engine mapping or a phase structure as verified.
- Every observation carries its ruleset (`vanilla`, `resurrection`).
- Do not commit proprietary game assets: game binaries, extracted archives, animation bundles, models or textures. Commit scripts, metadata, mappings, identifiers, hashes and annotations only.

## Third-party tools

The research relies on these community tools. They are run locally and are **not** included in this repository; get them from their own pages.

| Tool | Author | Used for | License / terms |
|---|---|---|---|
| [Sekiro-Debug-Patch](https://github.com/yuiamoroll/Sekiro-Debug-Patch) | yuiamoroll (overlay with help from Enlisted; sub-option patches found by Pav) | Enables Sekiro's developer debug menu, whose overlay shows the boss's current animation ID during recorded fights | No license file. The README describes it as a modder's resource that may be used freely, and asks to be contacted before it is packaged with another mod that is sold. Do not redistribute it from this repository. |
| [DS Anim Studio](https://github.com/Meowmaritus/DSAnimStudio) | Meowmaritus | Opening and inspecting character animation files (TAE events, AtkParam references, animation previews) | GPL-3.0 |

Every recording and extracted dataset records the tool versions it was made with, for example the Sekiro-Debug-Patch commit (latest is `88d51093de`, 2021-11-06, as there are no tagged releases) and the DS Anim Studio version (2.4.1 at the start of V3.1).

## Contents

| Path | What it holds |
|---|---|
| `genichiro-plan.md` | Step-by-step plan (in Chinese) for capturing every vanilla Genichiro move with verified accuracy: static animation set, overlay extraction, recording protocol, coverage review, semantic catalog. |
| `genichiro-recording-round2.md` | Guide (in Chinese) for the second round of castle Genichiro recordings: for each move the castle AI can use but the first recording missed, the AI condition and the way to play that should bring it out. |
| `semantic/genichiro_catalog.csv`, `semantic/genichiro_catalog.md` | Move catalog for castle Genichiro (V3.1 M4): every animation chain the castle AI can request, with triggers, evidence status, move families and the owner's labels. The `.md` is the review sheet, in Chinese; the owner approved every entry. |
| `semantic/wiki_mapping/` | Per-boss mapping between product moves, Fextralife entries and Fandom entries, made during V3 M5. It is the starting candidate list for the V3.1 semantic catalog and the baseline for measuring the gap to engine-level ground truth. |
| `scripts/wiki_mapping_report.py` | Rebuilds `semantic/wiki_mapping/README.md` from the JSON files, and checks that every product move is mapped exactly once (`--check`). |
| `rulesets/` | One file per ruleset with the game version and the tool versions used to observe it (`vanilla.json`). |
| `local.config.example` | Template for `local.config` (gitignored), which holds this machine's game and recording folders. |
| `engine/` | Animation IDs listed in each character's TAE file (`c7100_tae_ids.txt`, `c7110_tae_ids.txt`), extracted with `scripts/engine/`; the castle Genichiro AI results (`genichiro_castle_ai_reachability.csv`, flowcharts in `genichiro_castle_ai.md`). |
| `characters/README.md`, `characters/memory_bosses.csv` | Every vanilla boss that drops a Memory (17), with its map, character models (cNNNN), AI scripts, defeat flag and the evidence chain. The README has diagrams and the table, in Chinese. |
| `engine/genichiro_attack_windows.csv` | Every attack, projectile and 危 window of c7100 and c7110: animation, kind, behavior judge ID, hit number and its start and end time inside the animation (from the TAE, by `scripts/ai/attack_windows.py`). The V4 failure attribution uses it to tell which animation hit Wolf. |
| `engine/genichiro_castle_tae_classes.csv`, `semantic/genichiro_classification.md` | Plan step 7 (V3.1 M5): the 83 TAE entries the castle AI can request that have an attack or projectile event, with evidence, for the owner's review. The `.md` is the review sheet, in Chinese. All 353 entries of c7100 and c7110 are classified (CLAUDE.md section 31); no entry with an attack or projectile event is unknown. |
| `deferred/` | Results kept for later, not reviewed: the classification draft of the other 270 TAE entries (unreachable at the castle, or without an attack or projectile event). The owner decided on 2026-10-13 to revisit them only when a test shows an attack that is not in the catalog. Its README is in Chinese. |
| `semantic/genichiro_gap_report.md` | Draft gap report: the product's 22 Genichiro moves against the catalog entries that point to them. |
| `observations/vanilla/genichiro/chain_check.csv`, `.md` | The catalog's AI chains checked against the order of animations in both castle recordings (2026-10-15): every transition is explained by a chain step, an interrupt or an option start. The `.md` is in Chinese and lists the cases for the owner to look at. |
| `semantic/genichiro_content_review.csv`, `.md` | The owner's checklist for the product's Genichiro move texts (plan step 8): which descriptions, telegraphs, counters and move types to keep or change, each proposal with its evidence. In Chinese. |
| `semantic/genichiro_product_moveset.csv`, `.md` | The product's Genichiro moveset after the owner's step-8 decisions: 26 moves (5 new, iaijutsu merged into receding tide), with phases, names and catalog entries. The input for changing the product seed. In Chinese. |
| `semantic/genichiro_product_decisions.csv`, `.md` | Plan step 8 (V3.1 M6): the decision table for turning the approved catalog into the product's Genichiro moves. Section A proposes what each of the 22 product moves corresponds to, with the strength of the evidence; section B lists the catalog moves the product does not have yet. The `.md` is the owner's review sheet, in Chinese; the product seed changes only after the owner decides. |
| `characters/genichiro_models.json` | The six Genichiro-family model IDs: c7100 and c7110 are the combat models; c7101 and c7111 are cutscene models, c7102 a cutscene armor prop, c7103 an empty, unused shell (owner-confirmed). For each: archives, TAE entries, model summary, map placements, cutscenes and the events that play them. Summary table in `characters/README.md`. |
| `characters/genichiro.json` | Every placed Genichiro in the game and its encounter (confirmed by the owner): map, entity, AI script, NpcParam, health bar name. |
| `scripts/ai/` | Battle AI analysis: Lua 5.0 decompiler, requested-animation extraction, castle reachability, encounter finder, flowcharts. See its README. |
| `scripts/engine/` | Read-only extraction from the game's DCX/BND4 archives: file list, single-file extraction, every file of a kind at once (`bnd_extract_all.py`), TAE animation IDs, full TAE event dump (`tae_dump.py`, needs DS Anim Studio's template). |
| `scripts/log/` | `log_observation.py`: turns a game-state log (`research/game_state/sekiro_state.py fights`) into an observation: every animation play per phase, Wolf's HP losses against the damage windows, and the coverage table `reachability.py` reads. |
| `scripts/overlay/` | Reads the dev-menu overlay from a recording (character ID, every "Active Anime" line, animation time), builds per-animation occurrences, and makes the review sheets used to check them by eye. Run order is in its README. |
| `observations/<ruleset>/<boss>/<recording>/` | Verified observations from one recording, with its hash, tool versions, corrections and open questions. The recording itself stays local. |

The remaining folder from the roadmap (`annotations/`) is added when V3.1 work needs it.
