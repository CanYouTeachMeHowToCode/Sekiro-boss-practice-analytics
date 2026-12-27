import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import FightSummaryPage from "./FightSummaryPage";
import * as bossesApi from "../api/bosses";
import * as companionApi from "../api/companion";
import { genichiroWithCounter } from "../api/testRecordings";
import { testUser, withAuth } from "../auth/testAuth";
import type { AuthState } from "../auth/authContext";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import type { FightSummary } from "../types";

vi.mock("../api/companion", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/companion")>()),
  getFightSummary: vi.fn(),
  getPractice: vi.fn(),
}));

vi.mock("../api/bosses", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/bosses")>()),
  getBossById: vi.fn(),
}));

/** Three fights: Hawk Shot killed 3 times, Floating Passage once, and once the move is not certain (5 deaths). */
function makeSummary(overrides: Partial<FightSummary> = {}): FightSummary {
  return {
    boss_id: "genichiro-ashina",
    fights: 3,
    won: 1,
    first_at: "2026-11-29T02:00:00Z",
    last_at: "2026-11-30T03:00:00Z",
    by_move: [
      { move_id: "floating-passage", came: 9, hit: 4, damage: 3, posture_break: 0, death: 1 },
      { move_id: "hawk-shot", came: 4, hit: 3, damage: 0, posture_break: 0, death: 3 },
      { move_id: "counter-slash", came: 6, hit: 1, damage: 0, posture_break: 1, death: 0 },
    ],
    uncertain_occurrences: 2,
    uncertain_failures: { damage: 1, posture_break: 0, death: 1 },
    hits_fights: 0,
    by_move_hits: [],
    ...overrides,
  };
}

function renderSummary(language: Language = "en", auth: Partial<AuthState> = {}) {
  return render(
    withAuth(
      withLanguage(
        <MemoryRouter initialEntries={["/fights/summary"]}>
          <Routes>
            <Route path="/fights/summary" element={<FightSummaryPage />} />
          </Routes>
        </MemoryRouter>,
        language
      ),
      auth
    )
  );
}

describe("FightSummaryPage", () => {
  beforeEach(() => {
    vi.mocked(bossesApi.getBossById).mockResolvedValue(genichiroWithCounter);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("adds up the fights and names what kills you most, with how to deal with it", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([makeSummary()]);

    renderSummary();

    expect(await screen.findByRole("heading", { name: "Genichiro Ashina" })).toBeInTheDocument();
    const stats = Array.from(document.querySelectorAll(".stat-grid > div")).map((d) => d.textContent);
    expect(stats).toEqual(["Fights3", "Won1", "Deaths5", "Posture Breaks1", "Hits4"]);

    const deadliest = screen.getByRole("heading", { name: "What Kills You Most" }).parentElement!;
    const items = within(deadliest).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0]).getByRole("link", { name: "Hawk Shot" })).toHaveAttribute(
      "href",
      "/bosses/genichiro-ashina/moves#move-hawk-shot"
    );
    expect(within(items[0]).getByText("Deaths: 3 (60% of all)")).toBeInTheDocument();
    expect(within(items[0]).getByText("Came: 4 · Hit you: 3 (75%)")).toBeInTheDocument();
    expect(within(items[0]).getByText("Counter: Interrupt it as it starts.")).toBeInTheDocument();
    expect(within(items[1]).getByText("Deaths: 1 (20% of all)")).toBeInTheDocument();
    expect(within(items[1]).getByText("Came: 9 · Hit you: 4 (44%)")).toBeInTheDocument();
    expect(within(items[1]).queryByText(/^Counter:/)).not.toBeInTheDocument();

    const chart = screen.getByRole("figure");
    expect(
      within(chart)
        .getAllByRole("listitem")
        .map((li) => `${li.querySelector(".bar-name")!.textContent} ${li.querySelector(".bar-value")!.textContent}`)
    ).toEqual(["Floating Passage 4 · 40%", "Hawk Shot 3 · 30%", "Counter Slash 1 · 10%", "Move Unsure 2 · 20%"]);

    const rows = within(screen.getByRole("table"))
      .getAllByRole("row")
      .slice(1)
      .map((r) => r.querySelector("td")!.textContent);
    expect(rows).toEqual(["Hawk Shot", "Floating Passage", "Counter Slash"]);
    expect(screen.getByText("Times a move came whose move is not certain, not counted above: 2")).toBeInTheDocument();
  });

  it("counts the strikes of the fights that had the per-strike analysis and says how many those were", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([
      makeSummary({
        hits_fights: 2,
        by_move_hits: [
          { move_id: "floating-passage", hits: 5, responses: { deflect: 3, other: 2 }, outcomes: { contact: 3, damage: 2 },
            sources: { verdict: 3, other: 2 }, failures: 2, caught: 3, touched: 0, missed: 0, struck: 2, rows: [] },
          { move_id: null, hits: 1, responses: { guard: 1 }, outcomes: { damage: 1 }, sources: { verdict: 1 }, failures: 1,
            caught: 0, touched: 0, missed: 0, struck: 1, rows: [] },
        ],
      }),
    ]);

    renderSummary();

    expect(
      await screen.findByText("Counted from 2 of 3 fights; the others were analysed before strikes were counted.")
    ).toBeInTheDocument();
    await screen.findAllByText("Floating Passage");
    const strikes = screen.getByRole("heading", { name: "Every Strike" }).parentElement!;
    const rows = within(strikes)
      .getAllByRole("row")
      .map((r) => Array.from(r.querySelectorAll("th, td")).map((c) => c.textContent));
    expect(rows).toEqual([
      ["Move", "How each strike went", "Caught", "Missed you", "Met, no HP lost", "Hit you", "Failures caused"],
      ["Floating Passage", "", "3", "0", "0", "2", "2"],
      ["Move not certain", "", "0", "0", "0", "1", "1"],
    ]);
    // the bar shows no responses, so there is nothing a tester is told is hidden
    expect(screen.queryByText(/shown to administrators only/)).toBeNull();
    expect(screen.queryByText(/the program's inference/)).toBeNull();
  });

  it("needs no coverage line when every fight was counted, and tells an administrator which responses are inferred", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([
      makeSummary({
        hits_fights: 3,
        by_move_hits: [
          { move_id: "floating-passage", hits: 5, responses: { deflect: 3, dodge: 2 }, outcomes: { contact: 3, no_contact: 2 },
            sources: { verdict: 3, inferred: 2 }, failures: 0, caught: 3, touched: 0, missed: 2, struck: 0,
            rows: [{ response: "deflect", source: "verdict", caught: 3, touched: 0, missed: 0, struck: 0 },
                   { response: "dodge", source: "inferred", caught: 0, touched: 0, missed: 2, struck: 0 }] },
        ],
      }),
    ]);

    renderSummary();

    const strikes = (await screen.findByRole("heading", { name: "Every Strike" })).parentElement!;
    await userEvent.setup().click(within(strikes).getByRole("button", { name: "Details" }));
    const detail = within(strikes).getByRole("table", { name: "Each response with the results of its strikes (administrators only)" });
    expect(
      within(detail).getAllByRole("row").map((r) => Array.from(r.querySelectorAll("th, td")).map((c) => c.textContent))
    ).toEqual([
      ["Your response", "Caught", "Missed you", "Met, no HP lost", "Hit you"],
      ["Deflect", "3", "", "", ""],
      ["Step dodge (inferred)", "", "2", "", ""],
    ]);
    expect(
      screen.getByText(
        "Responses other than deflect, guard, Mikiri Counter and Lightning Reversal are the program's inference from what you began last."
      )
    ).toBeInTheDocument();
    expect(screen.queryByText(/Counted from/)).toBeNull();
    expect(screen.queryByText("Responses the program infers are not shown yet; they are counted as Other.")).toBeNull();
  });

  it("says when none of the fights has a per-strike analysis yet", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([makeSummary()]);

    renderSummary();

    expect(await screen.findByText("None of these fights has a per-strike analysis yet.")).toBeInTheDocument();
    expect(screen.getAllByRole("table")).toHaveLength(1);
  });

  it("shows the summary in Chinese", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([makeSummary()]);

    renderSummary("zh");

    expect(await screen.findByRole("heading", { name: "苇名弦一郎" })).toBeInTheDocument();
    const deadliest = screen.getByRole("heading", { name: "最常杀死你的招式" }).parentElement!;
    expect(within(deadliest).getByText("死亡 3 次，占全部死亡的 60%")).toBeInTheDocument();
    expect(within(deadliest).getByText("来了 4 次，打中你 3 次（75%）")).toBeInTheDocument();
    expect(within(deadliest).getByText("应对：在起手时打断。")).toBeInTheDocument();
    expect(screen.getByText("全部失败共 10 次，从多到少排列；全部数字见每一招的表。")).toBeInTheDocument();
  });

  it("says when you did not die", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([
      makeSummary({
        by_move: [{ move_id: "counter-slash", came: 6, hit: 1, damage: 1, posture_break: 0, death: 0 }],
        uncertain_failures: { damage: 0, posture_break: 0, death: 0 },
      }),
    ]);

    renderSummary();

    expect(await screen.findByText("You did not die in these fights.")).toBeInTheDocument();
  });

  it("says when there is nothing to add up yet", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([]);

    renderSummary();

    expect(await screen.findByText(/No analysed fights yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "About the companion app" })).toHaveAttribute("href", "/companion");
  });

  it("puts the practice suggestions first for an administrator, from their own fights", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([makeSummary({ hits_fights: 3 })]);
    vi.mocked(companionApi.getPractice).mockResolvedValue([
      {
        boss_id: "genichiro-ashina", rule: "m7-e-v2", fights: 3, failures_without_strike: 0, moves: [],
        recommendations: [
          { move_id: "hawk-shot", occurrences: 4, failed: 3, unhandled: 0, perfect: 2, guarded: 0, avoided: 0,
            out_of_reach: 0, success: 2, denominator: 5, rate: 0.4, focus: null, focus_response: null },
        ],
      },
    ]);

    renderSummary("en", { user: { ...testUser, is_admin: true } });

    const section = (await screen.findByRole("heading", { name: "Practice Suggestions (Admins Only)" })).parentElement!;
    expect(companionApi.getPractice).toHaveBeenCalledTimes(1);
    expect(await within(section).findByText("Handled 40% (2 of 5): 2 perfect; 3 failed.")).toBeInTheDocument();
    expect(within(section).getByText("Came 4 times (5 counted in the rate), failed 3.")).toBeInTheDocument();
    // before the boss's own summary
    const boss = screen.getByRole("heading", { level: 2, name: "Genichiro Ashina" });
    expect(section.compareDocumentPosition(boss) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("does not ask for the practice suggestions for anyone else", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([makeSummary()]);

    renderSummary();

    expect(await screen.findByRole("heading", { name: "Genichiro Ashina" })).toBeInTheDocument();
    expect(companionApi.getPractice).not.toHaveBeenCalled();
    expect(screen.queryByText("Practice Suggestions (Admins Only)")).toBeNull();
  });

  it("asks a visitor to log in", () => {
    renderSummary("en", { user: null });

    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(companionApi.getFightSummary).not.toHaveBeenCalled();
  });

  it("says when the summary cannot be loaded", async () => {
    vi.mocked(companionApi.getFightSummary).mockRejectedValue(new Error("down"));

    renderSummary();

    expect(await screen.findByRole("alert")).toHaveTextContent("The summary could not be loaded.");
  });
});
