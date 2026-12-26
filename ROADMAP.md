# Sekiro Boss Practice Analytics — Roadmap

English | [简体中文](ROADMAP.zh-CN.md)

This roadmap defines the planned evolution of **Sekiro Boss Practice Analytics**.

The project began as a lightweight manual boss-attempt tracker, but development exposed an important constraint:

> Wiki-level boss movesets are useful for human-readable product content, but they are not reliable enough to serve as complete ground truth for gameplay analysis.

Some boss moves are missing, grouped inconsistently, or described inaccurately across community sources. Because later gameplay-analysis features depend on a trustworthy move taxonomy, engine/runtime ground truth must be established before automated video analysis.

The roadmap therefore separates:

```text
Product foundation
        ↓
Combat ground truth
        ↓
Automated gameplay understanding
        ↓
Multi-game generalization
```

Each version should answer one clear technical and product question.

---

# V1 — Manual Boss Attempt Analytics ✅

## Core Question

> **What killed me?**

V1 established the smallest complete product workflow.

Players manually record information they can realistically remember after a boss attempt:

- result: victory or failure
- phase reached
- failure move, `Other`, or `Not Sure`
- optional notes

The application provides:

- boss selection
- boss dashboard
- attempt recording
- attempt history
- total attempts
- best phase reached
- defeated status
- main bottleneck phase
- most common known failure move
- basic phase and failure-move analytics

## Technology

- React
- TypeScript
- Vite
- FastAPI
- Pydantic
- JSON persistence
- GitHub Actions
- Docker

V1 intentionally validated one complete vertical slice before expanding the dataset.

Released as `v1.0.0`.

---

# V2 — Structured Sekiro Analytics Platform ✅

## Core Question

> **Where am I improving or struggling?**

V2 evolved the JSON-backed MVP into a structured, relational, multi-boss application.

Delivered:

- PostgreSQL persistence
- SQLAlchemy ORM
- Alembic migrations
- relational `Game → Boss → Phase / Move` domain model
- `phase_moves` many-to-many mapping
- 8 major Sekiro bosses
- richer move metadata
- boss-level source provenance
- progression analytics
- all-time vs. recent-attempt comparisons
- attempts until first victory
- Sekiro-level analytics dashboard
- integration tests
- Docker Compose
- four required CI jobs:
  - backend
  - frontend
  - integration
  - docker

V2 intentionally remained locally deployed.

Released as `v2.0.0`.

---

# V3 — Multi-User Product Foundation ✅

## Core Question

> **Can different players reliably use the application with their own data?**

V3 turns the local single-user analytics application into a multi-user-capable product foundation.

V3 does **not** attempt to establish complete engine-level boss movesets.

The discovery that Wiki movesets are incomplete or inconsistent changes the role of V3 content:

> V3 boss data is product-level semantic content, not final gameplay ground truth.

---

## Milestone 1 — Accounts and Authentication ✅

Delivered:

- `users` table
- `user_sessions` table
- argon2 password hashing
- register
- login
- logout
- current-user endpoint
- server-side sessions
- httpOnly session cookie
- only a SHA-256 hash of session tokens stored in PostgreSQL
- login and registration UI

Boss reference data remains publicly browsable.

User analytics require authentication.

---

## Milestone 2 — User-Owned Attempts ✅

Delivered:

- `attempts.user_id`
- new attempts belong to the logged-in user
- historical ownerless attempts remain preserved
- ownerless attempts are hidden until explicitly claimed
- migration helper for assigning historical attempts

No request body may choose another user's `user_id`.

---

## Milestone 3 — Per-User Analytics and Isolation ✅

Delivered:

- per-user attempt history
- per-user boss analytics
- per-user progression analytics
- per-user Sekiro dashboard
- API-level isolation tests
- service-level isolation tests
- cross-user analytics isolation

A user must never read, modify, or influence another user's attempt analytics.

---

## Milestone 4 — Bilingual Product Interface ✅

Add English / Chinese language support for the existing product.

Delivered:

- language switch in the navigation
- logged-in users store their language preference in their account
- visitors use browser-local preference
- first visit may default from browser language
- interface text available in both languages
- each language displays only its own text
- no mixed English/Chinese pages except where technically unavoidable
- boss names and existing boss reference content support both languages

Use a lightweight in-house translation dictionary for interface text unless a larger i18n framework becomes justified.

Boss-content translations must preserve the meaning of the source material.

Do not describe translated terminology as official unless an authoritative source supports that claim.

---

## Milestone 5 — Existing Content Cleanup ✅

Review the boss data already present in the application.

The purpose is **not** to prove moveset completeness.

Goals:

- remove obvious inaccuracies
- correct misleading descriptions
- preserve source provenance
- avoid placeholder moves
- mark or document uncertainty rather than inventing information
- avoid adding large numbers of new Wiki-derived moves merely to appear complete

If a move cannot be verified confidently:

```text
do not invent
do not silently guess
do not force completeness
```

It may remain explicitly uncertain or be deferred to V3.1 ground-truth research.

This milestone also records a per-boss mapping between the product's moves and the Fextralife and Fandom entries (`research/ground_truth/semantic/wiki_mapping/`). It measures how far the two wikis disagree, which is a lower bound on the gap to ground truth, and it becomes the starting point for V3.1.

Delivered: obvious errors and misleading descriptions fixed, phase structures corrected (True Corrupted Monk; Genichiro, Way of Tomoe added to the Isshin fight), actions that cannot end an attempt removed from the movesets, move-level sources for moves taken from another page, and the mapping for all 8 bosses. Across 106 product moves, 52 match one-to-one between the two wikis.

### Important Boundary

V3 does **not** require:

- every Sekiro boss
- every boss animation
- every combat action
- engine-level completeness
- Resurrection moveset completeness
- automatic gameplay observation

Those belong to V3.1.

---

## Milestone 6 — V3 Hardening and Release ✅

Before release:

- backend tests pass
- frontend unit tests pass
- frontend typecheck passes
- frontend lint passes
- frontend-backend integration tests pass
- Docker Compose build and smoke test pass
- authentication isolation remains covered
- bilingual behavior is tested
- data survives a Docker Compose restart
- documentation reflects the new roadmap

The application remains reproducibly runnable locally with Docker Compose.

Release:

```text
v3.0.0
```

Released as `v3.0.0`.

---

## V3 Non-Goals

Do not introduce in V3:

- full engine-derived boss movesets
- gameplay reverse engineering as production architecture
- public hosting
- production cloud infrastructure
- practice recommendation algorithms
- video upload
- computer vision
- automatic move detection
- player-action recognition
- success-rate estimation
- Black Myth: Wukong
- Redis without a demonstrated need
- Kafka or message queues without a demonstrated need
- Kubernetes solely for portfolio complexity
- microservices without a demonstrated need

---

## V3 Completion Target

V3 is complete when:

```text
Open Application
      ↓
Choose English / 中文
      ↓
Register / Log In
      ↓
Browse Existing Boss Reference Data
      ↓
Record Attempts
      ↓
See Only Personal History
      ↓
See Only Personal Analytics
      ↓
Restart Through Docker Compose
      ↓
Data Persists
```

V3 proves the application architecture is ready for real user identity and persistent personal data.

It does not claim the move taxonomy is complete.

---

# V3.1 — Combat Ground Truth Foundation ✅

**Numbering.** This stage was first planned as V4. It mainly adds a research foundation and a Genichiro content update to the V3 product, so it is V3.1 and ships as `v3.1.0` (owner decision, 2026-10-15). The later stages moved down by one: automated gameplay analysis is V4 and the multi-game platform V5. Commits, PR #23 and research notes written before that date use the old names.

## Core Question

> **What boss actions actually exist, and what evidence supports each semantic move?**

V3.1 establishes the trustworthy combat-data foundation required before video automation.

This is primarily a:

```text
reverse engineering
+
runtime instrumentation
+
dataset engineering
+
semantic modeling
```

version.

It is **not primarily a machine-learning version**.

---

# V3.1 Ground Truth Principle

No single source is sufficient.

Ground truth should combine:

```text
Runtime Truth
+
Engine/File Truth
+
Semantic Truth
+
Gameplay Evidence
```

Conceptually:

```text
Visible Gameplay Action
        ↕
Runtime Behavior / Event
        ↕
Animation / TAE
        ↕
Attack / Bullet / Effect Data
        ↕
Semantic Move
```

Wiki and community documentation remain useful for:

- human-readable names
- descriptions
- terminology
- discovery

They are not treated as final completeness authorities.

The project owner makes the final decision on what counts as ground truth. Tooling and assistants gather evidence and propose; they do not mark anything as verified on their own.

---

# V3.1 Data Layers

## 1. Ruleset

Every ground-truth observation belongs to a specific ruleset.

Examples:

```text
Sekiro Vanilla
Sekiro Resurrection
```

Rulesets must include version metadata where possible.

Do not mix Vanilla and Resurrection observations without explicitly labeling them.

V3.1 covers Sekiro Vanilla only. Resurrection work is deferred until after `v3.1.0` (see "Deferred — Resurrection Mapping" below), but every dataset keeps its ruleset label so Resurrection can be added later.

---

## 2. Character Identity

Map product bosses to game-engine character identities.

Conceptually:

```text
Boss
    ↓
Boss Variant / Ruleset
    ↓
Character ID
```

One product boss may involve multiple internal character IDs or encounter variants.

---

## 3. Runtime Observation

Capture what the game reports while a boss action actually occurs.

Possible evidence includes:

- current behavior
- fired behavior events
- runtime state
- runtime animation identifiers
- timestamps
- phase
- gameplay context

Debug/developer tooling should be preferred where it exposes reliable runtime state.

---

## 4. Engine Action

Represent low-level game actions separately from semantic moves.

An engine action may contain:

- character ID
- animation ID
- runtime event
- TAE metadata
- attack parameter references
- projectile references
- effect references
- ruleset
- phase/context information

Do not assume:

```text
1 animation = 1 semantic move
```

---

## 5. Semantic Move

The existing product-level `Move` concept should be treated conceptually as a semantic move:

```text
Floating Passage
Perilous Thrust
Sweep Follow-Up
Lightning Attack
```

A semantic move may map to several engine actions.

An engine action may also be reused in several semantic contexts.

The likely relationship is therefore:

```text
SemanticMove
      ↕
many-to-many
      ↕
EngineAction
```

Do not force a one-to-one schema before the evidence supports it.

---

## 6. Gameplay Evidence

Every high-confidence mapping should eventually include observed gameplay examples.

Example:

```text
video
timestamp_start
timestamp_end
boss
ruleset
phase
semantic_move
runtime_events
engine_actions
```

These clips later become the foundation of the V4 video dataset.

---

# V3.1 Milestone 1 — Ground Truth Research Workspace ✅

Create a research area separate from production application data.

Suggested structure:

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

Do not commit copyrighted raw game assets.

Do not commit:

- extracted game archives
- proprietary animation files
- full game binaries
- large captured gameplay videos unless distribution rights are clear

Commit only:

- metadata
- mappings
- scripts
- annotations
- hashes
- derived research data that is safe to distribute

---

# V3.1 Milestone 2 — Genichiro Runtime Ground Truth Pilot ✅

Use Genichiro as the first complete vertical slice.

Start with Vanilla.

Objectives:

- identify relevant character IDs
- enable runtime/debug instrumentation
- record gameplay with debug information visible or logged
- observe representative attacks
- capture runtime event/state/animation identifiers
- align timestamps with visible gameplay actions

Initial success does not require every move.

First prove:

```text
Visible Genichiro Action
        ↓
Runtime Identifier
```

for several representative attacks.

Once this bridge is proven, further recording is targeted. It fills gaps in the semantic catalog (Milestone 4), rather than trying to capture every animation in the game files:

- moves with only static or ambiguous evidence
- moves the product will support that have no reference clip yet

---

# V3.1 Milestone 3 — Static Engine Mapping ✅

Starting from known runtime identifiers, trace backward into game/mod data.

Possible layers:

```text
Runtime Event
    ↓
HKS / Behavior Logic
    ↓
Animation
    ↓
TAE
    ↓
AtkParam / Bullet / SpEffect
```

Use tools only where they provide necessary evidence.

Avoid full-game extraction when selective inspection is sufficient.

Prefer:

```text
runtime-first
↓
targeted static analysis
```

over:

```text
extract everything
↓
manually inspect thousands of animations
```

---

# V3.1 Milestone 4 — Genichiro Semantic Move Catalog ✅

Create a reviewed catalog of the boss's semantic moves and the engine actions behind them.

A semantic move is an action that can hit the player, cause a mistake, break the player's posture or kill. Guards, deflects, steps, dashes and hit reactions are engine actions but not moves. An animation can also be only part of a move.

Start the draft as soon as runtime identifiers exist, from the evidence already gathered:

- the battle AI: each AI option usually requests one complete move chain, with its branches and trigger conditions
- TAE: attack, projectile and effect events
- runtime recordings
- wiki names, as candidates
- animation previews

Group variants under a move family. For example, Genichiro's three Floating Passage variants form one family.

Every entry carries an evidence status:

```text
runtime observed
static evidence only
to confirm
```

The project owner confirms every name, grouping and variant.

Outputs:

- a reviewable move ↔ animation table
- time-labelled reference clips for the moves the product will support

Each mapping should retain evidence.

Example shape:

```json
{
  "move_slug": "floating-passage",
  "ruleset": "vanilla",
  "character_ids": ["..."],
  "phases": [1, 2],
  "runtime_events": ["..."],
  "animation_ids": ["..."],
  "observed_clip_count": 5,
  "tae_verified": true,
  "confidence": "high"
}
```

Actual field names may change as research reveals the real relationships.

Do not prematurely migrate this schema into production PostgreSQL.

---

# V3.1 Milestone 5 — Completeness Validation ✅

For the supported boss, define three sets:

```text
E = engine combat candidates
R = runtime-observed actions/events
S = semantic moves
```

Every engine combat candidate should eventually be classified as one of:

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

Guards, deflects, steps and dashes are `non_combat`. An animation that is only part of a move maps to that move.

Every runtime-observed combat action should map to:

```text
runtime observation
→ engine evidence
→ semantic move
```

The objective is not to prove mathematical completeness of every possible game state.

The objective is to make unexplained combat-relevant actions approach zero for the supported boss.

---

# V3.1 Milestone 6 — Product Integration ✅

Once the ground-truth schema is stable enough:

- connect verified semantic moves back to the application
- correct inaccurate V3 move records
- add verified phase relationships
- expose provenance where useful
- optionally expose verification status internally
- preserve existing attempt references safely
- make `attempts.user_id` NOT NULL through a migration, after confirming no ownerless pre-account attempts remain

**Delivered for castle Genichiro (owner decisions, 2026-10-15):**

- the product moveset rebuilt from the owner-approved catalog: 26 moves instead of 22, five new ones that neither wiki lists, Iaijutsu merged into Receding Tide, several moves extended to phase 3, and the owner's English and Chinese names (`research/ground_truth/semantic/genichiro_product_moveset.md`)
- move texts reviewed against the engine evidence; new moves have no text yet (`semantic/genichiro_content_review.md`)
- a migration that moves Iaijutsu attempts to Receding Tide before deleting the move
- `attempts.user_id` NOT NULL; the migration refuses to run while ownerless attempts remain
- the cross-wiki mapping marks every Genichiro row `owner_confirmed`, with the catalog entries behind it
- the moveset source line reads "Some descriptions from:", since not every text comes from the wiki
- no engine-mapping tables: the research catalog stays the source of the move ↔ animation chains (owner decision)

Only now should production schema changes for engine-action mappings be considered.

Potential future concepts include:

```text
rulesets
boss_variants
engine_actions
move_engine_actions
```

Do not introduce them until actual research demonstrates the required cardinality and fields.

---

# Boss Expansion

Not part of V3.1 (owner decision, 2026-10-13). It was to start after the V4 end-to-end flow works for Genichiro. It started with Owl (Father), ahead of Milestones 8 and 7 (owner decision, 2026-12-01): through the companion app, Milestones 5 and 6 work for castle Genichiro, and a new boss needs only its ground truth and its action-to-move table, no video references.

Done so far: Owl (Father) (deployed 2026-12-04, companion app 0.3.0), and Sword Saint Isshin with the Way of Tomoe Genichiro as a boss of his own (deployed 2026-12-10, companion app 0.4.0). Each was measured on new fights labelled blind before the site took its fights. The owner put Milestones 8 and 7 before the next boss (2026-12-10).

Each new boss then goes through the whole pipeline once: the ground truth and the data that V4's recognition needs. Expanding earlier would mean redoing those bosses once V4 shows what it needs.

Expand systematically.

The target is the 17 fights the game lets the player repeat. They use 11 character models (several fights share one, such as castle Genichiro, Inner Genichiro and the first phase of the Isshin fight), and animations, references and renders belong to a model, so a shared model is processed once. Before the second boss, the Genichiro-specific constants move into per-boss data and the render tools go into the repository.

Prioritize bosses that exercise different combat structures, for example:

```text
humanoid sword boss
beast boss
multi-phase boss
ranged/projectile-heavy boss
complex late-game boss
```

For each boss repeat:

```text
runtime discovery
↓
static engine tracing
↓
semantic mapping
↓
rendered move clips from the game files: the owner reviews looks and names
↓
controlled gameplay validation
↓
completeness review
↓
reference clips and labels for recognition (V4)
```

Do not return to Wiki-only bulk content expansion.

Rendering moves from the game files (2026-11-28): the model, animation, root motion and display masks give a clip of every catalog move without recording it; for Genichiro's 63 moves the owner judged them enough to recognise and name moves. Dev-menu recordings remain the runtime evidence. Whether rendered clips can also serve as recognition references is the next experiment; if they can, each boss needs fewer recordings.

---

# Deferred — Resurrection Mapping

Not part of V3.1's vanilla milestones. It starts after `v3.1.0`; whether in a v3.x release or after V4 is the project owner's decision.

Once Vanilla Genichiro is understood, analyze the Resurrection variant.

Treat Resurrection as a separate ruleset.

Use the mod override files as a differential clue:

```text
Vanilla
   ↓
Compare
   ↓
Resurrection Override
```

Classify moves/actions as:

```text
unchanged
modified
new_in_resurrection
vanilla_only
shared_semantic_move_with_different_engine_sequence
```

Do not mix Resurrection training examples with Vanilla examples without ruleset labels.

---

# V3.1 Release Strategy

Do **not** block the first V3.1 release on reverse-engineering every main boss.

Recommended release model:

```text
v3.1.0
=
ground-truth pipeline proven
+
castle Genichiro move catalog confirmed by the project owner
+
production integration
```

Public deployment is not part of V3.1. It waits for the V4 end-to-end flow, where a user uploads a recording and sees which moves caused their failures (V4 Milestone 4).

Boss expansion is not part of V3.1 either. It follows the Genichiro end-to-end flow (see "Deferred — Boss Expansion"), so ground-truth completeness for other bosses never blocks a release.

Resurrection is not part of `v3.1.0` (see "Deferred — Resurrection Mapping").

---

# V4 — Automated Gameplay Analysis

**First release: `v4.0.0` (2026-12-20).** It holds Milestones 1–3, 5 and 6, the private test of Milestone 4, and three more bosses: Owl (Father), Genichiro, Way of Tomoe and Isshin, the Sword Saint. Milestones 7 and 8 come in later 4.x releases (owner decision).

**Second release: `v4.1.0` (2026-12-26).** It brings Milestone 8 to the site: every strike of a companion fight is stored and shown, one result bar per move (caught, missed you, met with no HP lost, hit you); the responses inferred from Wolf's last action go to admins only. The test server's rollback was rehearsed before it. Milestone 7 comes in a later 4.x release.

## Core Question

> **What actually happened during this fight without asking the player to manually record everything?**

V4 uses the V3.1 ground-truth catalog to reduce or eliminate manual attempt entry.

The long-term user experience becomes:

```text
Upload Gameplay
      ↓
Processing
      ↓
Detected Boss / Phase / Moves
      ↓
Detected Player Responses
      ↓
Fight Analytics
      ↓
Practice Suggestions
```

---

## V4 Milestone 1 — Failure Attribution Prototype ✅

The first V4 goal is narrow: in the player's own recordings, find each failure and the boss move that caused it.

```text
detect damage taken / posture broken / death
        ↓
look back at the preceding boss actions
        ↓
identify the boss move (V3.1 catalog)
        ↓
merge events that belong to one failure
        ↓
failure record: time, clip, move
```

Work on local recordings first:

- label a small set of recordings by hand as the answer set: move start/end, phase, ruleset, failure events; keep uncertain labels
- at first the system proposes move candidates and a person confirms them; automate as accuracy allows
- player HP, posture and death can be read from the game HUD

The annotation tooling should be useful even if automatic recognition never becomes perfect.

Recordings made for V3.1 carry the dev-menu animation labels, so they double as labelled reference data. Mask the overlay region when training or evaluating, so a model cannot read the label.

Output: one recording → one failure report a person can check.

Delivered (owner confirmed, 2026-10-16; `research/failure_attribution/results.md`):

- one command per recording: HUD events (damage, posture break, death by the death screen, Wolf's deathblow, resurrection), boss tracking by the lock-on dot, the moves behind the failures, merged by the owner's rules
- a local review page: events, the three candidate moves per failure, merging, failures per move, processing progress
- dev-menu recordings read into observations with one command, checked against the AI chains, and used as answers and as the reference library
- an owner-checked answer set of 7 castle recordings: 141 events, 82 failures
- all 141 events correct with none missed; on recordings whose parameters were never tuned on them, the move behind a failure is the top candidate in 36 of 41 (88%) and among the top three in 38 of 41 (93%). Two rules were added after looking at the errors in one of them, so these numbers are optimistic; M2 measures again

---

## V4 Milestone 2 — Reliability Validation ✅

Check the prototype on independent fight recordings:

- missed failures
- misidentified moves
- one failure counted twice

Keep results the system cannot confirm as uncertain.

Measure precision and recall, for failure detection and for move identification.

Plan (`research/failure_attribution/plan_m2.md`, 2026-10-19): the M1 recordings are the development set. New recordings without the overlay are the test set: they are run only with the frozen pipeline, the owner labels their moves blind (the review page does not show the system's answer), and their errors are recorded, not fixed. Any change after that is a new version, measured on a new batch. A move answer counts as sure only when its score leads the next different move by a set margin; otherwise the report says the move is uncertain and names the top two.

Delivered (owner confirmed, 2026-10-25; `research/failure_attribution/results_m2.md`):

- a held-out test set of 9 fights (37 minutes, 70 failures), run once with the frozen pipeline and labelled blind by the owner
- the results, against criteria the owner set before seeing them: failure precision 97% and recall 100%; 81% of the move answers sure, and 93% of those right; every rate with its 95% interval
- the tooling: a blind review view, "uncertain" move answers, and a report of precision, recall, merge errors and failures per move
- for the next version (owner decision): a failure is classified by the action that hit the player and the response it needs, not by the AI chain; an arrow that opens a combo becomes its own move, and the perilous thrusts countered by Mikiri become one move

---

## V4 Milestone 3 — Video Upload and Failure Report ✅

Once attribution is reliable, let users upload recordings.

Add:

- gameplay video upload
- user ownership
- metadata
- processing status
- storage lifecycle
- a check that the upload is a castle Genichiro fight, not another boss, another game or an unrelated video (owner decision, 2026-10-19)
- a test on one recording at another resolution: the prototype reads the HUD at 2560×1440 (owner decision, 2026-10-19)

Show the failure times, their clips, the moves, and the number of failures per move.

These are failure counts, not success rates: how often each move occurred is not known yet.

Video blobs do not need to live inside PostgreSQL.

PostgreSQL should store metadata and references.

---

## V4 Milestone 4 — Private Test (running; public launch deferred)

Public deployment moves here from V3.1. The public product starts with the end-to-end flow: a user uploads a recording and sees their failures and the moves that caused them.

The private test is running: at most 20 testers on one Google Cloud VM, with visual style B, until 2027-02-17 when the Google Cloud trial ends. It runs the whole flow without process problems, and testers' feedback is about how well moves are recognised. So the public launch is deferred (owner decision, 2026-11-28): Milestones 5–8 come first, and the project owner decides when to launch. The conditions and concerns below still apply then.

Deploy only after:

- the upload → failure report flow works and has passed reliability validation (Milestones 1–3)
- authentication is stable
- personal data isolation is tested, uploaded recordings included
- bilingual UI works
- the application clearly distinguishes verified vs. uncertain combat content
- database migration strategy is stable

Rehearse first: once Milestone 3 work begins, deploy privately so hosting problems surface early. A small invite-only deployment is fine if outside feedback is needed sooner.

Production concerns include:

- HTTPS
- production PostgreSQL
- environment secrets
- database backups
- migration execution
- secure cookies
- deployment from `main`
- recovery procedures
- observability appropriate to the actual hosting environment
- object storage for uploaded recordings
- background processing for video analysis, and its cost
- upload size limits
- retention and privacy rules for users' recordings

Choose hosting from these actual requirements. Do not introduce infrastructure that is not required by the selected deployment platform.

---

## V4 Milestone 5 — Automatic Move Detection ✅

Done for castle Genichiro through the companion app (owner confirmed, 2026-12-01).

Detect every boss move in a fight, not only the ones before a failure. Move occurrences are the denominator that true per-move rates need.

Progress from:

```text
short clip
→ move classification
```

to:

```text
full fight
→ temporal segmentation
→ move classification
```

The dev-menu recordings' overlay readings name every animation the boss played, so development needs no new labelling.

The owner's decisions (2026-11-29; `research/failure_attribution/plan_m5.md`):

- An occurrence is one play of a product move under the version-2 rules.
- The bar is occurrence recall and precision of at least 90%, with sure answers right at least 90%.
- The frozen version is measured on 3–5 new dev-menu fights plus 1–2 normal fights labelled blind.
- References stay the gameplay ones: grey renders of the game files failed as references (first candidate right 27% against 91%).
- Comparing skeletons instead of images was tried and stopped: the boss's pose estimated from the footage was too noisy (2026-11-29).

**From the game state instead of the video** (owner decision, 2026-11-29). A standalone companion app reads the boss's animation, HP and posture from the game's memory while the player fights. It only reads: it never writes to the game, injects code or changes game files. Video upload stays as the fallback. The feasibility test passed. The boss's animation agreed with the dev-menu overlay in 94.7% of the frames, not counting the overlay's own misreads, and the reader works without the debug menu. The analysis of the app's log passed the frozen measurement on 4 new fights (owner confirmed, 2026-11-30): every failure found with no false ones, the move right on all 28 after the owner's recheck (26 as labelled blind), and 40 of 40 sampled move occurrences right. The video-based detection is paused at 90% occurrence recall and 88% precision on development data. The app's plan is `companion/plan.md`.

Expand coverage from what the system could not attribute in users' recordings: add samples, then the other Genichiro encounters (prologue, the Sword Saint fight's Way of Tomoe phase, Inner Genichiro).

---

## V4 Milestone 6 — Per-Move Counts ✅

Done (owner confirmed, 2026-12-01): each fight report and the summary of all fights show, per move, how often it came, how often it hit, and its hit rate (hit / came). Uploaded recordings keep failure counts only, since they do not observe occurrences.

Once Milestone 5 observes every move occurrence, the report can say how often each move came and how often it hit:

```text
Floating Passage

Occurrences: 12
Hit you: 4
```

A failure is a hit, so this rate is valid as soon as occurrences are observed; it does not need the player's responses.

This is fundamentally different from V1–V3 failure-count analytics.

---

## V4 Milestone 7 — Practice Recommendations (current)

Current (2026-12-22). The plan is `research/failure_attribution/plan_m7.md`; the owner made its decisions D1–D7 on 2026-12-25. The evaluation rules come from the M8 handover (`research/failure_attribution/m7_handover.md`, rules `m7-e-v1`), and the first version is for admins only.

Comes after Milestone 8 (owner decisions, 2026-11-30 and 2026-12-10): recommendations need how each move was handled, not only how often it hit.

Practice recommendations move here from the old V3 roadmap.

Recommendations should use actual observed gameplay evidence where possible.

Example:

```text
Floating Passage

Observed: 8 times
Cleanly handled: 2
Damaged or failed: 6

Suggested focus:
Practice the final sequence of Floating Passage.
```

Recommendations must remain explainable.

Do not introduce LLM-generated or opaque skill scores unless a real product need emerges.

---

## V4 Milestone 8 — Player Response Detection ✅

Done (owner confirmed, 2026-12-22). Every hit of a companion fight is stored with the player's response and its outcome, and shown in each fight report and the summary (deployed to the test server 2026-12-22; since 2026-12-26 as one result bar per move; released in v4.1.0). Responses inferred from Wolf's last action go to admins only for now. The formal measurement never passed its bar: in round 3, the last routine blind validation, the inferred responses agreed 27/30. Changes are checked by the everyday regression. Plans: `research/failure_attribution/plan_m8.md`, `plan_m8_product.md`; results: `results_m8.md`.

Detect or infer responses such as:

- deflect
- block
- dodge
- Mikiri Counter
- jump counter
- Lightning Reversal
- hit taken
- death

The overlay shows only the boss's animations, so this was planned as the hardest step and placed last (owner decision, 2026-11-28). The companion app's log changes that: it holds Wolf's own animations on every frame, and the game plays a different one for a deflect, a guard, a Mikiri Counter or a hit, so the responses are read rather than guessed. It became the current milestone, before Milestone 7 (owner decisions, 2026-11-30 and 2026-12-10; plan: `research/failure_attribution/plan_m8.md`). Since 2026-12-19 it gets about 20% of near-term development time and the Sekiro Agent research track about 80% (owner decision); the product order stays M8, then M7. It covers the companion app's fights; uploaded videos keep failure counts. It refines the per-move counts:

```text
Floating Passage

Occurrences: 12
Handled Successfully: 8
Failed / Damaged: 4
```

Only calculate metrics supported by observed events.

---

# V5 — Multi-Game Boss Analytics Platform

## Core Question

> **Can the same ground-truth and gameplay-analysis architecture work beyond Sekiro?**

The first planned additional game is:

**Black Myth: Wukong**

Goals:

- generalize game/ruleset abstractions
- preserve game-specific mechanics
- reuse video-analysis infrastructure
- reuse annotation infrastructure
- reuse semantic-move concepts where appropriate
- avoid pretending different combat systems share identical mechanics

Shared high-level hierarchy may remain:

```text
Game
 └── Boss
      ├── Phase
      └── Semantic Move
```

Game-specific concepts remain separate.

### Sekiro Examples

- Deflect
- Mikiri Counter
- Jump Counter
- Lightning Reversal
- Posture

### Black Myth: Wukong Examples

- Dodge
- Stance
- Spell
- Transformation
- Focus

---

# Version Summary

```text
V1
What killed me?
→ Manual attempt analytics

V2
Where am I improving or struggling?
→ Structured relational analytics

V3
Can different players reliably use it?
→ Multi-user product foundation

V3.1
What moves actually exist?
→ Combat ground truth

V4
What happened in the fight automatically?
→ Video / CV gameplay analysis + public product

V5
Can this work across games?
→ Multi-game analytics platform
```

---

# Guiding Principles

## Correctness Before Apparent Completeness

Do not add uncertain moves merely so the dataset looks complete.

```text
verified smaller dataset
>
large unreliable dataset
```

---

## Runtime and Engine Evidence Before Wiki Authority

Wiki data is useful for semantic naming and documentation.

It is not assumed to be complete ground truth.

---

## Preserve Lightweight Manual Tracking

Until video automation is reliable, the manual workflow remains:

```text
Result
Phase Reached
Failure Move / Other / Not Sure
Optional Notes
```

Do not turn manual attempt entry into combat telemetry.

---

## Maintain Honest Analytics

Before gameplay observation:

```text
failure count
```

is valid.

Without move-occurrence counts:

```text
success rate
```

is not valid.

True success rates begin only when V4 provides denominators.

---

## Add Technology Only for a Product or Research Need

```text
JSON
→ sufficient for V1

PostgreSQL
→ relational persistence in V2

Authentication
→ multi-user ownership in V3

Runtime / reverse-engineering tooling
→ trustworthy combat ground truth in V3.1

Public hosting
→ useful once product and content reliability justify exposure

Video / CV
→ reducing manual data-entry friction in V4

Multi-game abstraction
→ required only in V5
```

Avoid:

- unnecessary microservices
- Redis without a concrete need
- Kafka without a concrete need
- Kubernetes solely for complexity
- speculative infrastructure

---

# Final Project Direction

The long-term product goal is no longer merely:

> manually record boss attempts and view statistics.

The long-term goal is:

> **turn gameplay footage into trustworthy, explainable boss-practice analytics while minimizing manual input from the player.**

The project should progress toward that goal incrementally, with each version establishing the foundation required by the next.