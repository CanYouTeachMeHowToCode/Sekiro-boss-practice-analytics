import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import CompanionPage from "./CompanionPage";
import * as companionApi from "../api/companion";
import { withAuth } from "../auth/testAuth";
import type { AuthState } from "../auth/authContext";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import { inCompanionApp } from "../utils/companionApp";

vi.mock("../api/companion", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/companion")>()),
  getCompanionVersion: vi.fn(),
  createCompanionToken: vi.fn(),
  listCompanionTokens: vi.fn(),
  revokeCompanionToken: vi.fn(),
}));

function renderPage(language: Language = "en", auth: Partial<AuthState> = {}) {
  return render(
    withAuth(
      withLanguage(
        <MemoryRouter>
          <CompanionPage />
        </MemoryRouter>,
        language
      ),
      auth
    )
  );
}

const TOKEN = "sbpa_0123456789abcdefghijklmnopqrstuvwxyzABCD";

describe("CompanionPage", () => {
  beforeEach(() => {
    vi.mocked(companionApi.getCompanionVersion).mockResolvedValue({
      min_version: "0.1.0",
      download_url: "https://downloads.example/SekiroCompanion.zip",
    });
    vi.mocked(companionApi.listCompanionTokens).mockResolvedValue([]);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("says what the app reads and links to the download", async () => {
    renderPage();

    expect(screen.getByText(/Read-only: it never writes to the game/)).toBeInTheDocument();
    expect(screen.getByText(/Sekiro 1.06 without mods/)).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Download the app" })).toHaveAttribute(
      "href",
      "https://downloads.example/SekiroCompanion.zip"
    );
  });

  it("inside the app's window offers no download or code, only what it reads and the connections", async () => {
    vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 Edg/131.0 SekiroCompanion/0.2.0");
    vi.mocked(companionApi.listCompanionTokens).mockResolvedValue([
      { id: "4", created_at: "2026-11-30T03:00:00Z", last_used_at: null, revoked: false },
    ]);

    renderPage();

    expect(screen.getByRole("heading", { name: "You're in the App" })).toBeInTheDocument();
    expect(screen.getByText(/Read-only: it never writes to the game/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Revoke" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Download the app" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create a connection code" })).not.toBeInTheDocument();
  });

  it("tells the app's window by its user agent", () => {
    expect(inCompanionApp("Mozilla/5.0 Edg/131.0 SekiroCompanion/0.2.0")).toBe(true);
    expect(inCompanionApp("Mozilla/5.0 Chrome/131.0 Safari/537.36")).toBe(false);
    expect(inCompanionApp("NotSekiroCompanion/0.2.0")).toBe(false);
  });

  it("says when the download is not ready", async () => {
    vi.mocked(companionApi.getCompanionVersion).mockResolvedValue({ min_version: "0.1.0", download_url: null });
    renderPage("zh");

    expect(await screen.findByText("下载链接还没有准备好。")).toBeInTheDocument();
  });

  it("shows a new connection code once, with this site's address, and lists the connection", async () => {
    const user = userEvent.setup();
    vi.mocked(companionApi.createCompanionToken).mockResolvedValue({
      id: "5", created_at: "2026-11-30T03:00:00Z", last_used_at: null, revoked: false, token: TOKEN,
    });
    renderPage();
    expect(await screen.findByText("No connections yet.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create a connection code" }));

    const box = await screen.findByLabelText("Your connection code. Copy it now: it is shown only once.");
    expect(box).toHaveValue(`${window.location.origin}#${TOKEN}`);
    const items = screen.getAllByRole("listitem").filter((li) => li.closest(".connection-list"));
    expect(items).toHaveLength(1);
    expect(within(items[0]).getByText(/not used yet/)).toBeInTheDocument();
  });

  it("revokes a connection after confirmation", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    vi.mocked(companionApi.listCompanionTokens).mockResolvedValue([
      { id: "5", created_at: "2026-11-30T03:00:00Z", last_used_at: "2026-11-30T03:20:00Z", revoked: false },
    ]);
    vi.mocked(companionApi.revokeCompanionToken).mockResolvedValue(undefined);
    renderPage();

    const revoke = await screen.findByRole("button", { name: "Revoke" });
    await user.click(revoke);
    expect(companionApi.revokeCompanionToken).not.toHaveBeenCalled();
    await user.click(revoke);

    expect(companionApi.revokeCompanionToken).toHaveBeenCalledWith("5");
    expect(await screen.findByText("Revoked")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Revoke" })).not.toBeInTheDocument();
  });

  it("asks a visitor to log in before connecting", async () => {
    renderPage("en", { user: null });

    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create a connection code" })).not.toBeInTheDocument();
    expect(companionApi.listCompanionTokens).not.toHaveBeenCalled();
  });

  it("builds the connection code from the site's address", () => {
    expect(companionApi.connectionCode(TOKEN, "https://site.example")).toBe(`https://site.example#${TOKEN}`);
  });
});
