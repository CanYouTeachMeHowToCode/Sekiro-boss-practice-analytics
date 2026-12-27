import { UNAUTHORIZED_EVENT, apiRequest, getBaseUrl } from "./client";
import { UploadError } from "./recordings";
import type { BossPractice, CompanionToken, CompanionVersion, Fight, FightReport, FightSummary, NewCompanionToken } from "../types";

/** The oldest app version the site accepts, and where to download the app. */
export function getCompanionVersion(): Promise<CompanionVersion> {
  return apiRequest<CompanionVersion>("/companion/version");
}

/** A new connection token: the response is the only time the token itself is sent. */
export function createCompanionToken(): Promise<NewCompanionToken> {
  return apiRequest<NewCompanionToken>("/companion/tokens", { method: "POST" });
}

export function listCompanionTokens(): Promise<CompanionToken[]> {
  return apiRequest<CompanionToken[]>("/companion/tokens");
}

export function revokeCompanionToken(tokenId: string): Promise<void> {
  return apiRequest<void>(`/companion/tokens/${encodeURIComponent(tokenId)}`, { method: "DELETE" });
}

/** What the user pastes into the app: this site's address and the token, so the app needs no address built in. */
export function connectionCode(token: string, origin: string = window.location.origin): string {
  return `${origin}#${token}`;
}

export function listFights(): Promise<Fight[]> {
  return apiRequest<Fight[]>("/fights");
}

/** All of the user's analysed fights added up, one entry per boss. */
export function getFightSummary(): Promise<FightSummary[]> {
  return apiRequest<FightSummary[]>("/fights/summary");
}

/** M7 of the user's own fights, per boss (research/failure_attribution/plan_m7.md): an administrator's only for now; anyone
 * else gets a 404. */
export function getPractice(): Promise<BossPractice[]> {
  return apiRequest<BossPractice[]>("/fights/practice");
}

export function getFightReport(fightId: string): Promise<FightReport> {
  return apiRequest<FightReport>(`/fights/${encodeURIComponent(fightId)}`);
}

export function deleteFight(fightId: string): Promise<void> {
  return apiRequest<void>(`/fights/${encodeURIComponent(fightId)}`, { method: "DELETE" });
}

/** A failure's clip from the recording attached to the fight, for a <video> element. */
export function fightClipUrl(fightId: string, failureId: string): string {
  return `${getBaseUrl()}/fights/${encodeURIComponent(fightId)}/failures/${encodeURIComponent(failureId)}/clip`;
}

/** Sends the recording of a fight for its clips, reporting the fraction sent (as uploadRecording does); resolves with
 * the fight, its recording now waiting to be matched. Rejects with an UploadError (an upload's codes, plus busy and
 * not_analysed). */
export function uploadFightRecording(
  fightId: string,
  file: File,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal
): Promise<Fight> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new UploadError("aborted"));
      return;
    }
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${getBaseUrl()}/fights/${encodeURIComponent(fightId)}/recording?filename=${encodeURIComponent(file.name)}`);
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) onProgress(event.loaded / event.total);
    };
    xhr.onload = () => {
      if (xhr.status === 202) {
        resolve(JSON.parse(xhr.responseText) as Fight);
        return;
      }
      if (xhr.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
      let code = xhr.status === 413 ? "too_large" : "unknown";
      try {
        const body = JSON.parse(xhr.responseText);
        if (typeof body?.detail?.code === "string") code = body.detail.code;
      } catch {
        // not JSON
      }
      reject(new UploadError(code, xhr.status));
    };
    xhr.onerror = () => reject(new UploadError("network"));
    xhr.onabort = () => reject(new UploadError("aborted"));
    signal?.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(file);
  });
}
