import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import FightSummaryPage from "./FightSummaryPage";
import * as bossesApi from "../api/bosses";
import * as companionApi from "../api/companion";
import { genichiroWithCounter } from "../api/testRecordings";
import { withAuth } from "../auth/testAuth";
import type { AuthState } from "../auth/authContext";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import type { FightSummary } from "../types";

vi.mock("../api/companion", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/companion")>()),
  getFightSummary: vi.fn(),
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
    expect(within(items[0]).getByText("Came: 4 · Hit you: 3")).toBeInTheDocument();
    expect(within(items[0]).getByText("Counter: Interrupt it as it starts.")).toBeInTheDocument();
    expect(within(items[1]).getByText("Deaths: 1 (20% of all)")).toBeInTheDocument();
    expect(within(items[1]).getByText("Came: 9 · Hit you: 4")).toBeInTheDocument();
    expect(within(items[1]).queryByText(/^Counter:/)).not.toBeInTheDocument();

    const chart = screen.getByRole("figure");
    expect(
      within(chart)
        .getAllByRole("listitem")
        .map((li) => `${li.querySelector(".bar-name")!.textContent} ${li.querySelector(".bar-value")!.textContent}`)
    ).toEqual(["Hawk Shot 3 · 60%", "Floating Passage 1 · 20%", "Move Unsure 1 · 20%"]);

    const rows = within(screen.getByRole("table"))
      .getAllByRole("row")
      .slice(1)
      .map((r) => r.querySelector("td")!.textContent);
    expect(rows).toEqual(["Hawk Shot", "Floating Passage", "Counter Slash"]);
    expect(screen.getByText("Times a move came whose move is not certain, not counted above: 2")).toBeInTheDocument();
  });

  it("shows the summary in Chinese", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([makeSummary()]);

    renderSummary("zh");

    expect(await screen.findByRole("heading", { name: "苇名弦一郎" })).toBeInTheDocument();
    const deadliest = screen.getByRole("heading", { name: "最常杀死你的招式" }).parentElement!;
    expect(within(deadliest).getByText("死亡 3 次，占全部死亡的 60%")).toBeInTheDocument();
    expect(within(deadliest).getByText("来了 4 次，打中你 3 次")).toBeInTheDocument();
    expect(within(deadliest).getByText("应对：在起手时打断。")).toBeInTheDocument();
    expect(screen.getByText("死亡共 5 次，从多到少排列；全部数字见每一招的表。")).toBeInTheDocument();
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
    expect(screen.getByRole("radio", { name: "All failures" })).toHaveAttribute("aria-checked", "true");
  });

  it("says when there is nothing to add up yet", async () => {
    vi.mocked(companionApi.getFightSummary).mockResolvedValue([]);

    renderSummary();

    expect(await screen.findByText(/No analysed fights yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "About the companion app" })).toHaveAttribute("href", "/companion");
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
