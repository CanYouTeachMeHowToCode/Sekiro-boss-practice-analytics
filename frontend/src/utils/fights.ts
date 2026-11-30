import type { Language, MessageKey, Translate } from "../i18n/language";
import { messages } from "../i18n/messages";
import type { Fight, FightStatus } from "../types";
import { formatUploadTime } from "./recordings";

/** Statuses the worker has not finished with: pages showing them check again. A log takes seconds. */
const PENDING: FightStatus[] = ["queued", "processing"];

export function isFightPending(status: FightStatus): boolean {
  return PENDING.includes(status);
}

export function fightStatusLabel(fight: Fight, t: Translate): string {
  return t(`fightStatus.${fight.status}` as MessageKey);
}

/** When the fight was, by the player's clock (the upload time when the app did not say). */
export function fightName(fight: Fight, language: Language, t: Translate): string {
  return t("recordings.fightName", { time: formatUploadTime(fight.started_at ?? fight.created_at, language) });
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
