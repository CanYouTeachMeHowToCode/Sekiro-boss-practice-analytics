import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import FightReportPage from "./FightReportPage";
import * as adminApi from "../api/admin";
import * as bossesApi from "../api/bosses";
import { ApiError } from "../api/client";
import * as companionApi from "../api/companion";
import { makeFightReport, makeHitsReport } from "../api/testFights";
import { genichiro, genichiroWithCounter } from "../api/testRecordings";
import { testUser, withAuth } from "../auth/testAuth";
import type { AuthState } from "../auth/authContext";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import { REPORT_POLL_MS } from "../utils/recordings";

vi.mock("../api/companion", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/companion")>()),
  getFightReport: vi.fn(),
  deleteFight: vi.fn(),
  uploadFightRecording: vi.fn(),
}));

vi.mock("../api/admin", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/admin")>()),
  getAdminFightReport: vi.fn(),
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

function renderAdminReport(auth: Partial<AuthState> = { user: { ...testUser, username: "chief", is_admin: true } }) {
  return render(
    withAuth(
      withLanguage(
        <MemoryRouter initialEntries={["/admin/fights/3"]}>
          <Routes>
            <Route path="/admin/fights/:fightId" element={<FightReportPage admin />} />
          </Routes>
        </MemoryRouter>,
        "en"
      ),
      auth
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

    expect(await screen.findByText("Defeated Genichiro Ashina")).toBeInTheDocument();
    await screen.findAllByText("Hawk Shot");        // the moveset names the moves once it has loaded
    expect(screen.getByText("Companion app 0.1.0")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Summary of the Companion App's Fights" })).toHaveAttribute("href", "/fights/summary");
    const table = screen.getByRole("table");
    const rows = within(table)
      .getAllByRole("row")
      .map((r) => Array.from(r.querySelectorAll("th, td")).map((c) => c.textContent));
    expect(rows).toEqual([
      ["Move", "Came", "Hit you", "Hit rate", "Hits", "Posture Breaks", "Deaths▼"],
      ["Hawk Shot", "1", "1", "100%", "0", "0", "1"],
      ["Floating Passage", "2", "1", "50%", "1", "0", "0"],
    ]);
    expect(screen.getByText("Times a move came whose move is not certain, not counted above: 1")).toBeInTheDocument();
    const timeline = screen.getByRole("heading", { name: "Timeline" }).parentElement!;
    const moves = within(timeline).getAllByRole("listitem");
    expect(moves).toHaveLength(4);
    expect(within(moves[1]).getByText("hit you")).toBeInTheDocument();
    expect(within(moves[2]).getByText("Counter Slash or Hawk Shot (not certain)")).toBeInTheDocument();
    expect(screen.getByText("Events: Hit 1:35.2, Death 1:35.2")).toBeInTheDocument();
  });

  it("lists each strike under its move, links the one that cost HP to its failure and says where failures came from", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue(makeHitsReport());

    renderReport();

    await screen.findAllByText("Hawk Shot");
    const timeline = screen.getByRole("heading", { name: "Timeline" }).parentElement!;
    const first = within(timeline).getByText("Strike 1").closest("li")!;
    expect(within(first).getByText("Deflect")).toBeInTheDocument();
    expect(within(first).getByText("Met (no HP lost)")).toBeInTheDocument();
    expect(within(first).queryByRole("link")).toBeNull();
    const second = within(timeline).getByText("Strike 2").closest("li")!;
    expect(within(second).getByText("Guard")).toBeInTheDocument();
    expect(within(second).getByText("HP lost")).toBeInTheDocument();
    expect(within(second).getByRole("link", { name: "→ failure 1 (0:31.4)" })).toHaveAttribute("href", "#failure-1");
    // a response the program inferred is the owner's alone for now: the strike shows what happened only
    const shot = within(timeline).getByText("Shot 1").closest("li")!;
    expect(within(shot).getByText("HP lost, Death")).toBeInTheDocument();
    expect(shot.querySelector(".hit-response")).toBeNull();
    expect(within(shot).getByRole("link", { name: "→ failure 2 (1:35.2)" })).toHaveAttribute("href", "#failure-2");

    expect(screen.getByText("From: Floating Passage, Strike 2 (0:31.4)")).toBeInTheDocument();
    expect(screen.getByText("From: Hawk Shot, Shot 1 (1:35.2)")).toBeInTheDocument();
    expect(document.getElementById("failure-1")).toHaveClass("failure-item");
    // the strikes table: each move's strikes as one bar of four results, from good to bad (owner, 2026-12-26)
    const strikes = screen.getByRole("heading", { name: "Every Strike" }).parentElement!;
    const rows = within(strikes)
      .getAllByRole("row")
      .map((r) => Array.from(r.querySelectorAll("th, td")).map((c) => c.textContent));
    expect(rows).toEqual([
      ["Move", "How each strike went", "Caught", "Missed you", "Met, no HP lost", "Hit you", "Failures caused"],
      ["Hawk Shot", "", "0", "0", "0", "1", "1"],
      ["Floating Passage", "", "1", "0", "0", "1", "1"],
    ]);
    expect(
      within(strikes).getByRole("img", { name: "Of 2 strikes: 1 caught, 0 missed you, 0 met with no HP lost, 1 hit you" })
    ).toBeInTheDocument();
    expect(within(strikes).getByText("Hit you: HP lost, posture broken or death, a failure")).toBeInTheDocument();
    expect(within(strikes).queryByRole("button", { name: "Details" })).toBeNull();      // a tester gets no responses
    expect(
      screen.getByText("Responses the program infers are shown to administrators only for now: for those strikes the timeline gives only what happened.")
    ).toBeInTheDocument();
    expect(screen.queryByText(/marked inferred/)).toBeNull();
  });

  it("shows an administrator the inferred responses, marked as inferred", async () => {
    vi.mocked(adminApi.getAdminFightReport).mockResolvedValue({
      ...makeHitsReport(true), owner: "tester_a", error: null, cut_plays: 4, reversals: 3, chain_mismatches: 0,
      video_offset_s: null, video_matched: null, video_error: null,
    });

    renderAdminReport();

    expect(await screen.findByText("Jump (inferred)")).toBeInTheDocument();
    expect(
      screen.getByText("Responses marked inferred, in each move's details and in the timeline, are read from what you began last; to check marks a response the program could not settle.")
    ).toBeInTheDocument();
    expect(screen.queryByText(/shown to administrators only for now/)).toBeNull();
    // each move's details: every response with the results of its strikes
    const strikes = screen.getByRole("heading", { name: "Every Strike" }).parentElement!;
    const hawk = (await within(strikes).findByText("Hawk Shot")).closest("tr")!;
    await userEvent.setup().click(within(hawk).getByRole("button", { name: "Details" }));
    const detail = within(strikes).getByRole("table", { name: "Each response with the results of its strikes (administrators only)" });
    expect(
      within(detail).getAllByRole("row").map((r) => Array.from(r.querySelectorAll("th, td")).map((c) => c.textContent))
    ).toEqual([["Your response", "Caught", "Missed you", "Met, no HP lost", "Hit you"], ["Jump (inferred)", "", "", "", "1"]]);
  });

  it("says when a fight has no per-strike analysis, and when no strike reached the player", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue(makeFightReport());
    renderReport();
    expect(
      await screen.findByText("This fight was analysed before strikes were counted, so it has no per-strike analysis.")
    ).toBeInTheDocument();
    expect(screen.queryByText("Strike 1")).toBeNull();
    expect(screen.getAllByRole("table")).toHaveLength(1);
    cleanup();

    vi.mocked(companionApi.getFightReport).mockResolvedValue({ ...makeFightReport(), hits_analyzed: true });
    renderReport();
    expect(await screen.findByText("No strike reached you in this fight.")).toBeInTheDocument();
  });

  it("keeps a failure's clip next to the strikes it came from", async () => {
    const strikes = makeHitsReport();
    vi.mocked(companionApi.getFightReport).mockResolvedValue({
      ...strikes,
      fight: makeFightReport({ video_status: "attached" }).fight,
      failures: strikes.failures.map((f) => ({ ...f, has_clip: true, clip_start_s: f.time_s - 3 })),
    });

    renderReport();

    expect(await screen.findByText("From: Floating Passage, Strike 2 (0:31.4)")).toBeInTheDocument();
    const failure = document.getElementById("failure-1")!;
    expect(within(failure).getByText("From: Floating Passage, Strike 2 (0:31.4)")).toBeInTheDocument();
    expect(within(failure).getByRole("button", { name: "Play clip" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Play clip" })).toHaveLength(2);
    expect(screen.getByRole("link", { name: "→ failure 2 (1:35.2)" })).toHaveAttribute("href", "#failure-2");
  });

  it("shows the strikes in Chinese", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue(makeHitsReport());

    renderReport("zh");

    expect(await screen.findByText("第 2 下")).toBeInTheDocument();
    expect(screen.getByText("第 1 发")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "→ 第 1 次失败（0:31.4）" })).toHaveAttribute("href", "#failure-1");
    expect(await screen.findByText("来自：绝技·飞渡浮舟 第 2 下（0:31.4）")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "接住" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "造成失败" })).toBeInTheDocument();
    expect(screen.getByText("打中你：掉血、被打崩或死亡，算失败")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "2 下里：接住 1、没碰到你 0、碰到没掉血 0、打中你 1" })).toBeInTheDocument();
    expect(screen.getByText("程序推断的应对暂时只给管理员看：时间线里这些下只写结果。")).toBeInTheDocument();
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
    expect(await screen.findByText("Defeated Genichiro Ashina")).toBeInTheDocument();
  });

  it("says why a fight was not analysed", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue({
      ...makeFightReport({ status: "rejected", reject_code: "not_genichiro" }),
      failures: [],
      occurrences: [],
      by_move: [],
    });

    renderReport();

    expect(await screen.findByText("No fight of this boss was found in this log.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("says when the fight does not exist", async () => {
    vi.mocked(companionApi.getFightReport).mockRejectedValue(new ApiError(404, "Fight not found"));

    renderReport();

    expect(await screen.findByRole("alert")).toHaveTextContent("Fight not found.");
  });

  it("shows any user's fight to an admin, read-only, with its owner and the analysis's checks", async () => {
    vi.mocked(adminApi.getAdminFightReport).mockResolvedValue({
      ...makeFightReport(), owner: "tester_a", error: null, cut_plays: 4, reversals: 3, chain_mismatches: 0,
      video_offset_s: 106.2, video_matched: 13, video_error: null,
    });

    renderAdminReport();

    expect(await screen.findByText("tester_a")).toBeInTheDocument();
    expect(screen.getByText("0 mismatches · 4 cut · 3 reversals")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "← All recordings" })).toHaveAttribute("href", "/admin");
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    expect(adminApi.getAdminFightReport).toHaveBeenCalledWith("3");
    expect(companionApi.getFightReport).not.toHaveBeenCalled();
  });

  it("is a page that does not exist for anyone but an admin", async () => {
    renderAdminReport({ user: testUser });

    expect(screen.getByRole("alert")).toHaveTextContent("Page not found.");
    expect(adminApi.getAdminFightReport).not.toHaveBeenCalled();
  });

  it("links each move to how to handle it in the moveset", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue(makeFightReport());

    renderReport();

    await screen.findAllByText("Hawk Shot");
    const table = screen.getByRole("table");
    expect(within(table).getByRole("link", { name: "Floating Passage" })).toHaveAttribute(
      "href",
      "/bosses/genichiro-ashina/moves#move-floating-passage"
    );
  });

  it("takes the recording of the fight and shows the clips once it is matched", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const withClips = makeFightReport({ video_status: "attached" });
    withClips.failures = withClips.failures.map((f) => ({ ...f, has_clip: true, clip_start_s: f.time_s - 3 }));
    vi.mocked(companionApi.getFightReport)
      .mockResolvedValueOnce(makeFightReport())
      .mockResolvedValueOnce(makeFightReport({ video_status: "aligning" }))
      .mockResolvedValue(withClips);
    vi.mocked(companionApi.uploadFightRecording).mockImplementation(async (_id, _file, onProgress) => {
      onProgress(1);
      return makeFightReport({ video_status: "uploaded" }).fight;
    });

    renderReport();

    expect(await screen.findByText("Clips of Your Failures")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Play clip" })).not.toBeInTheDocument();
    const file = new File([new Uint8Array(1024)], "attempt.mp4", { type: "video/mp4" });
    await user.upload(screen.getByLabelText("Recording"), file);
    await user.click(screen.getByRole("button", { name: "Add the recording" }));

    expect(companionApi.uploadFightRecording).toHaveBeenCalledWith("3", file, expect.any(Function), expect.anything());
    expect(await screen.findByText("Matching the recording to this fight…")).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(REPORT_POLL_MS));
    expect(await screen.findByText("Clips from your recording are under each failure.")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Play clip" })).toHaveLength(2);
  });

  it("says when a recording is not of this fight", async () => {
    vi.mocked(companionApi.getFightReport).mockResolvedValue(
      makeFightReport({ video_status: "rejected", video_reject_code: "not_this_fight" })
    );

    renderReport("zh");

    expect(await screen.findByText("它和这一场对不上：录像里血条掉的时刻和这一场不一样。请上传这一次挑战的录像。")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "上传录像" })).toBeInTheDocument();
  });

  it("shows an admin the clips and how the recording lined up, with no upload", async () => {
    const report = makeFightReport({ video_status: "attached" });
    report.failures = report.failures.map((f) => ({ ...f, has_clip: true, clip_start_s: f.time_s - 3 }));
    vi.mocked(adminApi.getAdminFightReport).mockResolvedValue({
      ...report, owner: "tester_a", error: null, cut_plays: 4, reversals: 3, chain_mismatches: 0,
      video_offset_s: 106.219, video_matched: 13, video_error: null,
    });

    renderAdminReport();

    expect(await screen.findByText("13 HP drops lined up, offset 106.22 s")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Play clip" })).toHaveLength(2);
    expect(screen.queryByText("Clips of Your Failures")).not.toBeInTheDocument();
  });

  it("says how to deal with a move that hit you, when the moveset says", async () => {
    vi.mocked(bossesApi.getBossById).mockResolvedValue(genichiroWithCounter);
    vi.mocked(companionApi.getFightReport).mockResolvedValue(makeFightReport());

    renderReport();

    expect(await screen.findByText("Counter: Interrupt it as it starts.")).toBeInTheDocument();
    expect(screen.getAllByText(/^Counter:/)).toHaveLength(1);       // Floating Passage has none in this moveset
  });

  it("charts every failure by move, and one kind on request", async () => {
    const user = userEvent.setup();
    vi.mocked(companionApi.getFightReport).mockResolvedValue(makeFightReport());

    renderReport();

    await screen.findAllByText("Hawk Shot");
    const chart = screen.getByRole("figure");
    const bars = () =>
      within(chart)
        .getAllByRole("listitem")
        .map((li) => `${li.querySelector(".bar-name")!.textContent} ${li.querySelector(".bar-value")!.textContent}`);
    expect(within(chart).getAllByRole("radio").map((r) => r.textContent)).toEqual([
      "All failures", "Deaths", "Posture Breaks", "Hits",
    ]);
    expect(within(chart).getByRole("radio", { name: "All failures" })).toHaveAttribute("aria-checked", "true");
    expect(bars()).toEqual(["Hawk Shot 1 · 50%", "Floating Passage 1 · 50%"]);
    expect(within(chart).getByText("All failures: 2 in all, most first. Every number is in the table of every move.")).toBeInTheDocument();
    expect(within(chart).getAllByRole("listitem")[0]).toHaveAccessibleName(
      "Hawk Shot: All failures 1 · 50%. Came: 1 · Hit you: 1 (100%)"
    );

    await user.click(within(chart).getByRole("radio", { name: "Deaths" }));
    expect(bars()).toEqual(["Hawk Shot 1 · 100%"]);
    await user.click(within(chart).getByRole("radio", { name: "Posture Breaks" }));
    expect(within(chart).getByText("Posture Breaks: none.")).toBeInTheDocument();
  });

  it("sorts the moves by deaths, or by the column clicked", async () => {
    const user = userEvent.setup();
    vi.mocked(companionApi.getFightReport).mockResolvedValue(makeFightReport());

    renderReport();

    await screen.findAllByText("Hawk Shot");
    const table = screen.getByRole("table");
    const moves = () =>
      within(table)
        .getAllByRole("row")
        .slice(1)
        .map((r) => r.querySelector("td")!.textContent);
    expect(moves()).toEqual(["Hawk Shot", "Floating Passage"]);
    expect(within(table).getByRole("columnheader", { name: "Deaths" })).toHaveAttribute("aria-sort", "descending");

    await user.click(within(table).getByRole("button", { name: "Hit rate" }));
    expect(moves()).toEqual(["Hawk Shot", "Floating Passage"]);         // 100% before 50%
    await user.click(within(table).getByRole("button", { name: "Came" }));
    expect(moves()).toEqual(["Floating Passage", "Hawk Shot"]);
    await user.click(within(table).getByRole("button", { name: "Came" }));
    expect(moves()).toEqual(["Hawk Shot", "Floating Passage"]);
    expect(within(table).getByRole("columnheader", { name: "Came" })).toHaveAttribute("aria-sort", "ascending");
    expect(within(table).getByRole("columnheader", { name: "Deaths" })).toHaveAttribute("aria-sort", "none");
  });
});
