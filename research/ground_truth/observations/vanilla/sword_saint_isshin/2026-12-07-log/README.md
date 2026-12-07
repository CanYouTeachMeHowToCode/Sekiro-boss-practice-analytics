# Sword Saint Isshin: logged fights with the dev menu on video (2026-12-07)

- Ruleset: vanilla. Game version: 1.06. The dev menu was on; its overlay is in the owner's local recording (below), not in the log.
- Encounter: Isshin, the Sword Saint, entity 1120860 (c5400), without the Way of Tomoe phase before him (Reflection of Strength rematch, `m11_02_54_00`). Two fights: the first won (all three phases, Isshin's HP 0 at the end), the second lost in phase 2. The reader was started a few minutes into the session, after a fight that only the video holds; both logged fights are complete.
- The Way of Tomoe Genichiro fight of the same log is in `observations/vanilla/genichiro_tomoe/2026-12-07-log`.

## Files

| File | Content |
|---|---|
| `fights.csv` | One row per fight: when it was loaded, when phases 2 and 3 started, Isshin's HP at the end, how often Wolf's HP reached 0. |
| `occurrences.csv` | 830 animation plays of Isshin. |
| `coverage.csv` | One row per TAE entry of c5400, with the plays in each phase. |
| `losses.csv` | The 31 HP losses of Wolf and the damage windows they fell in. |

## Method

As on 2026-12-04 (`sekiro_state.py fights`, `log_observation.py sword_saint_isshin`). The log stays local (63,525,062 bytes, SHA-256 `16d7e96b5a3ca672b2953a01a94e4ad1518ebd97ee38db549d4276c069aa9436`). The owner's Steam recording of the session (dev menu on, 1031 s, local only) was lined up with the log by Wolf's HP drops (`analysis/sekiro_analysis/gamelog/align.py`): both fights agree within 0.006 s, so the overlay can be read at any logged moment.

## Checks

- Every animation in the log is in the TAE.
- 30 of the 31 HP losses fall in a damage window of `engine/sword_saint_isshin_attack_windows.csv`. The other (fight 1, phase 3, 273.367 s) comes 1.78 s into 3090, after the projectiles it launched at 1.5 s: a projectile hits after it has left.
- The owner read 3075 and 3101 on the video (2026-12-07); see `engine/sword_saint_isshin_ai.md`, section 1.

## Limits

- Two fights; 3056 was not played.
