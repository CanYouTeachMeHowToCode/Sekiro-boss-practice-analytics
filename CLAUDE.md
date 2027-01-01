# Sekiro Boss Practice Analytics — Claude Development Instructions

## 1. Project Overview

Sekiro Boss Practice Analytics is a full-stack application for tracking and eventually automatically analyzing player performance against bosses in *Sekiro: Shadows Die Twice*.

The project began as a lightweight manual attempt tracker.

The long-term direction is now:

```text
Manual Attempt Tracking
        ↓
Structured Multi-User Product
        ↓
Verified Combat Ground Truth
        ↓
Gameplay Video Analysis
        ↓
Automatic Practice Analytics
```

The project must evolve incrementally.

Do not pull later-stage technology into earlier versions without a concrete requirement.

---

# 2. Current Project Status

## V1 — Completed

V1 established the full manual-attempt workflow:

```text
Choose Boss
→ Boss Dashboard
→ Record Attempt
→ Result
→ Phase Reached
→ Failure Move / Other / Not Sure
→ Save
→ History
→ Analytics
```

V1 used:

- React
- TypeScript
- FastAPI
- Pydantic
- JSON persistence
- GitHub Actions
- Docker

---

## V2 — Completed

V2 migrated the application to a structured relational platform.

Delivered:

- PostgreSQL
- SQLAlchemy
- Alembic
- relational boss / phase / move data
- `phase_moves` mapping
- multiple Sekiro bosses
- richer move metadata
- progression analytics
- recent vs. historical analytics
- Sekiro-level dashboard
- integration tests
- Docker Compose
- four required CI jobs

Released as:

```text
v2.0.0
```

---

## V3 — Completed

V3 was re-scoped during development.

The old V3 goal was:

```text
Personalized Practice Coach
```

The new V3 goal is:

```text
Multi-User Product Foundation
```

This change is intentional.

During content expansion, Wiki-derived movesets were found to be incomplete or inconsistent.

Therefore:

> V3 must not pretend Wiki content is complete engine-level ground truth.

Ground-truth completeness is now explicitly a V3.1 concern.

Delivered:

- accounts and authentication (argon2, server-side sessions in an httpOnly cookie)
- user-owned attempts, with ownerless pre-account attempts kept until claimed
- per-user analytics and isolation
- English / 中文 interface
- existing-content cleanup, plus a cross-wiki move mapping for every boss in `research/ground_truth/semantic/wiki_mapping/`
- four required CI jobs, including a check that data survives a Docker restart

Released as:

```text
v3.0.0
```

---

## V3.1 — Completed

V3.1 established combat ground truth for castle Genichiro (vanilla, all three phases) and rebuilt the product's Genichiro moveset from it. It was first planned as V4 (see the numbering note in section 3).

Delivered:

- a research workspace and pipeline in `research/ground_truth/`: game-file and battle-AI extraction, and a reader for the dev-menu overlay that turns recordings into verified animation IDs
- two verified castle recordings, and a check that every recorded transition is explained by the AI chains
- the castle Genichiro move catalog (63 moves from 45 AI chains), every entry approved by the project owner
- a completeness review of all 353 TAE entries of c7100 and c7110
- the product's Genichiro moveset rebuilt from the catalog: 26 moves, Iaijutsu merged into Receding Tide, texts reviewed against the engine evidence
- `attempts.user_id` NOT NULL

Released as:

```text
v3.1.0
```

---

## V4.0 — First V4 Release

V4 is not finished (Milestone 7 continues, section 3). Its first release went out once the private test ran the whole flow (owner decision, 2026-12-20).

Delivered:

- failure attribution with its blind validations (Milestones 1–2), and the video upload and failure report for castle Genichiro (Milestone 3; pipeline v5)
- the private test on one Google Cloud VM, in visual style B (Milestone 4; the public launch is deferred)
- the Windows companion app (0.4.0) and the analysis of its game-state logs: every move occurrence, the failures and the per-move counts (Milestones 5–6; log analysis `log-v2`)
- Owl (Father), Genichiro, Way of Tomoe and Isshin, the Sword Saint, each through the ground-truth pipeline and a blind measurement
- M8's per-hit responses in the analysis, not yet stored by the site or shown

Released as:

```text
v4.0.0
```

Tagged on `main` at d5669bd (PR #85, dev → main) and published on 2026-12-20. At the release the test server ran 4e91f00, which differs from the tag only in documentation. From 2026-12-22 it ran dev b329e58, which added M8's per-hit storage, API and pages; they are released in v4.1.0.

## V4.1 — Player Responses on the Site

The second V4 release brings Milestone 8 to the product without waiting for Milestone 7 (owner decision, 2026-12-25).

Delivered:

- every hit of a companion fight stored in `fight_hits` (migration `7c2e5a9d4b16`), written by the worker with each analysis
- the fight report and the summary show each move's strikes as one result bar: caught, missed you, met with no HP lost, hit you (owner decision, 2026-12-26); each failure names the strike or strikes behind it, and the timeline lists every strike
- a tester gets each strike's outcomes, and its response only when the game settled it (deflect, guard, Mikiri Counter, Lightning Reversal); the inferred responses, the responses by result and the evidence behind them go to admins only, decided by the API
- a response that Wolf's death hid is marked to check (owner decision, 2026-12-25)
- the handover to Milestone 7: how each move occurrence went, from its strikes (research tool, rules `m7-e-v1`)
- the everyday regression compares every field of a hit
- a rehearsed rollback of the test server (`deploy/README.md`)
- from v4.1.0 on, a product release carries the companion app's exe and SHA-256, copied from its companion release and never rebuilt (owner decision, 2026-12-26; `companion/app/README.md`, Releasing)

Released as:

```text
v4.1.0
```

Tagged on `main` at 2083601 (PR #95, dev → main) and published on 2026-12-26, with the companion app 0.4.0 attached by the release workflow (PR #94). At the release the test server ran 072592c, which differs from the tag only in documentation and the release workflow; the rollback to b329e58 and back was rehearsed the same day (the site down 44 s).

---

# 3. Current Development Focus

## V4 — Automated Gameplay Analysis

V4 answers:

> **What happened during the fight without requiring the player to manually enter everything?**

V4 Milestone 1, the failure attribution prototype on local Genichiro recordings, is done (owner confirmed, 2026-10-16). Its code and tools are in `research/failure_attribution/`, its results in `research/failure_attribution/results.md`: an owner-checked answer set of 7 castle recordings, all HUD failure events correct, and the move behind a failure the top candidate in 88% and among the top three in 93% of the failures in recordings whose parameters were never tuned on them (two rules were added after looking at one of them, so these numbers are optimistic). V4 Milestone 2, reliability validation, is done (owner confirmed, 2026-10-25; `research/failure_attribution/results_m2.md`): on 9 held-out fights labelled blind, failure precision 97% and recall 100%, 81% of the move answers sure and 93% of those right. V4 Milestone 3, video upload and failure report, is done (owner confirmed, 2026-11-18; PR #31; `research/failure_attribution/plan_m3.md`): a user uploads a castle Genichiro recording, the Compose worker checks it and runs the pipeline, and the report lists every failure with its move, how sure, and a clip; end to end, the report equals the research tools'. V4 Milestone 4 is the private test (section 33; `deploy/plan_m4.md`): at most 20 testers on one Google Cloud VM, with visual style B, until 2027-02-17, when the Google Cloud trial ends. The public launch is deferred (owner decision, 2026-11-28): the private test runs the whole flow, and its feedback is about how well moves are recognised, so the product comes first. V4 Milestone 5, whole-fight move detection, is done for castle Genichiro from the game state instead of the video (owner decision, 2026-11-29; owner confirmed done, 2026-12-01; section 38): a standalone companion app (`companion/app`; now 0.4.0, one window with the site inside) reads the fight from the game's memory while the player fights, and video upload stays as the fallback. V4 Milestone 6, per-move counts, is done (owner confirmed, 2026-12-01): each fight report and the summary of all fights say how often each move came, how often it hit and its hit rate. Boss expansion then added Owl (Father) (deployed 2026-12-04, companion 0.3.0) and Sword Saint Isshin with the Way of Tomoe Genichiro, a boss of his own (deployed 2026-12-10, companion 0.4.0), each measured blind before the site took its fights (section 34). V4 Milestone 8, player-response detection, is done (owner confirmed, 2026-12-22; `research/failure_attribution/plan_m8.md`, `plan_m8_product.md`): every hit of a companion fight gets Wolf's response, read from his own animations, and its outcome. Since 2026-12-22 the hits are stored and shown in each fight report and the summary, the inferred responses to admins only. M8 is handed over to M7 with the evaluation rules `m7-e-v1` (`research/failure_attribution/m7_handover.md`). Its formal measurement never passed its bar (section 38); the owner accepted it on the everyday regression. Current: recommendations (M7; plan draft `research/failure_attribution/plan_m7.md`), then more bosses. The third M8 round, frozen at 97490cd, is the last routine full blind validation (owner decision, 2026-12-19): after it, an ordinary change is checked by the everyday regression (`research/game_state/regress_hits.py`: every hit and failure of the local logs, old version against new, one example per cause) and targeted looks within 5–10 minutes of the owner's time; a new blind measurement only when the rules change substantially, key evidence fails, or a new independent accuracy figure is to be published. A comparison of two versions is never reported as an accuracy. The Sekiro Agent (`research/sekiro_agent/`) runs in parallel: a program that fights the bosses by itself; the product never depends on it. Since 2026-12-30 it presses keys in the game, only those the owner has allowed and only in runs the owner starts in person; it reads the game's memory and never writes to it. V4's first release is `v4.0.0` (owner decision, 2026-12-20; section 2); the later V4 milestones ship in 4.x releases. Near-term effort (owner decision, 2026-12-19): about 80% of development time goes to the Agent and 20% to the product; the product order is M7, then the next boss. The Agent beat the Way of Tomoe Genichiro (accepted as A8) and all three phases of castle Genichiro on 2026-12-31, and Sword Saint Isshin on 2027-01-01, each without losing HP on the hardest setting; still open are ten such wins in a row over the Way of Tomoe (A9), and Owl (Father) is next (`research/sekiro_agent/A_SERIES.md`). Before M3's report was designed, the next version of the attribution classifies a failure by the action that hit the player and the response it needs, not by the AI chain (owner decision, 2026-10-25): an arrow that opens a combo is its own move, and the perilous thrusts countered by Mikiri are one move; the owner approves the action-to-move table. That version 2 passed (owner confirmed, 2026-11-13; `research/failure_attribution/results_v2.md`): frozen at 6c590d1 and run once on 9 new fights labelled blind, failure precision and recall 100%, 86% of the move answers sure and 93% of those right (100% after the owner rechecked the four disagreements and found them labelling slips). Every new version keeps the M2 protocol (`plan_m2.md`): frozen, then measured on new recordings without the overlay, labelled blind, and never changed because of a test recording's errors. The V3.1 research in `research/ground_truth/` remains the input: the owner-approved move catalog, the AI chains, and the dev-menu recordings, which double as labelled reference data.

**Numbering.** The combat ground-truth stage was first planned as V4. It mainly added a research foundation and a Genichiro content update to the V3 product, so it became V3.1 and shipped as `v3.1.0` (owner decision, 2026-10-15). The later stages moved down by one: automated gameplay analysis is V4 and the multi-game platform V5. Commits, PR #23 and research notes written before that date use the old names.

V3 and V3.1 are released. Sections 7–17 remain the reference for how the current product is built; their product rules (lightweight attempt recording, honest analytics, per-user isolation, one language per page) still apply. Sections 18–36 remain the reference for the ground-truth pipeline, which every later boss goes through (section 34).

V4 Milestone 4 is the private test: testers record their fights with the companion app (castle Genichiro, Owl (Father), the Way of Tomoe Genichiro, Sword Saint Isshin) or upload a castle Genichiro recording, on a test server with visual style B. The public launch is deferred (section 33).

Resurrection mod work is deferred (section 35). Boss expansion has done Owl (Father), the Way of Tomoe Genichiro and Sword Saint Isshin; the next boss comes after M7 (section 34).

Practice recommendations are part of V4.

---

# 4. Current Architecture

The product (updated 2026-12-12):

```text
Browser ──────────────┐
Companion app ────────┤   Windows; reads the game's memory, read-only; the site in a WebView2 window
                      ↓
React + TypeScript    (same-origin)
                      ↓   HTTP / JSON
FastAPI routers → services → SQLAlchemy → PostgreSQL
                      ↓   files under RECORDINGS_DIR: uploaded videos, fight logs, clips, app logs
Analysis worker       (Docker Compose service, polls PostgreSQL)
                      ↓
analysis/sekiro_analysis   gamelog/: the companion app's logs · the video pipeline: uploaded recordings
```

- **Frontend** (`frontend/`): React + TypeScript; it knows the API, never the database.
- **Backend** (`backend/app/`): routers `auth`, `bosses`, `attempts`, `sekiro` (dashboard), `recordings`, `fights`, `companion`, `admin`; each delegates to a service.
- **Worker** (`backend/app/worker/`): claims queued recordings (format and content checks, then the video pipeline), queued fight logs (the game-state analysis) and recordings attached to fights (clips); writes failures, move occurrences and results with the analysis version; `scripts.reanalyze` puts a recording or a fight back in the queue.
- **Analysis package** (`analysis/sekiro_analysis`): shared by the worker and the research scripts. `gamelog/` analyses the companion logs from per-boss data (`bosses.py`, `tables/`); the video pipeline reads a data folder mounted read-only, never baked into the image, with OpenCV pinned (section 38).
- **Companion app** (`companion/app`, C# on .NET 10, Windows Forms with WebView2): writes one gzip CSV log per fight and uploads it with a revocable token; it never writes to the game (section 38).
- **Files** stay on disk under `RECORDINGS_DIR` (a Docker volume), never in database columns (section 39).
- **Private test** (`deploy/`): one Google Cloud VM, Docker Compose, Caddy with HTTPS and a shared password, database backups (section 33).

Docker Compose provides the local stack: `postgres`, `backend`, `worker`, `frontend`.

The frontend must not depend directly on PostgreSQL or raw persistence details.

The backend should preserve clear separation between:

```text
routers
services
database access
domain / API models
```

Do not place substantial database or analytics logic directly inside route handlers. Analysis logic belongs in `analysis/sekiro_analysis`, which the worker calls; the API does not run analyses.

---

# 5. Current Core Domain Model

Boss content (global, from `backend/seed/bosses.json`):

```text
Game
 └── Boss            position (list order), crest
      ├── BossPhase
      └── Move

BossPhase
   ↕
PhaseMove
   ↕
Move
```

Player data (every row owned by its user):

```text
User                  preferred_language, is_admin
 ├── UserSession      server-side session, only a hash of the token stored
 ├── Attempt          manual: result, phase reached, failure move / Other / Not Sure, notes
 ├── Recording        an uploaded video (castle Genichiro)
 │    └── RecordingFailure    a failure: type, phase, move or candidates, how sure, clip
 ├── CompanionToken   the app's upload token: hash only, revocable
 ├── Fight            one fight from the companion app: boss, log file, analysis version, phase reached, won,
 │    │               cut plays, lightning reversals, chain mismatches; optionally a recording attached for clips
 │    ├── FightOccurrence     one play of a product move (M5): time, phase, move or candidates, animations, hit
 │    └── FightFailure        a failure merged by the M1 rules: type, phase, move or candidates, events, clip
 └── CompanionLog     the app's own log, sent for the administrator
```

Every query on player data is scoped to the authenticated user (section 7.3); only the read-only admin view crosses users. Boss content stays global. M8 added per-hit data in the table `fight_hits` (migration `7c2e5a9d4b16`): one row per hit, linked to its move occurrence and its failure, with the player's response, the outcomes and the press evidence. The server decides that the inferred and unverified responses go to admins only (`research/failure_attribution/plan_m8_product.md`).

---

# 6. Important Meaning of `Move`

The current production `Move` model should be understood as:

> **a human-readable semantic move**

Examples:

```text
Floating Passage
Perilous Thrust
Sweep
Lightning Attack
```

It is **not** currently:

- a raw engine animation
- a TAE event
- a behavior state
- an HKS event
- an attack parameter
- a guaranteed one-to-one gameplay action

Do not assume:

```text
Move
=
Animation
```

This distinction becomes critical in V3.1.

---

# 7. V3 Product Principles

## 7.1 Preserve Lightweight Attempt Recording

The manual attempt form remains:

```text
Result
Phase Reached
Failure Move / Other / Not Sure
Optional Notes
```

Do not require users to manually record:

- every move encountered
- number of deflects
- Mikiri attempts
- posture events
- healing usage
- every player response
- detailed combat timelines

Those belong to future gameplay observation.

---

## 7.2 Preserve Honest Analytics

The application may derive:

```text
Floating Passage recorded failures: 5
```

It must not claim:

```text
Floating Passage success rate: 75%
```

unless the system knows how many times the move actually occurred.

Before V4 automated gameplay observation, the denominator usually does not exist.

---

## 7.3 Per-User Isolation Is Mandatory

Every user-owned attempt query must be scoped to the authenticated user.

A user must never:

- read another user's attempts
- alter another user's attempts
- affect another user's analytics
- submit another user's `user_id`

Boss reference content remains global.

User attempts remain personal.

**Exception (owner decision, 2026-11-18): the read-only admin view.** During the M4 private test an admin (`users.is_admin`, set only on the server with `python -m scripts.set_admin <username>`) may list every user's recordings and open their reports and clips, and nothing more: no edit, delete or reassignment, and no API changes who is an admin. For everyone else the admin paths are a 404. Whether it stays after the public launch is decided in M4 step 4 (`deploy/plan_m4.md`); the owners' own endpoints stay strictly per user.

---

# 8. V3 Milestone 1 — Accounts and Authentication ✅

Already completed.

Current expected behavior includes:

- registration
- login
- logout
- current-user lookup
- argon2 password hashing
- server-side sessions
- httpOnly cookie
- SameSite behavior appropriate for same-origin deployment
- only a hash of the session token stored in the database

Do not replace the existing session design with JWTs merely because JWTs are common.

The current same-origin server-side session model is appropriate.

---

# 9. V3 Milestone 2 — User-Owned Attempts ✅

Already completed.

Current expectations:

- new attempts belong to the authenticated user
- ownerless historical attempts are preserved
- ownerless historical attempts are hidden
- since V3.1 every attempt has an owner: `attempts.user_id` is NOT NULL (section 32)
- explicit claiming is supported
- request bodies do not control ownership

Do not silently delete historical attempts.

---

# 10. V3 Milestone 3 — Per-User Analytics and Isolation ✅

Already completed.

The following must remain user-scoped:

- attempt history
- boss analytics
- progression
- recent-attempt comparisons
- Sekiro dashboard

Do not change the mathematical definitions of V2 analytics solely because user identity was added.

---

# 11. V3 Milestone 4 — Bilingual Interface ✅

Implement English / Chinese product support.

## User Preference

Logged-in users:

```text
language preference
→ stored in user account
```

Visitors:

```text
language preference
→ browser storage
```

The initial visitor language may use browser language.

---

## Interface Translation

Use a lightweight translation layer.

Example concept:

```typescript
t("nav.dashboard")
t("auth.login")
t("attempt.record")
```

For only English and Chinese, do not introduce a heavy localization framework unless the current simple approach becomes inadequate.

---

## Boss Content

Existing supported boss content should have both English and Chinese display forms where practical:

- boss name
- location
- phase names
- move name
- description
- telegraph
- counter
- common mistakes

Do not claim a Chinese term is official unless the source supports that claim.

If a translation is authored manually, treat it as a translation.

---

## Language Rule

A page should normally display one language at a time.

Avoid mixed-language content such as:

```text
Floating Passage 浮舟渡
```

unless there is a deliberate product reason.

---

## Delivered

- language switch in the nav bar; `users.preferred_language` (set through `PATCH /api/auth/me`) for logged-in users, `localStorage` for visitors, and the browser language on a first visit
- every interface string in `frontend/src/i18n/messages.ts`; the Chinese table must have exactly the same keys as the English one, enforced by the TypeScript type
- Chinese boss names, locations, phase names, move names, descriptions, telegraphs, counters and common mistakes for the existing bosses
- the seed rejects an English text field without its Chinese version, and a move without a Chinese name
- `moves.name_zh_source` is `wiki` (with `name_zh_source_url`, checked by a database constraint) only when the full name appears on a Chinese wiki page; everything else is `translation`
- Chinese move descriptions are translations of the sourced English text; the Chinese moveset shows one note saying so
- move descriptions appear as a hover tooltip and under the move select when recording an attempt

The user reviewed all Chinese content.

---

# 12. V3 Milestone 5 — Existing-Content Cleanup ✅

This milestone has changed significantly from the old roadmap.

## Old Requirement

The previous plan required:

```text
all main bosses
+
reviewed Wiki movesets
```

That is no longer the V3 target.

---

## New Requirement

Review the content already present.

Goals:

- fix obvious inaccuracies
- remove misleading descriptions
- preserve source links
- avoid placeholder content
- preserve phase relationships
- identify uncertain content
- do not invent missing moves

Do not bulk-add every remaining Sekiro boss from Wiki data solely to finish a checklist.

---

## Progress

The existing content was reviewed against both Fextralife and Fandom, and the user decided each item. Done on `dev`:

- fixed: True Corrupted Monk phase 2 keeps her phase-1 moves; Guardian Ape gains the phase-2 Jumping Sweep; misattributed or misleading text corrected; Owl (Father)'s Shadowfall named as the combat art 秘传·巨型忍者落杀
- the Isshin fight starts with a Genichiro, Way of Tomoe phase (only the moves both wikis agree on); Isshin's own phases are now 2-4, and existing Isshin attempts were moved up one phase by a migration
- actions that cannot end an attempt were removed from the movesets (Owl's zig-zag, Guardian Ape's roar, Lady Butterfly's rafter jump, Great Shinobi Owl's Shinobi Charm)
- both Owls gained Mikiri Counter, from Fandom, using the new move-level source fields
- move types made consistent
- the cross-wiki mapping for every boss is in `research/ground_truth/semantic/wiki_mapping/`; it records what both wikis say, including what the product does not use

Decided: Lady Butterfly and Guardian Ape keep their current move lists. Fandom's more specific lists are recorded in the mapping, and V3.1 rebuilds these movesets from engine evidence.

---

# 13. Wiki Data Policy

Wiki sources are useful for:

- move names
- human descriptions
- strategy descriptions
- community terminology
- discovery

Wiki sources are **not assumed to be complete ground truth**.

If two sources disagree:

```text
do not silently pick one
```

If the application cannot confidently resolve the disagreement:

```text
record uncertainty
or
defer to V3.1 research
```

Do not manufacture a confident answer.

Optional move fields:

Only fill `telegraph` and `common_mistakes` when the source explicitly states them.

Leave them null rather than inferring them from the description or from general game knowledge.

---

# 14. V3 Content Completeness Definition

V3 requires:

> **product-level content quality**

V3 does not require:

> **engine-level combat completeness**

Product-level quality means:

- the existing content is useful
- obviously wrong content is corrected
- major user-facing moves are represented
- uncertain information is not presented as fact

Engine completeness belongs to V3.1.

---

# 15. V3 Milestone 6 — Hardening and Release ✅

Before releasing V3:

- backend tests pass
- frontend tests pass
- TypeScript typecheck passes
- lint passes
- frontend build passes
- frontend-backend integration tests pass
- Docker Compose build passes
- Docker smoke test passes
- authentication isolation remains covered
- bilingual behavior is tested
- data survives a Docker Compose restart (checked by the `docker` CI job)

The application remains locally deployable through Docker Compose.

Release:

```text
v3.0.0
```

---

# 16. V3 Non-Goals

Do not implement in V3 unless explicitly requested:

- public cloud deployment
- production domain / HTTPS
- complete engine-derived movesets
- exhaustive character animation extraction
- full reverse engineering pipeline
- practice recommendation algorithms
- video upload
- computer vision
- automatic move detection
- automatic response detection
- gameplay telemetry
- true per-move success rates
- Black Myth: Wukong
- Redis without a demonstrated need
- Kafka without a demonstrated need
- Kubernetes solely for portfolio complexity
- microservices without a demonstrated need

---

# 17. V3 Success Criteria

V3 is complete when a user can:

```text
Open Application
      ↓
Choose English / 中文
      ↓
Register / Log In
      ↓
Browse Existing Boss Content
      ↓
Record Attempts
      ↓
See Only Personal Attempts
      ↓
See Only Personal Analytics
      ↓
Restart Docker Stack
      ↓
Data Persists
```

V3 proves the product architecture.

It does not claim complete combat knowledge.

---

# 18. V3.1 — Combat Ground Truth Foundation

V3.1 answers:

> **What boss actions actually exist, and what evidence supports the semantic moves used by the product?**

This version exists because the Wiki-only approach is not sufficiently reliable for later automated gameplay analysis.

V3.1 is primarily:

```text
runtime instrumentation
+
reverse engineering
+
data engineering
+
semantic mapping
```

Do not treat V3.1 primarily as a machine-learning milestone.

---

# 19. V3.1 Evidence Model

Ground truth should be based on several evidence layers.

Conceptually:

```text
Gameplay Observation
        ↕
Runtime Behavior/Event
        ↕
Engine Animation
        ↕
TAE / Attack / Projectile / Effect Data
        ↕
Semantic Move
```

No single source should automatically override all others.

**The project owner decides what is ground truth.** Claude and any tooling gather evidence, compare sources and propose, stating their uncertainty. They never mark a semantic move, an engine mapping or a phase structure as verified on their own.

---

# 20. Rulesets

Every dataset carries its combat ruleset.

V3.1 covers only:

```text
Vanilla Sekiro
```

The Resurrection mod is a separate ruleset. Its work is deferred until after `v3.1.0` (section 35), but the ruleset label stays on every dataset so it can be added later without reworking vanilla data.

Version metadata should be preserved where possible.

Do not combine Vanilla and Resurrection observations into one unlabeled dataset.

The same semantic move may have different:

- animations
- timing
- combo structure
- runtime events
- phase behavior

across rulesets.

---

# 21. Ground Truth Research Must Stay Separate Initially

Do not immediately add unstable reverse-engineering concepts to production PostgreSQL.

Begin with a research workspace.

Recommended:

```text
research/
└── ground_truth/
    ├── README.md
    ├── rulesets/
    ├── characters/
    ├── engine/
    ├── semantic/
    ├── observations/
    ├── annotations/
    └── scripts/
```

Example responsibilities:

```text
rulesets/
→ ruleset version metadata (vanilla in V3.1)

characters/
→ product boss ↔ character ID mappings

engine/
→ animation / runtime / TAE metadata

semantic/
→ semantic move mappings

observations/
→ runtime gameplay observations

annotations/
→ video timestamp labels

scripts/
→ extraction / validation utilities
```

`research/ground_truth/` already exists. V3 Milestone 5 added `semantic/wiki_mapping/`: one JSON file per boss that lines up product moves with Fextralife and Fandom entries, plus `scripts/wiki_mapping_report.py`, which rebuilds the readable report and checks that every product move is mapped exactly once. Use it as the starting candidate list for the semantic catalog and as the baseline for measuring the gap to engine-level ground truth.

---

# 22. Copyright / Repository Rule

Do not commit proprietary game assets to Git.

Do not commit:

- original game binaries
- extracted full game archives
- FromSoftware animation bundles
- proprietary model/texture files
- large copyrighted gameplay assets without a clear reason and permission

Prefer committing:

- scripts
- hashes
- derived metadata
- mappings
- identifiers
- annotations
- documentation

Raw extracted game assets should remain local and gitignored.

Renders made from the game's models and animations (frames, clips, galleries) and image features computed from them are game-derived too: they stay local, like the analysis data folder (section 38). The render tools are committed as scripts; DS Anim Studio's libraries are referenced by a local path and never committed.

---

# 23. V3.1 Milestone 1 — Research Foundation

Create:

- vanilla ruleset metadata (Resurrection metadata is deferred with the rest of the Resurrection work)
- research folder structure
- ground-truth schema drafts
- local asset paths through configuration
- `.gitignore` rules
- scripts for safe metadata extraction

Do not modify the production DB merely to anticipate later needs.

---

# 24. V3.1 Milestone 2 — Genichiro Runtime Pilot

Use Genichiro as the first vertical slice.

Vanilla only.

Objectives:

1. identify relevant character IDs
2. enable the available debug/developer instrumentation
3. record gameplay
4. observe runtime behavior/event/animation identifiers
5. align identifiers with visible attacks

First prove:

```text
visible action
→ runtime identifier
```

for a small number of representative attacks.

Do not attempt full game extraction before proving this bridge works.

Once the bridge is proven, recording is targeted at gaps in the semantic catalog (section 29): moves with only static or ambiguous evidence, and moves the product will support that lack a reference clip. Do not try to record every animation in the game files.

---

# 25. V3.1 Runtime-First Principle

Prefer:

```text
observe action in game
        ↓
capture runtime identifier
        ↓
search relevant files
        ↓
trace engine evidence
```

over:

```text
extract thousands of animations
        ↓
inspect everything manually
        ↓
guess which animation matches gameplay
```

Runtime instrumentation should shrink the static reverse-engineering search space.

---

# 26. V3.1 Milestone 3 — Static Engine Mapping

After obtaining runtime identifiers, trace them into engine data.

Possible chain:

```text
runtime event
    ↓
HKS / behavior logic
    ↓
animation
    ↓
TAE
    ↓
AtkParam / Bullet / SpEffect
```

Use:

- Debug Menu / developer runtime information
- targeted original-game extraction
- DSAnimStudio or equivalent animation inspection
- TAE extraction
- parameter inspection

only as required.

Do not introduce tooling simply because it exists.

---

# 27. Resurrection Analysis Strategy (Deferred)

Deferred until after `v3.1.0`, together with section 35. Kept here for when that work starts.

Treat Resurrection as:

> **a separate ruleset and a useful differential clue**

The mod override directory shows which resources Resurrection replaces.

Prefer:

```text
Mod Override First
        ↓
Trace Changed Resources
        ↓
Vanilla Extraction On Demand
```

instead of extracting the entire vanilla game immediately.

Later compare:

```text
Vanilla
    ↕
Resurrection
```

at the levels of:

- runtime behavior
- combo transitions
- animation sequence
- TAE timing
- attack/projectile/effect parameters

---

# 28. Engine Action vs. Semantic Move

Do not force:

```text
1 Engine Animation
=
1 Semantic Move
```

A semantic move may contain:

```text
Animation A
Animation B
Animation C
```

One low-level action may also be reused in several contexts.

Expect the eventual relationship to possibly be:

```text
SemanticMove
      ↕
many-to-many
      ↕
EngineAction
```

Preserve this uncertainty until actual data confirms the schema.

---

# 29. V3.1 Milestone 4 — Genichiro Semantic Catalog

The catalog lists every action that can hit the player, cause a mistake, break the player's posture or kill. Guards, deflects, steps, dashes and hit reactions are engine actions, not moves. An animation can be only part of a move.

Build the draft from the battle AI (each AI option usually requests one complete move chain, with branches and trigger conditions), TAE, runtime recordings, wiki names as candidates, and animation previews. Group variants under a move family: Genichiro's three Floating Passage variants are one family.

Every entry carries an evidence status: `runtime observed`, `static evidence only` or `to confirm`. The project owner confirms every name, grouping and variant.

Outputs: a reviewable move ↔ animation table, and time-labelled reference clips for the moves the product will support.

**Rendered move clips (owner decision, 2026-11-28).** Every catalog chain can be rendered straight from the game files, with no recording: the model, the animation and its root motion, weapons shown or hidden by bone scale as in the game, and the encounter's model display mask (`research/ground_truth/scripts/render/`). The owner judged Genichiro's 63 rendered moves enough to recognise and name moves. For a new boss, the look and the names of moves are reviewed on these clips. Dev-menu recordings still give the runtime evidence (which chains occur, the phase structure, when one animation hands over to the next) and the recognition references. Grey renders were tried as references and failed (2026-11-29). Used alone, the right move came first in 27% of the labelled failures, against 91% with gameplay references; added to the gameplay references, they changed nothing. The image features see the appearance gap: no textures, background or Wolf. The poses were right (`research/ground_truth/scripts/render/README.md`). A render shows how a move looks, not its exact in-game timing: the phase-3 throw's follow-up (c7110 4110) kicks about 0.2 s earlier in the game than in the raw animation, cause unknown.

For each semantic move, gather evidence such as:

- ruleset
- character ID
- phase
- runtime events
- animation IDs
- TAE evidence
- parameter references
- gameplay observations
- video examples
- confidence

Example conceptual record:

```json
{
  "move_slug": "floating-passage",
  "ruleset": "vanilla",
  "phases": [1, 2],
  "runtime_events": [],
  "animation_ids": [],
  "observed_clip_count": 0,
  "tae_verified": false,
  "confidence": "unknown"
}
```

This is an illustrative schema only.

Do not lock production architecture to it prematurely.

---

# 30. Confidence

Ground-truth mappings should support an evidence/confidence concept.

Possible values:

```text
high
medium
low
unknown
```

Confidence should be based on evidence, not intuition.

For example:

```text
high:
runtime observed
+
animation matched
+
TAE / attack evidence
+
multiple gameplay examples
```

Do not automatically treat a Wiki description as `high`.

Confidence values are proposals until the project owner confirms them.

---

# 31. V3.1 Milestone 5 — Completeness Review

For each supported boss define:

```text
E = engine combat candidates
R = runtime-observed actions
S = semantic moves
```

Classify every engine candidate as:

```text
mapped_to_semantic_move
non_combat
locomotion
hit_reaction
cinematic_or_scripted
duplicate_or_shared
unused_or_unreachable
unknown
```

Investigate unexplained combat candidates.

The goal is:

```text
unknown combat-relevant actions
→ as close to zero as practical
```

Do not claim absolute mathematical completeness unless evidence supports it.

---

# 32. V3.1 Milestone 6 — Product Integration

Only after the research schema stabilizes:

- correct inaccurate production moves
- improve phase mappings
- sync verified semantic content
- preserve attempt foreign-key integrity
- make `attempts.user_id` NOT NULL through a migration. V3 left it nullable so attempts recorded before accounts existed could stay ownerless until claimed with `python -m scripts.claim_attempts <username>`. The migration should fail loudly if any ownerless attempts remain.
- consider adding ruleset support
- consider adding engine-action mappings

**Delivered for castle Genichiro (owner decisions, 2026-10-15):**

- the product moveset rebuilt from the owner-approved catalog: 26 moves instead of 22, five new ones that neither wiki lists, Iaijutsu merged into Receding Tide, several moves extended to phase 3, and the owner's English and Chinese names (`research/ground_truth/semantic/genichiro_product_moveset.md`)
- move texts reviewed against the engine evidence; new moves have no text yet (`semantic/genichiro_content_review.md`)
- a migration that moves Iaijutsu attempts to Receding Tide before deleting the move
- `attempts.user_id` NOT NULL; the migration refuses to run while ownerless attempts remain
- the cross-wiki mapping marks every Genichiro row `owner_confirmed`, with the catalog entries behind it
- the moveset source line reads "Some descriptions from:", since not every text comes from the wiki
- no engine-mapping tables: the research catalog stays the source of the move ↔ animation chains (owner decision)

The product seed is written from the research files by `research/ground_truth/scripts/ai/sync_seed.py`; change the moveset there, not by hand. Importing V1 history now needs an owner: `python -m scripts.import_v1_data --attempts <file> --owner <username>`.

Potential future tables:

```text
rulesets
boss_variants
engine_actions
move_engine_actions
```

These are not mandatory names.

Let the actual research data determine the relational model.

---

# 33. Public Deployment (V4)

Public deployment moved from V3.1 to V4 (owner decision, 2026-10-12). The public product starts with the end-to-end flow: a user uploads a recording and sees their failures and the moves that caused them. It comes right after the video upload and failure report (section 38).

**Deferred (owner decision, 2026-11-28).** The private test runs the whole flow without process problems; testers' feedback is about how well moves are recognised. So the public launch waits, and product work comes first (section 38). The private test server stays up as the end-to-end test bed until 2027-02-17, when the Google Cloud trial ends. The project owner decides when to launch; the checklist below still applies then.

Before deployment ensure:

- the upload → failure report flow works and has passed reliability validation
- authentication works reliably
- user isolation is tested, uploaded recordings included
- bilingual UI works
- database migrations are reproducible
- verified content is distinguishable from uncertain content
- the whole site uses visual style B「天守之夜」, with original graphics only (no game art, section 22; owner decision, 2026-11-18; tokens in `research/failure_attribution/plan_m3.md`, decision 16)
- the worker's data folder is on the server, never in the image (section 38)

Rehearse with a private deployment once the upload work begins. A small invite-only deployment is fine if outside feedback is needed sooner.

Production concerns may include:

- HTTPS
- production PostgreSQL
- secure environment variables
- database backups
- migration execution
- secure cookies
- deployment workflow
- logging
- recovery
- object storage for uploaded recordings
- background processing for video analysis, and its cost
- upload size limits
- retention and privacy rules for users' recordings

Choose infrastructure based on actual hosting requirements.

Do not introduce Kubernetes by default.

---

# 34. Boss Expansion

Not part of V3.1 (owner decision, 2026-10-13). It was to start once the whole Genichiro sequence of section 38 works end to end; the public launch no longer gates it (owner decision, 2026-11-28). It starts now, with Owl (Father), ahead of M8 and M7 (owner decision, 2026-12-01): through the companion app, M5 and M6 work for castle Genichiro, and a new boss needs no video references, only its ground truth and its action-to-move table. The target is every boss the game lets the player fight again, 17 by the owner's count (2026-11-18); per-boss product features such as the style B crest are stored as boss data, not hard-coded for the current nine.

**Done so far**, each through the steps of its plan (`research/ground_truth/plan_owl_father.md`, `plan_sword_saint_isshin.md`): Owl (Father), measured 2026-12-03 and deployed 2026-12-04 (companion 0.3.0); Sword Saint Isshin and the Way of Tomoe Genichiro, a boss of his own since 2026-12-07, measured 2026-12-09 (passed on the rechecked numbers, owner decision) and deployed 2026-12-10 (companion 0.4.0), with a patch the same day (3075 is 弱弹竖砍; the phase 2-3 counter slash is 拼刀反斩（剑）). The final fight is uploaded as two fights; that split and Tomoe's win at 1 HP wait for the first real final-fight log. The owner put M8 and M7 before the next boss (2026-12-10).

Each new boss then goes through the whole pipeline once: the ground truth (V3.1 tooling) and the data that V4's recognition needs, such as reference clips and labels. Expanding earlier would mean redoing those bosses once V4 shows what it needs.

Expand boss-by-boss.

Do not immediately process every boss in parallel.

Prefer representative progression:

```text
Genichiro
↓
another humanoid boss
↓
beast boss
↓
projectile/special-effect-heavy boss
↓
late-game complex boss
```

Reuse tooling aggressively.

The ground-truth pipeline should become more automated with each boss.

Plan for the expansion (2026-11-28). The 17 fights use 11 character models. Genichiro's covers castle Genichiro, Inner Genichiro and the first phase of the Isshin fight; the Owl model covers three fights; the Isshin, Corrupted Monk and Guardian Ape models two each. Animations, references and renders belong to a model, so a shared model is processed once.

- Before the second boss: move the Genichiro-specific constants into per-boss data (the castle AI rules, `SAME_MOTION`, the plain-arrow lists, name templates, scene references, the Tomoe name check), and put the render tools in the repository.
- Then, for each boss:
  1. decompile the AI and draft the catalog;
  2. render the catalog for the owner's review (section 29);
  3. make targeted dev-menu recordings for what the reference coverage lacks;
  4. label fights;
  5. run a blind measurement.
- Time each step on the second boss (proposed: the Owl model) to estimate the rest.

---

# 35. Deferred — Resurrection Ground Truth

Not part of V3.1's vanilla milestones. It starts after `v3.1.0`; whether in a v3.x release or after V4 is the project owner's decision.

Once the vanilla pipeline is understood, build the Resurrection mapping.

Classify differences as:

```text
unchanged
modified
new_in_resurrection
vanilla_only
same_semantic_move_different_engine_sequence
```

Every gameplay/video observation must carry its ruleset.

This becomes essential for future CV training.

---

# 36. V3.1 Release Boundary

Do not block `v3.1.0` on ground-truth completeness for every Sekiro boss.

Recommended `v3.1.0` target:

```text
Genichiro ground-truth pipeline proven
+
castle Genichiro move catalog confirmed by the project owner
+
verified production integration
```

Public deployment is not part of `v3.1.0`; it comes in V4 (section 33).

Boss expansion is not part of V3.1 either. It follows the Genichiro end-to-end flow (section 34), so ground-truth completeness for other bosses never blocks a release.

Resurrection is not part of `v3.1.0` (section 35).

---

# 37. V4 — Automated Gameplay Analysis

V4 answers:

> **What happened during the fight without requiring the player to manually enter everything?**

The desired long-term flow is:

```text
Upload Gameplay
      ↓
Detect Boss / Ruleset
      ↓
Detect Phase
      ↓
Detect Move Occurrences
      ↓
Detect Player Responses
      ↓
Compute Analytics
      ↓
Recommend Practice
```

---

# 38. V4 Development Order

Do not jump directly to full automatic fight understanding.

Use:

```text
1. Failure attribution prototype on local recordings
   (hand-labelled answer set; detect damage / posture break / death
    → look back → identify the move → merge one failure → failure report)
2. Reliability validation on independent recordings
3. Video upload and failure report (failure counts per move)
4. Private test (section 33): until 2027-02-17; the public launch is deferred
5. Whole-fight move detection (short clips first, then temporal segmentation)
6. Per-move counts: how often each move came and how often it hit
7. Player-response detection (V4 Milestone 8: deflect, guard, dodge, jump, Mikiri)
8. Recommendations from the counts and the responses (V4 Milestone 7)
```

The order of 6–8 changed (owner decision, 2026-11-28). Counting occurrences and hits needs only milestone 5: a failure is a hit, so "came 12 times, hit you 5" is valid once occurrences are observed (section 40). Recommendations can build on those counts (section 41). Player responses were planned as the hardest step, because the overlay shows only the boss's animations, so they came last and refine the counts into handled versus failed. Then the order of 7 and 8 changed again (owner decisions, 2026-11-30 and 2026-12-10): the companion log holds Wolf's own animations, so responses are read rather than guessed, and recommendations need how each move was handled; responses come first. The milestone numbers stay (M8 responses, M7 recommendations). The aim is a fuller product for the second tester batch. Milestone 5 (owner decisions, 2026-11-29; `research/failure_attribution/plan_m5.md`):

- **An occurrence** is one play of a product move under the version-2 rules: an action the version-2 table counts apart counts as its own occurrence.
- **The bar**: occurrence recall and precision of at least 90%, and sure answers right at least 90%.
- **References**: version 5's gameplay references; rendered references failed (section 29).
- **Development**: the overlay readings of the six dev-menu recordings give every occurrence without new labelling.
- **The frozen version** is measured on 3–5 new dev-menu fights, where the overlay gives the answers and is masked for the analysis, plus 1–2 normal fights labelled blind for the failure check.
- **Skeleton comparison** was tried in a separate session and stopped (owner, 2026-11-29). The boss's pose estimated from the footage (RTMPose) was too noisy: median joint error 21 cm, wrists within 20 cm only about 30% of the time, left and right swapped in 18% of frames. On a single frame, the right animation came first only 11–14% of the time. The write-up is on branch `feature/pose-match`.

**Game state instead of video** (owner decisions, 2026-11-29). Video has a ceiling that no model removes: the boss is off screen or behind Wolf, and a move cut off a few frames before its damage window looks like one that reached it. The game state gives the boss's animation, the time into it and its length, and both characters' HP and posture on every frame. The owner chose a standalone companion app over a mod, and video upload stays as the fallback for players without the app. The video-based detection is paused at occurrence recall 90% and precision 88% on development data (branch `feature/m5-whole-fight`), and the failure report was not merged into its timeline.

- **Read-only**: the app opens `sekiro.exe` with `PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION` and only calls `ReadProcessMemory`. It never writes game memory, injects code or changes game files.
- **Game version 1.06 only**, checked against the `sekiro.exe` hash in `research/ground_truth/rulesets/vanilla.json`.
- **Sources**: the HP, posture, position, enemy-list and lock-on offsets come from GrigLog's SekiroNumbersMod, which has no license file: use those facts and credit it, never copy its code. The project found the boss's animation itself (`research/game_state/README.md`).
- **Feasibility passed** (2026-11-29; branch `feature/game-state-spike`). In a 13.8-minute dev-menu fight, the boss's newest-started animation agreed with the overlay in 94.7% of the frames once the overlay's own misreads (3 read as 8) were left out; 10 hand-checked frames all matched, within 1–2 frames of animation time. The remaining frames are the overlay's blend display: during a blend its line 1 is the outgoing animation. Without the debug menu a whole fight read the same: every ID is in Genichiro's TAE lists, c7100's in phases 1–2 and c7110's in phase 3.
- **Wolf's animation** is read the same way, from his own animation record; it judges posture breaks, lightning reversals and, in M8, the player's responses. His behavior-graph state names come from c0000 and the graph stays local (section 22).
- **Not found yet**: the full list of animations playing during a blend (the boss's record keeps only the last five frames).

The app's plan is `companion/plan.md` (approved by the owner, 2026-11-29, every decision as recommended): reader completion, analysis from the log, a frozen measurement under the M2 protocol, the site's part, the app, then the second tester batch. Steps 1–3 are done; the measurement passed (owner confirmed, 2026-11-30; `research/game_state/README.md`): the analysis frozen at cbb688c, run once on 4 new fights without the overlay, found all 28 failures with no false ones, sure of every move and right on 26 as labelled blind (28 after the owner rechecked the two disagreements and found them labelling slips), and 40 of 40 sampled move occurrences right. The rules it adds to the overlay answers (a posture break and a lightning reversal are judged by Wolf's own animation, read from his behavior graph) are owner-approved. Steps 4 (the site) and 5 (the app) are done (2026-11-30); the app is at 0.4.0 (2026-12-10).

Milestone 8 is done (owner confirmed, 2026-12-22; `research/failure_attribution/plan_m8.md`, items 1–32). Responses are read from Wolf's animations in the companion log, for companion fights only; uploaded videos keep failure counts.

- **What a hit gets.** Every hit an occurrence reaches gets the player's response: deflect, guard, Mikiri or Lightning Reversal (the game's own verdicts); dodge, jump, prosthetic tool, combat art, attack, guard up without a block or no action (inferred from what Wolf began last); or unclear. It also gets its outcomes: HP lost, posture broken, death, both recoiled, met at no cost or no contact. Every failure is traced to its hits.
- **Wolf's animation table** covers every animation of his a boss fight can play. It was built from all 2327 of his animations in the game files, and the owner approved how they are sorted (2026-12-16).
- **The formal measurement never passed** (`research/failure_attribution/results_m8.md`):
  - round 1 (frozen 4617d19): the inferred responses agreed 40/50 = 80%, bar 90%;
  - round 2 was void twice;
  - round 3 (frozen 97490cd) failed its automatic check on two conflicts that were bugs of the check; the inferred cards agreed 27/30.

  Round 3 is the last routine blind validation (owner decision, 2026-12-19); changes are checked by the everyday regression (section 3).
- **On the site since 2026-12-22** (`research/failure_attribution/plan_m8_product.md`): the hits are stored (`fight_hits`) and shown, since 2026-12-26 as one result bar per move; released in v4.1.0. The inferred and unverified responses go to admins only until the owner decides otherwise.
- **The handover to M7** (`research/failure_attribution/m7_handover.md`) fixes the evaluation rules `m7-e-v1`:
  - success is a perfect deflect, a guard or an inferred dodge;
  - the rate's denominator adds the failures and the unhandled contacts;
  - each failure counts once, with every cause kept;
  - the first M7 version is for admins only.

At first the system proposes move candidates and a person confirms them. Recordings made with the dev-menu overlay are labelled reference data; mask the overlay when training or evaluating.

Milestone 3 also checks that an upload is a castle Genichiro fight (not another boss, another game or an unrelated video) and is tested on one recording at another resolution (owner decisions, 2026-10-19). Reflection-of-Strength Genichiro (named 心中的弦一郎 in every phase, with somewhat different moves) is not castle Genichiro and is rejected. Resurrection-mod uploads are not detected for now: the upload page states that only vanilla Sekiro is supported (owner decisions, 2026-11-13). Videos from 720p up are analysed, but below 1080p fewer failures get a sure move (about half at 720p): the upload page recommends 1080p or higher and the report of a lower-resolution video says move recognition is less sure (owner decision, 2026-11-17).

Pipeline version 3 (owner decisions, 2026-11-18; `research/failure_attribution/plan_v3.md`) reads 30 samples a second at any frame rate, so its output at 60 fps is version 2's byte for byte. Constant 30 and 60 fps uploads are accepted and variable-frame-rate ones rejected; 30 fps passed its blind measurement on version 4 (below), so both rates are validated and no report carries the "for reference only" note. `python -m scripts.reanalyze <id>` sends a recording back to the worker after a new version.

Pipeline version 4 (owner decisions, 2026-11-20; `research/failure_attribution/plan_v4.md`) reads the fight's phase from the HUD, the deathblow dots above the boss bar and the 巴流 name of phase 3, instead of counting deathblows: in a tester's darker recording every deathblow was missed, so every failure was phase 1 and its move chosen among phase 1's. On the owner's recordings every phase is version 3's, so the outputs are too. The 30 fps measurement, made on version 4 with six new fights labelled blind, passed (owner, 2026-11-24; `research/failure_attribution/results_v4.md`): failure precision 41/43 = 95% and recall 100%, 87% of the move answers sure and all of those right. Pipeline version 5 (owner decisions, 2026-11-24 to 27; `research/failure_attribution/plan_v5.md`) adds references for the moves with the fewest, the perilous grabs first: two dev-menu recordings taking grabs, the labelled failures of the 16 latest recordings (now development data, with a tester's upload used with the tester's consent), and the grab's follow-up the game plays when the catch connects (c7100 3020 → 4100, c7110 3009 → 4110), whose damage is the TAE event `Throw Atk` that V3.1 had not counted; the research tables count it now. A death by the grab's punch links to it (8 s instead of 6). The owner decided not to record new blind fights: on the six scenario recordings version 5 passed (owner, 2026-11-27; `research/failure_attribution/results_v5.md`) with failure precision and recall 100%, 70% of the move answers sure (32/46 = 69.6%, judged a pass) and all of those right; there was no grab among them, so the grab gain (sure and right 3 → 8 of 11) rests on development data so far.

The pipeline is one package, `analysis/sekiro_analysis`: the research scripts call it and the Compose worker runs it, by default on the CPU. Its data folder (move references, name templates, model weights) is taken from the owner's recordings and the game's images, so it stays local and is mounted into the worker. Every step reads decoded pixels, so the worker's OpenCV must decode video exactly as the research's did (`analysis/README.md`, `python -m sekiro_analysis.decode`): do not change OpenCV or its FFmpeg without that check and a rerun on the labelled recordings.

Every stage should produce useful intermediate tooling.

---

# 39. V4 Video Data Model Principles

PostgreSQL should hold:

- metadata
- user ownership
- analysis records
- annotations
- processing status
- references

Large video blobs should generally use appropriate file/object storage rather than database byte columns.

Do not choose a storage provider until public deployment requirements justify it.

---

# 40. V4 Analytics Rule

True per-move success rates become valid only when move occurrences and responses are actually observed.

Before that:

```text
failure count
```

is valid.

After reliable gameplay observation:

```text
success / occurrence count
```

may become valid.

Do not mix the two definitions.

---

# 41. Practice Recommendations Move to V4

Do not build a sophisticated recommendation engine from incomplete manual failure labels.

Recommendations become significantly more valuable when based on observed move occurrences.

They should remain explainable.

Example:

```text
Floating Passage occurred 8 times.
You handled 2 cleanly.
You were hit or failed 6 times.

Suggested focus:
Floating Passage.
```

Avoid opaque skill scores.

---

# 42. V5 — Multi-Game Platform

V5 generalizes the architecture beyond Sekiro.

The first planned additional game is:

```text
Black Myth: Wukong
```

Do not begin V5 abstractions during V3–V4 unless a real shared requirement emerges.

Avoid speculative generic schemas.

---

# 43. Backend Engineering Rules

Use:

- FastAPI
- Pydantic
- SQLAlchemy
- Alembic
- PostgreSQL

Keep:

```text
router
→ service
→ database
```

separation.

Do not put complex queries directly in route handlers.

Use database constraints where domain invariants clearly belong in the database.

---

# 44. Alembic Rules

Every production schema change must have a reviewed Alembic migration.

Do not rely on:

```python
Base.metadata.create_all(...)
```

as a production migration strategy.

Check migration/model drift in tests.

Do not edit already-released migrations unless there is a compelling repository-specific reason.

Prefer a new migration.

---

# 45. Seed Data Rules

Boss reference data may continue to be maintained in source-controlled seed files.

Runtime product reads should come from PostgreSQL.

Seed sync must not silently delete rows that existing attempts reference.

If a semantic move needs to be removed:

1. check whether attempts reference it
2. decide how those attempts should be preserved
3. migrate deliberately
4. only then remove or hide the move

Sources are recorded per boss (`bosses.source_name`, `bosses.source_url`). When a move's data comes from a different page, set that move's own `source_name` and `source_url`; leave them null otherwise. The frontend shows a move-level source under the move.

When the product's moves change, update `research/ground_truth/semantic/wiki_mapping/` and run `python research/ground_truth/scripts/wiki_mapping_report.py`.

---

# 46. API Compatibility

Preserve existing API contracts where practical.

If a contract changes:

- update backend schema
- update frontend types
- update API client
- update tests
- update integration tests

Do not create hidden frontend/backend contract drift.

---

# 47. Frontend Rules

Keep frontend structure clear:

```text
api/
components/
pages/
types/
utils/
```

Prefer explicit TypeScript types for backend responses.

Keep persistence knowledge out of React components.

Do not let UI components know about SQLAlchemy or database tables.

---

# 48. Testing Rules

Maintain coverage at several layers.

## Backend

- unit tests
- service tests
- API tests
- PostgreSQL-backed tests
- migration tests
- user-isolation tests

## Frontend

- component tests
- typecheck
- lint
- build

## Integration

Test real frontend/backend contracts against PostgreSQL.

Important flows include:

```text
register
→ login
→ record attempt
→ read attempt
→ analytics update
```

Future V3.1/V4 tests should be added incrementally as those systems exist.

---

# 49. CI Rules

Current required checks should remain (five since 2026-11-30):

```text
backend
frontend
integration
docker
companion-app
```

`companion-app` (owner decision, 2026-11-29; `companion/plan.md`) builds, tests and publishes the companion app on Windows, so an app that does not compile or misreads its recorded bytes is never shipped. Every job runs on every push and pull request, with no path filters, so all five checks always report.

Do not add CI jobs solely to increase complexity.

A CI job should protect a real failure mode.

---

# 50. Docker Rules

Docker Compose remains the canonical local full-stack environment.

A developer should be able to bring up:

```text
frontend
backend
postgres
```

with documented environment variables.

Do not make public-cloud infrastructure necessary for local development.

---

# 51. Branch Workflow

Continue:

```text
main
↑
dev
↑
feature/*
```

Meaning:

```text
main
= released/stable

dev
= current integration branch

feature/*
= focused implementation branches
```

Ground-truth experiments may use focused branches such as:

```text
feature/ground-truth-genichiro
feature/bilingual
feature/content-cleanup
```

Do not use a `stg` branch merely to represent a deployment environment.

---

# 52. Scope Discipline

Do not add technology because it sounds production-grade.

Before adding a technology, answer:

```text
What current problem does this solve?
```

If there is no concrete answer, do not add it.

Examples currently not justified by default:

- Redis
- Kafka
- RabbitMQ
- Kubernetes
- service mesh
- microservices
- distributed tracing stack
- vector database
- LLM agent framework

---

# 53. Current Priority Order

V3 and V3.1 are released. V4 order (section 38):

```text
1. Failure attribution prototype on local recordings (V4 Milestone 1) — done (2026-10-16)
2. Reliability validation on independent recordings (V4 Milestone 2) — done (2026-10-25)
3. Video upload and failure report (V4 Milestone 3) — done (2026-11-18)
4. Private test (V4 Milestone 4) — running until 2027-02-17 (deploy/plan_m4.md); the public launch is deferred (owner, 2026-11-28)
5. Rendered-reference experiment — done (2026-11-29): grey renders do not work as references (research/ground_truth/scripts/render/README.md)
6. Whole-fight move detection (V4 Milestone 5) — done for castle Genichiro from the game state through the companion app (owner confirmed, 2026-12-01; section 38; companion/plan.md); the video-based detection is paused (research/failure_attribution/plan_m5.md); skeleton comparison was tried and stopped (2026-11-29)
7. Per-move counts in the report (V4 Milestone 6) — done (owner confirmed, 2026-12-01): came, hit and hit rate per move, in each fight report and in the summary of all fights
8. Boss expansion: Owl (Father), the Way of Tomoe Genichiro and Sword Saint Isshin — done (deployed 2026-12-04 and 2026-12-10; section 34)
9. Player-response detection (V4 Milestone 8) — done (owner confirmed, 2026-12-22): per-hit responses in the analysis (log-v2), stored and shown on the test server (2026-12-22), released in v4.1.0, handed over to M7 (research/failure_attribution/plan_m8.md, plan_m8_product.md, m7_handover.md)
10. Recommendations (V4 Milestone 7) — current; plan research/failure_attribution/plan_m7.md, its decisions D1–D7 made by the owner (2026-12-25)
11. More bosses (section 34)
```

The Sekiro Agent research track (`research/sekiro_agent/`) gets about 80% of near-term development time (owner, 2026-12-19): it beat the Way of Tomoe Genichiro, castle Genichiro (2026-12-31) and Sword Saint Isshin (2027-01-01) without losing HP, and Owl (Father) is next. It presses only the keys the owner has allowed, in runs the owner starts (`research/sekiro_agent/A_SERIES.md`). It never blocks the product, and the product never depends on it.

Rendering moves from the game files works (section 29). The next boss comes after M7 (section 34). Resurrection is deferred (section 35).

Keep the released product working: fix product bugs on `dev` as they appear.

---

# 54. When Content Is Uncertain

If asked to add or describe a move and the evidence is weak:

```text
STOP
```

Then:

1. identify the uncertainty
2. inspect available sources
3. compare runtime evidence if available
4. defer to V3.1 research if unresolved

Never fabricate combat behavior to complete a data file.

---

# 55. Current Definition of Success

The project should optimize for:

```text
correctness
+
traceability
+
useful product behavior
```

not:

```text
maximum number of features
+
maximum number of technologies
+
maximum number of boss rows
```

A smaller verified dataset is preferable to a larger unreliable one.

---

# 56. Long-Term Product Direction

The final product goal is:

> **A player uploads gameplay and receives trustworthy, explainable boss-practice analytics with minimal manual input.**

The project should reach this incrementally:

```text
V1
Manual attempt capture

V2
Structured analytics

V3
Multi-user product foundation

V3.1
Combat ground truth

V4
Automated gameplay analysis

V5
Multi-game platform
```

Every major version should leave the application in a coherent, working state.

Do not sacrifice a stable earlier layer merely to reach a more ambitious later feature.