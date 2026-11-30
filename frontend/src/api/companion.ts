import { apiRequest } from "./client";
import type { CompanionToken, CompanionVersion, Fight, FightReport, NewCompanionToken } from "../types";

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

export function getFightReport(fightId: string): Promise<FightReport> {
  return apiRequest<FightReport>(`/fights/${encodeURIComponent(fightId)}`);
}

export function deleteFight(fightId: string): Promise<void> {
  return apiRequest<void>(`/fights/${encodeURIComponent(fightId)}`, { method: "DELETE" });
}
