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
| [shadow.py](shadow.py) | A1: the live reader, the one-attack policy and its checks, the session files, the replay of a session and the comparison |
| [tests/](tests) | The fixture, copies of it with changed input, and synthetic animation records |

## Status

**A0 complete on 2026-12-17.** A1, shadow mode, started on 2026-12-19 (see below): its offline checks pass; it has not run against the game yet.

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

**What it does.** [shadow.py](shadow.py) reads the running game 60 times a second through the M8 reader `research/game_state/sekiro_state.py` (read-only), gives each sample to A0's `ThreatTracker.step()`, and records what the agent would do for one attack, Tomoe's `3004` (Two-Hit Slash) by default. It never presses anything: there is no input code, and every record says `sent: false`.

| Record | When |
| --- | --- |
| `seen` | a play of the attack starts, one per hit |
| `would_press` | the hit's window is within the lead: the agent would press guard now. `press` is true only if the boss is locked on, the sample is fresh (within 50 ms of the one before, no gap, stale or out-of-order read) and the game is in the foreground. Unknown blocks like false; `blocked` lists the checks |
| `withdrawn` / `dropped` | the play stopped after / before `would_press` |
| `too_late`, `reached`, `unresolved` | as A0's late, reached and unresolved |
| `not_supported` | a warning of any other attack, once per hit |

Live records also carry `read_ms` (the read of the frame) and `latency_ms` (read end to decision). Player inputs are not observed (`player_input: not_observed`); Wolf's animations are in the session file. Only the current and earlier samples reach the policy.

**Run it.** From the repository root, with the game at the Way of Tomoe rematch (any Python 3.10+, standard library):

```sh
python -m research.sekiro_agent.shadow live --out <a folder outside the repository>
python -m research.sekiro_agent.shadow replay --log <out>/session_<id>.csv --decisions <out>/decisions_<id>.jsonl
python -m pytest -q research/sekiro_agent/tests
```

The live run writes `session_<id>.csv` (the rows it read, companion format plus `fg`), `decisions_<id>.jsonl` and `summary_<id>.json`, and stops when the game exits. The replay feeds the session file through the same steps and reports the first record that differs from the live run.

**Shortest live check.** Start the live command, fight the Way of Tomoe rematch for a minute or two with the boss locked on, quit the game. Then: `would_press` records for `3004` with `press: true` while locked on and in the foreground; a `withdrawn` or `dropped` record whenever he cuts `3004` short; `sent` 0 in the summary; the replay's records equal the live run's. Nothing needs to be labelled.

**Verified offline (2026-12-19).** 47 tests: A0's 33 unchanged, and 14 for A1. The frames hold A0's samples and the tracker gives A0's events. On the fixture, `3004` is seen twice and dropped twice without a press, as A0 cancels it; with `--attack 3092` there are seven `would_press`, all blocked by `focus` because the fixture has no foreground column, and seven `reached`. Every prefix of the fixture gives the full run's records; samples read twice decide the same; one past with two futures decides the same until they part. Synthetic records cover a press withdrawn when the play stops, a slow read blocking the press, a boss not locked on, and castle Genichiro's phase 3 (the same `c7110` model) giving no record. A fake live reader over the fixture writes a session that replays to the same records. A scan finds no input or memory-writing call in the agent or its reader.

On the owner's 2026-12-09 development log (local, not the M8 measurement): `3004` seen 18 times, 10 `would_press` and 10 `reached`, 8 dropped, none withdrawn or late; every press blocked by `focus`, which old logs do not have.

**Not verified yet.** No live run against the game. Read and decision latency, sampling intervals and the share of unknown checks on the live game are unmeasured. The lead is still A0's 100 ms of animation time; when a press would actually have to be sent is A2's question.

## A2 acceptance order (not started)

A2 starts only after a live A1 run has been checked, and only on the owner's go. Each step passes before the next:

1. **A separate local controller.** Not the companion, not this package's shadow. It runs dry by default; sending needs an explicit flag and the owner's authorisation for that session.
2. **Stopping first.** A manual stop, losing focus, losing the target, stale observations and the process ending each cancel what is pending and release every input. Tested with guard held, before anything else is sent.
3. **End-to-end latency.** Observation to decision to send to the game's response (Wolf's guard animation in the ring), over many presses: p50, p95, p99 and jitter. Whether the perfect-deflect window starts when the guard animation starts.
4. **One attack.** Only then deflect `3004`, with the lead set from step 3. Every attempt is kept: sent or not, a game response or not, deflect, guard, HP lost, no contact, the owner stepping in. A first success shows the chain works, nothing more.

## Where this goes

1. **Observe.** Replay logs (A0, complete), then run in shadow mode (A1, offline checks pass, live run pending) with decisions recorded only. Player inputs are not read yet; Wolf's animations are.
2. **Act.** Measure end-to-end input latency with a separate local controller, then deflect one attack. Evaluate melee defense, aiming for 95% on common attacks, with projectiles and rare moves as a separate task. Start conservative single attacks once basic defense and safe stopping hold up, then win the rematch independently. Keep all active controls outside the companion.
3. **First no-damage win (A8, planned).** Beat the Way of Tomoe rematch once on its own, without Wolf losing HP. This follows the first independent win and runs in parallel with the post-fight evaluation (A7). It does not wait for the projectile and rare-move task (A4) or for automatic re-entry, which comes before unattended batches. A first no-damage win and consistent no-damage play are judged separately. [Test plan and modes](ARCHITECTURE.md)
4. **Learn if useful.** Compare a learned tactical policy against a frozen rule policy with the same observations, controller and test protocol. Keep deterministic timing and arbitration in both versions.

## Reuse

The agent reads the [Tomoe definition](../../analysis/sekiro_analysis/gamelog/bosses.py), [animation decoder](../../analysis/sekiro_analysis/gamelog/fights.py) and [attack windows](../../analysis/sekiro_analysis/gamelog/tables/genichiro_attack_windows.csv). Production code has no dependency on this directory. [M8](../failure_attribution/plan_m8.md) is a downstream evaluator once available. Keep measurement fights and AI experiments in separate datasets.
