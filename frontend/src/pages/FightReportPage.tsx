import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getAdminFightReport } from "../api/admin";
import { getBossById } from "../api/bosses";
import { ApiError } from "../api/client";
import { deleteFight, getFightReport } from "../api/companion";
import { useAuth } from "../auth/authContext";
import LoginPrompt from "../components/LoginPrompt";
import { formatPhase, useLanguage } from "../i18n/language";
import type { Language, MessageKey, Translate } from "../i18n/language";
import type { AdminFightReport, Boss, Fight, FightFailure, FightOccurrence, FightReport } from "../types";
import { fightChecks, fightName, fightRejectReason, isFightPending } from "../utils/fights";
import { getMoveName } from "../utils/moves";
import { REPORT_POLL_MS, alternatives, formatClock, formatDuration, formatUploadTime } from "../utils/recordings";

const FAILURE_TYPES = ["damage", "posture_break", "death"] as const;

type LoadState = "loading" | "error" | "not-found" | "ready";

function moveLabel(boss: Boss | null, moveId: string, language: Language): string {
  return (boss && getMoveName(boss, moveId, language)) ?? moveId;
}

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

function Report({ report, boss }: { report: FightReport; boss: Boss | null }) {
  const { language, t } = useLanguage();
  const { failures, occurrences, by_move: byMove } = report;
  const count = (type: string) => failures.filter((f) => f.type === type).length;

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

      <section className="failures-by-move">
        <h2>{t("fight.byMove")}</h2>
        <p>{t("fight.byMove.intro")}</p>
        {byMove.length === 0 ? (
          <p>{t("fight.timeline.none")}</p>
        ) : (
          <div className="table-scroll">
            <table className="failure-breakdown">
              <thead>
                <tr>
                  <th scope="col">{t("report.col.move")}</th>
                  <th scope="col">{t("fight.col.came")}</th>
                  <th scope="col">{t("fight.col.hit")}</th>
                  {FAILURE_TYPES.map((type) => (
                    <th key={type} scope="col">
                      {t(`report.stat.${type}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {byMove.map((m) => (
                  <tr key={m.move_id}>
                    <td>{moveLabel(boss, m.move_id, language)}</td>
                    <td>{m.came}</td>
                    <td>{m.hit}</td>
                    <td>{m.damage}</td>
                    <td>{m.posture_break}</td>
                    <td>{m.death}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {report.uncertain_occurrences > 0 && (
          <p>{t("fight.byMove.uncertain", { count: report.uncertain_occurrences })}</p>
        )}
      </section>

      <section className="failure-list">
        <h2>{t("report.failures")}</h2>
        {failures.length === 0 ? (
          <p>{t("fight.noFailures")}</p>
        ) : (
          <ol>
            {failures.map((f) => (
              <li key={f.id} className={`failure-item ${f.sure ? "sure" : "unsure"}`}>
                <p className="failure-heading">
                  <span className="failure-time">{formatClock(f.time_s)}</span>
                  <span>{formatPhase(f.phase, language)}</span>
                  <span>{t(`failureType.${f.type}`)}</span>
                </p>
                <p className="failure-move">{failureMove(f, boss, language, t)}</p>
                {f.events.length > 1 && (
                  <p className="failure-events">
                    {t("report.failure.events", {
                      events: f.events
                        .map((e) => `${t(`failureType.${e.type}`)} ${formatClock(e.time_s)}`)
                        .join(t("listSeparator")),
                    })}
                  </p>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="fight-timeline">
        <h2>{t("fight.timeline")}</h2>
        <p>{t("fight.timeline.intro")}</p>
        {occurrences.length === 0 ? (
          <p>{t("fight.timeline.none")}</p>
        ) : (
          <ol className="timeline-list">
            {occurrences.map((o) => (
              <li key={o.id} className={o.hit ? "timeline-hit" : undefined}>
                <span className="failure-time">{formatClock(o.start_s)}</span>
                <span className="timeline-phase">{formatPhase(o.phase, language)}</span>
                <span className="timeline-move">{occurrenceMove(o, boss, language, t)}</span>
                {o.hit && <span className="timeline-badge">{t("fight.timeline.hit")}</span>}
              </li>
            ))}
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
          if (isFightPending(data.fight.status)) timer = window.setTimeout(load, REPORT_POLL_MS);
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
  }, [allowed, admin, fightId]);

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
      <h1 className="recording-title">{fightName(fight, language, t)}</h1>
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
              {fight.won ? t("fight.result.won") : t("fight.result.notWon", { phase: fight.phase_reached ?? 1 })}
            </dd>
          </>
        )}
        <dt>{t("fight.source")}</dt>
        <dd>{t("fight.source.value", { version: fight.app_version })}</dd>
      </dl>

      <StatusMessage fight={fight} t={t} />
      {fight.from_log_start && fight.status === "done" && <p className="notice">{t("fight.fromLogStart")}</p>}
      {fight.status === "done" && <Report report={report} boss={boss} />}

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
