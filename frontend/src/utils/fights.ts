import { bossName } from "../i18n/content";
import type { Language, MessageKey, Translate } from "../i18n/language";
import { messages } from "../i18n/messages";
import type { BossSummary, Fight, FightStatus } from "../types";
import { formatUploadTime } from "./recordings";

/** Statuses the worker has not finished with: pages showing them check again. A log takes seconds. */
const PENDING: FightStatus[] = ["queued", "processing"];

export function isFightPending(status: FightStatus): boolean {
  return PENDING.includes(status);
}

export function fightStatusLabel(fight: Fight, t: Translate): string {
  return t(`fightStatus.${fight.status}` as MessageKey);
}

/** When the fight was, by the player's clock (the upload time when the app did not say), and against whom once the
 * boss is known (the app records more than one boss since 0.3.0). */
export function fightName(
  fight: Fight,
  language: Language,
  t: Translate,
  boss?: Pick<BossSummary, "name" | "name_zh"> | null
): string {
  const time = formatUploadTime(fight.started_at ?? fight.created_at, language);
  return boss ? t("recordings.bossFightName", { boss: bossName(boss, language), time }) : t("recordings.fightName", { time });
}

/** "defeated him" / "reached phase 2", once analysed. */
export function fightOutcome(fight: Fight, t: Translate): string | null {
  if (fight.won) return t("recordings.fightWon");
  if (fight.phase_reached !== null) return t("recordings.fightReached", { phase: fight.phase_reached });
  return null;
}

export function fightRejectReason(code: string | null, t: Translate): string {
  const key = `fightReject.${code}`;
  return t(key in messages.en ? (key as MessageKey) : "fightReject.unknown");
}

/** The analysis's own checks of a fight, once analysed, for the admin view: "0 mismatches · 4 cut · 3 reversals". */
export function fightChecks(
  f: { chain_mismatches: number | null; cut_plays: number | null; reversals: number | null },
  t: Translate
): string {
  if (f.chain_mismatches === null) return "";
  return t("admin.checks", { mismatches: f.chain_mismatches, cut: f.cut_plays ?? 0, reversals: f.reversals ?? 0 });
}
