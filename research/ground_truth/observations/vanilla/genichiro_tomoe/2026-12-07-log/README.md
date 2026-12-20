# Genichiro, Way of Tomoe (Sword Saint fight): first logged fight (2026-12-07)

- Ruleset: vanilla. Game version: 1.06. The dev menu was on (the overlay is in the owner's local recording).
- Encounter: the Way of Tomoe Genichiro of the Sword Saint fight, entity 1120830 (c7110, NpcParam 71101000 with 3711500, AI 711000), fought alone in his Reflection of Strength (`m11_02_71_10`: the same entity and NpcParam as the story fight). One fight, won (one health bar; his HP was 0 at the end). Counted apart from Isshin (owner, 2026-12-03).

## Files

| File | Content |
|---|---|
| `fights.csv` | The fight: when it was loaded, his HP at the end, how often Wolf's HP reached 0. |
| `occurrences.csv` | 115 animation plays of c7110. |
| `coverage.csv` | One row per TAE entry of c7110 (listed in `engine/genichiro_castle_ai_reachability.csv`, the same model and TAE as castle Genichiro's phase 3), with the plays. |
| `losses.csv` | The one HP loss of Wolf. |

## Method and checks

The same log as `observations/vanilla/sword_saint_isshin/2026-12-07-log` (see there). Every animation is in the c7110 TAE; the one HP loss falls in a damage window of `engine/genichiro_attack_windows.csv`. The Mortal Blade moves 3085 and 3086 were played (3085, then 3086 2.2 s later); the owner identified them on the video as two area attacks with the Mortal Blade (2026-12-07). 3087 was not played.

## Limits

- One fight.
