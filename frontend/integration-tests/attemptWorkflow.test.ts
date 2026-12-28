import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { spawn, spawnSync } from "node:child_process";
import type { ChildProcess } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import { fileURLToPath } from "node:url";

// These tests boot the real FastAPI backend as a subprocess and drive it
// through the frontend's own (unmocked) api/ layer. They verify that the
// TypeScript request/response shapes actually match what the backend
// returns over the wire, which the mocked component/page tests can't catch.
//
// Requires the backend's Python environment (backend/.venv) and a running
// PostgreSQL server. The connection comes from TEST_DATABASE_URL, or from
// the repo's .env file. Not run as part of the default `npm test` / CI, see
// `npm run test:integration`.

const REPO_DIR = fileURLToPath(new URL("../..", import.meta.url));
const BACKEND_DIR = join(REPO_DIR, "backend");
const PORT = 8123;
const HEALTH_URL = `http://127.0.0.1:${PORT}/health`;
const API_BASE_URL = `http://127.0.0.1:${PORT}/api`;
// Separate from the backend's pytest database so the two suites never wipe each other's data.
const DATABASE_NAME = "sekiro_integration_test";

let backendProcess: ChildProcess;
// uploaded videos go to a temporary folder, not into the repository
let recordingsDir: string;
// the moveset's clips: a temporary folder with one stand-in file, named as backend/seed/move_clips.json names it
let moveClipsDir: string;
const CLIP_BYTES = Buffer.concat([Buffer.from("\x00\x00\x00\x18ftypmp42", "latin1"), Buffer.alloc(4096, 7)]);

// Node's fetch has no cookie jar. Browsers keep the session cookie automatically;
// this keeps it for the real api/ layer the same way.
const cookieJar = new Map<string, string>();

function installCookieJar(): void {
  const realFetch = globalThis.fetch;
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const headers = new Headers(init.headers);
    if (cookieJar.size > 0) {
      headers.set("Cookie", [...cookieJar].map(([name, value]) => `${name}=${value}`).join("; "));
    }
    const res = await realFetch(input, { ...init, headers });
    for (const cookie of res.headers.getSetCookie()) {
      const [pair] = cookie.split(";");
      const separator = pair.indexOf("=");
      const name = pair.slice(0, separator).trim();
      const value = pair.slice(separator + 1).trim().replace(/^"|"$/g, "");
      if (!value || /max-age=0/i.test(cookie)) cookieJar.delete(name);
      else cookieJar.set(name, value);
    }
    return res;
  });
}

function readDotEnv(): Record<string, string> {
  const path = join(REPO_DIR, ".env");
  if (!existsSync(path)) return {};
  const entries = readFileSync(path, "utf-8")
    .split(/\r?\n/)
    .map((line) => line.match(/^([^#=]+)=(.*)$/))
    .filter((match): match is RegExpMatchArray => match !== null)
    .map((match) => [match[1].trim(), match[2].trim()]);
  return Object.fromEntries(entries);
}

function integrationDatabaseUrl(): string {
  const base = process.env.TEST_DATABASE_URL ?? readDotEnv().TEST_DATABASE_URL;
  if (!base) {
    throw new Error("Set TEST_DATABASE_URL (or add it to the repo's .env) to run the integration tests");
  }
  const url = new URL(base);
  url.pathname = `/${DATABASE_NAME}`;
  return url.toString();
}

function resolvePython(): string {
  const isWindows = process.platform === "win32";
  const venvPython = join(BACKEND_DIR, ".venv", isWindows ? "Scripts/python.exe" : "bin/python");
  if (existsSync(venvPython)) return venvPython;
  return isWindows ? "python" : "python3";
}

async function waitForHealth(timeoutMs: number): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  let lastError: unknown;

  while (Date.now() < deadline) {
    try {
      const res = await fetch(HEALTH_URL);
      if (res.ok) return;
    } catch (err) {
      lastError = err;
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }

  throw new Error(`Backend did not become healthy within ${timeoutMs}ms: ${String(lastError)}`);
}

beforeAll(async () => {
  recordingsDir = mkdtempSync(join(tmpdir(), "sekiro-recordings-"));
  moveClipsDir = mkdtempSync(join(tmpdir(), "sekiro-move-clips-"));
  const manifest = JSON.parse(readFileSync(join(BACKEND_DIR, "seed", "move_clips.json"), "utf-8")) as
    { boss: string; move: string; sha256?: string }[];
  const combo = manifest.find((c) => c.boss === "genichiro-ashina" && c.move === "slash-combo")!;
  writeFileSync(join(moveClipsDir, `${combo.sha256}.mp4`), CLIP_BYTES);
  // the analysis package on the path, as in the backend image: M7 runs its rules (research/failure_attribution/plan_m7.md)
  const env = { ...process.env, DATABASE_URL: integrationDatabaseUrl(), RECORDINGS_DIR: recordingsDir,
               MOVE_CLIPS_DIR: moveClipsDir, PYTHONPATH: join(REPO_DIR, "analysis") };

  const reset = spawnSync(resolvePython(), ["-m", "scripts.reset_test_database"], {
    cwd: BACKEND_DIR,
    env,
    encoding: "utf-8",
  });
  if (reset.status !== 0) {
    throw new Error(`Failed to reset the integration database:\n${reset.stderr}`);
  }

  backendProcess = spawn(resolvePython(), ["-m", "uvicorn", "app.main:app", "--port", String(PORT)], {
    cwd: BACKEND_DIR,
    env,
    stdio: "pipe",
  });

  const startupErrors: string[] = [];
  backendProcess.stderr?.on("data", (chunk) => startupErrors.push(String(chunk)));

  vi.stubEnv("VITE_API_BASE_URL", API_BASE_URL);
  installCookieJar();

  try {
    await waitForHealth(15000);
  } catch (err) {
    throw new Error(`${(err as Error).message}\nbackend stderr:\n${startupErrors.join("")}`);
  }
});

afterAll(() => {
  backendProcess?.kill();
  if (recordingsDir) rmSync(recordingsDir, { recursive: true, force: true });
  if (moveClipsDir) rmSync(moveClipsDir, { recursive: true, force: true });
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("frontend calling the real backend", () => {
  it("lists the seeded bosses exactly as the backend returns them", async () => {
    const { getBosses } = await import("../src/api/bosses");

    const bosses = await getBosses();

    expect(bosses.map((b) => b.id).sort()).toEqual([
      "corrupted-monk",
      "genichiro-ashina",
      "genichiro-way-of-tomoe",
      "great-shinobi-owl",
      "guardian-ape",
      "isshin-sword-saint",
      "lady-butterfly",
      "owl-father",
      "true-corrupted-monk",
    ]);
  });

  it("fetches boss detail with a real move id usable for recording an attempt", async () => {
    const { getBossById } = await import("../src/api/bosses");

    const boss = await getBossById("genichiro-ashina");

    expect(boss.name).toBe("Genichiro Ashina");
    const phase1Moves = boss.phases.find((p) => p.phase_number === 1)?.moves ?? [];
    expect(phase1Moves.some((m) => m.id === "floating-passage")).toBe(true);
  });

  it("surfaces a 404 from the real backend as an ApiError", async () => {
    const { getBossById } = await import("../src/api/bosses");
    const { ApiError } = await import("../src/api/client");

    await expect(getBossById("nonexistent-boss")).rejects.toThrow(ApiError);
  });

  it("requires login for attempts, then registers and keeps the session", async () => {
    const { getCurrentUser, register } = await import("../src/api/auth");
    const { getBossAttempts } = await import("../src/api/attempts");
    const { ApiError } = await import("../src/api/client");

    expect(await getCurrentUser()).toBeNull();
    await expect(getBossAttempts("genichiro-ashina")).rejects.toMatchObject({ status: 401 });
    await expect(getBossAttempts("genichiro-ashina")).rejects.toThrow(ApiError);

    const user = await register({ username: "Integration_Wolf", password: "kusabimaru" });

    expect(user.username).toBe("integration_wolf");
    expect(await getCurrentUser()).toEqual(user);
  });

  it("records an attempt end-to-end and reflects it in history and analytics", async () => {
    const { getBossAttempts, createAttempt, getBossAnalytics } = await import("../src/api/attempts");

    const created = await createAttempt("genichiro-ashina", {
      result: "failed",
      phase_reached: 2,
      failure_move_id: "floating-passage",
      failure_category: null,
      notes: "integration test",
    });

    expect(created.id).toBeTruthy();
    expect(created.failure_move_id).toBe("floating-passage");
    expect(created.failure_category).toBeNull();

    const history = await getBossAttempts("genichiro-ashina");
    expect(history).toHaveLength(1);
    expect(history[0].notes).toBe("integration test");

    const analytics = await getBossAnalytics("genichiro-ashina");
    expect(analytics.total_attempts).toBe(1);
    expect(analytics.main_bottleneck_phase).toBe(2);
    expect(analytics.failure_by_move["floating-passage"]).toBe(1);
  });

  it("lets the backend default an unknown failure cause to not_sure, matching the V1 spec", async () => {
    const { createAttempt } = await import("../src/api/attempts");

    const created = await createAttempt("genichiro-ashina", {
      result: "failed",
      phase_reached: 1,
      failure_move_id: null,
      failure_category: null,
      notes: "",
    });

    expect(created.failure_move_id).toBeNull();
    expect(created.failure_category).toBe("not_sure");
  });

  it("summarizes the attempts recorded above in the game-level analytics", async () => {
    const { getSekiroAnalytics } = await import("../src/api/sekiro");

    const analytics = await getSekiroAnalytics();

    expect(analytics.total_bosses).toBe(9);
    expect(analytics.bosses_attempted).toBe(1);
    expect(analytics.total_attempts).toBe(2);
    expect(analytics.most_practiced_bosses).toEqual(["genichiro-ashina"]);
    expect(analytics.recent_attempts.map((a) => a.boss_id)).toEqual(["genichiro-ashina", "genichiro-ashina"]);
    const genichiro = analytics.bosses.find((b) => b.id === "genichiro-ashina");
    expect(genichiro).toMatchObject({ attempts: 2, defeated: false, total_phases: 3, name_zh: "苇名弦一郎" });
  });

  it("returns progression and a recent-window comparison for the attempts recorded above", async () => {
    const { getBossProgression, getBossAnalytics } = await import("../src/api/attempts");

    const points = await getBossProgression("genichiro-ashina");
    expect(points.map((p) => p.attempt_number)).toEqual([1, 2]);
    expect(points.map((p) => p.phase_reached)).toEqual([2, 1]);

    const analytics = await getBossAnalytics("genichiro-ashina", 1);
    expect(analytics.attempts_until_first_victory).toBeNull();
    expect(analytics.failure_by_phase).toEqual({ "2": 1, "1": 1 });
    expect(analytics.recent).toEqual({
      window_size: 1,
      total_attempts: 1,
      main_bottleneck_phase: 1,
      most_common_failure_move: null,
      failure_by_phase: { "1": 1 },
      failure_by_move: {},
    });
  });

  it("gives a second user an empty history that stays separate from the first", async () => {
    const { register } = await import("../src/api/auth");
    const { createAttempt, getBossAnalytics, getBossAttempts } = await import("../src/api/attempts");
    const { getSekiroAnalytics } = await import("../src/api/sekiro");

    // Act as a different browser: set the first user's session aside.
    const firstUserCookies = new Map(cookieJar);
    cookieJar.clear();
    try {
      await register({ username: "integration_emma", password: "kusabimaru" });

      expect(await getBossAttempts("genichiro-ashina")).toEqual([]);
      expect((await getSekiroAnalytics()).total_attempts).toBe(0);

      await createAttempt("genichiro-ashina", {
        result: "victory",
        phase_reached: null,
        failure_move_id: null,
        failure_category: null,
        notes: "",
      });
      const analytics = await getBossAnalytics("genichiro-ashina");
      expect(analytics.total_attempts).toBe(1);
      expect(analytics.attempts_until_first_victory).toBe(1);
    } finally {
      cookieJar.clear();
      for (const [name, value] of firstUserCookies) cookieJar.set(name, value);
    }

    // The first user's numbers are unchanged by the second user's victory.
    const analytics = await getBossAnalytics("genichiro-ashina");
    expect(analytics.total_attempts).toBe(2);
    expect(analytics.defeated).toBe(false);
  });

  it("logs out and loses access to attempts again", async () => {
    const { getCurrentUser, login, logout } = await import("../src/api/auth");
    const { getBossAttempts } = await import("../src/api/attempts");

    await logout();

    expect(await getCurrentUser()).toBeNull();
    await expect(getBossAttempts("genichiro-ashina")).rejects.toMatchObject({ status: 401 });

    await expect(login({ username: "integration_wolf", password: "wrong-password" })).rejects.toMatchObject({
      status: 401,
    });
    await login({ username: "integration_wolf", password: "kusabimaru" });
    expect(await getBossAttempts("genichiro-ashina")).toHaveLength(2);
  });

  it("saves the interface language on the account and serves boss content in both languages", async () => {
    const { getCurrentUser, updatePreferredLanguage } = await import("../src/api/auth");
    const { getBossById } = await import("../src/api/bosses");

    expect((await getCurrentUser())?.preferred_language).toBeNull();
    await updatePreferredLanguage("zh");
    expect((await getCurrentUser())?.preferred_language).toBe("zh");

    const boss = await getBossById("genichiro-ashina");
    const floatingPassage = boss.phases[0].moves.find((m) => m.id === "floating-passage");
    expect(boss.location_zh).toBeTruthy();
    expect(boss.phases[0].name_zh).toBe("第一阶段");
    expect(floatingPassage?.name_zh).toBe("绝技·飞渡浮舟");
    expect(floatingPassage?.description).toBeTruthy();
    expect(floatingPassage?.description_zh).toBeTruthy();
  });
  it("uploads a recording, reads it back, keeps it from another user and deletes it", async () => {
    const { register } = await import("../src/api/auth");
    const { deleteRecording, getRecordingReport, listRecordings, uploadUrl } = await import("../src/api/recordings");
    type Recording = Awaited<ReturnType<typeof listRecordings>>[number];

    // The browser uploads with XMLHttpRequest to report progress, which Node does not have: the same request by fetch.
    const res = await fetch(uploadUrl("castle fight.mp4"), {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: new Uint8Array(4096),
    });
    expect(res.status).toBe(201);
    const created = (await res.json()) as Recording;
    // no worker runs here, so the recording stays uploaded: not yet checked, size unknown
    expect(created).toMatchObject({
      boss_id: "genichiro-ashina",
      filename: "castle fight.mp4",
      status: "uploaded",
      reject_code: null,
      size_bytes: 4096,
      duration_s: null,
      width: null,
      height: null,
      low_resolution: false,
    });

    expect((await listRecordings()).map((r) => r.id)).toEqual([created.id]);
    expect(await getRecordingReport(created.id)).toEqual({ recording: created, failures: [], by_move: [], uncertain: 0 });

    const firstUserCookies = new Map(cookieJar);
    cookieJar.clear();
    try {
      await register({ username: "integration_kuro", password: "kusabimaru" });
      expect(await listRecordings()).toEqual([]);
      await expect(getRecordingReport(created.id)).rejects.toMatchObject({ status: 404 });
      await expect(deleteRecording(created.id)).rejects.toMatchObject({ status: 404 });
    } finally {
      cookieJar.clear();
      for (const [name, value] of firstUserCookies) cookieJar.set(name, value);
    }

    await deleteRecording(created.id);
    expect(await listRecordings()).toEqual([]);
    await expect(getRecordingReport(created.id)).rejects.toMatchObject({ status: 404 });
  });

  it("shows every user's recordings to an admin, read-only, and to nobody else", async () => {
    const { getCurrentUser, register } = await import("../src/api/auth");
    const { getAdminRecordingReport, listAdminRecordings } = await import("../src/api/admin");
    const { deleteRecording, getRecordingReport, uploadUrl } = await import("../src/api/recordings");

    const res = await fetch(uploadUrl("tester fight.mp4"), {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: new Uint8Array(2048),
    });
    expect(res.status).toBe(201);
    const { id } = (await res.json()) as { id: string };
    const ownReport = await getRecordingReport(id);

    // not an admin: the admin paths answer like paths that do not exist
    expect((await getCurrentUser())?.is_admin).toBe(false);
    await expect(listAdminRecordings()).rejects.toMatchObject({ status: 404, message: "Not Found" });
    await expect(getAdminRecordingReport(id)).rejects.toMatchObject({ status: 404 });

    const firstUserCookies = new Map(cookieJar);
    cookieJar.clear();
    try {
      await register({ username: "integration_admin", password: "kusabimaru" });
      // admin is set only on the server, from the command line
      const setAdmin = spawnSync(resolvePython(), ["-m", "scripts.set_admin", "integration_admin"], {
        cwd: BACKEND_DIR,
        env: { ...process.env, DATABASE_URL: integrationDatabaseUrl() },
        encoding: "utf-8",
      });
      expect(setAdmin.status, setAdmin.stderr).toBe(0);
      expect((await getCurrentUser())?.is_admin).toBe(true);

      const rows = await listAdminRecordings();
      expect(rows.find((r) => r.id === id)).toMatchObject({ owner: "integration_wolf", filename: "tester fight.mp4" });
      expect(await getAdminRecordingReport(id)).toEqual({ ...ownReport, owner: "integration_wolf" });
      // the owners' own API stays per user, admin or not
      await expect(getRecordingReport(id)).rejects.toMatchObject({ status: 404 });
      await expect(deleteRecording(id)).rejects.toMatchObject({ status: 404 });
    } finally {
      cookieJar.clear();
      for (const [name, value] of firstUserCookies) cookieJar.set(name, value);
    }

    await deleteRecording(id);
  });

  it("connects the companion app, takes a fight from it by token, and shows the analysed report", async () => {
    const { register } = await import("../src/api/auth");
    const { createCompanionToken, deleteFight, getFightReport, getFightSummary, getPractice, listCompanionTokens, listFights,
            revokeCompanionToken } =
      await import("../src/api/companion");

    const created = await createCompanionToken();
    expect(created.token).toMatch(/^sbpa_/);
    expect((await listCompanionTokens()).map((tok) => tok.id)).toContain(created.id);

    // the app: only the token, the log of a fight as its body (the owner's 57 s phase-3 test log)
    const log = readFileSync(join(BACKEND_DIR, "tests", "data", "companion_phase3_lightning.csv.gz"));
    const params = new URLSearchParams({
      client_fight_id: "integration-fight-0001",
      app_version: "0.1.0",
      game_sha256: "637aca527538c0ec6e1f136c8ed66046e95dfbdbb1f51926e134d9916398b856",
      started_at: "2026-11-30T02:31:13Z",
    });
    const upload = (token: string) =>
      fetch(`${API_BASE_URL}/companion/fights?${params}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/gzip" },
        body: log,
      });
    const res = await upload(created.token);
    expect(res.status).toBe(201);
    const uploaded = (await res.json()) as { id: string; status: string; report_path: string };
    expect(uploaded).toMatchObject({ status: "queued", report_path: `/fights/${uploaded.id}` });

    // the app's own log, sent for the administrator with the same token (app 0.2.1)
    const sentLog = await fetch(`${API_BASE_URL}/companion/logs?app_version=0.2.1`, {
      method: "POST",
      headers: { Authorization: `Bearer ${created.token}`, "Content-Type": "application/gzip" },
      body: gzipSync(Buffer.from("integration: app 0.2.1 started\n")),
    });
    expect(sentLog.status).toBe(201);
    const sentLogId = ((await sentLog.json()) as { id: string }).id;

    // one step of the worker: the fight log goes first, analysed with sekiro_analysis.gamelog
    const worker = spawnSync(
      resolvePython(),
      [
        "-c",
        "from app.db.session import get_sessionmaker\n" +
          "from app.worker import jobs\n" +
          "from app.worker.analyzer import load_log_analyzer\n" +
          "with get_sessionmaker()() as s:\n" +
          "    print(jobs.process_next_fight(s, load_log_analyzer()).status)\n",
      ],
      {
        cwd: BACKEND_DIR,
        env: { ...process.env, DATABASE_URL: integrationDatabaseUrl(), RECORDINGS_DIR: recordingsDir,
               PYTHONPATH: join(REPO_DIR, "analysis") },
        encoding: "utf-8",
      }
    );
    expect(worker.stderr).not.toMatch(/Traceback/);
    expect(worker.stdout.trim()).toBe("done");

    const fights = await listFights();
    expect(fights.map((f) => f.id)).toContain(uploaded.id);
    const report = await getFightReport(uploaded.id);
    expect(report.fight).toMatchObject({ status: "done", won: false, phase_reached: 3, from_log_start: true,
                                         app_version: "0.1.0", game_version: "1.06", analysis_version: "log-v2" });
    expect(report.failures.map((f) => [f.type, f.move_id, f.sure])).toEqual([
      ["damage", "lightning-of-tomoe-smash", true],
      ["death", "slash-combo", true],
    ]);
    expect(report.occurrences).toHaveLength(13);
    expect(report.by_move.find((m) => m.move_id === "lightning-of-tomoe-smash")).toMatchObject({ hit: 1, damage: 1 });
    // every hit (M8), each failure listing its own; the inferred responses are the administrator's only
    expect(report.hits_analyzed).toBe(true);
    expect(report.hits).toHaveLength(15);
    for (const f of report.failures) {
      expect(f.hit_ids.length).toBeGreaterThan(0);
      expect(f.hit_ids.sort()).toEqual(report.hits.filter((h) => h.failure_id === f.id).map((h) => h.id).sort());
    }
    const inferred = report.hits.filter((h) => h.source !== "verdict");
    expect(inferred).toHaveLength(4);
    expect(inferred.every((h) => h.response === null && h.outcomes.length > 0)).toBe(true);
    // the summary of all fights counts this one fight as its report does
    const [summary] = await getFightSummary();
    expect(summary).toMatchObject({ boss_id: "genichiro-ashina", fights: 1, won: 0,
                                    uncertain_occurrences: report.uncertain_occurrences, hits_fights: 1 });
    expect(summary.by_move).toEqual(report.by_move);
    expect(summary.by_move_hits).toEqual(report.by_move_hits);
    // M7 is an administrator's only for now (research/failure_attribution/plan_m7.md, D6): the owner gets a 404
    await expect(getPractice()).rejects.toMatchObject({ status: 404 });

    const firstUserCookies = new Map(cookieJar);
    cookieJar.clear();
    try {
      await register({ username: "integration_genichiro", password: "kusabimaru" });
      expect(await listFights()).toEqual([]);
      expect(await getFightSummary()).toEqual([]);
      await expect(getFightReport(uploaded.id)).rejects.toMatchObject({ status: 404 });
    } finally {
      cookieJar.clear();
      for (const [name, value] of firstUserCookies) cookieJar.set(name, value);
    }

    // the recording of the fight, for clips: taken and waiting to be matched (no worker runs here)
    const attached = await fetch(`${API_BASE_URL}/fights/${uploaded.id}/recording?filename=attempt.mp4`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: new Uint8Array(4096),
    });
    expect(attached.status).toBe(202);
    expect((await getFightReport(uploaded.id)).fight).toMatchObject({ video_status: "uploaded", video_reject_code: null });
    expect((await getFightReport(uploaded.id)).failures.every((f) => !f.has_clip && f.clip_start_s === null)).toBe(true);

    // the admin view (made admin in the case above) shows it read-only, with its owner and the analysis's checks
    const ownReportNow = await getFightReport(uploaded.id);
    const ownSummaryNow = await getFightSummary();
    const getFightReportAsOwner = async () => ownReportNow;
    const { login } = await import("../src/api/auth");
    const { companionLogUrl, getAdminFightReport, getAdminUserPractice, getAdminUserSummary, listAdminFights, listAdminUsers,
            listCompanionLogs } = await import("../src/api/admin");
    cookieJar.clear();
    try {
      await login({ username: "integration_admin", password: "kusabimaru" });
      expect((await listAdminFights()).find((f) => f.id === uploaded.id)).toMatchObject({
        owner: "integration_wolf", status: "done", chain_mismatches: 0, error: null,
      });
      // the owner's report, with the inferred responses of the hits the owner does not get (M8, admin only for now)
      const { hits: ownHits, by_move_hits: ownByMoveHits, ...ownRest } = await getFightReportAsOwner();
      const { hits: adminHits, by_move_hits: adminByMoveHits, ...adminRest } = await getAdminFightReport(uploaded.id);
      expect(adminRest).toEqual({
        ...ownRest, owner: "integration_wolf", error: null, cut_plays: 4, reversals: 3,
        chain_mismatches: 0, video_offset_s: null, video_matched: null, video_error: null,
      });
      expect(adminHits.map((h) => [h.id, h.failure_id, h.source])).toEqual(ownHits.map((h) => [h.id, h.failure_id, h.source]));
      expect(adminHits.every((h) => h.response !== null)).toBe(true);
      expect(adminByMoveHits.map((m) => [m.move_id, m.hits])).toEqual(ownByMoveHits.map((m) => [m.move_id, m.hits]));
      // one user's summary for the admin: their fights as they see them, the hits' inferred responses too
      const wolf = (await listAdminUsers()).find((u) => u.username === "integration_wolf")!;
      expect(wolf.fights).toBe(1);
      const userSummary = await getAdminUserSummary(wolf.id);
      expect(userSummary.username).toBe("integration_wolf");
      const withoutHits = (summaries: object[]) =>
        summaries.map((s) => Object.fromEntries(Object.entries(s).filter(([key]) => key !== "by_move_hits")));
      expect(withoutHits(userSummary.fights)).toEqual(withoutHits(ownSummaryNow));
      expect(userSummary.fights[0].by_move_hits.some((m) => "other" in m.responses)).toBe(false);
      expect(ownSummaryNow[0].by_move_hits.some((m) => "other" in m.responses)).toBe(true);
      // M7 of the user's fights, read-only: every occurrence of the one fight, its two failures; the admin's own is empty
      const practice = await getAdminUserPractice(wolf.id);
      expect(
        practice.map((p) => ({ boss_id: p.boss_id, rule: p.rule, fights: p.fights, failures_without_strike: p.failures_without_strike }))
      ).toEqual([
        { boss_id: "genichiro-ashina", rule: "m7-e-v2", fights: 1, failures_without_strike: 0 },
      ]);
      expect(practice[0].moves.reduce((sum, m) => sum + m.occurrences, 0)).toBe(ownReportNow.occurrences.length);
      expect(practice[0].moves.reduce((sum, m) => sum + (m.counts.failed ?? 0), 0)).toBe(ownReportNow.failures.length);
      for (const r of practice[0].recommendations) {
        expect(practice[0].moves.find((m) => m.move_id === r.move_id)).toMatchObject({
          occurrences: r.occurrences, success: r.success, denominator: r.denominator, rate: r.rate,
        });
      }
      expect(await getPractice()).toEqual([]);
      expect((await listCompanionLogs()).find((l) => l.id === sentLogId)).toMatchObject({
        owner: "integration_wolf", app_version: "0.2.1",
      });
      const logText = await fetch(companionLogUrl(sentLogId), {
        headers: { Cookie: [...cookieJar].map(([name, value]) => `${name}=${value}`).join("; ") },
      });
      expect(await logText.text()).toBe("integration: app 0.2.1 started\n");
    } finally {
      cookieJar.clear();
      for (const [name, value] of firstUserCookies) cookieJar.set(name, value);
    }

    await revokeCompanionToken(created.id);
    expect((await upload(created.token)).status).toBe(401);
    await deleteFight(uploaded.id);
    expect((await listFights()).map((f) => f.id)).not.toContain(uploaded.id);
  });
  it("says which moves have a clip and serves it to logged-in users only", async () => {
    const { register } = await import("../src/api/auth");
    const { getBossById, moveClipUrl } = await import("../src/api/bosses");

    // Tomoe Genichiro's slash combo shows castle Genichiro's clip (owner, 2026-12-27); Owl (Father) has none yet
    const tomoe = await getBossById("genichiro-way-of-tomoe");
    expect(tomoe.phases.flatMap((p) => p.moves).find((m) => m.id === "slash-combo")).toMatchObject({
      has_clip: true, clip_same_as: "genichiro-ashina/slash-combo",
    });
    const owl = await getBossById("owl-father");
    expect(owl.phases.flatMap((p) => p.moves).some((m) => m.has_clip)).toBe(false);

    const savedCookies = new Map(cookieJar);
    cookieJar.clear();
    try {
      expect((await fetch(moveClipUrl("genichiro-ashina", "slash-combo"))).status).toBe(401);
      await register({ username: "integration_clips", password: "kusabimaru" });
      const clip = await fetch(moveClipUrl("genichiro-way-of-tomoe", "slash-combo"));
      expect(clip.status).toBe(200);
      expect(clip.headers.get("content-type")).toBe("video/mp4");
      expect(Buffer.from(await clip.arrayBuffer()).equals(CLIP_BYTES)).toBe(true);
      const part = await fetch(moveClipUrl("genichiro-ashina", "slash-combo"), { headers: { Range: "bytes=0-15" } });
      expect(part.status).toBe(206);
      expect((await part.arrayBuffer()).byteLength).toBe(16);
      // a move whose file is not in the folder: no clip, not an error page
      expect((await fetch(moveClipUrl("genichiro-ashina", "advance"))).status).toBe(404);
    } finally {
      cookieJar.clear();
      for (const [name, value] of savedCookies) cookieJar.set(name, value);
    }
  });
});
