import type { Fight, FightHit, FightReport } from "../types";

/** Fights the companion app sent, for the fight pages' tests (moves of testRecordings' small Genichiro moveset). */
export function makeFight(overrides: Partial<Fight> = {}): Fight {
  return {
    id: "3",
    boss_id: "genichiro-ashina",
    status: "done",
    reject_code: null,
    started_at: "2026-11-30T02:31:13Z",
    duration_s: 237.4,
    won: true,
    phase_reached: 3,
    from_log_start: false,
    app_version: "0.1.0",
    game_version: "1.06",
    analysis_version: "log-v1",
    created_at: "2026-11-30T02:35:20Z",
    processed_at: "2026-11-30T02:35:23Z",
    video_status: null,
    video_reject_code: null,
    ...overrides,
  };
}

/** Floating Passage came twice and hit once (a hit); Hawk Shot came once and killed; one occurrence not certain. */
export function makeFightReport(fight: Partial<Fight> = {}): FightReport {
  return {
    fight: makeFight(fight),
    failures: [
      {
        id: "1", time_s: 31.4, type: "damage", phase: 1, sure: true, move_id: "floating-passage",
        candidates: [{ move_id: "floating-passage", score: 1 }], events: [{ type: "damage", time_s: 31.4 }],
        has_clip: false, clip_start_s: null, hit_ids: [],
      },
      {
        id: "2", time_s: 95.2, type: "death", phase: 2, sure: true, move_id: "hawk-shot",
        candidates: [{ move_id: "hawk-shot", score: 1 }],
        events: [{ type: "damage", time_s: 95.2 }, { type: "death", time_s: 95.2 }],
        has_clip: false, clip_start_s: null, hit_ids: [],
      },
    ],
    occurrences: [
      { id: "10", start_s: 12.0, end_s: 14.1, first_damage_s: 13.0, phase: 1, move_id: "floating-passage", candidates: [], hit: false },
      { id: "11", start_s: 30.2, end_s: 32.5, first_damage_s: 31.0, phase: 1, move_id: "floating-passage", candidates: [], hit: true },
      { id: "12", start_s: 60.0, end_s: 61.0, first_damage_s: 60.5, phase: 2, move_id: null, candidates: ["counter-slash", "hawk-shot"], hit: false },
      { id: "13", start_s: 94.0, end_s: 95.9, first_damage_s: 95.0, phase: 2, move_id: "hawk-shot", candidates: [], hit: true },
    ],
    by_move: [
      { move_id: "hawk-shot", came: 1, hit: 1, damage: 0, posture_break: 0, death: 1 },
      { move_id: "floating-passage", came: 2, hit: 1, damage: 1, posture_break: 0, death: 0 },
    ],
    uncertain_occurrences: 1,
    uncertain_failures: 0,
    // analysed with log-v1, before the per-hit analysis (M8): no hits to show
    hits_analyzed: false,
    hits: [],
    by_move_hits: [],
  };
}

function hit(overrides: Partial<FightHit> & Pick<FightHit, "id" | "occurrence_id">): FightHit {
  return {
    failure_id: null, number: 1, animation: 3068, kind: "attack", phase: 1, start_s: 0, end_s: 0, contact_s: null,
    source: "verdict", response: "deflect", tool: null, outcomes: ["contact"], press_anim: 50203000, press_s: 0.1,
    press_window: true, repress: null, flags: [], ...overrides,
  };
}

/** The same fight with its strikes (M8), as a player who is not an administrator gets it: Floating Passage's second
 * occurrence deflected, then guarded at a cost (failure 1); the shot of Hawk Shot that killed, whose response the
 * program inferred and does not send (failure 2). With `admin`, as an administrator gets it: that response too. */
export function makeHitsReport(admin = false): FightReport {
  const report = makeFightReport();
  const shot = admin
    ? { source: "inferred" as const, response: "jump", press_anim: null, press_s: null, press_window: null }
    : { source: "inferred" as const, response: null, press_anim: null, press_s: null, press_window: null };
  return {
    ...report,
    failures: [
      { ...report.failures[0], hit_ids: ["21"] },
      { ...report.failures[1], hit_ids: ["22"] },
    ],
    hits_analyzed: true,
    hits: [
      hit({ id: "20", occurrence_id: "11", number: 1, start_s: 30.8, end_s: 31.0, contact_s: 30.95 }),
      hit({ id: "21", occurrence_id: "11", number: 2, start_s: 31.3, end_s: 31.5, contact_s: 31.4, failure_id: "1",
            response: "guard", outcomes: ["damage"] }),
      hit({ id: "22", occurrence_id: "13", animation: 3044, kind: "bullet", phase: 2, start_s: 94.9, end_s: 94.95,
            contact_s: 95.2, failure_id: "2", outcomes: ["damage", "death"], ...shot }),
    ],
    by_move_hits: [
      { move_id: "hawk-shot", hits: 1, responses: admin ? { jump: 1 } : { other: 1 }, outcomes: { damage: 1, death: 1 },
        sources: admin ? { inferred: 1 } : { other: 1 }, failures: 1, caught: 0, touched: 0, missed: 0, struck: 1,
        rows: admin ? [{ response: "jump", source: "inferred", caught: 0, touched: 0, missed: 0, struck: 1 }] : [] },
      { move_id: "floating-passage", hits: 2, responses: { deflect: 1, guard: 1 }, outcomes: { contact: 1, damage: 1 },
        sources: { verdict: 2 }, failures: 1, caught: 1, touched: 0, missed: 0, struck: 1,
        rows: admin
          ? [{ response: "deflect", source: "verdict", caught: 1, touched: 0, missed: 0, struck: 0 },
             { response: "guard", source: "verdict", caught: 0, touched: 0, missed: 0, struck: 1 }]
          : [] },
    ],
  };
}
