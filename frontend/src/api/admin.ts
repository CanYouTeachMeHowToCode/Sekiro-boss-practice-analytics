import { apiRequest, getBaseUrl } from "./client";
import type { AdminCompanionLog, AdminFight, AdminFightReport, AdminRecording, AdminRecordingReport, AdminUser, AdminUserSummary, BossPractice } from "../types";

/** The read-only admin view: every user's recordings. For anyone but an admin the backend answers 404. */
export function listAdminRecordings(): Promise<AdminRecording[]> {
  return apiRequest<AdminRecording[]>("/admin/recordings");
}

export function getAdminRecordingReport(recordingId: string): Promise<AdminRecordingReport> {
  return apiRequest<AdminRecordingReport>(`/admin/recordings/${encodeURIComponent(recordingId)}`);
}

/** A failure's clip of any user's recording, for a <video> element. */
export function adminClipUrl(recordingId: string, failureId: string): string {
  return `${getBaseUrl()}/admin/recordings/${encodeURIComponent(recordingId)}/failures/${encodeURIComponent(failureId)}/clip`;
}

/** Every user's fights sent by the companion app, read-only. */
export function listAdminFights(): Promise<AdminFight[]> {
  return apiRequest<AdminFight[]>("/admin/fights");
}

export function getAdminFightReport(fightId: string): Promise<AdminFightReport> {
  return apiRequest<AdminFightReport>(`/admin/fights/${encodeURIComponent(fightId)}`);
}

/** A failure's clip of any user's fight, for a <video> element. */
export function adminFightClipUrl(fightId: string, failureId: string): string {
  return `${getBaseUrl()}/admin/fights/${encodeURIComponent(fightId)}/failures/${encodeURIComponent(failureId)}/clip`;
}

/** The logs testers sent from the companion app, newest first. */
export function listCompanionLogs(): Promise<AdminCompanionLog[]> {
  return apiRequest<AdminCompanionLog[]>("/admin/companion-logs");
}

/** One log as plain text, to open in a new tab. */
export function companionLogUrl(logId: string): string {
  return `${getBaseUrl()}/admin/companion-logs/${encodeURIComponent(logId)}`;
}

/** Every user, to pick whose summary to read. */
export function listAdminUsers(): Promise<AdminUser[]> {
  return apiRequest<AdminUser[]>("/admin/users");
}

/** One user's fights and recordings summed up, read-only. */
export function getAdminUserSummary(userId: string): Promise<AdminUserSummary> {
  return apiRequest<AdminUserSummary>(`/admin/users/${encodeURIComponent(userId)}/summary`);
}

/** M7 of one user's fights, per boss, read-only (research/failure_attribution/plan_m7.md). */
export function getAdminUserPractice(userId: string): Promise<BossPractice[]> {
  return apiRequest<BossPractice[]>(`/admin/users/${encodeURIComponent(userId)}/practice`);
}
