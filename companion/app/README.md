# The companion app

A small Windows app the player keeps open while fighting castle Genichiro, Owl (Father) (since 0.3.0), or the Way of Tomoe
Genichiro and Sword Saint Isshin (since 0.4.0) (V4 M5, [`companion/plan.md`](../plan.md); Owl:
`research/ground_truth/plan_owl_father.md` step 8; Isshin: `research/ground_truth/plan_sword_saint_isshin.md` step 8).
It reads the boss's animations, HP and posture from the running game's memory, 60 times a second, and uploads each
fight's log to the site, where the worker turns it into the report (`analysis/sekiro_analysis/gamelog`).

Since 0.2.0 (tester feedback, 2026-11-30: one app for everything) the window also holds the site itself, in Microsoft
Edge WebView2: the app's status on top (game, recording, uploads, account), a row of shortcuts (recordings, summary,
upload a recording, moveset), and the site below, where the player logs in, reads the reports and uploads recordings.
The window opens at up to 1440×960 and is at least 960×640 (both at 100% scaling), which fits a 1280×720 screen. The
analysis stays on the server.

## What it reads, and what it does not

- **Read-only.** It opens `sekiro.exe` with `PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION` and only calls
  `ReadProcessMemory`. It never writes to the game, injects code or changes game files, and needs no administrator
  rights: the same kind of access a speedrun timer's autosplitter uses.
- **Only the game's numbers.** Wolf's and the boss's HP, posture, position and animation record (Owl's bird too). No
  screen capture, nothing else on the computer.
- **Only Sekiro 1.06 without mods.** `sekiro.exe` is checked by SHA-256; a `dinput8.dll` in the game folder must be
  the debug menu (`GameChecks.KnownDinput8`), so Mod Engine (Resurrection) and unknown mods are turned away
  (decision 6).
- **Only the bosses the site analyses** are recorded: castle Genichiro; Owl (Father) with his bird since 0.3.0; the
  Way of Tomoe Genichiro and Sword Saint Isshin since 0.4.0 (`Bosses` in `GameState.cs`: each boss fight the app
  records, by entity ID, with its slug, which the upload sends). Inner Genichiro, the prologue Genichiro, Inner Father,
  the Great Shinobi Owl, Inner Isshin and the Shura ending's Isshin are recognised and shown as not supported. The
  window's "Moveset" opens the moves of the boss last recorded (castle Genichiro before any).
- **The final fight is two fights** (0.4.0): the game loads Isshin only once the Way of Tomoe's deathblows are used up
  (event 11125830 of `m11_02`), so when Isshin appears during Tomoe's fight, Tomoe's log ends and Isshin's starts
  (`BossFight.Follows`), and the two are uploaded apart. Tomoe stays loaded through Isshin's fight; the app never starts
  another fight for him until he is gone (a reload).
- **The connection.** On the first run the player types the site's address from the invitation (no server address is
  built in: the private test's holds the server's IP). Logging in on the site inside the window connects the app: with
  that login's cookie it asks the site for a token (`POST /api/companion/tokens`, as the Companion App page does) that
  can only upload fights and list the user's own fights, and that the user can revoke on that page. The app keeps the
  token encrypted with Windows DPAPI for the current user and never sees the account's password. The private test's
  shared password is asked for in the app's own dialog and kept, encrypted the same way, only if the player chooses.
  Pages of other sites open in the player's browser.
- **Local files**, in `%LOCALAPPDATA%\SekiroCompanion`: `settings.json` (the site, the encrypted token and kept shared
  password, the recent fights), `pending/` (logs waiting to be uploaded; each is deleted once the site has it, or once
  the site's own refusal says it never will: `SiteClient.NeverTaken`), `logs/` (the app's own log, below) and
  `WebView2/` (the window's browser data: the site's login cookie). Uninstalling is deleting the exe and that folder.
- **The app's log** (0.2.1), `logs/app.log`, rotated at 1 MB into three files: the app's version, the game it found,
  fights started and ended, every upload with its HTTP status, connections and shared-password checks. It never holds
  the token, the password or the cookie, and the user's folders and Windows user name are masked. "More ▾" sends its
  newest part to the site for the private test's administrator (`POST /api/companion/logs`, with the app's token) or
  opens the folder.

## The log

The app writes the same CSV as `research/game_state/sekiro_state.py fights` (`LogFormat`), gzip-compressed, one file
per fight: a row for Wolf and one for each castle Genichiro character per frame. A fight starts when castle Genichiro
is there and ends when he has been gone for more than 3 s, or when a new phase-1/2 character appears: the rule of the
analysis's `split_fights`, so every upload holds exactly one fight. Half a second of Wolf's rows before the boss
appears leads each log, so the analysis knows the start of the fight is in it (a log that begins with the boss there
means the app was started mid-fight).

The memory offsets for HP, posture, position, the enemy list and the lock-on come from GrigLog's
[SekiroNumbersMod](https://github.com/GrigLog/SekiroNumbersMod); it has no license, so only those facts are used, none
of its code. The entity / NpcParam / NpcThinkParam fields and the animation record were found in this project's
research (`research/game_state/README.md`).

## Build, test, publish

Needs the .NET 10 SDK, on Windows.

```text
dotnet test SekiroCompanion.slnx                     # the tests (also the CI's companion-app job)
dotnet publish src/SekiroCompanion -c Release -o publish
```

`publish/SekiroCompanion.exe` is one self-contained file (about 50 MB): the player needs no .NET install. It is not
code-signed during the private test (decision 8), so Windows shows "Windows protected your PC" the first time; the
tester notice says how to continue.

To try a first run without touching your own settings, start it with another data folder:
`SekiroCompanion.exe --data <folder>` keeps the settings, the waiting logs and the window's browser data there (and
runs beside the usual instance).

The tests check the app against the Python reader and analysis on reference data from a log the owner recorded
(`tests/make_fixtures.py` writes `tests/SekiroCompanion.Tests/Fixtures`): the animation records parse to the same
entries, numbers are written exactly as Python writes them, and fights split where the analysis splits them. Reading
a live game is checked by running the app and `sekiro_state.py fights` on the same fight and comparing the logs row by
row (companion plan step 5).

## Releasing

Testers get a build CI made from a tagged commit, never one made on a personal computer
(`.github/workflows/companion-release.yml`; owner decision, 2026-11-30: GitHub releases):

1. Set `AppVersion.Current` (`src/SekiroCompanion.Core/Checks.cs`) to the new version and merge it.
2. On GitHub, draft a release with the tag `companion-v<version>` (for example `companion-v0.1.0`) on the branch to ship,
   tick **Set as a pre-release** so it does not take the place of the product's latest release, and publish it.
3. The workflow checks that the tag matches `AppVersion.Current`, runs the tests, publishes the exe, and attaches
   `SekiroCompanion-<version>.exe` and `SekiroCompanion-<version>.exe.sha256` to the release (about 5 minutes). It
   stops if the release already holds either file and never overwrites one (owner decision, 2026-12-26): a second
   build is a different file, so it needs a new version. Keep **Set as a pre-release** as it is when editing a
   published companion release: GitHub picks the latest release by version number when it is not set, and its
   documentation does not say which events turning a pre-release into a release fires.
4. Point the server's `COMPANION_DOWNLOAD_URL` at the new exe (`deploy/README.md`). To make older apps ask for the
   update, also set `COMPANION_MIN_VERSION`.
5. A product release (a tag starting with `v`, such as `v4.1.0`) needs no build. The same workflow reads
   `AppVersion.Current` at the tagged commit, downloads `SekiroCompanion-<version>.exe` and its `.sha256` from
   `companion-v<version>`, checks the exe against the SHA-256 and attaches both to the product release as they are
   (owner decision, 2026-12-26). A version number thus always names one file, the one `COMPANION_DOWNLOAD_URL` points
   at. When the version changed, publish the companion release first and wait for its exe: if it is missing, the
   product release's job fails and says why; re-run that job once the exe is there.
