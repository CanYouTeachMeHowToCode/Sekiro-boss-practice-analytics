# Sekiro Agent

**Research prototype · A0 offline replay (complete) · Genichiro, Way of Tomoe**

Can we warn about an upcoming attack using only the frames seen so far, then cancel the pending response if the boss changes course?

A0 replays an existing fight log. It reports when an attack window is approaching and whether the animation eventually reaches it. It does not connect to a running game, send inputs, or train a model. The Windows companion stays read-only.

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
| [tests/](tests) | The fixture, copies of it with changed input, and synthetic animation records |

## Status

**A0 complete on 2026-12-17.** A1, shadow mode, is the next stage. It has not started.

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

## Where this goes

1. **Observe.** Replay logs (A0, complete), then run in shadow mode (A1, next, not started) with decisions recorded only, alongside the player's own inputs.
2. **Act.** Measure end-to-end input latency with a separate local controller, then deflect one attack. Evaluate melee defense, aiming for 95% on common attacks, with projectiles and rare moves as a separate task. Start conservative single attacks once basic defense and safe stopping hold up, then win the rematch independently. Keep all active controls outside the companion.
3. **First no-damage win (A8, planned).** Beat the Way of Tomoe rematch once on its own, without Wolf losing HP. This follows the first independent win and runs in parallel with the post-fight evaluation (A7). It does not wait for the projectile and rare-move task (A4) or for automatic re-entry, which comes before unattended batches. A first no-damage win and consistent no-damage play are judged separately. [Test plan and modes](ARCHITECTURE.md)
4. **Learn if useful.** Compare a learned tactical policy against a frozen rule policy with the same observations, controller and test protocol. Keep deterministic timing and arbitration in both versions.

## Reuse

The agent reads the [Tomoe definition](../../analysis/sekiro_analysis/gamelog/bosses.py), [animation decoder](../../analysis/sekiro_analysis/gamelog/fights.py) and [attack windows](../../analysis/sekiro_analysis/gamelog/tables/genichiro_attack_windows.csv). Production code has no dependency on this directory. [M8](../failure_attribution/plan_m8.md) is a downstream evaluator once available. Keep measurement fights and AI experiments in separate datasets.
