import { describe, expect, it } from "vitest";
import { makeTranslate } from "../i18n/language";
import type { FightHit, MoveHitCount } from "../types";
import { distributionText, hitNumbers, responseLabel, responseText, RESPONSES, someHidden, someInferred } from "./hits";

const en = makeTranslate("en");
const zh = makeTranslate("zh");

function hit(id: string, extra: Partial<FightHit> = {}): FightHit {
  return {
    id, occurrence_id: "o1", failure_id: null, number: 1, animation: 3000, kind: "attack", phase: 1, start_s: 1,
    end_s: 1.2, contact_s: 1.1, source: "verdict", response: "deflect", tool: null, outcomes: ["contact"],
    press_anim: null, press_s: null, press_window: null, repress: null, flags: [], ...extra,
  };
}

function counts(responses: Record<string, number>, sources: Record<string, number>): MoveHitCount {
  return { move_id: "floating-passage", hits: 2, responses, outcomes: { contact: 2 }, sources, failures: 0, caught: 2,
           touched: 0, missed: 0, struck: 0, rows: [] };
}

describe("hits", () => {
  it("lists counts in the pages' order, keys it does not know last, each count kept with its label", () => {
    const text = distributionText({ other: 1, dodge: 2, deflect: 6, zz_new: 1, guard: 0 }, RESPONSES, responseLabel, en);
    expect(text).toBe("Deflect\u00a06, Step dodge\u00a02, Other\u00a01, zz_new\u00a01");
    expect(distributionText({ guard: 2, deflect: 6 }, RESPONSES, responseLabel, zh)).toBe("弹开\u00a06、格挡\u00a02");
  });

  it("numbers the strikes and the shots of each occurrence apart", () => {
    const numbers = hitNumbers([
      hit("a"), hit("b", { kind: "bullet" }), hit("c"), hit("d", { occurrence_id: "o2" }), hit("e", { kind: "bullet" }),
    ]);
    expect(Object.fromEntries(numbers)).toEqual({ a: 1, b: 1, c: 2, d: 1, e: 2 });
  });

  it("names what a response rests on unless it is the game's verdict, and gives nothing for a hidden one", () => {
    expect(responseText(hit("a"), en)).toBe("Deflect");
    expect(responseText(hit("b", { source: "inferred", response: "jump" }), en)).toBe("Jump (inferred)");
    expect(responseText(hit("c", { source: "unverified", response: "unclear" }), zh)).toBe("看不出来（待核）");
    expect(responseText(hit("d", { source: "inferred", response: null }), en)).toBeNull();
  });

  it("tells a viewer's hidden responses from an administrator's inferred ones", () => {
    const tester = [hit("a"), hit("b", { source: "inferred", response: null })];
    expect(someHidden(tester, [])).toBe(true);
    expect(someInferred(tester, [])).toBe(false);
    expect(someHidden([], [counts({ deflect: 1, other: 1 }, { verdict: 1, other: 1 })])).toBe(true);
    expect(someInferred([], [counts({ deflect: 1, other: 1 }, { verdict: 1, other: 1 })])).toBe(false);

    const admin = [hit("a"), hit("b", { source: "inferred", response: "jump" })];
    expect(someHidden(admin, [])).toBe(false);
    expect(someInferred(admin, [])).toBe(true);
    expect(someInferred([], [counts({ deflect: 1, unclear: 1 }, { verdict: 1, unverified: 1 })])).toBe(true);
    expect(someInferred([hit("a")], [counts({ deflect: 2 }, { verdict: 2 })])).toBe(false);
  });
});
