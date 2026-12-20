# Sekiro Agent

**Research prototype · A0 offline replay (complete) · A1 shadow mode (offline checks pass, live run pending) · Genichiro, Way of Tomoe**

Can we warn about an upcoming attack using only the frames seen so far, then cancel the pending response if the boss changes course?

A0 replays an existing fight log. It reports when an attack window is approaching and whether the animation eventually reaches it. A1 runs the same tracker on the running game, read-only, and records what the agent would do for one attack. Neither sends inputs or trains a model. The Windows companion stays read-only.

中文导读 ｜ 第一阶段只用巴流弦一郎的旧日志验证逐帧预警。最终目标是让高层策略选择战术，规则控制器把握时机，M8 在战后评估。[设计与验收](ARCHITECTURE.md)

## A fight worth replaying

In the [20-second Tomoe fixture](../../backend/tests/data/tomoe_mortal_blade.csv.gz), animation `3004` starts near 14.00 s. It stops advancing at 0.25 s when `3101` appears. The first two attack windows would open at 0.80 s and 1.20 s. A timer scheduled at animation start would warn twice about attacks that never came.

The next sequence illustrates the opposite risk. `3068` changes into `3092`. A tracker that discards the entire sequence on any transition could lose seven windows.

| Fixture check | Potential windows at start | Warnings at 100 ms lead | Windows reached |
| --- | ---: | ---: | ---: |
| `3085` and `3086` | 2 | 2 | 2 |
| `3004` | 2 | 0 | 0 |
| `3068` | 2 | 2 | 2 |
| `3092` | 7 | 7 | 7 |
| **Total** | **13** | **11** | **11** |

These are reference observations for one development fixture. Reaching a window says nothing about distance, contact, a successful response or a win. The 100 ms lead is an experiment setting in animation time. Live input timing remains unmeasured.

## Reproduce the experiment

**A0 interface.** Run from the repository root with Python 3.10 or newer. The replay uses the standard library. Tests use pytest.

```sh
python -m research.sekiro_agent.replay --log backend/tests/data/tomoe_mortal_blade.csv.gz --lead-ms 100
python -m pytest -q research/sekiro_agent/tests
```

The report identifies the fixture (SHA-256), the commit and table revisions, the lead setting and the input's condition (repeated, stale, out-of-order, gaps, invalid rows, truncation). It lists every candidate with its warning, reached window, cancellation or unresolved end. `--events` prints the online event stream. `--check-prefixes` replays every prefix from scratch and compares its emitted events with the same prefix of the full run.

| File | Role |
| --- | --- |
| [threats.py](threats.py) | The online tracker. `ThreatTracker.step(sample)` sees one sample and the static table, and returns that sample's events. `settle()` reports what is still open at the end, apart from them |
| [replay.py](replay.py) | Reads the log row by row with `fights.open_log` and `fights.entries`. Takes Tomoe's melee windows from `attribution.tables(bosses.TOMOE)`, limited to his approved action table. Also holds the command line, report and prefix check |
| [shadow.py](shadow.py) | A1: the live reader on a 60 or 120 Hz slot schedule, the one-attack policy and its checks, the session and timing files, the replay of a session and the comparison |
| [sampling.py](sampling.py) | A1's sampling comparison: one recording replayed as its full, even and odd slots on its own clock and paired hit by hit; native 60 and 120 Hz sessions side by side |
| [tests/](tests) | The fixture, copies of it with changed input, and synthetic animation records |

## Status

**A0 complete on 2026-12-17.** A1, shadow mode, started on 2026-12-19 (see below): its offline checks pass, including the 60 and 120 Hz sampling comparison; it has not run against the game yet.

**A0 verified on 2026-12-13** on `feature/agent-a0-replay` from `dev` 5351f52, committed as 8121160. Fixture SHA-256 `857b6a70…6ee62`, tables `genichiro_attack_windows.csv` and `genichiro_tomoe_actions.csv` as of that commit.

- **Fixture.** 1,200 samples, 402 of them repeats (the first 6.7 s do not move). 13 candidates, 11 warnings, 11 reached. The two `3004` candidates are cancelled without a warning at 0.25 s, three entries after `3101` begins. No late, unresolved, gap, stale or discontinuous entries.
- **All 1,200 prefixes** give the full run's events up to their last sample.
- **33 tests pass.** Since b59992c (2026-12-17) they include the fixture read at 30 and 20 Hz, every second or third sample at each phase: each warning comes on the first kept sample at or after the full log's warning, before its window. They also cover the fixture's hits one by one, and the same fixture with every row and sample repeated, a 10 s pause inside a lead zone, every other sample dropped, a gap over a window and a gap over a cut play. They also cover a log that starts mid-combo, a cut log, a cut gzip, a CSV cut inside its last row, a stale read, an out-of-order sample and rows of castle Genichiro's c7110. Synthetic records cover a restart from zero, time going back inside one entry, a warning then a cancel, one missed frame that is not a stop, a skipped lead zone, one past with two futures, and a new instance.

**Rules the counts rest on.** All are in the [threats.py](threats.py) docstring.

- New ring entries are found by lining the ring up with the previous one, in order.
- A play continues while each entry's time-before equals its last time-after.
- A play counts as stopped once another play has had three entries since its own last one. That means at least two missed game frames; one could be a read between two writes of the same frame.
- Comparisons allow 1 ms for float32 times against a table with 4 decimals. With 0 ms the counts are the same.

**Known limits.**

- A cut is called 2–3 frames after the play's last entry.
- A stale read more than ten entries old looks like a gap.
- Continuing a play across a gap assumes the same animation, with time not going back, is the same play.
- The lead is in animation time. Animation speed changes are not modelled.
- Gaps, stale reads, late starts and restarts have only been tested on changed or synthetic input; the fixture has none of them.

### Sampling checks (2026-12-17)

Three kinds of evidence, kept apart.

**In the repository: the fixture read more sparsely.** The fixture is sampled about every 16.6 ms (60 Hz). With every second or third sample kept, at each phase, every outcome is unchanged and no gap appears. The shortest lead is measured against the full log's window. `python -m pytest -q -s research/sekiro_agent/tests -k sparse` prints the 30 and 20 Hz values:

| Sampling | 60 Hz (all) | 30 Hz | 20 Hz |
| --- | ---: | ---: | ---: |
| Shortest lead | 99.8 ms | 82.1 ms | 66.0 ms |

**Synthetic stress test on the fixture.** Consecutive samples are dropped from each warning's sample, one replay per window. Each dropped sample costs about 16–17 ms of lead: 82–84 ms remain after one, 16–17 ms after five. After six, about 100 ms, all 11 warnings are late. This ran with a diagnostic script kept outside the repository.

**On this machine only: two development logs.** Five Way of Tomoe fights from the owner's own play on 2026-12-07 and 2026-12-09. The logs stay local; no M8 measurement data or tester logs were used.

| Samples | Candidates | Warnings | Reached | Cancelled | Late / gap / unresolved |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 26,126 | 188 | 156 | 156 | 32 | 0 / 0 / 0 |

Sampling intervals have p99 18.0 ms and a longest of 30.2 ms. The shortest observed lead is 83.1 ms. That warning, for `3004`, lost one frame: two reads fell inside one game frame and the next came two frames later, so the frame at 100 ms to go was never the newest seen. The reader is not in step with the game's frames. Repeated reads, a ring identical to the previous one, are 34% of the fixture's samples and 41% and 2% of the two logs. The cause of the difference has not been investigated.

**Limits.** The offline checks cover only the melee windows A0 supports now. A warning in time does not mean a deflect would succeed. Real input latency is still to be measured in A2.

## A1 shadow mode

**What it does.** [shadow.py](shadow.py) reads the running game 60 or 120 times a second (`--sample-hz`, default 60) through the M8 reader `research/game_state/sekiro_state.py` (read-only), gives each sample to A0's `ThreatTracker.step()`, and records what the agent would do for one attack, Tomoe's `3004` (Two-Hit Slash) by default. It never presses anything: there is no input code, and every record says `sent: false`.

| Record | When |
| --- | --- |
| `seen` | a play of the attack starts, one per hit |
| `would_press` | the hit's window is within the lead: the agent would press guard now. `press` is true only if the boss is locked on, the sample is fresh (within 50 ms of the one before, no gap, stale or out-of-order read), the observation is at most 50 ms old when checked (`age`, from the read's start) and the game is in the foreground. Unknown blocks like false; `blocked` lists the checks; the record keeps `interval_ms` and `age_ms` |
| `withdrawn` / `dropped` | the play stopped after / before `would_press` |
| `too_late`, `reached`, `unresolved` | as A0's late, reached and unresolved. After a warning, `reached` has `after_warning_ms` and `warning_press` (whether that warning was allowed); files written before 2026-12-19 have `after_press_ms`, which meant the same as `after_warning_ms` |
| `not_supported` | a warning of any other attack, once per hit |

Every record carries the read's `slot`. Live records also carry `read_ms` (the read of the frame) and `latency_ms` (read end to decision). Player inputs are not observed (`player_input: not_observed`); Wolf's animations are in the session file. Only the current and earlier samples reach the policy.

**Run it.** From the repository root, with the game at the Way of Tomoe rematch (any Python 3.10+, standard library):

```sh
python -m research.sekiro_agent.shadow live --out <a folder outside the repository>
python -m research.sekiro_agent.shadow live --out <out> --sample-hz 120
python -m research.sekiro_agent.shadow replay --log <out>/session_<id>.csv --decisions <out>/decisions_<id>.jsonl
python -m research.sekiro_agent.sampling paired --log <out>/session_<id>.csv --out <report folder>
python -m research.sekiro_agent.sampling runs <out>/summary_*.json --out <report folder>/runs.md
python -m pytest -q research/sekiro_agent/tests
```

The live run writes `session_<id>.csv` (the rows it read, companion format plus `fg`, `slot` and `age_ms`), `decisions_<id>.jsonl`, `timing_<id>.csv` (one row per read, with its sample number and slot) and `summary_<id>.json`, and stops when the game exits or on Ctrl+C. The session rows are written after each decision, so writing never delays it, and they carry the age the check used: a replay checks the recorded age, never the replaying machine's clock or the live answer. A log without `age_ms` has an unknown age, which blocks like every unknown check. The replay feeds the session file through the same steps and reports the first record that differs from the live run.

**Check a live run.** `python -m research.sekiro_agent.shadow check --out <out>` checks the latest session in the folder end to end: the four files and none cut; nothing sent; timing's samples, slots and skipped slots against the session; the replay record by record; Tomoe and the foreground read at least once; no duplicate `would_press` for one hit and no allowed warning with a failed or unknown check; the attack hit by hit (seen, warned, allowed, blocked with each reason, reached after an allowed or a blocked warning, withdrawn, dropped, too late, unresolved); and the paired report (`paired_<id>/`). It writes `check_<id>.json` and gives one verdict:

| Verdict | Means |
| --- | --- |
| `pass` | at least one hit of the attack was allowed (`press: true`) and then reached, and nothing above failed |
| `valid_but_attack_not_covered` | the data is sound, but no hit of the attack was allowed and reached; the reason says why (never seen, all dropped, all blocked with their reasons, or allowed but withdrawn) |
| `capture_or_replay_problem` | something above failed; the problems are listed in the order found. The exit code is 1 |

**Shortest live run.** In PowerShell, from this checkout, with Sekiro 1.06: start the first command, fight one Way of Tomoe rematch as usual with him locked on, quit the game (or press Ctrl+C in the window), then run the second. Nothing needs labelling; the run stays outside the repository.

```powershell
$run = Join-Path $env:LOCALAPPDATA ("SekiroA1\" + (Get-Date -Format "yyyy-MM-dd_HHmmss"))
python -m research.sekiro_agent.shadow live --out $run --sample-hz 120
python -m research.sekiro_agent.shadow check --out $run
```

### Before the first live run (review of 2026-12-19)

An independent review (Codex) reproduced three faults on the merged A1 with fake clocks and the repository's synthetic records; all three are fixed and tested:

- **A boss position that cannot be read** stopped the whole recording (`pos=None` from `sekiro_state.character()`). The read now keeps its slot, time and animation, leaves the position empty and the lock-on unknown, which blocks; the next read recovers. A boss record that cannot be read leaves no boss row, as before; the summary counts both (`reader_could_not_read`).
- **A late wake-up** read an overslept slot and then the next one 0.4 ms later. The slot is now chosen again after every sleep: an overslept slot is skipped, and each skipped slot is counted once, also after a slow read followed by a late wake-up.
- **A slow read** could still be allowed: the check looked only at the interval between read starts. It now also checks the observation's age, from the read's start to the check, at most 50 ms; both are recorded. A fast read followed by a stall before the check is blocked as well. 50.000 ms passes, 50.001 does not, live and in the replay alike.

Also from the review: `reached` now says how long after the warning and whether that warning was allowed, every record has its slot, and the timing file maps each sample to its slot.

**Verified offline (2026-12-19).** 47 tests: A0's 33 unchanged, and 14 for A1. The frames hold A0's samples and the tracker gives A0's events. On the fixture, `3004` is seen twice and dropped twice without a press, as A0 cancels it; with `--attack 3092` there are seven `would_press`, all blocked by `focus` because the fixture has no foreground column, and seven `reached`. Every prefix of the fixture gives the full run's records; samples read twice decide the same; one past with two futures decides the same until they part. Synthetic records cover a press withdrawn when the play stops, a slow read blocking the press, a boss not locked on, and castle Genichiro's phase 3 (the same `c7110` model) giving no record. A fake live reader over the fixture writes a session that replays to the same records. A scan finds no input or memory-writing call in the agent or its reader.

On the owner's 2026-12-09 development log (local, not the M8 measurement): `3004` seen 18 times, 10 `would_press` and 10 `reached`, 8 dropped, none withdrawn or late; every press blocked by `focus`, which old logs do not have.

**Not verified yet.** No live run against the game. Read and decision latency, sampling intervals and the share of unknown checks on the live game are unmeasured. The lead is still A0's 100 ms of animation time; when a press would actually have to be sent is A2's question.

### Sampling rate: 60 and 120 Hz (2026-12-19)

A second read per game frame can see a new state sooner: on average 4.17 ms instead of 8.33 ms after it is written, in theory. A0's shortest lead (83.1 ms) came from two reads in one game frame. The default stays 60 Hz until the comparison below says otherwise; 240 Hz is not offered. The deflect rate itself is A2's question.

**Reads on a schedule.** Slot k is planned at k / hz seconds after the first read. A slot more than half a period overdue is skipped and counted, never caught up in a burst. `timing_<id>.csv` records, per read, its slot, the slots skipped before it, the planned time, start, read end and decision end on one `perf_counter` clock, the process's CPU time and whether Tomoe's animation record changed. The summary adds the actual rate overall and while Tomoe is loaded (repeated reads count as reads), how often his record changed per second, skipped slots, start lateness, read interval, read duration and read-to-decision time (p50/p95/p99/max with n), and CPU as a share of one core. Game frame time is `not_measured`: nothing reads it.

**Same fight, three streams** (`sampling.py paired`). A 120 Hz session is replayed as its full stream, its even slots and its odd slots: 120 Hz and 60 Hz at two phases 8.33 ms apart. The rows of a read stay together; skipped slots stay gaps; nothing is deduplicated first. The recording is decoded once, so all three keep its clock (`replay.to_samples` would restart each at 0 and hide the 8.33 ms). Each stream has its own tracker and sees only its own reads. Hits are paired only after the replays, by entity, animation, hit and the play's start within two game frames, not by playback number. The reference is the full stream's first sight of each window. The report gives, per stream, candidates, warnings, reached, cancelled, late, unresolved, duplicate warnings and the input's condition; against the full stream, matched and unmatched hits, renumbered plays, missed and extra warnings, outcome changes, the shortest and p05 lead, the median difference and how often the full stream warned earlier, the same or later; and every hit that differs. Even and odd come from one fight, so they are not two samples.

**Native runs** (`sampling.py runs`). The same machine, settings and rematch at 60, 120, 120 and 60 Hz, one reader at a time. Compare the same attack and hit across sessions, not totals. A replay cannot show CPU cost or scheduling; these runs can.

**Deciding.** Take 120 Hz into A2 first if both phases, over several recordings, lengthen the short leads or remove late warnings, and the live runs show no new duplicate or wrong decisions and no visible stutter; keep 60 Hz as the fallback. Otherwise, or with too little evidence, stay at 60 Hz. A duplicate warning, a state going back or a stale action approved is a bug to fix with a regression test, never a threshold to tune.

**Verified offline (2026-12-19).** 61 tests: the 47 above and 14 for sampling (76 since the review fixes: 15 more, and the synthetic A1 rows now carry the age a live run writes). On the ideal 120 Hz input the full and even streams warn at 100.00 ms and the odd stream at 108.33 ms, 8.33 ms later; the same odd slots replayed on a clock of their own would show 0 ms. A 60 Hz game read at 120 Hz repeats every state and still warns once per hit, the phase that reads the new state second warning 8.33 ms later. A play cut after its warning is cancelled, and a recording cut mid-play leaves its hits unresolved, in all three streams. Skipped slots keep their times. The same animation played twice pairs each play with its own; a play one stream missed does not shift the others. Every prefix of each stream gives its events. The fixture split into even and odd gives A0's sparse check again (shortest lead 83.0 and 82.1 ms). The schedule skips overdue slots, a fake 120 Hz session records every read's timing and replays to its own records, and the scan of the agent's sources (now including `sampling.py`) finds no input or memory-writing call. On the owner's two 60 Hz development logs, split into 30 Hz streams as a check of the tool, all 188 hits pair with none unmatched or renumbered.

**Not measured yet.** No 120 Hz recording and no native run exist. CPU cost, game frame time, scheduling at 120 Hz and the leads it gives are unknown.

**Shortest live steps.** (1) The live run above at 120 Hz: `check` writes its same-fight comparison. (2) Later, during normal practice, sessions at 60, 120, 120 and 60 Hz, then `sampling runs` on their summaries. Nothing needs labelling.

## A2: perfect deflects (not started)

The goal (owner, 2026-12-19), on normal and hard difficulty alike: every melee hit that would touch Wolf and can be deflected with the sword gets a perfect deflect. A plain guard is a failure, even without HP lost. No holding the guard as a fallback and no mashing: one new press per hit, its release scheduled when it is pressed. The first version handles Tomoe's `3004` only, standing at close range, locked on. The design, the mechanics checked against the game files and the owner's logs, the interfaces and the verification plan are in [ARCHITECTURE.md](ARCHITECTURE.md) ("A2 完美弹开").

A2 starts only on the owner's go, after a live A1 run has been checked. Each step passes before the next:

1. **A separate local controller.** Not the companion, not this package's shadow. Dry by default; sending needs the owner's authorisation for that session.
2. **Stopping first.** A manual stop, losing focus or the target, stale observations and the process ending cancel what is pending and release every input.
3. **Input calibration.** The shortest hold the game always reads, the release-to-next-press gap and the delay from a press to Wolf's guard animation, as distributions.
4. **`3004`'s first hit, then both hits of one play.** Every attempt is kept: missed, not sent, early, late, guard, hit, no contact, the owner stepping in. A first success and stability across fights are reported apart.

Already shown by the game files and the owner's logs: a short press keeps the whole window (the guard cannot be let go before 0.3 s; 76 of 76 releases in the logs came at 0.299 s or later); pressing again during a raise that touched nothing is penalised, after a melee deflect it is not; and the owner deflected both hits of all 5 uncut `3004` plays the same way, the second press inside the first deflect's 0.3 s stretch (`299060`) and the guard raised again by the game at its end. Not known yet: the press-to-guard delay, the shortest hold and the re-press gap.

## Where this goes

1. **Observe.** Replay logs (A0, complete), then run in shadow mode (A1, offline checks pass, live run pending) with decisions recorded only. Player inputs are not read yet; Wolf's animations are.
2. **Act.** Calibrate input with a separate local controller, then perfect-deflect one attack, `3004`: its first hit, then both (a guard counts as a failure). Evaluate melee defense, aiming for 95% on common attacks, with projectiles and rare moves as a separate task. Start conservative single attacks once basic defense and safe stopping hold up, then win the rematch independently. Keep all active controls outside the companion.
3. **First no-damage win (A8, planned).** Beat the Way of Tomoe rematch once on its own, without Wolf losing HP. This follows the first independent win and runs in parallel with the post-fight evaluation (A7). It does not wait for the projectile and rare-move task (A4) or for automatic re-entry, which comes before unattended batches. A first no-damage win and consistent no-damage play are judged separately. [Test plan and modes](ARCHITECTURE.md)
4. **Learn if useful.** Compare a learned tactical policy against a frozen rule policy with the same observations, controller and test protocol. Keep deterministic timing and arbitration in both versions.

## Reuse

The agent reads the [Tomoe definition](../../analysis/sekiro_analysis/gamelog/bosses.py), [animation decoder](../../analysis/sekiro_analysis/gamelog/fights.py) and [attack windows](../../analysis/sekiro_analysis/gamelog/tables/genichiro_attack_windows.csv). Production code has no dependency on this directory. [M8](../failure_attribution/plan_m8.md) is a downstream evaluator once available. Keep measurement fights and AI experiments in separate datasets.
