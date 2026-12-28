import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import MovesetReference from "./MovesetReference";
import { withAuth } from "../auth/testAuth";
import { withLanguage } from "../i18n/testLanguage";
import type { Boss } from "../types";

const boss: Boss = {
  crest: null,
  id: "isshin-sword-saint",
  name: "Isshin, the Sword Saint",
  name_zh: "剑圣 苇名一心",
  game: "sekiro",
  location: "Ashina Reservoir",
  location_zh: null,
  source_name: "Fextralife Sekiro Wiki",
  source_url: "https://sekiroshadowsdietwice.wiki.fextralife.com/Isshin,+the+Sword+Saint",
  phases: [
    {
      phase_number: 1,
      name: "Phase 1",
      name_zh: null,
      moves: [
        {
          id: "dragon-flash",
          name: "Dragon Flash",
          move_type: "ranged",
          description: "Launches a force wave.",
          telegraph: "A glint shows on the hilt.",
          counter: "Deflect the first wave.",
          common_mistakes: "Blocking the waves instead of deflecting them.",
          name_zh: "秘传·龙闪",
          name_zh_source: "wiki",
          name_zh_source_url: "https://wiki.biligame.com/sekiro/dragon-flash",
          has_clip: false,
          clip_same_as: null,
          description_zh: "向下斩击放出一道剑气。",
          telegraph_zh: "刀柄上闪过一道光。",
          counter_zh: "弹开第一道剑气。",
          common_mistakes_zh: "防御剑气而不是弹开。",
          source_name: null,
          source_url: null,
        },
        {
          id: "thrust",
          name: "Thrust",
          move_type: "thrust",
          description: null,
          telegraph: null,
          counter: null,
          common_mistakes: null,
          name_zh: "突刺",
          name_zh_source: "translation",
          name_zh_source_url: null,
          has_clip: false,
          clip_same_as: null,
          description_zh: null,
          telegraph_zh: null,
          counter_zh: null,
          common_mistakes_zh: null,
          source_name: null,
          source_url: null,
        },
      ],
    },
  ],
};

describe("MovesetReference", () => {
  it("shows the telegraph, counter, and common mistake for a move", () => {
    render(<MovesetReference boss={boss} />);

    expect(screen.getByText("Telegraph: A glint shows on the hilt.")).toBeInTheDocument();
    expect(screen.getByText("Counter: Deflect the first wave.")).toBeInTheDocument();
    expect(screen.getByText("Common mistake: Blocking the waves instead of deflecting them.")).toBeInTheDocument();
  });

  it("omits fields a move doesn't have", () => {
    render(<MovesetReference boss={boss} />);

    const thrust = screen.getByText("Thrust").closest("li") as HTMLElement;
    // Only the names: no description, telegraph, counter or common-mistake paragraphs.
    expect(thrust.querySelectorAll("p")).toHaveLength(0);
    expect(thrust.textContent).toBe("Thrust");
  });

  it("links to the boss's data source, which only some descriptions come from", () => {
    render(<MovesetReference boss={boss} />);

    expect(screen.getByText("Some descriptions from:")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Fextralife Sekiro Wiki" })).toHaveAttribute("href", boss.source_url);
  });

  it("labels the boss's data source in Chinese mode", () => {
    render(withLanguage(<MovesetReference boss={boss} />, "zh"));

    expect(screen.getByText("部分描述来自：")).toBeInTheDocument();
  });

  it("shows no source line when the boss has no source", () => {
    render(<MovesetReference boss={{ ...boss, source_name: null, source_url: null }} />);

    expect(screen.queryByText(/descriptions from:/i)).not.toBeInTheDocument();
  });

  it("shows only English in English mode", () => {
    render(<MovesetReference boss={boss} />);

    expect(screen.getByText("Dragon Flash")).toBeInTheDocument();
    expect(screen.queryByText("秘传·龙闪")).not.toBeInTheDocument();
    expect(screen.queryByText(/向下斩击/)).not.toBeInTheDocument();
  });

  it("shows only Chinese in Chinese mode, with one note about translations", () => {
    render(withLanguage(<MovesetReference boss={boss} />, "zh"));

    expect(screen.getByRole("heading", { name: "Boss 招式" })).toBeInTheDocument();
    expect(screen.getByText("向下斩击放出一道剑气。")).toBeInTheDocument();
    expect(screen.getByText("前摇：刀柄上闪过一道光。")).toBeInTheDocument();
    expect(screen.getByText("常见失误：防御剑气而不是弹开。")).toBeInTheDocument();
    expect(screen.queryByText("Dragon Flash")).not.toBeInTheDocument();
    expect(screen.queryByText(/Launches a force wave/)).not.toBeInTheDocument();
    expect(screen.getAllByText(/大多由本站译自/)).toHaveLength(1);
  });

  it("links a Chinese name taken from a wiki to its page, and leaves translations unlinked", () => {
    render(withLanguage(<MovesetReference boss={boss} />, "zh"));

    expect(screen.getByRole("link", { name: "秘传·龙闪" })).toHaveAttribute(
      "href",
      "https://wiki.biligame.com/sekiro/dragon-flash"
    );
    expect(screen.getByText("突刺")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "突刺" })).not.toBeInTheDocument();
  });

  it("links a move's own source when it differs from the boss's", () => {
    const withMoveSource: Boss = {
      ...boss,
      phases: [
        {
          ...boss.phases[0],
          moves: [
            {
              ...boss.phases[0].moves[1],
              source_name: "Fandom Sekiro Wiki",
              source_url: "https://sekiro-shadows-die-twice.fandom.com/wiki/Example",
            },
          ],
        },
      ],
    };
    render(<MovesetReference boss={withMoveSource} />);

    expect(screen.getByText("Source for this move:")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Fandom Sekiro Wiki" })).toHaveAttribute(
      "href",
      "https://sekiro-shadows-die-twice.fandom.com/wiki/Example"
    );
  });

  it("gives each move an anchor at its first appearance, for the fight report's links", () => {
    const { container } = render(withLanguage(<MovesetReference boss={boss} />, "en"));
    const anchored = Array.from(container.querySelectorAll("li[id]")).map((li) => li.id);
    expect(new Set(anchored).size).toBe(anchored.length);
    expect(anchored.length).toBeGreaterThan(0);
    expect(anchored.every((id) => id.startsWith("move-"))).toBe(true);
  });
});

describe("MovesetReference clips", () => {
  // Dragon Flash has its own clip; Thrust shows another move's (as Tomoe Genichiro's moves show castle Genichiro's)
  const clipped: Boss = {
    ...boss,
    phases: boss.phases.map((p) => ({
      ...p,
      moves: p.moves.map((m) =>
        m.id === "dragon-flash"
          ? { ...m, has_clip: true }
          : { ...m, has_clip: true, clip_same_as: "genichiro-ashina/perilous-thrust" }
      ),
    })),
  };
  const item = (name: string) => screen.getByText(name).closest("li") as HTMLElement;

  it("is not offered to a visitor", () => {
    render(<MovesetReference boss={clipped} />);
    expect(screen.queryByRole("button", { name: "Watch the move" })).not.toBeInTheDocument();

    render(withAuth(<MovesetReference boss={clipped} />, { user: null }));
    expect(screen.queryByRole("button", { name: "Watch the move" })).not.toBeInTheDocument();
  });

  it("opens a muted, looping clip on demand for a logged-in user and closes it again", () => {
    render(withAuth(<MovesetReference boss={clipped} />));
    const flash = item("Dragon Flash");
    expect(flash.querySelector("video")).toBeNull();

    fireEvent.click(within(flash).getByRole("button", { name: "Watch the move" }));
    const video = flash.querySelector("video") as HTMLVideoElement;
    expect(video).toHaveAttribute("src", "/api/bosses/isshin-sword-saint/moves/dragon-flash/clip");
    expect(video.muted).toBe(true);
    expect(video.loop).toBe(true);
    expect(within(flash).getByRole("button", { name: "Hide the clip" })).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(within(flash).getByRole("button", { name: "Hide the clip" }));
    expect(flash.querySelector("video")).toBeNull();
  });

  it("offers no clip for a move without one", () => {
    const one: Boss = {
      ...clipped,
      phases: clipped.phases.map((p) => ({ ...p, moves: p.moves.map((m) => (m.id === "thrust" ? { ...m, has_clip: false, clip_same_as: null } : m)) })),
    };
    render(withAuth(<MovesetReference boss={one} />));
    expect(within(item("Thrust")).queryByRole("button")).not.toBeInTheDocument();
    expect(within(item("Dragon Flash")).getByRole("button", { name: "Watch the move" })).toBeInTheDocument();
  });

  it("says when a move shows castle Genichiro's phase-3 clip, in either language", () => {
    render(withLanguage(withAuth(<MovesetReference boss={clipped} />), "zh"));
    expect(within(item("突刺")).getByText("该招式和天守阁弦一郎三阶段相同")).toBeInTheDocument();
    expect(within(item("秘传·龙闪")).queryByText("该招式和天守阁弦一郎三阶段相同")).not.toBeInTheDocument();
    expect(within(item("突刺")).getByRole("button", { name: "看动作" })).toBeInTheDocument();
  });

  it("says when the clip cannot be played", () => {
    render(withAuth(<MovesetReference boss={clipped} />));
    const flash = item("Dragon Flash");
    fireEvent.click(within(flash).getByRole("button", { name: "Watch the move" }));
    fireEvent.error(flash.querySelector("video") as HTMLVideoElement);
    expect(within(flash).getByText("The clip could not be played.")).toBeInTheDocument();
  });
});
