import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import PracticeSuggestions from "./PracticeSuggestions";
import { genichiroWithCounter } from "../api/testRecordings";
import { withLanguage } from "../i18n/testLanguage";
import type { Language } from "../i18n/language";
import type { BossPractice, Recommendation } from "../types";

function rec(overrides: Partial<Recommendation> = {}): Recommendation {
  return {
    move_id: "hawk-shot",
    occurrences: 34,
    failed: 5,
    unhandled: 0,
    perfect: 3,
    guarded: 2,
    avoided: 1,
    out_of_reach: 0,
    success: 6,
    denominator: 11,
    rate: 6 / 11,
    focus: { kind: "shot", number: 2, count: 3 },
    focus_response: { response: "deflect", source: "verdict", count: 2 },
    ...overrides,
  };
}

/** Floating Passage: every occurrence counted, failures mostly at Strike 5 with an inferred step dodge. Hawk Shot: 11
 * of 34 counted, the failures mostly at Shot 2, and the moveset says how to deal with it. */
function practice(overrides: Partial<BossPractice> = {}): BossPractice {
  return {
    boss_id: "genichiro-ashina",
    rule: "m7-e-v2",
    fights: 4,
    failures_without_strike: 0,
    moves: [],
    recommendations: [
      rec({
        move_id: "floating-passage", occurrences: 20, failed: 9, unhandled: 1, perfect: 10, guarded: 0, avoided: 0,
        success: 10, denominator: 20, rate: 0.5, focus: { kind: "strike", number: 5, count: 6 },
        focus_response: { response: "dodge", source: "inferred", count: 4 },
      }),
      rec(),
    ],
    ...overrides,
  };
}

function renderSuggestions(
  props: Partial<Parameters<typeof PracticeSuggestions>[0]> = {},
  language: Language = "en"
) {
  return render(
    withLanguage(
      <MemoryRouter>
        <PracticeSuggestions
          bossIds={["genichiro-ashina"]}
          practice={[practice()]}
          failed={false}
          bosses={{ "genichiro-ashina": genichiroWithCounter }}
          {...props}
        />
      </MemoryRouter>,
      language
    )
  );
}

/** Each suggestion's lines, in order (no-break spaces read as spaces). */
function suggestions(): string[][] {
  return screen
    .getAllByRole("listitem")
    .map((li) => Array.from(li.querySelectorAll("p")).map((p) => (p.textContent ?? "").replace(/\u00a0/g, " ")));
}

describe("PracticeSuggestions", () => {
  afterEach(cleanup);

  it("lists the moves to practise first, each fact only when it reached its threshold", () => {
    renderSuggestions();

    expect(screen.getByRole("heading", { level: 2, name: "Practice Suggestions (Admins Only)" })).toBeInTheDocument();
    expect(screen.getByText(/^Ranked by failures; only moves with at least 5 successes and failures together/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Genichiro Ashina" })).toBeInTheDocument();
    expect(screen.getByText("Based on 4 fights with the per-strike analysis.")).toBeInTheDocument();
    expect(suggestions()).toEqual([
      [
        "Floating Passage",
        "Came 20 times, failed 9.",
        "Handled 50% (10 of 20): 10 perfect; 9 failed, 1 unhandled.",
        "More than half of the failures were at Strike 5 (6 of 9).",
        "Your response there: Step dodge (inferred), 4 of 6.",
      ],
      [
        "Hawk Shot",
        "Came 34 times (11 counted in the rate), failed 5.",
        "Handled 55% (6 of 11): 3 perfect, 2 guarded, 1 avoided (inferred); 5 failed.",
        "More than half of the failures were at Shot 2 (3 of 5).",
        "Your response there: Deflect (game verdict), 2 of 3.",
        "Counter (moveset): Interrupt it as it starts.",
      ],
    ]);
    expect(screen.getByRole("link", { name: "Hawk Shot" })).toHaveAttribute("href", expect.stringContaining("hawk-shot"));
  });

  it("says it in Chinese", () => {
    renderSuggestions({}, "zh");

    expect(screen.getByRole("heading", { level: 2, name: "练习建议（仅管理员）" })).toBeInTheDocument();
    expect(screen.getByText(/^按失手次数排，只排成功加失手至少 5 次的招/)).toBeInTheDocument();
    expect(screen.getByText("依据：4 场有逐击分析的战斗。")).toBeInTheDocument();
    expect(suggestions()).toEqual([
      [
        "绝技·飞渡浮舟",
        "来了 20 次，失手 9 次。",
        "化解率 50%（10/20）：完美 10；失手 9、未化解 1。",
        "失手过半在第 5 下（6/9）。",
        "那一下的应对：垫步（推断），4/6。",
      ],
      [
        "鹰射",
        "来了 34 次（11 次计入化解率），失手 5 次。",
        "化解率 55%（6/11）：完美 3、格挡 2、躲开 1（推断）；失手 5。",
        "失手过半在第 2 发（3/5）。",
        "那一发的应对：弹开（游戏判定），2/3。",
        "应对（招式表）：在起手时打断。",
      ],
    ]);
  });

  it("leaves out the focus, its response and every tier that did not reach a threshold", () => {
    renderSuggestions({
      practice: [
        practice({
          recommendations: [
            rec({ move_id: "counter-slash", occurrences: 5, failed: 5, perfect: 0, guarded: 0, avoided: 0, success: 0,
                  denominator: 5, rate: 0, focus: null, focus_response: null }),
            rec({ occurrences: 12, perfect: 0, guarded: 0, avoided: 0, out_of_reach: 4, success: 4, denominator: 9,
                  rate: 4 / 9, focus: { kind: "shot", number: 1, count: 5 }, focus_response: null }),
          ],
        }),
      ],
    });

    expect(suggestions()).toEqual([
      ["Counter Slash", "Came 5 times, failed 5.", "Handled 0% (0 of 5): 5 failed."],
      [
        "Hawk Shot",
        "Came 12 times (9 counted in the rate), failed 5.",
        "Handled 44% (4 of 9): 4 out of reach; 5 failed.",
        "More than half of the failures were at Shot 1 (5 of 5).",
        "Counter (moveset): Interrupt it as it starts.",
      ],
    ]);
  });

  it("says when no move qualifies, and when a boss's fights all predate the per-strike analysis", () => {
    renderSuggestions({
      bossIds: ["genichiro-ashina", "owl-father"],
      practice: [practice({ fights: 1, recommendations: [] })],
    });

    const genichiro = screen.getByRole("heading", { name: "Genichiro Ashina" }).parentElement!;
    expect(within(genichiro).getByText("Based on 1 fight with the per-strike analysis.")).toBeInTheDocument();
    expect(
      within(genichiro).getByText("No move has 5 successes and failures together yet, so there is no suggestion.")
    ).toBeInTheDocument();
    // no boss data loaded for it: the boss's id stands in for its name
    const owl = screen.getByRole("heading", { name: "owl-father" }).parentElement!;
    expect(within(owl).getByText("No fight with the per-strike analysis yet, so there is no suggestion.")).toBeInTheDocument();
    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
  });

  it("says while it loads and when it cannot be loaded", () => {
    const { rerender } = renderSuggestions({ practice: null });
    expect(screen.getByText("Loading the practice suggestions…")).toBeInTheDocument();
    expect(screen.queryByText(/^Ranked by failures/)).toBeNull();

    rerender(
      withLanguage(
        <MemoryRouter>
          <PracticeSuggestions bossIds={["genichiro-ashina"]} practice={null} failed={true} bosses={{}} />
        </MemoryRouter>,
        "en"
      )
    );
    expect(screen.getByRole("alert")).toHaveTextContent("The practice suggestions could not be loaded.");
  });
});
