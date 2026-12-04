import { act, cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminPage from "./AdminPage";
import * as adminApi from "../api/admin";
import * as bossesApi from "../api/bosses";
import { makeFight } from "../api/testFights";
import { makeRecording } from "../api/testRecordings";
import { testUser, withAuth } from "../auth/testAuth";
import type { AuthState } from "../auth/authContext";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import type { AdminFight, AdminRecording } from "../types";
import { LIST_POLL_MS } from "../utils/recordings";

vi.mock("../api/admin", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/admin")>()),
  listAdminRecordings: vi.fn(),
  listAdminFights: vi.fn(),
  listCompanionLogs: vi.fn(),
  listAdminUsers: vi.fn(),
}));

vi.mock("../api/bosses", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/bosses")>()),
  getBosses: vi.fn(),
}));

const admin = { ...testUser, username: "chief", is_admin: true };

function adminRecording(overrides: Partial<AdminRecording> = {}): AdminRecording {
  return { ...makeRecording(), owner: "tester_a", error: null, fps: 59.94, ...overrides };
}

function adminFight(overrides: Partial<AdminFight> = {}): AdminFight {
  return { ...makeFight(), owner: "tester_a", error: null, size_bytes: 900_000, cut_plays: 4, reversals: 3,
           chain_mismatches: 0, video_offset_s: null, video_matched: null, video_error: null, ...overrides };
}

function renderAdmin(language: Language = "en", auth: Partial<AuthState> = { user: admin }) {
  return render(
    withAuth(
      withLanguage(
        <MemoryRouter>
          <AdminPage />
        </MemoryRouter>,
        language
      ),
      auth
    )
  );
}

describe("AdminPage", () => {
  beforeEach(() => {
    vi.mocked(adminApi.listAdminFights).mockResolvedValue([]);
    vi.mocked(adminApi.listCompanionLogs).mockResolvedValue([]);
    vi.mocked(adminApi.listAdminUsers).mockResolvedValue([]);
    vi.mocked(bossesApi.getBosses).mockResolvedValue([]);
  });

  it("lists the users, each with a link to their summary", async () => {
    vi.mocked(adminApi.listAdminRecordings).mockResolvedValue([]);
    vi.mocked(adminApi.listAdminUsers).mockResolvedValue([
      { id: "3", username: "tester_a", is_admin: false, recordings: 2, fights: 5 },
      { id: "1", username: "chief", is_admin: true, recordings: 0, fights: 0 },
    ]);

    renderAdmin();

    const section = (await screen.findByRole("heading", { name: "Users" })).parentElement!;
    const rows = within(section)
      .getAllByRole("row")
      .slice(1)
      .map((r) => Array.from(r.querySelectorAll("td")).map((c) => c.textContent));
    expect(rows).toEqual([
      ["tester_a", "5", "2", "Summary"],
      ["chief (admin)", "0", "0", "Summary"],
    ]);
    expect(within(section).getAllByRole("link", { name: "Summary" })[0]).toHaveAttribute("href", "/admin/users/3/summary");
  });

  it("lists the logs testers sent from the app, each opening as text", async () => {
    vi.mocked(adminApi.listAdminRecordings).mockResolvedValue([]);
    vi.mocked(adminApi.listCompanionLogs).mockResolvedValue([
      { id: "12", owner: "tester_a", app_version: "0.2.1", size_bytes: 52_000, created_at: "2026-12-01T05:30:00Z" },
    ]);

    renderAdmin();

    const section = (await screen.findByRole("heading", { name: "Companion App Logs" })).parentElement!;
    const link = within(section).getByRole("link", { name: "#12" });
    expect(link).toHaveAttribute("href", "/api/admin/companion-logs/12");
    expect(link).toHaveAttribute("target", "_blank");
    expect(within(section).getByText("tester_a")).toBeInTheDocument();
    expect(within(section).getByText("0.2.1")).toBeInTheDocument();
    expect(within(section).getByText("51 KB")).toBeInTheDocument();
  });

  it("says when no log was sent", async () => {
    vi.mocked(adminApi.listAdminRecordings).mockResolvedValue([]);

    renderAdmin("zh");

    expect(await screen.findByText("还没有人发日志。")).toBeInTheDocument();
  });

  afterEach(() => {
    vi.useRealTimers();
    // unmount first: a pending effect that calls a mocked API must run before the mocks are restored
    cleanup();
    vi.restoreAllMocks();
  });

  it("lists every user's recordings with their owner, status and a link to each report", async () => {
    vi.mocked(adminApi.listAdminRecordings).mockResolvedValue([
      adminRecording({ id: "9", filename: "queued.mp4", status: "queued", owner: "wolf" }),
      adminRecording({ id: "8", filename: "rejected.mp4", status: "rejected", reject_code: "not_sekiro" }),
      adminRecording({ id: "7", filename: "broken.mp4", status: "failed", error: "ffmpeg exited with 1" }),
      adminRecording({ id: "6", filename: "done.mp4" }),
    ]);

    renderAdmin();

    expect(await screen.findByRole("heading", { name: "All Recordings" })).toBeInTheDocument();
    // the heading is there before the lists load, so wait for the table itself
    const rows = within(await screen.findByRole("table")).getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getByRole("link").getAttribute("href"))).toEqual([
      "/admin/recordings/9",
      "/admin/recordings/8",
      "/admin/recordings/7",
      "/admin/recordings/6",
    ]);
    expect(within(rows[0]).getByText("wolf")).toBeInTheDocument();
    expect(within(rows[0]).getByText("Waiting to be analysed")).toBeInTheDocument();
    expect(within(rows[1]).getByText(/not look like a Sekiro recording/)).toBeInTheDocument();
    expect(within(rows[2]).getByText("ffmpeg exited with 1")).toBeInTheDocument();
    expect(within(rows[3]).getByText("2560×1440 · 5:07 · 60 fps")).toBeInTheDocument();
    expect(within(rows[3]).getByText("Report ready")).toBeInTheDocument();
  });

  it("checks for new uploads and progress every few seconds, in Chinese too", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(adminApi.listAdminRecordings)
      .mockResolvedValueOnce([adminRecording({ status: "processing", progress: 0.4 })])
      .mockResolvedValueOnce([adminRecording({ status: "done" })]);

    renderAdmin("zh");

    expect(await screen.findByRole("heading", { name: "所有录像" })).toBeInTheDocument();
    expect(await screen.findByText("分析中：40%")).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(LIST_POLL_MS));
    expect(await screen.findByText("报告已生成")).toBeInTheDocument();
  });

  it("is a page that does not exist for anyone but an admin", async () => {
    for (const auth of [{ user: testUser }, { user: null }]) {
      const { unmount } = renderAdmin("en", auth);
      expect(screen.getByRole("alert")).toHaveTextContent("Page not found.");
      expect(screen.queryByRole("table")).not.toBeInTheDocument();
      unmount();
    }
    expect(adminApi.listAdminRecordings).not.toHaveBeenCalled();
  });

  it("says when the list cannot be loaded", async () => {
    vi.mocked(adminApi.listAdminRecordings).mockRejectedValue(new Error("offline"));

    renderAdmin();

    expect(await screen.findByRole("alert")).toHaveTextContent("Failed to load the recordings.");
  });

  it("lists every user's fights from the companion app with the analysis's checks", async () => {
    vi.mocked(adminApi.listAdminRecordings).mockResolvedValue([]);
    vi.mocked(adminApi.listAdminFights).mockResolvedValue([
      adminFight({ id: "5", status: "queued", owner: "wolf", duration_s: null, won: null, phase_reached: null,
                   chain_mismatches: null, cut_plays: null, reversals: null }),
      adminFight({ id: "4", status: "failed", error: "ValueError: the log holds 2 fights, not one" }),
      adminFight({ id: "3", chain_mismatches: 2 }),
    ]);

    renderAdmin();

    expect(await screen.findByRole("heading", { name: "Fights from the Companion App" })).toBeInTheDocument();
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getByRole("link").getAttribute("href"))).toEqual([
      "/admin/fights/5",
      "/admin/fights/4",
      "/admin/fights/3",
    ]);
    expect(within(rows[0]).getByText("wolf")).toBeInTheDocument();
    expect(within(rows[0]).getByText("Waiting to be analysed")).toBeInTheDocument();
    expect(within(rows[1]).getByText("ValueError: the log holds 2 fights, not one")).toBeInTheDocument();
    expect(within(rows[2]).getByText("2 mismatches · 4 cut · 3 reversals")).toHaveClass("admin-check-warn");
    expect(within(rows[2]).getByText("3:57 · defeated him")).toBeInTheDocument();
  });
});
