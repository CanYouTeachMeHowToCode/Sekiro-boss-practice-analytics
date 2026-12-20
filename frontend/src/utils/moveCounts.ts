import type { Translate } from "../i18n/language";
import type { FailureTypeCounts, MoveCount } from "../types";

/** The kinds of failure, in the order the report shows them. */
export const FAILURE_KINDS = ["damage", "posture_break", "death"] as const;
export type FailureKind = (typeof FAILURE_KINDS)[number];

/** What the failure chart counts: one kind of failure, or all of them. */
export type FailureMetric = FailureKind | "all";

/** A column of the per-move table. */
export type MoveSortKey = "came" | "hit" | "rate" | FailureKind;

/** How often a move hit you when it came (hit / came; a hit is a play that caused a failure): the move's failure rate
 * (owner, 2026-11-30). Valid because both counts are observed in the game (CLAUDE.md section 40). Null when it never
 * came. */
export function hitRate(m: Pick<MoveCount, "came" | "hit">): number | null {
  return m.came > 0 ? m.hit / m.came : null;
}

function sortValue(m: MoveCount, key: MoveSortKey): number {
  if (key === "rate") return hitRate(m) ?? -1;
  return m[key];
}

export function failuresOf(counts: Pick<FailureTypeCounts, FailureKind>, metric: FailureMetric): number {
  return metric === "all" ? counts.damage + counts.posture_break + counts.death : counts[metric];
}

/** The moves sorted by one column; ties go to more deaths, then more failures, more hits, more times it came, and
 * last the name, so the order never depends on the server's. */
export function sortMoveCounts(
  rows: MoveCount[],
  key: MoveSortKey,
  ascending: boolean,
  name: (moveId: string) => string
): MoveCount[] {
  const sign = ascending ? 1 : -1;
  return [...rows].sort(
    (a, b) =>
      sign * (sortValue(a, key) - sortValue(b, key)) ||
      b.death - a.death ||
      failuresOf(b, "all") - failuresOf(a, "all") ||
      b.hit - a.hit ||
      b.came - a.came ||
      name(a.move_id).localeCompare(name(b.move_id))
  );
}

/** A share as a whole percentage (44%), rounded; 0 of 0 is 0. */
export function sharePercent(count: number, total: number): number {
  return total > 0 ? Math.round((count / total) * 100) : 0;
}

/** "Came: 4 · Hit you: 3 (75%)": how often a move came and hit you, with its hit rate when it came at all. */
export function cameHitText(m: Pick<MoveCount, "came" | "hit">, t: Translate): string {
  const rate = hitRate(m);
  return rate === null
    ? t("chart.cameHit", { came: m.came, hit: m.hit })
    : t("chart.cameHitRate", { came: m.came, hit: m.hit, rate: Math.round(rate * 100) });
}

/** The hit rate as the table shows it: "75%", or "—" for a move that never came. */
export function formatHitRate(m: Pick<MoveCount, "came" | "hit">): string {
  const rate = hitRate(m);
  return rate === null ? "—" : `${Math.round(rate * 100)}%`;
}
