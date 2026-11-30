import type { FailureTypeCounts, MoveCount } from "../types";

/** The kinds of failure, in the order the report shows them. */
export const FAILURE_KINDS = ["damage", "posture_break", "death"] as const;
export type FailureKind = (typeof FAILURE_KINDS)[number];

/** What the failure chart counts: one kind of failure, or all of them. */
export type FailureMetric = FailureKind | "all";

/** A column of the per-move table. */
export type MoveSortKey = "came" | "hit" | FailureKind;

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
      sign * (a[key] - b[key]) ||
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
