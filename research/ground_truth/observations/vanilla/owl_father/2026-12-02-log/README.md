# Owl (Father): first logged fights (2026-12-02)

- Ruleset: vanilla. The game's `dinput8.dll` was the dev menu's (same SHA-256 as the owner's copy); the Resurrection mod's loader was renamed and not loaded.
- Game version: 1.06. The reader's offsets are for 1.06; the owner's `sekiro.exe` was not hashed again for this log.
- Encounter: Owl (Father), Hirata Estate, entity 1000900, with his bird 1000901. Played through the Reflection of Strength rematch (confirmed by the project owner). Three fights, all lost in phase 2.
- **There is no video.** The dev menu was on, but no recording was made, so nothing here was checked against the overlay. The owner looks at the animations in DS Anim Studio instead.

## Files

| File | Content |
|---|---|
| `fights.csv` | One row per fight: when it was loaded, when phase 2 started, Owl's HP at the end, how often Wolf's HP reached 0. |
| `occurrences.csv` | 1724 animation plays of Owl (c5060) and the bird (c5070): fight, phase, seconds into the log, and how far the animation got. |
| `coverage.csv` | One row per TAE entry of both characters, with the plays in each phase. `reachability.py` reads it. |
| `losses.csv` | The 28 HP losses of Wolf and the damage windows they fell in. |

## Method

`research/game_state/sekiro_state.py fights` read the game's memory 60 times a second, read-only. `scripts/log/log_observation.py` made the files. The log itself stays local (114,522,659 bytes, SHA-256 `4a6397853f71265a03d529b50076515039bc485244b08cf168d7f605102acd81`).

## Checks

- Every animation in the log is in the TAE files.
- 26 of the 28 HP losses fall in a damage window of `engine/owl_father_attack_windows.csv`. The windows come from the game files, so wrong IDs or times would not line up like this. The other two follow a projectile that had left earlier.
- What the log says about the mechanics is in `engine/owl_father_ai.md`, section 1. The project owner has not confirmed it yet.

## Limits

- The counts are from three fights; an animation that is missing can still be played.
- The phase 1 and phase 2 split is read from Owl's HP: it refills a few seconds after the first deathblow.
