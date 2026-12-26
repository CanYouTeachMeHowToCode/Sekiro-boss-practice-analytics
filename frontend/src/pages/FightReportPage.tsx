import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { adminFightClipUrl, getAdminFightReport } from "../api/admin";
import { getBossById } from "../api/bosses";
import { ApiError } from "../api/client";
import { deleteFight, fightClipUrl, getFightReport, uploadFightRecording } from "../api/companion";
import { UploadError, uploadProblem } from "../api/recordings";
import { useAuth } from "../auth/authContext";
import FailureBars from "../components/FailureBars";
import FailureClip from "../components/FailureClip";
import LoginPrompt from "../components/LoginPrompt";
import MoveCountsTable from "../components/MoveCountsTable";
import MoveHitsTable from "../components/MoveHitsTable";
import MoveName from "../components/MoveName";
import { bossName } from "../i18n/content";
import { formatPhase, useLanguage } from "../i18n/language";
import type { Language, MessageKey, Translate } from "../i18n/language";
import type { AdminFightReport, Boss, Fight, FightFailure, FightHit, FightOccurrence, FightReport } from "../types";
import { clipMarks } from "../utils/clipMarks";
import { fightChecks, fightName, fightRejectReason, isFightPending } from "../utils/fights";
import { hitLabel, hitNumbers, outcomesText, responseText, someHidden, someInferred } from "../utils/hits";
import { moveCounter, moveLabel } from "../utils/moves";
import {
  REPORT_POLL_MS,
  alternatives,
  formatClock,
  formatDuration,
  formatUploadTime,
  percent,
  rejectReason,
  uploadErrorMessage,
} from "../utils/recordings";

const FAILURE_TYPES = ["damage", "posture_break", "death"] as const;

type LoadState = "loading" | "error" | "not-found" | "ready";

function StatusMessage({ fight, t }: { fight: Fight; t: Translate }) {
  switch (fight.status) {
    case "done":
      return null;
    case "rejected":
      return (
        <div className="recording-rejected" role="alert">
          <p>{t("fight.rejected")}</p>
          <p>{fightRejectReason(fight.reject_code, t)}</p>
        </div>
      );
    case "failed":
      return <p role="alert">{t("fight.status.failed")}</p>;
    default:
      return <p className="recording-waiting">{t(`fight.status.${fight.status}` as MessageKey)}</p>;
  }
}

/** A recording attached for clips that the worker has not finished with: the page checks again. */
const VIDEO_PENDING = ["uploaded", "aligning"];

function occurrenceMove(o: FightOccurrence, boss: Boss | null, language: Language, t: Translate): string {
  if (o.move_id) return moveLabel(boss, o.move_id, language);
  const names = o.candidates.map((c) => moveLabel(boss, c, language));
  return names.length > 0 ? t("fight.timeline.unsure", { moves: alternatives(names, t) }) : "—";
}

function failureMove(f: FightFailure, boss: Boss | null, language: Language, t: Translate): string {
  if (f.sure && f.move_id) return moveLabel(boss, f.move_id, language);
  const names = f.candidates.map((c) => moveLabel(boss, c.move_id, language));
  return names.length > 0 ? t("report.failure.unsure", { moves: alternatives(names, t) }) : t("report.failure.unsureNoCandidates");
}

type ClipSource = (failureId: string) => string;

function FailureItem({
  failure,
  failures,
  bossId,
  boss,
  clipSrc,
  from,
}: {
  failure: FightFailure;
  failures: FightFailure[];
  bossId: string;
  boss: Boss | null;
  clipSrc: ClipSource;
  /** The strikes it came from, as text (M8); null without the per-strike analysis. */
  from: string | null;
}) {
  const { language, t } = useLanguage();
  const [showClip, setShowClip] = useState(false);
  const counter = failure.sure && failure.move_id ? moveCounter(boss, failure.move_id, language) : null;
  return (
    <li id={`failure-${failure.id}`} className={`failure-item ${failure.sure ? "sure" : "unsure"}`}>
      <p className="failure-heading">
        <span className="failure-time">{formatClock(failure.time_s)}</span>
        <span>{formatPhase(failure.phase, language)}</span>
        <span>{t(`failureType.${failure.type}`)}</span>
      </p>
      <p className="failure-move">
        {failure.sure && failure.move_id ? (
          <MoveName bossId={bossId} moveId={failure.move_id} boss={boss} />
        ) : (
          failureMove(failure, boss, language, t)
        )}
      </p>
      {counter && <p className="move-counter">{t("moveset.counter", { text: counter })}</p>}
      {failure.events.length > 1 && (
        <p className="failure-events">
          {t("report.failure.events", {
            events: failure.events
              .map((e) => `${t(`failureType.${e.type}`)} ${formatClock(e.time_s)}`)
              .join(t("listSeparator")),
          })}
        </p>
      )}
      {from && <p className="failure-from">{t("report.failure.fromHits", { hits: from })}</p>}
      {failure.has_clip && failure.clip_start_s !== null && (
        <>
          <button type="button" className="btn btn-small" onClick={() => setShowClip((v) => !v)}>
            {showClip ? t("report.hideClip") : t("report.playClip")}
          </button>
          {showClip && (
            <FailureClip
              src={clipSrc(failure.id)}
              start={failure.clip_start_s}
              marks={clipMarks(failure, failures)}
              legend="fight.clip.legend"
            />
          )}
        </>
      )}
    </li>
  );
}

/** Attaching the recording of this fight for clips: the upload, then where the worker is with it. */
function RecordingSection({ fight, onUploaded }: { fight: Fight; onUploaded: (fight: Fight) => void }) {
  const { t } = useLanguage();
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [replacing, setReplacing] = useState(false);
  const abort = useRef<AbortController | null>(null);
  useEffect(() => () => abort.current?.abort(), []);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    const problem = uploadProblem(file);
    if (problem) {
      setError(uploadErrorMessage(problem, t));
      return;
    }
    setError(null);
    setProgress(0);
    abort.current = new AbortController();
    try {
      const updated = await uploadFightRecording(fight.id, file, setProgress, abort.current.signal);
      setReplacing(false);
      setFile(null);
      onUploaded(updated);
    } catch (err) {
      const code = err instanceof UploadError ? err.code : "unknown";
      if (code !== "aborted") setError(uploadErrorMessage(code, t));
    } finally {
      setProgress(null);
    }
  }

  const status = fight.video_status;
  const canUpload = replacing || status === null || status === "rejected" || status === "failed";
  return (
    <section className="fight-clips">
      <h2>{t("fight.clips.heading")}</h2>
      {status === "attached" && !replacing && (
        <p>
          {t("fight.clips.attached")}{" "}
          <button type="button" className="btn btn-small" onClick={() => setReplacing(true)}>
            {t("fight.clips.replace")}
          </button>
        </p>
      )}
      {status !== null && VIDEO_PENDING.includes(status) && <p className="recording-waiting">{t("fight.clips.aligning")}</p>}
      {status === "rejected" && (
        <div className="recording-rejected" role="alert">
          <p>{t("fight.clips.rejected")}</p>
          <p>
            {fight.video_reject_code === "not_this_fight" || fight.video_reject_code === "too_few_hits"
              ? t(`fightVideoReject.${fight.video_reject_code}`)
              : rejectReason(fight.video_reject_code, t)}
          </p>
        </div>
      )}
      {status === "failed" && <p role="alert">{t("fight.clips.failed")}</p>}
      {canUpload && (
        <form className="upload-form" onSubmit={handleSubmit}>
          <p>{t("fight.clips.intro")}</p>
          <p className="recording-meta">{t("fight.clips.requirements")}</p>
          <label>
            {t("fight.clips.file")}{" "}
            <input
              type="file"
              accept=".mp4,.mkv,.mov,video/mp4,video/x-matroska,video/quicktime"
              onChange={(e) => setFile(e.currentTarget.files?.[0] ?? null)}
              disabled={progress !== null}
            />
          </label>
          {progress !== null && (
            <div className="upload-progress">
              <progress max={1} value={progress} />
              <p>{t("fight.clips.uploading", { percent: percent(progress) })}</p>
            </div>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="form-actions">
            <button type="submit" className="btn btn-primary" disabled={!file || progress !== null}>
              {t("fight.clips.upload")}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

/** One strike under its move in the timeline: its place, the response when the viewer gets it, what happened, and the
 * failure it led to. */
function HitRow({ hit, n, failure }: { hit: FightHit; n: number; failure: { index: number; time_s: number } | null }) {
  const { t } = useLanguage();
  const response = responseText(hit, t);
  return (
    <li className={hit.failure_id ? "hit-cost" : undefined}>
      <span className="hit-label">{hitLabel(hit, n, t)}</span>
      {response && <span className={`hit-response hit-${hit.source}`}>{response}</span>}
      <span className="hit-outcome">{outcomesText(hit.outcomes, t)}</span>
      {failure && hit.failure_id && (
        <a className="hit-failure" href={`#failure-${hit.failure_id}`}>
          {t("hits.toFailure", { n: failure.index + 1, time: formatClock(failure.time_s) })}
        </a>
      )}
    </li>
  );
}

function Report({ report, boss, clipSrc }: { report: FightReport; boss: Boss | null; clipSrc: ClipSource }) {
  const { language, t } = useLanguage();
  const { failures, occurrences, by_move: byMove, hits, by_move_hits: byMoveHits } = report;
  const bossId = report.fight.boss_id;
  const count = (type: string) => failures.filter((f) => f.type === type).length;
  const unsure = (type: string) => failures.filter((f) => !f.sure && f.type === type).length;
  const uncertainFailures = { damage: unsure("damage"), posture_break: unsure("posture_break"), death: unsure("death") };
  // the strikes (M8): their place under their move, the failures they led to, and the moves they came in
  const numbers = hitNumbers(hits);
  const failureAt = new Map(failures.map((f, index) => [f.id, { index, time_s: f.time_s }]));
  const occurrenceOf = new Map(occurrences.map((o) => [o.id, o]));
  const hitsOf = (occurrenceId: string) => hits.filter((h) => h.occurrence_id === occurrenceId);
  const fromText = (f: FightFailure) => {
    const mine = hits.filter((h) => f.hit_ids.includes(h.id));
    if (!report.hits_analyzed || mine.length === 0) return null;
    return mine
      .map((h) => {
        const o = occurrenceOf.get(h.occurrence_id);
        return t("report.failure.fromHit", {
          move: o ? occurrenceMove(o, boss, language, t) : "—",
          hit: hitLabel(h, numbers.get(h.id) ?? 1, t),
          time: formatClock(h.contact_s ?? h.start_s),
        });
      })
      .join(t("listSeparator"));
  };

  return (
    <>
      <div className="stat-grid">
        <div>
          <h3>{t("report.stat.failures")}</h3>
          <p>{failures.length}</p>
        </div>
        {FAILURE_TYPES.map((type) => (
          <div key={type}>
            <h3>{t(`report.stat.${type}`)}</h3>
            <p>{count(type)}</p>
          </div>
        ))}
        <div>
          <h3>{t("report.stat.uncertain")}</h3>
          <p>{report.uncertain_failures}</p>
        </div>
      </div>

      {failures.length > 0 && (
        <section className="failures-chart">
          <h2>{t("chart.heading")}</h2>
          <FailureBars rows={byMove} uncertain={uncertainFailures} boss={boss} />
        </section>
      )}

      <section className="failures-by-move">
        <h2>{t("fight.byMove")}</h2>
        <p>{t("fight.byMove.intro")}</p>
        {byMove.length === 0 ? (
          <p>{t("fight.timeline.none")}</p>
        ) : (
          <MoveCountsTable rows={byMove} bossId={bossId} boss={boss} />
        )}
        {report.uncertain_occurrences > 0 && (
          <p>{t("fight.byMove.uncertain", { count: report.uncertain_occurrences })}</p>
        )}
      </section>

      <section className="hits-by-move">
        <h2>{t("hits.heading")}</h2>
        {!report.hits_analyzed ? (
          <p>{t("hits.notAnalyzed")}</p>
        ) : hits.length === 0 ? (
          <p>{t("hits.none")}</p>
        ) : (
          <>
            <p>{t("hits.intro")}</p>
            {someInferred(hits, byMoveHits) && <p>{t("hits.inferred")}</p>}
            <MoveHitsTable rows={byMoveHits} bossId={bossId} boss={boss} />
            {someHidden(hits, byMoveHits) && <p className="notice">{t("hits.hidden")}</p>}
          </>
        )}
      </section>

      <section className="failure-list">
        <h2>{t("report.failures")}</h2>
        {failures.length === 0 ? (
          <p>{t("fight.noFailures")}</p>
        ) : (
          <ol>
            {failures.map((f) => (
              <FailureItem
                key={f.id}
                failure={f}
                failures={failures}
                bossId={bossId}
                boss={boss}
                clipSrc={clipSrc}
                from={fromText(f)}
              />
            ))}
          </ol>
        )}
      </section>

      <section className="fight-timeline">
        <h2>{t("fight.timeline")}</h2>
        <p>{t("fight.timeline.intro", { boss: boss ? bossName(boss, language) : t("fight.theBoss") })}</p>
        {report.hits_analyzed && hits.length > 0 && <p>{t("fight.timeline.hits")}</p>}
        {occurrences.length === 0 ? (
          <p>{t("fight.timeline.none")}</p>
        ) : (
          <ol className="timeline-list">
            {occurrences.map((o) => {
              const mine = hitsOf(o.id);
              return (
                <li key={o.id} className={o.hit ? "timeline-hit" : undefined}>
                  <span className="failure-time">{formatClock(o.start_s)}</span>
                  <span className="timeline-phase">{formatPhase(o.phase, language)}</span>
                  <span className="timeline-move">{occurrenceMove(o, boss, language, t)}</span>
                  {o.hit && <span className="timeline-badge">{t("fight.timeline.hit")}</span>}
                  {mine.length > 0 && (
                    <ol className="hit-list">
                      {mine.map((h) => (
                        <HitRow
                          key={h.id}
                          hit={h}
                          n={numbers.get(h.id) ?? 1}
                          failure={h.failure_id ? failureAt.get(h.failure_id) ?? null : null}
                        />
                      ))}
                    </ol>
                  )}
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </>
  );
}

/** One fight the companion app sent: where it is in the analysis, and once analysed, its report. With `admin`, the
 * read-only admin view of any user's fight: its owner and the analysis's checks, no delete, a link back to the admin
 * page, and a page that does not exist for anyone but an admin. */
export default function FightReportPage({ admin = false }: { admin?: boolean }) {
  const { fightId } = useParams<{ fightId: string }>();
  const { status: authStatus, user } = useAuth();
  const { language, t } = useLanguage();
  const navigate = useNavigate();
  const [report, setReport] = useState<FightReport | AdminFightReport | null>(null);
  const [boss, setBoss] = useState<Boss | null>(null);
  const [state, setState] = useState<LoadState>("loading");
  const [deleteFailed, setDeleteFailed] = useState(false);
  const [reload, setReload] = useState(0);
  const bossId = report?.fight.boss_id;
  const allowed = admin ? user?.is_admin === true : user !== null;

  useEffect(() => {
    if (!allowed || !fightId) return;
    let cancelled = false;
    let timer: number | undefined;
    let loaded = false;
    setState("loading");
    const fetchReport = admin ? getAdminFightReport : getFightReport;
    const load = () => {
      fetchReport(fightId)
        .then((data) => {
          if (cancelled) return;
          loaded = true;
          setReport(data);
          setState("ready");
          const videoPending = data.fight.video_status !== null && VIDEO_PENDING.includes(data.fight.video_status);
          if (isFightPending(data.fight.status) || videoPending) timer = window.setTimeout(load, REPORT_POLL_MS);
        })
        .catch((err) => {
          if (cancelled) return;
          if (err instanceof ApiError && err.status === 404) setState("not-found");
          else if (loaded) timer = window.setTimeout(load, REPORT_POLL_MS);
          else setState("error");
        });
    };
    load();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [allowed, admin, fightId, reload]);

  // the boss's moveset names the moves; without it the report still shows, with the moves' ids
  useEffect(() => {
    if (!bossId) return;
    let cancelled = false;
    getBossById(bossId)
      .then((data) => {
        if (!cancelled) setBoss(data);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [bossId]);

  async function handleDelete(fight: Fight) {
    if (!window.confirm(t("fight.deleteConfirm"))) return;
    setDeleteFailed(false);
    try {
      await deleteFight(fight.id);
      navigate("/recordings");
    } catch {
      setDeleteFailed(true);
    }
  }

  if (authStatus !== "loading" && admin && !allowed) {
    return (
      <main className="page">
        <p role="alert">{t("admin.notFound")}</p>
      </main>
    );
  }

  if (authStatus === "loading" || (user && state === "loading")) {
    return (
      <main className="page">
        <p>{t("loading")}</p>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="page">
        <LoginPrompt rest="recordings.loginPrompt" />
      </main>
    );
  }

  const back = admin ? { to: "/admin", label: t("admin.back") } : { to: "/recordings", label: t("report.back") };

  if (state === "not-found" || state === "error" || !report) {
    return (
      <main className="page">
        <Link to={back.to} className="back-link">
          {back.label}
        </Link>
        <p role="alert">{state === "not-found" ? t("fight.notFound") : t("fight.loadError")}</p>
      </main>
    );
  }

  const { fight } = report;
  const adminReport = "owner" in report ? report : null;
  return (
    <main className="page">
      <Link to={back.to} className="back-link">
        {back.label}
      </Link>
      <h1 className="recording-title">{fightName(fight, language, t, boss)}</h1>
      {!admin && fight.status === "done" && (
        <p>
          <Link to="/fights/summary">{t("fight.summaryLink")}</Link>
        </p>
      )}
      <dl className="comparison recording-details">
        {adminReport && (
          <>
            <dt>{t("admin.owner")}</dt>
            <dd>{adminReport.owner}</dd>
            {adminReport.chain_mismatches !== null && (
              <>
                <dt>{t("admin.fight.checks")}</dt>
                <dd>{fightChecks(adminReport, t)}</dd>
              </>
            )}
            {adminReport.error && (
              <>
                <dt>{t("admin.fight.error")}</dt>
                <dd>{adminReport.error}</dd>
              </>
            )}
            {(adminReport.video_matched !== null || adminReport.video_error) && (
              <>
                <dt>{t("admin.fight.video")}</dt>
                <dd>
                  {adminReport.video_error ??
                    t("admin.fight.videoValue", {
                      matched: adminReport.video_matched ?? 0,
                      offset: (adminReport.video_offset_s ?? 0).toFixed(2),
                    })}
                </dd>
              </>
            )}
          </>
        )}
        {fight.started_at && (
          <>
            <dt>{t("fight.started")}</dt>
            <dd>{formatUploadTime(fight.started_at, language)}</dd>
          </>
        )}
        {fight.duration_s !== null && (
          <>
            <dt>{t("report.length")}</dt>
            <dd>{formatDuration(fight.duration_s)}</dd>
          </>
        )}
        {fight.status === "done" && (
          <>
            <dt>{t("fight.result")}</dt>
            <dd>
              {fight.won
                ? t("fight.result.won", { boss: boss ? bossName(boss, language) : t("fight.theBoss") })
                : t("fight.result.notWon", { phase: fight.phase_reached ?? 1 })}
            </dd>
          </>
        )}
        <dt>{t("fight.source")}</dt>
        <dd>{t("fight.source.value", { version: fight.app_version })}</dd>
      </dl>

      <StatusMessage fight={fight} t={t} />
      {fight.from_log_start && fight.status === "done" && <p className="notice">{t("fight.fromLogStart")}</p>}
      {fight.status === "done" && (
        <Report
          report={report}
          boss={boss}
          clipSrc={(failureId) => (admin ? adminFightClipUrl : fightClipUrl)(fight.id, failureId)}
        />
      )}
      {fight.status === "done" && !admin && (
        <RecordingSection
          fight={fight}
          onUploaded={(updated) => {
            setReport((r) => (r ? { ...r, fight: updated } : r));
            setReload((n) => n + 1);
          }}
        />
      )}

      {!admin && (
        <>
          {deleteFailed && <p role="alert">{t("fight.deleteError")}</p>}
          <div className="form-actions">
            <button type="button" className="btn" onClick={() => handleDelete(fight)}>
              {t("recordings.delete")}
            </button>
          </div>
        </>
      )}
    </main>
  );
}
