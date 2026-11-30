import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import MovesetPage from "./MovesetPage";
import * as attemptsApi from "../api/attempts";
import * as bossesApi from "../api/bosses";
import { ApiError } from "../api/client";
import { genichiroWithCounter } from "../api/testRecordings";
import { withAuth } from "../auth/testAuth";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";

vi.mock("../api/bosses");
vi.mock("../api/attempts");

function renderMoveset(path = "/bosses/genichiro-ashina/moves", language: Language = "en") {
  return render(
    withAuth(
      withLanguage(
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/bosses/:bossId/moves" element={<MovesetPage />} />
          </Routes>
        </MemoryRouter>,
        language
      )
    )
  );
}

describe("MovesetPage", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows the boss's moves and how to deal with them, and no one's records", async () => {
    vi.mocked(bossesApi.getBossById).mockResolvedValue(genichiroWithCounter);

    renderMoveset();

    expect(await screen.findByRole("heading", { level: 1, name: "Genichiro Ashina" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Boss Moveset" })).toBeInTheDocument();
    expect(screen.getByText("Hawk Shot")).toBeInTheDocument();
    expect(screen.getByText("Counter: Interrupt it as it starts.")).toBeInTheDocument();
    expect(document.getElementById("move-hawk-shot")).not.toBeNull();       // the anchor a report's link goes to
    // nothing of the boss page's hand-recorded attempts
    expect(screen.queryByRole("button", { name: /Record/ })).not.toBeInTheDocument();
    expect(attemptsApi.getBossAttempts).not.toHaveBeenCalled();
    expect(attemptsApi.getBossAnalytics).not.toHaveBeenCalled();
  });

  it("shows the moves in Chinese", async () => {
    vi.mocked(bossesApi.getBossById).mockResolvedValue(genichiroWithCounter);

    renderMoveset(undefined, "zh");

    expect(await screen.findByRole("heading", { level: 1, name: "苇名弦一郎" })).toBeInTheDocument();
    expect(screen.getByText("应对：在起手时打断。")).toBeInTheDocument();
  });

  it("says when the boss does not exist", async () => {
    vi.mocked(bossesApi.getBossById).mockRejectedValue(new ApiError(404, "Boss not found"));

    renderMoveset("/bosses/nobody/moves");

    expect(await screen.findByText("Boss not found.")).toBeInTheDocument();
  });

  it("says when the moves cannot be loaded", async () => {
    vi.mocked(bossesApi.getBossById).mockRejectedValue(new Error("down"));

    renderMoveset();

    expect(await screen.findByRole("alert")).toHaveTextContent("The moveset could not be loaded.");
  });
});
