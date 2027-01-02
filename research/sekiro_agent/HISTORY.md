# Sekiro Agent: the long record

This was the Agent's README until 1 January 2027. Only this title and paragraph are new. The overview is now [README.md](README.md), and newer results go into the [boss records](BOSSES.md).

**Research prototype · A0 offline replay (complete) · A1 shadow mode (live run passed 2026-12-20) · A2 perfect deflects (accepted on 2026-12-30: both hits of one `3004`, 5 of 6 in a live fight) · A3 melee defence ([his ordinary attacks](A3_PROGRESS.md): accepted on 2026-12-30, 280 of 290 blows over six live fights; [his thrusts and sweeps](A3_PROGRESS.md#突刺和下段): accepted on 2026-12-31, 14 of 15 and 20 of 20 over three live fights; [dodging his Mortal Blade](A3_PROGRESS.md#躲不死斩): accepted on 2026-12-31, 24 of 24 over two live fights) · A4 projectiles ([his arrows](A4_PROGRESS.md): accepted on 2026-12-30, 58 of 59 over four live fights) · A5 [its own attacks](A5_PROGRESS.md) (three live fights on 2026-12-31, all won without losing HP, the last two with nobody at the controls) · A8 [first win without damage](A5_PROGRESS.md#a8-验收2026-12-31) (accepted on 2026-12-31) · A9 [castle Genichiro](BOSSES.md) beaten without losing HP on 2026-12-31, and ten no-damage wins in a row (not started) · A10 more bosses: [Sword Saint Isshin](BOSSES.md#剑圣苇名一心) beaten without losing HP on 2027-01-01 · A2.1 no-device executor (simulation only, [负责人已正式验收](A2_1_CLOSURE.md)) · Genichiro, Way of Tomoe**

Can we warn about an upcoming attack using only the frames seen so far, then cancel the pending response if the boss changes course?

A0 replays an existing fight log. It reports when an attack window is approaching and whether the animation eventually reaches it. A1 runs the same tracker on the running game, read-only, and records what the agent would do for one attack. A2 proposes a virtual press and release for each eligible hit. All three paths leave the controls to the player. The Windows companion stays read-only.

[A 系列开发接续](A_SERIES.md) · [别的 boss](BOSSES.md) · [A5 进度](A5_PROGRESS.md) · [A4 进度](A4_PROGRESS.md) · [A3 进度](A3_PROGRESS.md) · [A2 进度与 Windows 验证](A2_PROGRESS.md)

中文导读 ｜ 第一阶段只用巴流弦一郎的旧日志验证逐帧预警。最终目标是让高层策略选择战术，规则控制器把握时机，M8 在战后评估。[设计与验收](ARCHITECTURE.md)

**A2.2 · [Right-button safety lab](A2_2.md) · owner accepted the v2 zero-output simulation only (`ebfc6a3`). A2 remains open.** Each synthetic session has one press opportunity. The separate [3004 rehearsal](a2_combo.py) checks a pair of virtual decisions on one playback. Neither path can send system input. See the [remaining A2 work and evidence](A2_PROGRESS.md).

**Own test window · [one real key](own_window/README.md) · passed on 2026-12-30.** On a temporary private desktop, the program pressed and released K once in its own window: 50.04 ms held for a planned 50 ms, received by that window only. In a second run the pressing process was killed about 20 ms into the hold, and another process released K 6.5 ms later (limit 33.3 ms). One sample each.

**In the game · [one K](game_key/press_once.py) · accepted on 2026-12-30.** With no enemy near and Wolf standing still, the program pressed K once for 50 ms. Wolf began to raise his guard 24.8 ms later and lowered it normally. In a second run it pressed thirty times at random moments: he raised it every time, 20.6 to 35.3 ms after the call. The evidence is his animation, since the game gives no receipt.

**In a fight · [both hits of `3004`](game_key/tomoe_3004.py) · 5 of 6 on 2026-12-30.** The owner fought the Way of Tomoe on the hardest setting and let go at a tone; the program pressed K twice and both hits were perfectly deflected, without losing HP. The product's own hit analysis agrees on all ten. The one miss was a distance limit set too low, since raised. One fight so far. [Details](A2_PROGRESS.md#3004-实战2026-12-30).

**In a fight · [all his ordinary melee attacks](game_key/boss_fight.py) · 280 of 290 over six fights, 2026-12-30 and 31.** The same press, for 24 animations and 47 blows, up to his nine-blow chain, with no tone and nothing to let go of. All six fights were on the hardest setting, and five of them were won. The other ten blows were plain guards. Nine of those were the sixth blow of his seven-blow Floating Passage, met so near that the fourth connects too: it comes 17 to 19 frames after the fifth, and Wolf can raise his guard again only after 18. On record it has been deflected once in 18 such passages, by the program, in the fourth fight. Retiming its presses before the fifth fight did not help. That fight showed why, and the owner's own way avoids it: deflect two, step back out of the third and the fourth, deflect the last three. In the old recordings all 46 steps begun 2 to 7 frames before the third blow got clear of both. The program does that now. It has met the passage once since, and lost nothing ([details](A3_PROGRESS.md#往后垫步)). 17 of the 24 animations have come up. [defend.py](defend.py) plans each raise from when that blow has arrived in past fights and from when Wolf can raise his guard, which his own animations say: 1,575 recorded raises all fall inside [that table](wolf_guard.csv). His grab gets two steps back, untested so far. [Details](A3_PROGRESS.md).

**In a fight · [his arrows](A4_PROGRESS.md) · 58 of 59 over four fights.** The same program answers his plain arrows too: seven animations, nine arrows, two of them shot in pairs 0.267 s apart. An arrow flies at a constant 60 m/s, so the distance tells when it arrives, within 25 ms early and 50 ms late over the 77 recorded arrows that met Wolf. In four live fights on the hardest setting, 59 arrows met Wolf and the program deflected 58 of them. The other one came while the owner was swinging the sword, when Wolf cannot raise his guard. Five of the seven animations came up. One of the others rests on replays of recorded fights, and the last has never been recorded.

**In a fight · [his thrusts and sweeps](A3_PROGRESS.md#突刺和下段) · 14 of 15 and 20 of 20 over three fights, 2026-12-31.** The same program steps into his thrusts (the Mikiri Counter) with L and jumps over his sweeps with J. In three live fights on the hardest setting it countered 14 of 15 thrusts and cleared all 20 sweeps. The other thrust began 0.016 s after the owner had started to drink. A drink holds Wolf for 1.1 s, so the step came 0.02 s late. He often answers a drink that way. In the recorded fights a step with the left stick at rest countered 147 of 152 thrusts, and all 83 jumps cleared their sweep. [try_keys.py](game_key/try_keys.py) first checks in a quiet place that the game takes both keys, and it passed, five presses each.

**In a fight · [his Mortal Blade](A3_PROGRESS.md#躲不死斩) · 24 of 24 over two fights, 2026-12-31.** It costs HP even when perfectly deflected, so the program steps out of it, with the same L. A step is invincible for its first 0.3 s, or 0.2 s when it goes back or to a side. In the recorded fights 56 steps were invincible for the whole time the blade was out, and none of them cost HP. The program plans for the shorter of the two, so the left stick may point anywhere. Replayed twice against the 11 recorded fights, it dodged 174 of 174, and 172 with the owner's own moves put back in: one blade, both times, came while Wolf was using a prosthetic tool. In two live fights on the hardest setting it dodged all 24 blades without losing HP. The owner accepted this part after the first.

**In a fight · [the program fights by itself](A5_PROGRESS.md) · won without losing HP on 2026-12-31.** The owner locked on and laid the controller down. The program walked up to him, handled all 40 attacks that came at Wolf, struck 34 times and broke his posture after about 70 s, on the hardest setting. It gave that deathblow; the owner gave the last one. [attack.py](attack.py) decides, and only while the defence has nothing to press. A swing takes the guard from Wolf for 0.72 s, so [a table](openings.csv) says when one is safe: in 22 recorded fights, how soon after each moment of each of his animations did the next blow come at the earliest? No swing cost an answer in that fight.

**In a fight · [nobody at the controls](A5_PROGRESS.md#第二次实战2026-12-31) · two wins without losing HP on 2026-12-31.** The owner asked for three additions. The program now locks on by itself (I), gives the last deathblow as well, and after jumping over a sweep kicks off his head, which adds as much posture damage as two deflects. In the next run it won two fights in a row on the hardest setting, 48 and 53 seconds after locking on, and Wolf lost no HP. The owner only walked in, and accepted A8, the first win without damage, the same day ([what was checked](A5_PROGRESS.md#a8-验收2026-12-31)); A6, an independent win, is part of it.

**In a fight · [castle Genichiro](BOSSES.md) · all three phases won without losing HP on 2026-12-31.** A9 asks for two things on the hardest setting, both without losing HP: one win over castle Genichiro, and ten wins in a row over the Way of Tomoe. The first is done. In 158 seconds the program handled all 66 attacks that reached Wolf. Four of them were lightning: it caught them with a combat art, the Sakura Dance, and sent two back at him. Wolf had full HP in every one of the 18,975 samples, and every key from the lock-on to the last deathblow was the program's. It is the same program that beat the Way of Tomoe. It finds out by itself who is there, and what a boss does is data ([foes.py](foes.py)).

The fight before that, an hour earlier, was lost after 53 seconds. The program had handled 20 of the 23 blows that reached Wolf and taken the first of his three lives. All three misses had one cause. In his first two phases a standing animation runs beneath his moves and starts again every two seconds; the program took each start for a new move and dropped the guard it had planned. The offline replay had made the same mistake, so it had skipped exactly these blows. Both are corrected: on the same recording the program now raises the sword three more times, for exactly those blows. In 4,406 simulated blows and 1,661 replayed from recorded fights it misses one, an attack he only uses on Wolf lying down.

The owner then fought him twice more the same evening. The program won both, the second again without losing HP. In the first, a wall stopped one step back after 2 m instead of 3, and the blow that Wolf was stepping away from hit him. Now the program raises the sword when a step has not taken Wolf out of reach.

**In a fight · [Sword Saint Isshin](BOSSES.md#剑圣苇名一心) · beaten without losing HP on 2027-01-01, in the third fight.** On the hardest setting the same program beat him at the first try on 2026-12-31, in 4 minutes 55 seconds from his appearance to the last blow, but Wolf lost HP four times ([each cause and its fix](BOSSES.md#一心第一局实战2026-12-31)). One attack leaves a second strike behind that explodes 1.35 s later; only the game's bullet parameters know it, so the tables did not. That blow threw Wolf down. He lay there for 4.7 s, and the next one met him as he got up. The last two came from one bolt of lightning that lasted 0.03 s longer than the step out of it. All of this was corrected, and his lightning is now caught and sent back with the Sakura Dance, as castle Genichiro's is. In the second fight, on 2027-01-01, Wolf lost HP once in 3 minutes 16 seconds ([the cause](BOSSES.md#一心第二局实战2027-01-01)). As he draws his spear he throws Wolf down and then sweeps it round for 0.43 s; Wolf got up in front of him and guarded too early. He now stays down until the sweep begins and gets up through it. The third fight, the same day, took 3 minutes 30 seconds, and Wolf's HP stayed full in all 25,190 samples ([record](BOSSES.md#一心第三局实战2027-01-01)). A fourth, that evening and with the same program, was won in 3 minutes 29 seconds and cost HP once. Eight of the nine times his lightning was sent back to him, Isshin staggered for about 2.7 s; this time he struck again after 0.23 s, just as Wolf was landing, and a guard raised in the air turns into a plain block when Wolf touches the ground. The dance had come too early. It turns three times and sends the lightning back with the third, and its first turn had met Isshin before he was down from his leap. Struck in the air he drops, is free at once, and can parry the third. Of 11 dances, the two whose first turn came before he had landed both made him drop, and none of the other nine did. The dance now waits for his landing; no fight has tried that yet ([record](BOSSES.md#一心第四局实战2027-01-01)).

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

**Shortest live run.** In PowerShell, from a checkout of `dev`, with Sekiro 1.06 running and the save loaded (Wolf on screen): the status line reads, for 5 s and read-only, whether Kuro's Charm is given back and the Demon Bell rung (run it again if it only says `no Wolf`); then the live command records. Fight one Way of Tomoe rematch as usual with him locked on, quit the game (or press Ctrl+C in the window), wait for the summary, then run the check in the same window. Only one reader at a time; nothing needs labelling; the run stays outside the repository.

```powershell
$run = Join-Path $env:LOCALAPPDATA ("SekiroA1-" + (Get-Date -Format "yyyy-MM-dd_HHmmss"))
New-Item -ItemType Directory -Path $run | Out-Null
python -I research/game_state/game_status.py watch 5 "$run\status.jsonl"
python -m research.sekiro_agent.shadow live --out "$run" --sample-hz 120 --attack 3004 --lead-ms 100
```

```powershell
python -m research.sekiro_agent.shadow check --out "$run"
```

### Before the first live run (review of 2026-12-19)

An independent review (Codex) reproduced three faults on the merged A1 with fake clocks and the repository's synthetic records; all three are fixed and tested:

- **A boss position that cannot be read** stopped the whole recording (`pos=None` from `sekiro_state.character()`). The read now keeps its slot, time and animation, leaves the position empty and the lock-on unknown, which blocks; the next read recovers. A boss record that cannot be read leaves no boss row, as before; the summary counts both (`reader_could_not_read`).
- **A late wake-up** read an overslept slot and then the next one 0.4 ms later. The slot is now chosen again after every sleep: an overslept slot is skipped, and each skipped slot is counted once, also after a slow read followed by a late wake-up.
- **A slow read** could still be allowed: the check looked only at the interval between read starts. It now also checks the observation's age, from the read's start to the check, at most 50 ms; both are recorded. A fast read followed by a stall before the check is blocked as well. 50.000 ms passes, 50.001 does not, live and in the replay alike.

Also from the review: `reached` now says how long after the warning and whether that warning was allowed, every record has its slot, and the timing file maps each sample to its slot.

**Verified offline (2026-12-19).** 47 tests: A0's 33 unchanged, and 14 for A1. The frames hold A0's samples and the tracker gives A0's events. On the fixture, `3004` is seen twice and dropped twice without a press, as A0 cancels it; with `--attack 3092` there are seven `would_press`, all blocked by `focus` because the fixture has no foreground column, and seven `reached`. Every prefix of the fixture gives the full run's records; samples read twice decide the same; one past with two futures decides the same until they part. Synthetic records cover a press withdrawn when the play stops, a slow read blocking the press, a boss not locked on, and castle Genichiro's phase 3 (the same `c7110` model) giving no record. A fake live reader over the fixture writes a session that replays to the same records. A scan finds no input or memory-writing call in the agent or its reader.

On the owner's 2026-12-09 development log (local, not the M8 measurement): `3004` seen 18 times, 10 `would_press` and 10 `reached`, 8 dropped, none withdrawn or late; every press blocked by `focus`, which old logs do not have.

**Live run (2026-12-20): passed** (owner, after an independent review). One Way of Tomoe rematch at 120 Hz, lead 100 ms, commit `6bb2761`. Kuro's Charm given back and the Demon Bell rung: both player-confirmed, neither checked automatically (the status check ran at the title screen and read no Wolf); later sessions read them once Wolf has loaded and bind them to the session. `check`: `pass`. Three things stay apart: the agent's simulated permission (`would_press` with `press: true`; A1 sent no input at all), the attack reaching its window (`reached`: Tomoe's animation reached the hit's damage window), and what the owner's own response did.

- **Reads.** 21,877 in 182.4 s, 119.94 Hz (119.95 while Tomoe was loaded). 11 skipped slots: 6 before Tomoe appeared, 5 in three places while she was loaded (0.5 s after she appeared, and twice in the wind-up of another attack), none near a `3004`. Observation age p50 0.35 ms, p99 1.04 ms, max 24.9 ms (one slow read); read to decision p50 0.39 ms, p99 1.18 ms, max 25.2 ms; CPU 5.5% of one core.
- **Decisions.** Nothing sent. The replay gives the live run's 46 records one for one (`check`, and a separate `replay --decisions`). `3004` played four times: twice in full, where each of the 4 hits got its simulated permission 100 ms of animation time before its window, all four checks passing, and reached that window 99.9-100.6 ms later; twice cut by the owner's attacks at 0.233 s, before any warning (`dropped`). No warning blocked, withdrawn, late, duplicated or unresolved.
- **Data.** The tracker counted one discontinuity, 0.8 s after Tomoe appeared and before any attack; no boss read was missing while she was loaded (the 65 reads without her record came after she died).
- **The owner's responses to those four hits** (the owner's play, not the agent's): read from Wolf's animations and the game's settlement, with M8's per-hit reading agreeing to within 8 ms: a guard (raised 0.234 s before contact, past the 0.2 s window; 122 HP lost), then three perfect deflects.

Not measured: game frame time, and a run at 60 Hz on the live game.

### Sampling rate: 60 and 120 Hz (2026-12-19)

A second read per game frame can see a new state sooner: on average 4.17 ms instead of 8.33 ms after it is written, in theory. A0's shortest lead (83.1 ms) came from two reads in one game frame. The default stays 60 Hz until the comparison below says otherwise; 240 Hz is not offered. The deflect rate itself is A2's question.

**Reads on a schedule.** Slot k is planned at k / hz seconds after the first read. A slot more than half a period overdue is skipped and counted, never caught up in a burst. `timing_<id>.csv` records, per read, its slot, the slots skipped before it, the planned time, start, read end and decision end on one `perf_counter` clock, the process's CPU time and whether Tomoe's animation record changed. The summary adds the actual rate overall and while Tomoe is loaded (repeated reads count as reads), how often his record changed per second, skipped slots, start lateness, read interval, read duration and read-to-decision time (p50/p95/p99/max with n), and CPU as a share of one core. Game frame time is `not_measured`: nothing reads it.

**Same fight, three streams** (`sampling.py paired`). A 120 Hz session is replayed as its full stream, its even slots and its odd slots: 120 Hz and 60 Hz at two phases 8.33 ms apart. The rows of a read stay together; skipped slots stay gaps; nothing is deduplicated first. The recording is decoded once, so all three keep its clock (`replay.to_samples` would restart each at 0 and hide the 8.33 ms). Each stream has its own tracker and sees only its own reads. Hits are paired only after the replays, by entity, animation, hit and the play's start within two game frames, not by playback number. The reference is the full stream's first sight of each window. The report gives, per stream, candidates, warnings, reached, cancelled, late, unresolved, duplicate warnings and the input's condition; against the full stream, matched and unmatched hits, renumbered plays, missed and extra warnings, outcome changes, the shortest and p05 lead, the median difference and how often the full stream warned earlier, the same or later; and every hit that differs. Even and odd come from one fight, so they are not two samples.

**Native runs** (`sampling.py runs`). The same machine, settings and rematch at 60, 120, 120 and 60 Hz, one reader at a time. Compare the same attack and hit across sessions, not totals. A replay cannot show CPU cost or scheduling; these runs can.

**Deciding.** Take 120 Hz into A2 first if both phases, over several recordings, lengthen the short leads or remove late warnings, and the live runs show no new duplicate or wrong decisions and no visible stutter; keep 60 Hz as the fallback. Otherwise, or with too little evidence, stay at 60 Hz. A duplicate warning, a state going back or a stale action approved is a bug to fix with a regression test, never a threshold to tune.

**Verified offline (2026-12-19).** 61 tests: the 47 above and 14 for sampling (76 since the review fixes: 15 more, and the synthetic A1 rows now carry the age a live run writes). On the ideal 120 Hz input the full and even streams warn at 100.00 ms and the odd stream at 108.33 ms, 8.33 ms later; the same odd slots replayed on a clock of their own would show 0 ms. A 60 Hz game read at 120 Hz repeats every state and still warns once per hit, the phase that reads the new state second warning 8.33 ms later. A play cut after its warning is cancelled, and a recording cut mid-play leaves its hits unresolved, in all three streams. Skipped slots keep their times. The same animation played twice pairs each play with its own; a play one stream missed does not shift the others. Every prefix of each stream gives its events. The fixture split into even and odd gives A0's sparse check again (shortest lead 83.0 and 82.1 ms). The schedule skips overdue slots, a fake 120 Hz session records every read's timing and replays to its own records, and the scan of the agent's sources (now including `sampling.py`) finds no input or memory-writing call. On the owner's two 60 Hz development logs, split into 30 Hz streams as a check of the tool, all 188 hits pair with none unmatched or renumbered.

**Measured on the live run (2026-12-20).** The same fight's three streams: 42 hits and 30 warnings, all paired in both 60 Hz phases, with no warning missed or added and no outcome changed. The 60 Hz phases warned 0-10 ms later (median 7.5 and 0 ms; 120 Hz was earlier on 18 and 12 of the 30 warnings, never later); shortest lead 98.8 ms at 120 Hz, 89.6 and 90.6 ms at 60 Hz. CPU 5.5% of one core. Not measured yet: game frame time, and the native runs.

**Shortest live steps.** (1) The live run above at 120 Hz: `check` writes its same-fight comparison. (2) Later, during normal practice, sessions at 60, 120, 120 and 60 Hz, then `sampling runs` on their summaries. Nothing needs labelling.

## A2: perfect deflects (dry only)

**Round 3 · 2026-12-21.** Run from the repository root. Choose a new, empty directory outside the checkout for each run. The tracked fixture exercises the interrupted attack. The following commands use PowerShell.

```powershell
$out = Join-Path $env:TEMP ("SekiroA2-" + [guid]::NewGuid().ToString("N"))
python -m research.sekiro_agent.a2 replay --log backend/tests/data/tomoe_mortal_blade.csv.gz --out "$out"
python -m pytest -q research/sekiro_agent/tests
```

On Windows the live command waits for Sekiro 1.06 to start. Use one reader, load the save and play normally. Stop with Ctrl+C between fights and wait for the report.

```powershell
$live = Join-Path $env:LOCALAPPDATA ("SekiroA2-" + [guid]::NewGuid().ToString("N"))
python -m research.sekiro_agent.a2 live --sample-hz 120 --out "$live"
python -m research.sekiro_agent.a2 check --out "$live"
```

- `replay` accepts companion or A1 logs (.csv or .csv.gz). Missing focus or age leaves proposals advisory. The CLI has no device mode. `live` defaults to 60 Hz. The command above explicitly selects the 120 Hz experiment.
- `trace.jsonl` contains sample-level events and *virtual* edge times, all with `sent: false`. `report.json` separates each plan and its blockers from the player's M8 observations. `agent_deflect_rate` stays null. A simulated release time is an ideal timer deadline or an earlier cancellation, with the processing sample recorded separately.
- The v3 live report keeps whole-session `sampling` and adds `sampling.boss_present`. It uses `session.csv` and `timing.csv` after the session ends. The new group gives first and last presence in seconds, actual Hz, skipped slots, gaps, slots skipped immediately after snapshots and read-to-decision latency (n, p50, p99, max). Only adjacent reads that both contain the target contribute to frequency and skipped slots.
- `check` verifies both v2 and v3 recordings under their recorded rules. It recomputes both sampling groups and leaves the original files intact. For v2 it returns the additional figures in the command output. To test the current policy against a v2 session, run `replay` on its CSV in a new output directory. A single CSV lacks the live timing data.
- Read `coverage_by_play` for counts. The second decision uses the actual first response of the player. A plain guard fails the first deflect even when the second hit has a `guard_reverse` proposal. The `lockout` field gives the stop sample, reason and subsequent reached windows.
- The profile in [deflect.py](deflect.py) is an uncalibrated timing hypothesis. Override fields with an optional `--profile` JSON file (seconds, distance in game units). Keep one profile for both sampling rates. Never copy these values into a live controller as measured input latency.

**Verified in the review workspace.** 214 tests passed. A0 and A2 each matched on all 1,200 fixture prefixes. The two `3004` candidates were cancelled before either window. Five synthetic v2 directories passed the new check without any file changes. The owner's round 2 Windows recording contained three interrupted plays and no reached `3004` window. The [round 3 handoff](A2_HANDOFF.md) lists the two private logs and the original Windows directory for independent comparison.

The goal (owner, 2026-12-19): every melee hit that would touch Wolf and can be deflected with the sword gets a perfect deflect. A plain guard is a failure, even without HP lost. No holding the guard as a fallback and no mashing: one new press per hit, its release scheduled when it is pressed. The first version handles Tomoe's `3004` only, standing at close range, locked on. All of it is developed and tested on the owner's double-hard save (Kuro's Charm given back, Demon Bell rung); normal difficulty is not tested any more (owner, 2026-12-31). Each session records the charm and the bell (`game_status.py`: checked; otherwise the owner's word or unknown). The design, the mechanics checked against the game files and the owner's logs, the interfaces and the verification plan are in [ARCHITECTURE.md](ARCHITECTURE.md) ("A2 完美弹开").

The owner started A2 on 2026-12-20, after the live A1 run was checked, for offline development, automated tests and live dry runs only: no real key is sent, no input driver installed and the physical keys are not read. The input device, reading the owner's guard key and every step that sends input each need the owner's separate authorisation. Each step passes before the next:

1. **A separate local controller.** Not the companion, not this package's shadow. Dry by default; sending needs the owner's authorisation for that session.
2. **Stopping first.** A manual stop, losing focus or the target, stale observations and the process ending cancel what is pending and release every input.
3. **Input calibration.** The shortest hold the game always reads, the release-to-next-press gap and the delay from a press to Wolf's guard animation, as distributions.
4. **Both hits of the same `3004` playback.** The first combat trial targets two independent perfect deflects by the Agent (owner decision, 2026-12-26). It requires separate authorization after device verification and calibration. Keep every attempt, including late or missed inputs, guards, hits, no contact and player intervention. Report the first success separately from stability across fights.

The owner's files and development logs support a short press. All 76 observed releases began at 0.299 s or later. Pressing again during a raise that touched nothing incurred a penalty in 42 of 43 cases. There was no penalty in 22 re-presses after release or 116 after a melee deflect. The five complete December 9 pairs and one December 20 pair show the player deflecting twice with a protected re-raise. The other December 20 pair began with a guard, followed by a direct raise and a player deflect.

The round 2 review covered ten development logs. Of 21 presses during 46 guard reactions, 20 produced a direct raise and one incurred a penalty. The earliest acceptances were 0.033 s and 0.067 s. Round 3 retains the conservative 0.100 s floor and caps reads by TAE reference 227 for seven guard reactions. Three medium deflect reactions now share the small deflect rules, switching from protection to direct re-raise at 0.300 s. The press-to-guard delay, shortest hold and re-press gap remain uncalibrated.

## A2.1: the no-device executor (simulation only)

**2026-12-26 · [负责人已正式验收 A2.1，仅限模拟输入](A2_1_CLOSURE.md#负责人验收决定)。** The owner accepted the simulated input safeguards and the test assertion fix at `3e849e5`. See the [R6 handoff](A2_1_R6_HANDOFF.md) and [independent Windows review of R6](reviews/A2_1_R6_Claude.md). The Windows harness uses only a simulated key, target and desktop. There is no real input option, game connection or link to A2 live.

**Real input requires separate owner authorization.** Before enabling it, [address three risks](A2_1_CLOSURE.md#真实发键前的风险) involving a blocked shared device service, a failed release followed by repeated query failures, and device checks before the first heartbeat. A run without sealed evidence stays incomplete. A verified alarm alone cannot establish that a key was released.

The simulator orders foreground changes, new samples, cancellations, stops, fences and delivery on one lock. A new heartbeat invalidates an unused approval even if the plan is unchanged. Each approval can be consumed once. The supervisor checks the executor's send journal before accepting progress. Cleanup consults the device even when the intent journal is lost, and attempts release before waiting for storage. Unknown process identity blocks recovery.

The supervisor and guardian retain their respective 6.5 ms and 6 ms leads for release. The executor silence threshold remains two slots while a press is pending or a key may be held. Three slots are for comparison only. The owner accepted the observed false stops under full load for this simulation stage. The local deadline and the 41.67 ms silence bound still apply.

The R6 checker uses `a2.1-sim-v6` evidence. Use the checker at b5450ca for [v5](A2_1_R5_HANDOFF.md), 82d299e for [v4](A2_1_R4_HANDOFF.md) and d69d0d8 for [v3](A2_1_HANDOFF.md). The release-only guardian follows the receiver's press and the supervisor's last validated progress independently. A new interpreter must match its spawning handle before arming. Termination cells require a confirmed process loss and, while held, a cleanup before the planned release. A protocol pass can include a verified alarm and a held simulated key. Report `release_verified`, `alarm_verified` and `alarm_only` separately. The simulator's direct access to the source signal and receiver history is a test assumption.

Claude Code's [native Windows checks](A2_1_CLOSURE.md#claude-code-原生-windows-复核) passed. The elevated-window test passed in 20/20 independent runs. The full suite had 692 passes and 0 skips. See the [archived review brief](reviews/A2_1_Closure_Claude.md). The simulator examples below are for reference.

```powershell
$root = Join-Path $env:LOCALAPPDATA ("SekiroA2_1-" + [guid]::NewGuid().ToString("N"))
python -m research.sekiro_agent.a2_1 sim --out "$root\run" --state "$root\state"
python -m research.sekiro_agent.a2_1 check --out "$root\run"
python -m research.sekiro_agent.a2_1 soak --out "$root\soak" --runs 20
python -m pytest -q research/sekiro_agent/tests
```

`check` says `pass`, `fail` (a violation) or `incomplete` (cut, missing or unfinished evidence, or a fault that missed its window), and exits with 0 only for `pass`. Each press is reported apart as released with its own receipt, alarmed, or stuck. `soak --hold-silent-slots 3` repeats the soak with round one's executor silence limit, for comparison; `A2_1_HOLD_SILENT_SLOTS=3` does the same for the virtual matrix. A soak with no runs or no matching cell is refused.

| File | Role |
| --- | --- |
| [protocol.py](protocol.py) | Time limits, the one-session authorization bound to its target, messages, the hold journal, the release evidence (the target's receipt of one named attempt), the per-machine store under one mutex, and the cleaner that fences, sends any required provisional release before termination and follows it with a final release after confirmed death |
| [executor.py](executor.py) | The only role that may press: one approval per hit, the cleanup responsibility written first, every message that arrived applied before the final checks, the checks handed to the device with the call, the release fixed when the key goes down |
| [supervisor.py](supervisor.py) | Renews the lease on every read and arbitration, checks approvals, accepts an executor message as liveness only after validating it, revokes on the device before telling the executor, takes over before the local deadline, coordinates cleanup and locks out. Holds the executor's kill-on-close job |
| [guardian.py](guardian.py) | Outside the Job. Monitors the local deadline and progress even while the supervisor lives. Releases on takeover or supervisor loss, then retries pending alarms after cleanup |
| [simdevice.py](simdevice.py) | The simulated key, desktop and target window. A single ordered log records source notices, receiver decisions, revocations and edges |
| [winproc.py](winproc.py) | Job object, inherited process handles, termination, process creation time, timer resolution |
| [a2_1.py](a2_1.py) | The process harness, the fault soak, where a fault landed, and the offline check |
| [a2_1_audit.py](a2_1_audit.py) | Cross-check the sender and receiver journals, consume each release receipt once, reconstruct silence intervals and pair stop-file events |

## Where this goes

1. **Observe.** Replay logs (A0, complete), then run in shadow mode (A1, complete: one live run passed on 2026-12-20) with decisions recorded only. Player inputs are not read yet; Wolf's animations are.
2. **Act.** Calibrate input with a separate local controller, then perfect-deflect both hits of a single `3004` playback. A guard counts as a failure. Evaluate melee defense, aiming for 95% on common attacks, with projectiles and rare moves as a separate task. Start conservative single attacks once basic defense and safe stopping hold up, then win the rematch independently. Keep all active controls outside the companion.
3. **First no-damage win (A8, accepted on 2026-12-31).** Beat the Way of Tomoe rematch once on its own, without Wolf losing HP. This follows the first independent win and runs in parallel with the post-fight evaluation (A7). It does not wait for the projectile and rare-move task (A4) or for automatic re-entry, which comes before unattended batches. A first no-damage win and consistent no-damage play are judged separately. [Test plan and modes](ARCHITECTURE.md)
4. **Learn if useful.** Compare a learned tactical policy against a frozen rule policy with the same observations, controller and test protocol. Keep deterministic timing and arbitration in both versions.

## Reuse

The agent reads the [Tomoe definition](../../analysis/sekiro_analysis/gamelog/bosses.py), [animation decoder](../../analysis/sekiro_analysis/gamelog/fights.py) and [attack windows](../../analysis/sekiro_analysis/gamelog/tables/genichiro_attack_windows.csv). Production code has no dependency on this directory. [M8](../failure_attribution/plan_m8.md) runs after the A2 trace closes for a post-session comparison. Keep measurement fights and AI experiments in separate datasets.
