import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import RecordingsPage from "./RecordingsPage";
import * as bossesApi from "../api/bosses";
import * as companionApi from "../api/companion";
import * as recordingsApi from "../api/recordings";
import { makeFight } from "../api/testFights";
import { makeRecording } from "../api/testRecordings";
import { withAuth } from "../auth/testAuth";
import type { AuthState } from "../auth/authContext";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import { LIST_POLL_MS } from "../utils/recordings";

vi.mock("../api/recordings", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/recordings")>()),
  listRecordings: vi.fn(),
  deleteRecording: vi.fn(),
}));

vi.mock("../api/companion", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/companion")>()),
  listFights: vi.fn(),
  deleteFight: vi.fn(),
}));

vi.mock("../api/bosses", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/bosses")>()),
  getBosses: vi.fn(),
}));

const BOSS_LIST = [
  { id: "genichiro-ashina", name: "Genichiro Ashina", name_zh: "苇名弦一郎", location: "", location_zh: null, crest: null },
  { id: "owl-father", name: "Owl (Father)", name_zh: "义父", location: "", location_zh: null, crest: null },
];

function renderList(language: Language = "en", auth: Partial<AuthState> = {}) {
  return render(
    withAuth(
      withLanguage(
        <MemoryRouter>
          <RecordingsPage />
        </MemoryRouter>,
        language
      ),
      auth
    )
  );
}

describe("RecordingsPage", () => {
  beforeEach(() => {
    vi.mocked(companionApi.listFights).mockResolvedValue([]);
    vi.mocked(bossesApi.getBosses).mockResolvedValue(BOSS_LIST);
  });

  afterEach(() => {
    vi.useRealTimers();
    // unmount first: a pending effect that calls a mocked API must run before the mocks are restored
    cleanup();
    vi.restoreAllMocks();
  });

  it("lists the recordings with their status and links to each report", async () => {
    vi.mocked(recordingsApi.listRecordings).mockResolvedValue([
      makeRecording({ id: "8", filename: "new.mp4", status: "rejected", reject_code: "too_long" }),
      makeRecording({ id: "7", filename: "genichiro.mp4", width: 1280, height: 720, low_resolution: true }),
    ]);

    renderList();

    const items = await screen.findAllByRole("listitem");
    expect(items.map((item) => within(item).getByRole("link").getAttribute("href"))).toEqual([
      "/recordings/8",
      "/recordings/7",
    ]);
    expect(within(items[0]).getByText("Not analysed")).toBeInTheDocument();
    expect(within(items[1]).getByText("Report ready")).toBeInTheDocument();
    expect(within(items[1]).getByText(/^Uploaded recording · genichiro\.mp4 · 5:07 · 720p$/)).toBeInTheDocument();
    expect(await within(items[1]).findByRole("link", { name: /^Genichiro Ashina, uploaded / })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "+ Upload a Recording" })).toHaveAttribute("href", "/recordings/upload");
  });

  it("checks again while a recording is being analysed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(recordingsApi.listRecordings)
      .mockResolvedValueOnce([makeRecording({ status: "processing", progress: 0.1 })])
      .mockResolvedValueOnce([makeRecording({ status: "done" })]);

    renderList("zh");

    expect(await screen.findByText("分析中：10%")).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(LIST_POLL_MS));
    expect(await screen.findByText("报告已生成")).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(LIST_POLL_MS * 2));
    expect(recordingsApi.listRecordings).toHaveBeenCalledTimes(2);
  });

  it("deletes a recording only after confirmation", async () => {
    const user = userEvent.setup();
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    vi.mocked(recordingsApi.listRecordings).mockResolvedValue([makeRecording()]);
    vi.mocked(recordingsApi.deleteRecording).mockResolvedValue(undefined);

    renderList();
    const button = await screen.findByRole("button", { name: "Delete" });
    await user.click(button);
    expect(recordingsApi.deleteRecording).not.toHaveBeenCalled();
    await user.click(button);

    expect(confirm).toHaveBeenCalledTimes(2);
    expect(recordingsApi.deleteRecording).toHaveBeenCalledWith("7");
    expect(await screen.findByText("No fights yet.")).toBeInTheDocument();
  });

  it("asks a visitor to log in", async () => {
    renderList("en", { user: null });

    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "+ Upload a Recording" })).not.toBeInTheDocument();
    expect(recordingsApi.listRecordings).not.toHaveBeenCalled();
  });

  it("says when the list cannot be loaded", async () => {
    vi.mocked(recordingsApi.listRecordings).mockRejectedValue(new Error("offline"));

    renderList();

    expect(await screen.findByRole("alert")).toHaveTextContent("Failed to load your fights.");
  });

  it("lists the companion app's fights with the recordings, newest first", async () => {
    vi.mocked(recordingsApi.listRecordings).mockResolvedValue([makeRecording({ id: "7", created_at: "2026-11-17T10:30:00Z" })]);
    vi.mocked(companionApi.listFights).mockResolvedValue([
      makeFight({ id: "3", created_at: "2026-11-30T02:35:20Z" }),
      makeFight({ id: "2", created_at: "2026-11-10T01:00:00Z", won: false, phase_reached: 2, status: "rejected", reject_code: "not_genichiro" }),
    ]);

    renderList();

    const items = await screen.findAllByRole("listitem");
    expect(items.map((item) => within(item).getByRole("link").getAttribute("href"))).toEqual([
      "/fights/3",
      "/recordings/7",
      "/fights/2",
    ]);
    expect(within(items[0]).getByText("Companion app · 3:57 · defeated him")).toBeInTheDocument();
    expect(await within(items[0]).findByText(/^Genichiro Ashina, fight of /)).toBeInTheDocument();
    expect(within(items[0]).getByText("Report ready")).toBeInTheDocument();
    expect(within(items[2]).getByText("Companion app · 3:57 · reached phase 2")).toBeInTheDocument();
    expect(within(items[2]).getByText("Not analysed")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Or record with the companion app" })).toHaveAttribute("href", "/companion");
    expect(screen.getByRole("link", { name: "Summary of the Companion App's Fights" })).toHaveAttribute("href", "/fights/summary");
  });

  it("names the boss of each fight, Owl (Father) too", async () => {
    vi.mocked(recordingsApi.listRecordings).mockResolvedValue([]);
    vi.mocked(companionApi.listFights).mockResolvedValue([makeFight({ id: "4", boss_id: "owl-father" })]);

    renderList("zh");

    expect(await screen.findByRole("link", { name: /^义父：.* 的战斗$/ })).toHaveAttribute("href", "/fights/4");
  });

  it("names no boss when the bosses cannot be loaded", async () => {
    vi.mocked(bossesApi.getBosses).mockRejectedValue(new Error("offline"));
    vi.mocked(recordingsApi.listRecordings).mockResolvedValue([]);
    vi.mocked(companionApi.listFights).mockResolvedValue([makeFight({ id: "4", boss_id: "owl-father" })]);

    renderList();

    expect(await screen.findByRole("link", { name: /^Fight of / })).toHaveAttribute("href", "/fights/4");
  });

  it("checks again while a fight is being analysed and deletes a fight after confirmation", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.mocked(recordingsApi.listRecordings).mockResolvedValue([]);
    vi.mocked(companionApi.listFights)
      .mockResolvedValueOnce([makeFight({ status: "queued", duration_s: null, won: null, phase_reached: null })])
      .mockResolvedValue([makeFight()]);
    vi.mocked(companionApi.deleteFight).mockResolvedValue(undefined);

    renderList("zh");

    expect(await screen.findByText("等待分析")).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(LIST_POLL_MS));
    expect(await screen.findByText("报告已生成")).toBeInTheDocument();
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(screen.getByRole("button", { name: "删除" }));
    expect(companionApi.deleteFight).toHaveBeenCalledWith("3");
    expect(await screen.findByText("还没有战斗。")).toBeInTheDocument();
  });
});
