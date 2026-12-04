import { useEffect, useState } from "react";
import { getBosses } from "../api/bosses";
import type { BossSummary } from "../types";

/** The bosses by id, to name the boss of each fight in a list. Empty until they load, and if loading fails: the list
 * then names no boss. */
export function useBosses(enabled = true): Record<string, BossSummary> {
  const [bosses, setBosses] = useState<Record<string, BossSummary>>({});
  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    getBosses()
      .then((list) => {
        if (!cancelled) setBosses(Object.fromEntries(list.map((b) => [b.id, b])));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [enabled]);
  return bosses;
}
