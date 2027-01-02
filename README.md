# Sekiro Boss Practice Analytics

English | [简体中文](README.zh-CN.md)

A web app, with a Windows companion app, for practising *Sekiro: Shadows Die Twice* bosses: record your attempts by hand, or let the companion app read each fight from the game and report every boss move, which ones hit you and how often.

## What It Does

* **Companion app (Windows, recommended).** Keep it open while you play. It reads the game's state 60 times a second, read-only, and uploads each fight's log; a few seconds later the fight's report is on the site, which opens inside the app's window. Bosses: castle Genichiro, Owl (Father), Genichiro, Way of Tomoe and Isshin, the Sword Saint.
* **Video upload (castle Genichiro).** Upload a recording of the fight and get a failure report with a short clip of each failure. A recording can also be added to a companion-app fight, to get clips of its failures.
* **Manual tracking (every boss on the site).** Record an attempt in a few clicks: the result, the phase reached and the move that ended it. Boss dashboards, progression and an overall Sekiro dashboard are built from your history.
* **Accounts and two languages.** Each player sees only their own fights, recordings and attempts; the interface is in English or 中文.

## Sekiro Agent (Research)

https://github.com/user-attachments/assets/a61396eb-c598-43c0-9522-ca8c38bcb184

This repository also holds a separate research project: [a program that fights the bosses by itself](research/sekiro_agent/README.md). On the hardest setting it has beaten Genichiro Ashina, the Way of Tomoe Genichiro and Isshin, the Sword Saint, each at least once without losing any HP. It reads the fight from the game's memory, decides by written rules and presses real keys; there is no machine learning in it. The video shows one of those fights; it starts muted, so turn the sound on. [The full one is on Bilibili](https://www.bilibili.com/video/BV1Ey2azxEEn/).

One command shows what it would do in a recorded fight. It needs Python 3.10 or newer, but neither the game nor any packages:

```sh
python -m research.sekiro_agent.demo
```

The agent is no part of the website or the companion app. The companion app only reads; it never presses a key.

## Why This Tool

Sekiro players often struggle with bosses such as Genichiro, Isshin, Owl (Father), and Corrupted Monk, yet most players do not have a structured way to understand:

* which boss attacks or skills cause the most deaths
* whether they are actually improving
* which phase is the main bottleneck
* how many attempts it takes to defeat each boss

Sekiro Boss Practice Analytics turns individual boss attempts into structured practice data.

It started with what players can realistically recall after each attempt, such as the phase reached and the move that caused the final failure, and uses this history to identify recurring weaknesses and progression patterns. Since V4 a companion app records each fight from the game itself, so the report no longer depends on memory: every move the boss made, every failure and the move behind it.

## What a Report Shows

A fight recorded by the companion app gets:

* **the result**: defeated, or the phase reached;
* **every failure** (each HP loss, posture break and death, merged by fixed rules) with the move that caused it, or its candidates when the system is not sure, and a link to how to handle that move;
* **every move**: how often each move came (reached the point where it could hit you), how often it hit you, and the hit rate;
* **a timeline** of every move the boss made, in order, with the ones that hit you marked;
* **clips** of each failure, once you add your recording of that attempt.

The summary adds up all your fights: fights and wins, the moves that kill you most, and every move's counts with how to handle it. An uploaded recording gets the failures and clips; it does not observe every move, so it has no per-move counts. Hand-recorded attempts feed the attempt dashboards.

## Architecture

```text
Browser / Companion app (Windows: reads the game's memory, read-only; the site in a WebView2 window)
        ↓  HTTP / JSON
React + TypeScript  →  FastAPI  →  services  →  SQLAlchemy  →  PostgreSQL
                                     ↓  logs, videos and clips on disk
                             Analysis worker  →  analysis/sekiro_analysis
                                                  game-state logs · video pipeline
```

* Each boss's moves come from the game itself: its battle AI, its animation data and dev-menu recordings, reviewed and approved move by move ([research/ground_truth/](research/ground_truth/README.md)). No game files or recordings are committed.
* The analysis package is shared by the worker and the research scripts, so the product runs exactly what was measured.
* Deployed as a private test on one Google Cloud VM with Docker Compose and Caddy (HTTPS).

## How the Analysis Is Measured

Each analysis version is frozen before it is measured, and mistakes found in a test fight are never fixed in that version. Most versions are measured once on new fights the player labels blind; the exceptions are named below. The companion app's measurements, per boss:

| Boss | Moves | Test fights | Failures found (blind → after recheck) | Sure move answers right (blind → after recheck) | Sampled move occurrences right |
| --- | --- | --- | --- | --- | --- |
| Genichiro Ashina (castle) | 27 | 4 | 28 of 28, none false | 26 of 28 → 28 of 28 | 40 of 40 |
| Owl (Father) | 20 | 3 | 24 of 24, none false | 22 of 23 → 23 of 23 | 40 of 40 |
| Genichiro, Way of Tomoe | 16 | 4 | 23 of 23, none false | 20 of 23 → 23 of 23 | 40 of 40 |
| Isshin, the Sword Saint | 46 | 4 | 43 of 44 → 43 of 43, none false | 38 of 42 → 43 of 43 | 40 of 40 |

The Way of Tomoe passed on the rechecked numbers: blind, 20 of 23 (87%) is below the 90% bar, and the owner found the three disagreements to be labelling slips, which the log's animation IDs confirm. The sampled occurrences check that the occurrences found are right (40 drawn each time); they do not measure how many were missed. The patch to Isshin's moves of 2026-12-10 was checked on the owner's own fight rather than measured again.

The video pipeline: version 2 found every failure on 9 new fights labelled blind, with no false ones; 86% of its move answers were sure, and 93% of those matched the blind labels. Version 4 was measured at 30 fps on 6 new fights: failure precision 41 of 43 and recall 100%, every sure move answer right. Version 5, the one deployed, was checked on 6 scenario recordings that were already labelled rather than on new fights: all 46 failures found with no false ones, a sure move for 32 of them (69.6%, which the owner accepted against the 70% bar), all right; these recordings contain no grab. How it got there, version by version: [docs/genichiro-analysis.md](docs/genichiro-analysis.md).

## Status and Roadmap

The site runs as an invitation-only test until February 2027; the public launch comes later.

### Milestones

* ✅ **Failure attribution from video (M1–M2):** the HUD gives the failure events and the fight's phase; image features of the boss before each hit, compared with labelled references, give the move.
* ✅ **Upload and report (M3):** upload page, background worker, report with clips, and a read-only admin view.
* ✅ **Private test (M4):** HTTPS on a Google Cloud VM, invitations, database backups and the site's own visual style. The public launch is deferred until the analysis covers more.
* ✅ **Every boss move (M5):** read from the game's memory instead of the video; the boss's animation agreed with the developer-menu overlay in 94.7% of the frames. Detecting every move from video alone is paused at 90% recall and 88% precision.
* ✅ **Per-move counts (M6):** how often each move came, how often it hit and the hit rate, per fight and over all fights.
* ✅ **More bosses:** Owl (Father), Genichiro, Way of Tomoe and Isshin, the Sword Saint, each through the same ground-truth pipeline as Genichiro (catalog from the battle AI, completeness review of every animation entry, moveset rebuilt and approved) and measured before the site takes their fights.
* ✅ **Player responses (M8):** the same log holds Wolf's own animations, so the response to every hit (deflect, guard, Mikiri Counter, Lightning Reversal, dodge, jump) is read rather than guessed ([plan](research/failure_attribution/plan_m8.md)). The fight report shows each move's strikes as one bar: caught, missed you, met with no HP lost, hit you. Responses inferred from Wolf's last action are shown to admins only for now.
* 🚧 **Practice recommendations (M7, current):** explainable suggestions from the observed counts and responses ([plan draft](research/failure_attribution/plan_m7.md)).
* ✅ **Moves rendered from the game files:** every catalog move as a clip, from the game's model and animation data, for reviewing and naming moves without recording them.

### Where It Is Going

The full plan is in [ROADMAP.md](ROADMAP.md). In short:

```text
V1    What killed me?                      → manual attempt analytics
V2    Where am I improving or struggling?  → structured relational analytics
V3    Can different players use it?        → multi-user product foundation
V3.1  What moves actually exist?           → combat ground truth
V4    What happened in the fight?          → automated gameplay analysis + practice recommendations
V5    Can this work across games?          → multi-game platform
```

* **V3.1** builds verified boss data from the game itself, through runtime instrumentation and targeted reverse engineering, starting with Genichiro.
* **V4** analyzes each fight: the failures and the moves behind them, every boss move and how often each one hit. It now also reads the player's response to every hit (M8). Next come practice recommendations (M7), then more bosses and the public launch. Knowing how often each move actually occurred, and how it was handled, makes true per-move success rates and explainable recommendations possible.
* **V5** extends the platform beyond Sekiro, starting with Black Myth: Wukong.

The long-term goal is to turn gameplay footage into trustworthy, explainable boss-practice analytics with as little manual input as possible.

## Running Locally

Requires [Docker](https://www.docker.com/) (Docker Desktop on Windows or macOS).

1. Create your environment file and choose a database password:

   ```bash
   cp .env.example .env
   ```

   Replace `change-me` everywhere in `.env` with the same password.

2. Build and start the stack:

   ```bash
   docker compose up -d --build
   ```

   On every start the backend applies database migrations and loads the bosses from `backend/seed/bosses.json`.

3. Open http://localhost:8080 and create an account. Boss movesets can be browsed without one; recording attempts and viewing analytics need a login. Switch between English and 中文 in the top-right corner. The API documentation is at http://localhost:8000/docs.

The stack also starts the analysis worker. It analyses the companion app's fight logs as it is. Analysing uploaded videos also needs the pipeline's data folder (move references and model weights, taken from the owner's recordings and the game's images), which is not in the repository: point `ANALYSIS_DATA` in `.env` at it. Without it, uploads are checked but not analysed. The companion app is built from `companion/app` ([companion/app/README.md](companion/app/README.md)).

To open the app on a phone on the same network, use `http://<your computer's LAN IP>:8080`. On Windows, find the IP with `ipconfig` under the Ethernet or Wi-Fi adapter, not the `vEthernet (WSL)` one.

Each account sees only its own attempts. Since v3.1.0 every attempt must have an owner. Attempts recorded before accounts existed (V1 and V2) had none, and the v3.1.0 database migration refuses to run while any remain: the backend then stops at startup. If you upgrade from an older version, claim them first, on the version you are running: register, then run

```bash
docker compose exec backend python -m scripts.claim_attempts <your-username>
```

It only assigns attempts that have no owner, so running it again does nothing.

Attempt data is kept in the `postgres-data` Docker volume. `docker compose down` keeps it; `docker compose down -v` deletes it.

### Running the Tests

The backend and integration tests need PostgreSQL running (`docker compose up -d postgres`).

```bash
# Backend: database tests read TEST_DATABASE_URL from the environment and are skipped without it
cd backend
pip install -r requirements.txt
set -a; . ../.env; set +a   # load .env into the environment (bash)
pytest

# Frontend
cd frontend
npm ci
npm test
npm run test:integration   # reads TEST_DATABASE_URL from .env; needs the backend's Python environment
```

## Tech Stack by Version

### V1.0

* **Backend:** FastAPI
* **Persistence:** JSON
* **Frontend:** React + TypeScript
* **Deployment:** Docker

V1 intentionally uses JSON persistence because the initial dataset is small and the primary goal is validating the complete application workflow.

### V2.0

* **Backend:** FastAPI
* **Database:** PostgreSQL
* **ORM:** SQLAlchemy
* **Database Migrations:** Alembic
* **Frontend:** React + TypeScript
* **Deployment:** Docker Compose (local)
* **CI:** GitHub Actions

### V3

Everything in V2, plus:

* **Authentication:** argon2 password hashing, server-side sessions in an httpOnly cookie
* **Interface languages:** English and Chinese, with a small in-house translation dictionary

### V4

Everything in V3, plus:

* **Analysis:** a Python package, `analysis/sekiro_analysis`: the analysis of the game-state logs, and a video pipeline on OpenCV (its version pinned so videos decode identically everywhere)
* **Background worker:** a Docker Compose service that checks and analyses uploaded videos and fight logs
* **Companion app:** C# on .NET 10, Windows Forms with Microsoft Edge WebView2; it reads the game's memory and never writes to it
* **Deployment:** a Google Cloud VM with Docker Compose, Caddy for HTTPS, and database backups
* **CI:** GitHub Actions jobs for the backend, the frontend, the integration tests, Docker and the companion app; a release workflow builds the app's exe

---

---

## Project History

### V1 — Manual Attempt Analytics

V1 is a manual boss-attempt tracking and failure analytics tool.

Players record how far they reached and what ended each attempt, and the app identifies their most common failure moves and bottleneck phases.

#### V1.0 — Completed

V1.0 implements the complete initial end-to-end workflow using **Genichiro Ashina** as the representative boss.

The goal of V1 was intentionally not to provide complete Sekiro boss coverage. Instead, it validates the full application architecture and user workflow before expanding the dataset.

#### V1 Features

* Browse supported Sekiro bosses
* View boss phases and movesets
* Record boss attempts
* Record whether an attempt ended in victory or failure
* Record the phase reached
* Record the boss move that caused the final failure
* Support `Other` and `Not Sure` when the failure move is unknown
* Add optional notes to an attempt
* View attempt history
* View total attempt statistics
* Identify the most common failure move
* Identify the main bottleneck phase
* View basic progress analytics

#### V1 User Flow

```text
Choose Boss
    ↓
Boss Dashboard
    ↓
Record Attempt
    ↓
Result + Phase Reached + Failure Move
    ↓
Save Attempt
    ↓
Attempt History
    ↓
Failure Analytics
```

V1 intentionally focuses on a small dataset and a complete vertical slice rather than broad boss coverage.

### V2 — Structured Sekiro Analytics Platform

#### V2.0 — Completed

V2 expanded the V1 prototype into a structured, multi-boss Sekiro practice analytics platform.

The main change in V2 was moving from a small JSON-backed MVP to a relational persistence and analytics architecture that supports multiple bosses and larger attempt histories. The lightweight attempt form from V1 is unchanged: result, phase reached, failure move / `Other` / `Not Sure`, and optional notes.

#### V2 Features

##### PostgreSQL Persistence

The V1 JSON persistence layer was replaced with PostgreSQL, using SQLAlchemy for the ORM and Alembic for schema migrations.

The relational model:

```text
Game
 └── Boss
      ├── Phase
      ├── Move
      └── Attempt
           └── Failure Move

Phase ←── many-to-many ──→ Move
```

A move belongs to a boss and is stored once, even when it appears in several phases. A join table records which phases each move appears in, and in what order, so an attempt that failed to the same move always points to the same record, regardless of the phase.

Database constraints and service-level validation reject invalid data, such as a failure move from another boss, a move that does not appear in the phase reached, or a victory with a failure cause.

Boss data lives in `backend/seed/bosses.json` and is synced into PostgreSQL every time the backend starts. The sync is idempotent. A separate one-time import script migrated the V1 attempt history.

The frontend API contract from V1 was preserved through the migration.

##### Expanded Boss Coverage

V2 supports 8 major Sekiro bosses:

* Genichiro Ashina
* Owl (Father)
* Lady Butterfly
* Guardian Ape
* Corrupted Monk
* True Corrupted Monk
* Great Shinobi Owl
* Isshin, the Sword Saint

Bosses have different numbers of phases and different movesets, and every boss uses the same code path. Boss cards show both English and Chinese names.

##### Richer Boss Data

Each move includes:

* the phases it appears in
* move type
* attack description
* telegraph, where the source describes one
* counter
* common mistakes, where the source describes them

##### Progress Analytics

On top of the V1 metrics, each boss dashboard now shows:

* an attempt progression chart of the phase reached on each attempt
* all-time vs. last 10 attempts comparisons of failures by phase and by move
* attempts until first victory, counting the winning attempt

For example:

```text
                     All-Time   Last 10
Floating Passage        12         2
```

This shows that recorded failures to a move are becoming less common. The app does not present this as a move success rate, because it does not know how many times the move occurred.

Ties are shown as ties, not broken arbitrarily.

##### Overall Sekiro Dashboard

The home page is now a game-level dashboard showing:

* bosses attempted and bosses defeated
* total attempts
* most practiced boss
* boss requiring the most attempts before first victory
* recent practice activity (last 7 days and the last 10 attempts across all bosses)
* a boss comparison table with attempts, best result, and defeated status

The boss list moved to `/bosses`.

##### Data Provenance

Every boss records the wiki page its moveset data came from. Move details are taken from those sources rather than invented.

##### CI and Local Deployment

Every pull request runs four GitHub Actions jobs, and all four must pass before merging into `dev` or `main`:

* **backend:** pytest against PostgreSQL, including a check that the models match the Alembic migrations
* **frontend:** type checking, linting, unit tests, and a production build
* **integration:** the frontend's API client against the real backend and PostgreSQL
* **docker:** builds the Docker Compose stack and smoke tests it through nginx

V2 runs locally with Docker Compose.

##### Deferred or Skipped

* **Public deployment** was deferred: without accounts, a public instance would let anyone record attempts. V3 adds accounts. Public hosting is now planned for V4, once a player can upload a recording and see which moves caused their failures.
* **Boss search and filtering** was skipped, because 8 bosses fit comfortably on one page.

### V3 — Multi-User Product Foundation

#### V3.0 — Completed

V3 turned the single-user local app into a foundation that several players can use, each with their own data.

* ✅ **Accounts and authentication:** registration, login and logout, argon2-hashed passwords, and server-side sessions in an httpOnly cookie. Boss data stays browsable without an account.
* ✅ **User-owned attempts:** every attempt belongs to the player who recorded it. Attempts recorded before accounts existed are kept and can be claimed with `scripts.claim_attempts`.
* ✅ **Per-user analytics:** attempt history, boss analytics, progression, and the Sekiro dashboard only cover your own attempts.
* ✅ **English / 中文 interface:** a language switch, with each language showing only its own text. The choice is saved on the account, or in the browser for visitors. Most Chinese move names and descriptions are translations of the English source material.
* ✅ **Existing content cleanup:** the current boss data was checked against two wikis (Fextralife and Fandom); errors and misleading text were fixed and phase structures corrected, rather than adding more bosses from wikis. The comparison for every boss is kept in [`research/ground_truth/semantic/wiki_mapping/`](research/ground_truth/semantic/wiki_mapping/README.md) as the starting point for V3.1.
* ✅ **Hardening:** the four required CI jobs also check that accounts and attempts survive a Docker restart.

While expanding boss coverage, community wiki movesets turned out to be incomplete and sometimes inconsistent with each other. V3 therefore treats boss data as human-readable reference content, not as a complete record of every attack in the game. Verifying movesets against the game itself is the job of V3.1.

### V3.1 — Combat Ground Truth

#### V3.1 — Completed

V3.1 checked castle Genichiro's moves against the game itself, then rebuilt the product's moveset from that evidence. It was first planned as V4.

* ✅ **Research pipeline:** scripts that read the game files and the boss's battle AI, and a reader for the developer-menu overlay that turns gameplay recordings into verified animation IDs ([`research/ground_truth/`](research/ground_truth/README.md)). No game files or recordings are committed.
* ✅ **Move catalog:** every attack chain castle Genichiro's AI can use in all three phases, 63 moves in all, with their triggers, phases and evidence, each entry approved by the project owner.
* ✅ **Completeness review:** all 353 animation entries of the two Genichiro models are classified, and every move transition in two recorded fights is explained by the AI.
* ✅ **Rebuilt moveset:** Genichiro now has 26 moves, five of them listed by neither wiki, with Iaijutsu merged into Receding Tide and descriptions corrected where the game contradicted the wiki. New moves have no description yet.
* ✅ **Every attempt has an owner:** claim attempts recorded before accounts existed before upgrading (see "Running Locally").
