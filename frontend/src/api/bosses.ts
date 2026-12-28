import { apiRequest, getBaseUrl } from "./client";
import type { Boss, BossSummary } from "../types";

export function getBosses(): Promise<BossSummary[]> {
  return apiRequest<BossSummary[]>("/bosses");
}

export function getBossById(bossId: string): Promise<Boss> {
  return apiRequest<Boss>(`/bosses/${bossId}`);
}

/** A move's clip for a <video> element: for a logged-in user only (the backend answers anyone else with 401). */
export function moveClipUrl(bossId: string, moveId: string): string {
  return `${getBaseUrl()}/bosses/${encodeURIComponent(bossId)}/moves/${encodeURIComponent(moveId)}/clip`;
}
