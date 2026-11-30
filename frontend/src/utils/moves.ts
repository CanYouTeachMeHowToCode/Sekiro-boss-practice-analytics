import { moveName, moveText } from "../i18n/content";
import type { Language, Translate } from "../i18n/language";
import type { Attempt, Boss, BossMove } from "../types";

export function getMoveName(boss: Boss, moveId: string | null, language: Language = "en"): string | null {
  if (!moveId) return null;
  for (const phase of boss.phases) {
    const move = phase.moves.find((m) => m.id === moveId);
    if (move) return moveName(move, language);
  }
  return moveId;
}

export function getFailureLabel(boss: Boss, attempt: Attempt, t: Translate, language: Language): string {
  if (attempt.result === "victory") return t("result.victory");
  if (attempt.failure_move_id) return getMoveName(boss, attempt.failure_move_id, language) ?? attempt.failure_move_id;
  if (attempt.failure_category === "not_sure") return t("cause.notSure");
  if (attempt.failure_category === "other") return t("cause.other");
  return t("cause.unknown");
}

/** The anchor of a move in the boss's moveset (its first appearance), which a fight report links to. */
export function moveAnchor(moveId: string): string {
  return `move-${moveId}`;
}

/** Where a move is explained: the boss's moves-only page, scrolled to the move (not the boss page, whose
 * hand-recorded attempts are not the companion app's fights). */
export function movesetPath(bossId: string): string {
  return `/bosses/${encodeURIComponent(bossId)}/moves`;
}

export function moveLink(bossId: string, moveId: string): string {
  return `${movesetPath(bossId)}#${moveAnchor(moveId)}`;
}

function findMove(boss: Boss | null, moveId: string): BossMove | null {
  for (const phase of boss?.phases ?? []) {
    const move = phase.moves.find((m) => m.id === moveId);
    if (move) return move;
  }
  return null;
}

/** A move's name in the language, or its id while the boss is not loaded. */
export function moveLabel(boss: Boss | null, moveId: string, language: Language): string {
  return (boss && getMoveName(boss, moveId, language)) ?? moveId;
}

/** How to deal with a move, as the boss's moveset says it (owner-reviewed content); null when the moveset has none. */
export function moveCounter(boss: Boss | null, moveId: string, language: Language): string | null {
  const move = findMove(boss, moveId);
  return move ? moveText(move, "counter", language) : null;
}
