import { act, cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import FightReportPage from "./FightReportPage";
import * as bossesApi from "../api/bosses";
import { ApiError } from "../api/client";
import * as companionApi from "../api/companion";
import { makeFightReport } from "../api/testFights";
import { genichiro } from "../api/testRecordings";
import { withAuth } from "../auth/testAuth";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import { REPORT_POLL_MS } from "../utils/recordings";

vi.mock("../api/companion", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/companion")>()),
  getFightReport: vi.fn(),
  deleteFight: vi.fn(),
}));

vi.mock("../api/bosses", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/bosses")>()),
  getBossById: vi.fn(),
}));

function renderReport(language: Language = "en") {
  return render(
    withAuth(
      withLanguage(
        <MemoryRouter initialEntries={["/fights/3"]}>
          <Routes>
            <Route path="/fights/:fightId" element={<FightReportPage />} />
          </Routes>
        </MemoryRouter>,
        language
      )
    )
  );
}

describe("FightReportPage", () => {
  beforeEach(() => {
    vi.mocked(bossesApi.getBossById).mockResolvedValue(genichiro);
  });

  afterEach(() => {
    vi.useRealTimers();
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows how often each move came and hit, every failure and the timeline", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue(makeFightReport());

    renderReport();

    expect(await screen.findByText("Defeated Genichiro")).toBeInTheDocument();
    await screen.findAllByText("Hawk Shot");        // the moveset names the moves once it has loaded
    expect(screen.getByText("Companion app 0.1.0")).toBeInTheDocument();
    const table = screen.getByRole("table");
    const rows = within(table)
      .getAllByRole("row")
      .map((r) => Array.from(r.querySelectorAll("th, td")).map((c) => c.textContent));
    expect(rows).toEqual([
      ["Move", "Came", "Hit you", "Hits", "Posture Breaks", "Deaths"],
      ["Hawk Shot", "1", "1", "0", "0", "1"],
      ["Floating Passage", "2", "1", "1", "0", "0"],
    ]);
    expect(screen.getByText("Times a move came whose move is not certain, not counted above: 1")).toBeInTheDocument();
    const timeline = screen.getByRole("heading", { name: "Timeline" }).parentElement!;
    const moves = within(timeline).getAllByRole("listitem");
    expect(moves).toHaveLength(4);
    expect(within(moves[1]).getByText("hit you")).toBeInTheDocument();
    expect(within(moves[2]).getByText("Counter Slash or Hawk Shot (not certain)")).toBeInTheDocument();
    expect(screen.getByText("Events: Hit 1:35.2, Death 1:35.2")).toBeInTheDocument();
  });

  it("shows the report in Chinese", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue(
      makeFightReport({ won: false, phase_reached: 2, from_log_start: true })
    );

    renderReport("zh");

    expect(await screen.findByText("没有击败（打到第 2 阶段）")).toBeInTheDocument();
    expect(screen.getByText("这一场开始后程序才开始记录，所以报告里缺了这一场的开头。")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "打中你" })).toBeInTheDocument();
    expect((await screen.findAllByText("绝技·飞渡浮舟")).length).toBeGreaterThan(0);
  });

  it("checks again while the fight is analysed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(companionApi.getFightReport)
      .mockResolvedValueOnce({ ...makeFightReport({ status: "queued" }), failures: [], occurrences: [], by_move: [] })
      .mockResolvedValue(makeFightReport());

    renderReport();

    expect(await screen.findByText("Waiting to be analysed…")).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(REPORT_POLL_MS));
    expect(await screen.findByText("Defeated Genichiro")).toBeInTheDocument();
  });

  it("says why a fight was not analysed", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue({
      ...makeFightReport({ status: "rejected", reject_code: "not_genichiro" }),
      failures: [],
      occurrences: [],
      by_move: [],
    });

    renderReport();

    expect(await screen.findByText("No castle Genichiro fight was found in this log.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("says when the fight does not exist", async () => {
    vi.mocked(companionApi.getFightReport).mockRejectedValue(new ApiError(404, "Fight not found"));

    renderReport();

    expect(await screen.findByRole("alert")).toHaveTextContent("Fight not found.");
  });
});
