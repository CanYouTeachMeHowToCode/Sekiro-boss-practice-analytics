# Sword Saint Isshin: first logged fight (2026-12-04)

- Ruleset: vanilla. Game version: 1.06 (the reader's offsets are for 1.06). The dev menu was not used.
- Encounter: Isshin, the Sword Saint, entity 1120860 (c5400). He appeared without the Way of Tomoe phase before him, as in the Reflection of Strength rematch (`m11_02_54_00`). One fight, lost in phase 2. Phases are Isshin's own 1–3 (owner, 2026-12-03).
- **There is no video.**

## Files

| File | Content |
|---|---|
| `fights.csv` | One row per fight: when it was loaded, when phases 2 and 3 started, Isshin's HP at the end, how often Wolf's HP reached 0. |
| `occurrences.csv` | 312 animation plays of Isshin: fight, phase, seconds into the log, and how far the animation got. a100 plays are named `a100_…` (in memory 100,000,000 + n). |
| `coverage.csv` | One row per TAE entry of c5400, with the plays in each phase. `scripts/ai/reachability.py` reads it. |
| `losses.csv` | The 13 HP losses of Wolf and the damage windows they fell in. |

## Method

`research/game_state/sekiro_state.py fights` read the game's memory 60 times a second, read-only. `scripts/log/log_observation.py sword_saint_isshin` made the files. The log itself stays local (20,979,060 bytes, SHA-256 `33b2a1c53b2aca9e7974420135a652f61f408ec648927ad40dd81d1febbe7240`).

## Checks

- Every animation in the log is in the TAE.
- All 13 HP losses fall in a damage window of `engine/sword_saint_isshin_attack_windows.csv`.
- What the logs say about the mechanics is in `engine/sword_saint_isshin_ai.md`, section 1.

## Limits

- One fight, up to phase 2; an animation that is missing can still be played.
- The phases are read from Isshin's HP: it refills a few seconds after each deathblow.
