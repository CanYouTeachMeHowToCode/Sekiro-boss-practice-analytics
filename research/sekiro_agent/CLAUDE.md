# Working on Sekiro Agent

Read the repository instructions and [ARCHITECTURE.md](ARCHITECTURE.md). Report findings to the owner in Chinese. Keep identifiers and test names in English.

## Scope

- This directory is an independent research track under `research/sekiro_agent/`. The main product order remains M8, then M7. Start from the task's branch and verify the worktree before editing.
- The initial milestone is **A0 offline replay** for `bosses.TOMOE`. Keep A0 changes here. Reuse existing tracked fixtures and tables in place. Production modules must never import the agent.
- A0 has no live reader, controller, OS input, gameplay automation, training, server, network, or background service. Use the Python standard library plus pytest for tests. Later milestones are design context only.
- Keep the released companion read-only. Keep game files, private logs, recordings, credentials and generated traces out of Git. Never use the reserved M8 blind set for agent development.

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
