export type AttemptResult = "failed" | "victory";

export type FailureCategory = "not_sure" | "other";

export interface BossMove {
  id: string;
  name: string;
  move_type: string;
  description: string | null;
  telegraph: string | null;
  counter: string | null;
  common_mistakes: string | null;
  /** Chinese versions of the text above: translations of the sourced English text. */
  description_zh: string | null;
  telegraph_zh: string | null;
  counter_zh: string | null;
  common_mistakes_zh: string | null;
  /** Set only when this move's data comes from a different page than the boss's source. */
  source_name: string | null;
  source_url: string | null;
  /** Chinese name: from a Chinese wiki ("wiki", see name_zh_source_url) or a translation. */
  name_zh: string | null;
  name_zh_source: ChineseNameSource | null;
  name_zh_source_url: string | null;
  /** Whether a logged-in user can watch the move's clip (api/bosses.ts moveClipUrl); move clips, owner 2026-12-27. */
  has_clip: boolean;
  /** The move whose clip this one shows, as "<boss>/<move>": Tomoe Genichiro's moves show castle Genichiro's. */
  clip_same_as: string | null;
}

export type ChineseNameSource = "wiki" | "translation";

export interface BossPhase {
  phase_number: number;
  name: string;
  name_zh: string | null;
  moves: BossMove[];
}

export interface Boss {
  id: string;
  name: string;
  name_zh: string | null;
  game: string;
  location: string;
  location_zh: string | null;
  phases: BossPhase[];
  source_name: string | null;
  source_url: string | null;
  /** The one character in the boss's crest (visual style B); null until the owner picks it. */
  crest: string | null;
}

export interface BossSummary {
  id: string;
  name: string;
  name_zh: string | null;
  location: string;
  location_zh: string | null;
  crest: string | null;
}

export interface Attempt {
  id: string;
  boss_id: string;
  timestamp: string;
  result: AttemptResult;
  phase_reached: number;
  failure_move_id: string | null;
  failure_category: FailureCategory | null;
  notes: string;
}

export interface CreateAttemptRequest {
  result: AttemptResult;
  phase_reached: number | null;
  failure_move_id: string | null;
  failure_category: FailureCategory | null;
  notes: string;
}

export interface RecentAnalytics {
  /** How many recent attempts were requested. */
  window_size: number;
  /** How many attempts the window actually covers; fewer than window_size early on. */
  total_attempts: number;
  main_bottleneck_phase: number | null;
  most_common_failure_move: string | null;
  failure_by_phase: Record<string, number>;
  failure_by_move: Record<string, number>;
}

/** Top-level statistics cover the full attempt history; `recent` covers the latest attempts. */
export interface BossAnalytics {
  total_attempts: number;
  defeated: boolean;
  best_phase: number | null;
  main_bottleneck_phase: number | null;
  most_common_failure_move: string | null;
  failure_by_phase: Record<string, number>;
  failure_by_move: Record<string, number>;
  /** Attempts up to and including the first victory; null if never defeated. */
  attempts_until_first_victory: number | null;
  recent: RecentAnalytics;
}

export interface ProgressionPoint {
  /** 1 for the boss's first attempt, counting up chronologically. */
  attempt_number: number;
  attempt_id: string;
  timestamp: string;
  result: AttemptResult;
  phase_reached: number;
  failure_move_id: string | null;
}

export interface BossComparisonRow {
  id: string;
  name: string;
  name_zh: string | null;
  total_phases: number;
  attempts: number;
  best_phase: number | null;
  defeated: boolean;
  attempts_until_first_victory: number | null;
  last_attempt_at: string | null;
}

export interface RecentAttempt {
  attempt_id: string;
  boss_id: string;
  boss_name: string;
  timestamp: string;
  result: AttemptResult;
  phase_reached: number;
  failure_move_id: string | null;
  failure_move_name: string | null;
  failure_move_name_zh: string | null;
  boss_name_zh: string | null;
  failure_category: FailureCategory | null;
}

export interface SekiroAnalytics {
  total_bosses: number;
  bosses_attempted: number;
  bosses_defeated: number;
  total_attempts: number;
  /** Boss ids with the most attempts; more than one when tied. */
  most_practiced_bosses: string[];
  /** The highest attempts_until_first_victory among defeated bosses. */
  most_attempts_to_defeat: number | null;
  /** Defeated boss ids whose first victory took most_attempts_to_defeat attempts. */
  bosses_requiring_most_attempts: string[];
  recent_window_days: number;
  attempts_in_recent_window: number;
  /** Newest first, across all bosses. */
  recent_attempts: RecentAttempt[];
  bosses: BossComparisonRow[];
}

export interface User {
  id: string;
  username: string;
  /** Interface language saved in the account; null until the user picks one. */
  preferred_language: "en" | "zh" | null;
  /** May open every user's recordings and reports, read-only; set only on the server. */
  is_admin: boolean;
}

export interface Credentials {
  username: string;
  password: string;
}

/** Where an uploaded recording is: checked, then analysed (or rejected), see backend app/worker/jobs.py. */
export type RecordingStatus = "uploaded" | "checking" | "rejected" | "queued" | "processing" | "done" | "failed";

export interface Recording {
  id: string;
  boss_id: string;
  filename: string;
  status: RecordingStatus;
  /** Why it was rejected, as a code the frontend translates. */
  reject_code: string | null;
  /** 0 to 1 while it is being analysed. */
  progress: number;
  size_bytes: number;
  /** Known once the worker has checked the video. */
  duration_s: number | null;
  width: number | null;
  height: number | null;
  /** Below the recommended 1080p: analysed, but fewer failures get a sure move. */
  low_resolution: boolean;
  /** Frames per second, known once the worker has checked the video. */
  fps: number | null;
  /** A frame rate the attribution has not been measured at (anything but 60): its results are for reference only. */
  unvalidated_frame_rate: boolean;
  created_at: string;
  processed_at: string | null;
}

export type RecordingFailureType = "damage" | "posture_break" | "death";

export interface MoveCandidate {
  move_id: string;
  score: number;
}

export interface RecordingFailure {
  id: string;
  time_s: number;
  type: RecordingFailureType;
  phase: number;
  /** The move is named only when the system is sure of it; otherwise the candidates say what it might be. */
  sure: boolean;
  move_id: string | null;
  candidates: MoveCandidate[];
  events: { type: RecordingFailureType; time_s: number }[];
  has_clip: boolean;
  /** Where the clip starts in the video, in seconds (null without a clip). */
  clip_start_s: number | null;
}

/** Failure counts per move from the sure answers: not success rates, how often each move came is unknown. */
export interface MoveFailureCount {
  move_id: string;
  damage: number;
  posture_break: number;
  death: number;
  total: number;
}

export interface RecordingReport {
  recording: Recording;
  failures: RecordingFailure[];
  by_move: MoveFailureCount[];
  /** Failures whose move the system is not sure of. */
  uncertain: number;
}

/** A recording in the read-only admin view: whose it is, and the worker's error when it failed. */
export interface AdminRecording extends Recording {
  owner: string;
  error: string | null;
}

export interface AdminRecordingReport extends RecordingReport {
  owner: string;
}

/** A connection token of the companion app as the companion page lists it: never the token itself. */
export interface CompanionToken {
  id: string;
  created_at: string;
  last_used_at: string | null;
  revoked: boolean;
}

/** A token just created: the only time the token itself is shown. */
export interface NewCompanionToken extends CompanionToken {
  token: string;
}

export interface CompanionVersion {
  min_version: string;
  /** Where the app is downloaded; null until the deployment sets it. */
  download_url: string | null;
}

/** Where an uploaded fight log is, see backend app/worker/jobs.py. */
export type FightStatus = "queued" | "processing" | "rejected" | "done" | "failed";

/** A fight the companion app logged from the game's memory and uploaded. */
export interface Fight {
  id: string;
  boss_id: string;
  status: FightStatus;
  reject_code: string | null;
  /** When the fight started, by the player's clock. */
  started_at: string | null;
  duration_s: number | null;
  won: boolean | null;
  phase_reached: number | null;
  /** The app was started after the fight had begun, so its start is missing. */
  from_log_start: boolean | null;
  app_version: string;
  game_version: string;
  analysis_version: string | null;
  created_at: string;
  processed_at: string | null;
  /** The recording attached for clips: being matched, attached (clips cut), rejected or failed; null when none. */
  video_status: FightVideoStatus | null;
  /** Why it was rejected: its format (as a recording upload's reject codes), not_this_fight or too_few_hits. */
  video_reject_code: string | null;
}

export type FightVideoStatus = "uploaded" | "aligning" | "attached" | "rejected" | "failed";

export interface FightFailure {
  id: string;
  /** Seconds into the fight. */
  time_s: number;
  type: RecordingFailureType;
  phase: number;
  sure: boolean;
  move_id: string | null;
  candidates: MoveCandidate[];
  events: { type: RecordingFailureType; time_s: number }[];
  /** A clip cut from the attached recording, and where it starts in fight time. */
  has_clip: boolean;
  clip_start_s: number | null;
  /** The hits its events fall to (M8); empty for a fight without the per-hit analysis. */
  hit_ids: string[];
}

/** One time a move came (it reached its damage window): its move when certain, else the moves it could be. */
export interface FightOccurrence {
  id: string;
  start_s: number;
  end_s: number;
  first_damage_s: number;
  phase: number;
  move_id: string | null;
  candidates: string[];
  /** One of the fight's failures fell inside it with the same move. */
  hit: boolean;
}

/** How often a move came and hit, and the failures it caused: both counts are observed in the game's memory. */
export interface MoveCount {
  move_id: string;
  came: number;
  hit: number;
  damage: number;
  posture_break: number;
  death: number;
}

/** What a hit's response rests on: the game's own verdict (deflect, guard, Mikiri, lightning reversal), an inference
 * from what Wolf last began, or not enough evidence (research/failure_attribution/plan_m8_product.md section 3.2). */
export type HitSource = "verdict" | "inferred" | "unverified";

/** One hit of a companion-app fight (M8): a damage window a move occurrence reached, Wolf's response and its outcomes.
 * For a viewer who is not an administrator, no hit has a tool, press, re-press basis or flags, and an inferred or
 * unverified hit has no response either (the owner's decisions of 2026-12-21 and 2026-12-25); its outcomes always
 * come. */
export interface FightHit {
  id: string;
  occurrence_id: string;
  /** The failure its events fall to; null when it caused none. */
  failure_id: string | null;
  /** Its place among the hits of its animation, from 1. */
  number: number;
  animation: number;
  /** A bullet's start_s is when it was fired. */
  kind: "attack" | "bullet";
  phase: number;
  start_s: number;
  end_s: number;
  /** When it met Wolf; null when it did not. */
  contact_s: number | null;
  source: HitSource;
  response: string | null;
  tool: number | null;
  /** damage, posture_break, death, both_recoil; or contact; or no_contact. */
  outcomes: string[];
  /** Wolf's guard behind it: the guard-raise animation, seconds from the press, whether its deflect window was open. */
  press_anim: number | null;
  press_s: number | null;
  press_window: boolean | null;
  repress: string | null;
  flags: string[];
}

/** The hits of a move's occurrences (M8), apart from MoveCount; move_id null: occurrences whose move is not certain.
 * responses and sources lump the inferred and unverified ones as "other" for a viewer who is not an administrator. */
/** One response among a move's hits with the results of those hits (owner, 2026-12-26): an administrator's only. */
export interface MoveHitRow {
  response: string;
  source: HitSource;
  caught: number;
  touched: number;
  missed: number;
  struck: number;
}

export interface MoveHitCount {
  move_id: string | null;
  hits: number;
  responses: Record<string, number>;
  outcomes: Record<string, number>;
  sources: Record<string, number>;
  /** The failures these hits fall to, each counted once. */
  failures: number;
  /** Each hit's result, the bar of the strikes table (owner, 2026-12-26); they add up to hits. caught: the game settled
   * it and it fell to no failure; touched: it met Wolf at no cost with no settled verdict; missed: it never met him;
   * struck: it fell to a failure. */
  caught: number;
  touched: number;
  missed: number;
  struck: number;
  /** Each response with the results of its hits; an administrator's only, empty for anyone else. */
  rows: MoveHitRow[];
}

export interface FightReport {
  fight: Fight;
  failures: FightFailure[];
  occurrences: FightOccurrence[];
  by_move: MoveCount[];
  uncertain_occurrences: number;
  uncertain_failures: number;
  /** False for a fight analysed before the per-hit analysis (no hits to show); true otherwise, even with no hit. */
  hits_analyzed: boolean;
  hits: FightHit[];
  by_move_hits: MoveHitCount[];
}

export interface FailureTypeCounts {
  damage: number;
  posture_break: number;
  death: number;
}

/** All of the user's analysed fights against one boss, added up the way a fight report counts one fight. */
export interface FightSummary {
  boss_id: string;
  fights: number;
  won: number;
  first_at: string | null;
  last_at: string | null;
  by_move: MoveCount[];
  uncertain_occurrences: number;
  // failures whose move is not certain, by kind
  uncertain_failures: FailureTypeCounts;
  /** Of these fights, how many had the per-hit analysis; by_move_hits counts theirs only. */
  hits_fights: number;
  by_move_hits: MoveHitCount[];
}

/** The analysis's own checks of a fight, for the admin view: plays cut before their damage window, lightning reversals
 * that cost HP (not failures), and chain-check mismatches (a sign something was misread). */
interface FightChecks {
  error: string | null;
  cut_plays: number | null;
  reversals: number | null;
  chain_mismatches: number | null;
  /** The attached recording: video time = fight time + offset; how many HP drops lined up; the worker's error. */
  video_offset_s: number | null;
  video_matched: number | null;
  video_error: string | null;
}

/** A fight in the read-only admin view: whose it is and the analysis's checks. */
export interface AdminFight extends Fight, FightChecks {
  owner: string;
  size_bytes: number;
}

/** A user's analysed recordings of one boss, added up: failure counts only, since a recording does not say how often
 * each move came. */
export interface RecordingsSummary {
  boss_id: string;
  recordings: number;
  first_at: string | null;
  last_at: string | null;
  by_move: MoveFailureCount[];
  uncertain: number;
}

/** A user in the admin view, to pick whose summary to read. */
export interface AdminUser {
  id: string;
  username: string;
  is_admin: boolean;
  recordings: number;
  fights: number;
}

/** One user's data for the admin: fights (with move occurrences) and recordings (failure counts only), apart. */
export interface AdminUserSummary {
  user_id: string;
  username: string;
  fights: FightSummary[];
  recordings: RecordingsSummary[];
}

/** A log the companion app sent for the administrator (app 0.2.1). */
export interface AdminCompanionLog {
  id: string;
  owner: string;
  app_version: string;
  size_bytes: number;
  created_at: string;
}

export interface AdminFightReport extends FightReport, FightChecks {
  owner: string;
}

/** A place in a move occurrence as the site numbers it: Strike n or Shot n, counted apart (utils/hits.ts). */
export interface StrikePosition {
  kind: "strike" | "shot";
  number: number;
  count: number;
}

/** What Wolf did on the first strike that caused a failure, at one place, and what that rests on. A failure whose first
 * cause has no certain place has neither: kind, number and response null, source unverified. */
export interface PositionResponse {
  kind: "strike" | "shot" | null;
  number: number | null;
  response: string | null;
  source: "verdict" | "inferred" | "unverified";
  count: number;
}

/** One move's occurrences by M7 (research/failure_attribution/plan_m7.md): move_id null for the occurrences whose move
 * is not certain. */
export interface MovePractice {
  move_id: string | null;
  occurrences: number;
  m6_hits: number;
  counts: Record<string, number>;
  success: number;
  denominator: number;
  rate: number | null;
  positions: StrikePosition[];
  unknown_positions: number;
  focus: StrikePosition | null;
  responses: PositionResponse[];
}

/** The response on the focus strike that holds a strict majority of the failures there (count of focus.count). */
export interface FocusResponse {
  response: string;
  source: "verdict" | "inferred";
  count: number;
}

/** A move to practise first, with only the facts that reach their thresholds (plan_m7.md, D2-D4 and D8): success =
 * perfect + guarded + avoided (inferred) + out_of_reach, denominator = success + failed + unhandled. */
export interface Recommendation {
  move_id: string;
  occurrences: number;
  failed: number;
  unhandled: number;
  perfect: number;
  guarded: number;
  avoided: number;
  out_of_reach: number;
  success: number;
  denominator: number;
  rate: number;
  focus: StrikePosition | null;
  focus_response: FocusResponse | null;
}

/** M7 of one boss's fights with the per-hit analysis: an administrator's only for now (plan_m7.md, D6). */
export interface BossPractice {
  boss_id: string;
  rule: string;
  fights: number;
  failures_without_strike: number;
  moves: MovePractice[];
  recommendations: Recommendation[];
}
