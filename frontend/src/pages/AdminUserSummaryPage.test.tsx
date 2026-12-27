import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminUserSummaryPage from "./AdminUserSummaryPage";
import * as adminApi from "../api/admin";
import * as bossesApi from "../api/bosses";
import { ApiError } from "../api/client";
import { genichiroWithCounter } from "../api/testRecordings";
import { testUser, withAuth } from "../auth/testAuth";
import type { AuthState } from "../auth/authContext";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import type { AdminUserSummary } from "../types";

vi.mock("../api/admin", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/admin")>()),
  getAdminUserSummary: vi.fn(),
  getAdminUserPractice: vi.fn(),
}));

vi.mock("../api/bosses", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/bosses")>()),
  getBossById: vi.fn(),
}));

const admin = { ...testUser, username: "chief", is_admin: true };

function makeSummary(overrides: Partial<AdminUserSummary> = {}): AdminUserSummary {
  return {
    user_id: "3",
    username: "tester_a",
    fights: [
      {
        boss_id: "genichiro-ashina",
        fights: 2,
        won: 0,
        first_at: "2026-12-01T04:11:44Z",
        last_at: "2026-12-01T04:30:00Z",
        by_move: [{ move_id: "hawk-shot", came: 4, hit: 3, damage: 0, posture_break: 0, death: 3 }],
        uncertain_occurrences: 0,
        uncertain_failures: { damage: 0, posture_break: 0, death: 0 },
        hits_fights: 0,
        by_move_hits: [],
      },
    ],
    recordings: [
      {
        boss_id: "genichiro-ashina",
        recordings: 2,
        first_at: "2026-11-20T10:00:00Z",
        last_at: "2026-11-21T10:00:00Z",
        by_move: [{ move_id: "floating-passage", damage: 4, posture_break: 1, death: 2, total: 7 }],
        uncertain: 3,
      },
    ],
    ...overrides,
  };
}

function renderSummary(language: Language = "en", auth: Partial<AuthState> = { user: admin }) {
  return render(
    withAuth(
      withLanguage(
        <MemoryRouter initialEntries={["/admin/users/3/summary"]}>
          <Routes>
            <Route path="/admin/users/:userId/summary" element={<AdminUserSummaryPage />} />
          </Routes>
        </MemoryRouter>,
        language
      ),
      auth
    )
  );
}

describe("AdminUserSummaryPage", () => {
  beforeEach(() => {
    vi.mocked(bossesApi.getBossById).mockResolvedValue(genichiroWithCounter);
    vi.mocked(adminApi.getAdminUserPractice).mockResolvedValue([]);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows the user's fights as they see them and their recordings apart, failure counts only", async () => {
    vi.mocked(adminApi.getAdminUserSummary).mockResolvedValue(makeSummary());

    renderSummary();

    expect(await screen.findByRole("heading", { level: 1, name: "tester_a: Summary" })).toBeInTheDocument();
    expect(adminApi.getAdminUserSummary).toHaveBeenCalledWith("3");

    const fights = screen.getByRole("heading", { name: "Fights from the Companion App" }).parentElement!;
    expect(within(fights).getByRole("heading", { name: "What Kills You Most" })).toBeInTheDocument();
    expect(await within(fights).findByText("Counter: Interrupt it as it starts.")).toBeInTheDocument();

    const recordings = screen.getByRole("heading", { name: "Uploaded Recordings" }).parentElement!;
    expect(within(recordings).getByText(/Failure counts only/)).toBeInTheDocument();
    expect(within(recordings).getByText(/Recordings analysed: 2/)).toBeInTheDocument();
    const rows = within(recordings)
      .getAllByRole("row")
      .map((r) => Array.from(r.querySelectorAll("th, td")).map((c) => c.textContent));
    expect(rows).toEqual([
      ["Move", "Hits", "Posture Breaks", "Deaths", "Total"],
      ["Floating Passage", "4", "1", "2", "7"],
    ]);
    expect(within(recordings).getByText("Failures whose move is unsure, not counted in this table: 3")).toBeInTheDocument();
    // no hit rate for recordings: their table has no "came" or rate column
    expect(within(recordings).queryByText("Hit rate")).not.toBeInTheDocument();
  });

  it("puts the practice suggestions of the user's fights first", async () => {
    vi.mocked(adminApi.getAdminUserSummary).mockResolvedValue(makeSummary());

    renderSummary("zh");

    const section = (await screen.findByRole("heading", { name: "练习建议（仅管理员）" })).parentElement!;
    expect(adminApi.getAdminUserPractice).toHaveBeenCalledWith("3");
    // the user's two fights both predate the per-strike analysis
    expect(await within(section).findByText("还没有逐击分析的战斗，暂时没有建议。")).toBeInTheDocument();
    const fights = screen.getByRole("heading", { name: "辅助程序的战斗" });
    expect(section.compareDocumentPosition(fights) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("says when the user has neither fights nor recordings", async () => {
    vi.mocked(adminApi.getAdminUserSummary).mockResolvedValue(makeSummary({ fights: [], recordings: [] }));

    renderSummary("zh");

    expect(await screen.findByText("没有分析完的战斗。")).toBeInTheDocument();
    expect(screen.getByText("没有分析完的录像。")).toBeInTheDocument();
    expect(screen.queryByText("练习建议（仅管理员）")).toBeNull();
  });

  it("is not there for anyone but an admin", () => {
    renderSummary("en", { user: testUser });

    expect(screen.getByRole("alert")).toHaveTextContent("Page not found.");
    expect(adminApi.getAdminUserSummary).not.toHaveBeenCalled();
    expect(adminApi.getAdminUserPractice).not.toHaveBeenCalled();
  });

  it("says when the user does not exist", async () => {
    vi.mocked(adminApi.getAdminUserSummary).mockRejectedValue(new ApiError(404, "Not Found"));

    renderSummary();

    expect(await screen.findByRole("alert")).toHaveTextContent("Page not found.");
  });
});
