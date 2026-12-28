import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import RecordAttemptForm from "./RecordAttemptForm";
import { withLanguage } from "../i18n/testLanguage";
import * as attemptsApi from "../api/attempts";
import { ApiError } from "../api/client";
import type { Attempt, Boss } from "../types";

vi.mock("../api/attempts");

const boss: Boss = {
  crest: null,
  id: "genichiro-ashina",
  name: "Genichiro Ashina",
  game: "sekiro",
  location: "Ashina Castle",
  location_zh: null,
  phases: [
    {
      phase_number: 1,
      name: "Phase 1",
      name_zh: null,
      moves: [
        { id: "thrust-attack", name: "Thrust Attack", move_type: "thrust", description: "A quick lunge.", telegraph: null, counter: null, common_mistakes: null, name_zh: "突刺攻击", name_zh_source: "translation", name_zh_source_url: null, has_clip: false, clip_same_as: null, description_zh: "快速突进一刺。", telegraph_zh: null, counter_zh: null, common_mistakes_zh: null, source_name: null, source_url: null },
      ],
    },
    {
      phase_number: 2,
      name: "Phase 2",
      name_zh: null,
      moves: [
        { id: "floating-passage", name: "Floating Passage", move_type: "combo", description: null, telegraph: null, counter: null, common_mistakes: null, name_zh: null, name_zh_source: null, name_zh_source_url: null, has_clip: false, clip_same_as: null, description_zh: null, telegraph_zh: null, counter_zh: null, common_mistakes_zh: null, source_name: null, source_url: null },
      ],
    },
  ],
  name_zh: null,
  source_name: null,
  source_url: null,
};

function stubbedAttempt(overrides: Partial<Attempt>): Attempt {
  return {
    id: "attempt-001",
    boss_id: boss.id,
    timestamp: "2026-08-24T21:00:00Z",
    result: "failed",
    phase_reached: 1,
    failure_move_id: null,
    failure_category: null,
    notes: "",
    ...overrides,
  };
}

describe("RecordAttemptForm", () => {
  it("submits a failed attempt with the selected phase and move", async () => {
    const user = userEvent.setup();
    const onSuccess = vi.fn();
    vi.mocked(attemptsApi.createAttempt).mockResolvedValue(
      stubbedAttempt({ phase_reached: 2, failure_move_id: "floating-passage" })
    );

    render(<RecordAttemptForm boss={boss} onSuccess={onSuccess} onCancel={vi.fn()} />);

    await user.selectOptions(screen.getByLabelText(/phase reached/i), "2");
    await user.selectOptions(screen.getByLabelText(/what ended this attempt/i), "floating-passage");
    await user.click(screen.getByRole("button", { name: /save attempt/i }));

    await waitFor(() =>
      expect(attemptsApi.createAttempt).toHaveBeenCalledWith("genichiro-ashina", {
        result: "failed",
        phase_reached: 2,
        failure_move_id: "floating-passage",
        failure_category: null,
        notes: "",
      })
    );
    expect(onSuccess).toHaveBeenCalled();
  });

  it("hides the phase and failure cause fields and omits them from the payload when the result is Victory", async () => {
    const user = userEvent.setup();
    vi.mocked(attemptsApi.createAttempt).mockResolvedValue(
      stubbedAttempt({ result: "victory", phase_reached: 2 })
    );

    render(<RecordAttemptForm boss={boss} onSuccess={vi.fn()} onCancel={vi.fn()} />);

    await user.click(screen.getByLabelText(/victory/i));

    expect(screen.queryByLabelText(/phase reached/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/what ended this attempt/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /save attempt/i }));

    await waitFor(() =>
      expect(attemptsApi.createAttempt).toHaveBeenCalledWith("genichiro-ashina", {
        result: "victory",
        phase_reached: null,
        failure_move_id: null,
        failure_category: null,
        notes: "",
      })
    );
  });

  it("records Not Sure as a failure category instead of requiring a move", async () => {
    const user = userEvent.setup();
    vi.mocked(attemptsApi.createAttempt).mockResolvedValue(stubbedAttempt({ failure_category: "not_sure" }));

    render(<RecordAttemptForm boss={boss} onSuccess={vi.fn()} onCancel={vi.fn()} />);

    await user.selectOptions(screen.getByLabelText(/what ended this attempt/i), "__not_sure__");
    await user.click(screen.getByRole("button", { name: /save attempt/i }));

    await waitFor(() =>
      expect(attemptsApi.createAttempt).toHaveBeenCalledWith(
        "genichiro-ashina",
        expect.objectContaining({ failure_move_id: null, failure_category: "not_sure" })
      )
    );
  });

  it("allows saving a failed attempt without picking a failure cause at all", async () => {
    const user = userEvent.setup();
    vi.mocked(attemptsApi.createAttempt).mockResolvedValue(stubbedAttempt({}));

    render(<RecordAttemptForm boss={boss} onSuccess={vi.fn()} onCancel={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: /save attempt/i }));

    await waitFor(() =>
      expect(attemptsApi.createAttempt).toHaveBeenCalledWith(
        "genichiro-ashina",
        expect.objectContaining({ failure_move_id: null, failure_category: null })
      )
    );
  });

  it("shows the backend's error message when saving fails", async () => {
    const user = userEvent.setup();
    vi.mocked(attemptsApi.createAttempt).mockRejectedValue(new ApiError(400, "Phase 5 does not exist"));

    render(<RecordAttemptForm boss={boss} onSuccess={vi.fn()} onCancel={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: /save attempt/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Phase 5 does not exist");
  });

  it("describes each move on hover and shows the chosen move's description", async () => {
    const user = userEvent.setup();
    render(<RecordAttemptForm boss={boss} onSuccess={vi.fn()} onCancel={vi.fn()} />);

    expect(screen.getByRole("option", { name: "Thrust Attack" })).toHaveAttribute("title", "A quick lunge.");
    expect(screen.queryByText("A quick lunge.")).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/what ended this attempt/i), "thrust-attack");

    expect(screen.getByText("A quick lunge.")).toBeInTheDocument();
    expect(screen.getByLabelText(/what ended this attempt/i)).toHaveAccessibleDescription("A quick lunge.");
  });

  it("shows no description for a move without one, or for Other", async () => {
    const user = userEvent.setup();
    render(<RecordAttemptForm boss={boss} onSuccess={vi.fn()} onCancel={vi.fn()} />);
    const cause = screen.getByLabelText(/what ended this attempt/i);

    await user.selectOptions(screen.getByLabelText(/phase reached/i), "2");
    await user.selectOptions(cause, "floating-passage");
    expect(screen.getByRole("option", { name: "Floating Passage" })).not.toHaveAttribute("title");
    expect(document.querySelector(".move-description-hint")).toBeNull();

    await user.selectOptions(cause, "__other__");
    expect(document.querySelector(".move-description-hint")).toBeNull();
  });

  it("describes moves in Chinese in Chinese mode", async () => {
    const user = userEvent.setup();
    render(withLanguage(<RecordAttemptForm boss={boss} onSuccess={vi.fn()} onCancel={vi.fn()} />, "zh"));

    expect(screen.getByRole("option", { name: "突刺攻击" })).toHaveAttribute("title", "快速突进一刺。");
    await user.selectOptions(screen.getByLabelText("这次是被什么打败的？"), "thrust-attack");
    expect(screen.getByText("快速突进一刺。")).toBeInTheDocument();
  });
});
