# Working on Sekiro Agent

Read the repository instructions and [ARCHITECTURE.md](ARCHITECTURE.md). Report findings to the owner in Chinese. Keep identifiers and test names in English.

## Scope

- This directory is an independent research track under `research/sekiro_agent/`. The main product order remains M8, then M7. Start from the task's branch and verify the worktree before editing.
- A0 offline replay for `bosses.TOMOE` is complete, and so is **A1 shadow mode** (owner, 2026-12-19; its live run passed on 2026-12-20): the A0 tracker on the running game, one attack (`3004` by default), what the agent would do recorded and never done. Keep agent changes here. Reuse existing tracked fixtures and tables in place. Production modules must never import the agent.
- Near-term effort (owner, 2026-12-19): about 80% Agent, 20% M8; the product order stays M8, then M7. The first review comes after A2 deflects both hits of one `3004`.
- A2 (perfect deflects) started on 2026-12-20 (owner) for offline development, automated tests and live dry runs only: no input driver, no reading of the physical keys. Key sending lives only in `own_window/` and `game_key/`, never in the agent's own modules, and every run of it is started by the owner in person (first real keys: 2026-12-30); the input device, reading the owner's guard key and each step that sends input need the owner's separate authorisation. It is dry by default and sends input only with that session's authorisation. Its goal is a perfect deflect for every deflectable melee hit, on normal and hard difficulty: a guard is a failure, never hold the guard as a fallback or mash, one new press per hit with its release scheduled when it is pressed. Never hard-code the worked examples' milliseconds. Develop and test A2 to A8 on the double-hard save (charm given back, bell rung); re-check normal mode with a frozen version and report the two apart. Record the charm and the bell for every session (`research/game_state/game_status.py`, read-only: checked; otherwise the owner's word or unknown).
- A3 (melee defence) started on 2026-12-30 (owner accepted A2 that day). It covers the Way of Tomoe's ordinary physical melee attacks: decisions in `defend.py`, keys only in `game_key/tomoe_defend.py`. The owner accepted the ordinary combos the same day, then his plain arrows (A4, [A4_PROGRESS.md](A4_PROGRESS.md)), then opened his thrusts (Mikiri) and sweeps (jump) and two more keys for them: L for the step and J for the jump, beside K for the guard. The same two modules handle all of these. The grab and the Mortal Blade stay with the player until the owner opens them. `wolf_guard.csv` is written by `guard_table.py`; never edit it by hand. See [A3_PROGRESS.md](A3_PROGRESS.md).
- A2 round 3 uses `python -m research.sekiro_agent.a2`. Run `check` to verify v2 or v3 recordings with the original rules. Use `replay` in a fresh output directory to compare current decisions. See [A2_HANDOFF.md](A2_HANDOFF.md) for the evidence and [CLAUDE_REVIEW_PROMPT.md](CLAUDE_REVIEW_PROMPT.md) for the independent review. Simulation parameters are hypotheses. Keep the no-device scan and A0/A1 regression suite intact.
- A1 reads at 60 Hz by default or 120 Hz (`--sample-hz`); `sampling.py` compares them on one recording and across native sessions. Never tune the lead or a threshold separately per rate.
- A check that cannot be read blocks, the observation's age included. A replay checks the inputs a live run recorded (`age_ms`, `slot`), never the replaying machine's clock or the live answer. `shadow check` verifies a live run before its result is reported.
- A1 may read the running game only through `research/game_state/sekiro_state.py` (ReadProcessMemory) and ask Windows which window is in the foreground. It has no controller, OS input, key sending, gameplay automation, training, server, network or background service. Every record says `sent: false`, and a test scans the agent and its reader for input and memory-writing calls. Use the Python standard library plus pytest for tests. A3 and later are design context only until the owner starts them.
- Keep A0's offline replay and its tests unchanged in behaviour; A1 builds on `ThreatTracker` and `replay` without changing them.
- Keep the released companion read-only. Keep game files, private logs, recordings, credentials and generated traces out of Git. Never use the reserved M8 blind set for agent development. It lies beside the ordinary logs (`~/.sekiro-research/work/m8/formal*` and `round2*`), and so do testers' logs, so a study names the files it reads and never searches the whole folder.

## Behavioral invariants

1. At frame k, consume only the observations through k and static metadata. A completed fight, later chain members, eventual contact, end time and M8 labels are unavailable to the decision path.
2. Resolve the encounter by entity and use the selected boss's windows. The model name `c7110` is shared. Track each playback instance, including immediate restarts of one animation.
3. Key a melee threat by fight, entity, playback, animation and hit number. Repeated rows or stale animation entries must not emit duplicate warnings. Use animation progress for triggers and monotonic sample time for ordering.
4. Keep candidates, issued warnings, reached windows and contact distinct. Preserve issued warnings on cancellation. Report unresolved ends and missing data explicitly.
5. When live control is developed, only the arbiter can authorize an action. Tactical policies output intent. Controllers own timing and legality. A stop, invalid observation or expired intent cannot be overridden by a model.
6. M8 describes what happened. It cannot label an unexecuted action as successful. Offline optimization produces a candidate for a separate evaluation.

## Verify before reporting

- Run the replay and focused tests in [README.md](README.md) from the repository root. Test determinism, prefix invariance, interrupted play, transitions, duplicate samples, restart, pause, late arrival and truncated input.
- Keep expected fixture counts in tests only. Investigate disagreements using the first divergent frame and raw evidence. Never tune the lead or filter cases to make a total pass.
- Record the commands actually run, commit, fixture identity, result counts, unresolved cases and limitations. Update the README status only after verification.
- Inspect tracked and untracked changes. Keep the branch focused. Follow the owner's explicit instructions for commits and publication.
