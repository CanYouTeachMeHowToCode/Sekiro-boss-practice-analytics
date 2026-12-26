import type { MessageKey, Translate } from "../i18n/language";
import type { FightHit, MoveHitCount } from "../types";

/** The responses in the order the pages list them: the game's verdicts, then what the program infers, then the rest.
 * "other" is the inferred and unverified ones together, as a viewer who is not an administrator gets them. */
export const RESPONSES = [
  "deflect", "guard", "mikiri", "lightning",
  "dodge", "jump", "prosthetic", "combat_art", "attack", "guard_up", "none",
  "unclear", "other",
] as const;

/** A strike's results on the bar of the strikes table, from good to bad (owner, 2026-12-26). */
export const RESULTS = ["caught", "missed", "touched", "struck"] as const;

/** A hit's outcomes in the order the pages list them. */
export const OUTCOMES = ["damage", "posture_break", "death", "both_recoil", "contact", "no_contact"] as const;

/** Each hit's place in its move occurrence, strikes and shots counted apart (Strike 1, Shot 1, Strike 2…). The API
 * lists the hits by when they began, so the count follows the fight. */
export function hitNumbers(hits: FightHit[]): Map<string, number> {
  const counted = new Map<string, number>();
  const numbers = new Map<string, number>();
  for (const h of hits) {
    const key = `${h.occurrence_id}:${h.kind}`;
    const n = (counted.get(key) ?? 0) + 1;
    counted.set(key, n);
    numbers.set(h.id, n);
  }
  return numbers;
}

export function hitLabel(hit: FightHit, n: number, t: Translate): string {
  return t(hit.kind === "bullet" ? "hits.shot" : "hits.strike", { n });
}

function known(list: readonly string[], key: string): boolean {
  return list.includes(key);
}

export function responseLabel(response: string, t: Translate): string {
  return known(RESPONSES, response) ? t(`hits.response.${response}` as MessageKey) : response;
}

export function outcomeLabel(outcome: string, t: Translate): string {
  return known(OUTCOMES, outcome) ? t(`hits.outcome.${outcome}` as MessageKey) : outcome;
}

/** The response with what it rests on, when that is not the game's own verdict: "Step dodge (inferred)". Null when
 * the viewer does not get it (an inferred or unverified response, for an administrator only for now). */
export function responseText(hit: FightHit, t: Translate): string | null {
  if (hit.response === null) return null;
  const label = responseLabel(hit.response, t);
  return hit.source === "verdict" ? label : t("hits.withSource", { response: label, source: t(`hits.source.${hit.source}`) });
}

export function outcomesText(outcomes: string[], t: Translate): string {
  return outcomes.map((o) => outcomeLabel(o, t)).join(t("listSeparator"));
}

/** Counts by key as "Deflect 6, Guard 2", in the order of `order` (keys it lacks last). A no-break space keeps each
 * count with its label when a narrow cell wraps the list. */
export function distributionText(
  counts: Record<string, number>,
  order: readonly string[],
  label: (key: string, t: Translate) => string,
  t: Translate
): string {
  const rank = (key: string) => (order.includes(key) ? order.indexOf(key) : order.length);
  return Object.entries(counts)
    .filter(([, n]) => n > 0)
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([key, n]) => `${label(key, t)}\u00a0${n}`)
    .join(t("listSeparator"));
}

/** Whether some responses were kept from this viewer (they get an "other" count, or hits without a response). */
export function someHidden(hits: FightHit[], byMove: MoveHitCount[]): boolean {
  return hits.some((h) => h.response === null) || byMove.some((m) => (m.responses.other ?? 0) > 0);
}

/** Whether this viewer is shown responses that rest on the program's inference or that it could not settle (an
 * administrator, for now): the page then says what they rest on. */
export function someInferred(hits: FightHit[], byMove: MoveHitCount[]): boolean {
  return (
    hits.some((h) => h.response !== null && h.source !== "verdict") ||
    byMove.some((m) => (m.sources.inferred ?? 0) + (m.sources.unverified ?? 0) > 0)
  );
}
