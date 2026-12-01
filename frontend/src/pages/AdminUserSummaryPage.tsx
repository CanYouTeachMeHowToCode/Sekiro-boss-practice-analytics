import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getAdminUserSummary } from "../api/admin";
import { getBossById } from "../api/bosses";
import { ApiError } from "../api/client";
import { useAuth } from "../auth/authContext";
import MoveName from "../components/MoveName";
import { bossName } from "../i18n/content";
import { useLanguage } from "../i18n/language";
import type { AdminUserSummary, Boss, RecordingsSummary } from "../types";
import { formatUploadTime } from "../utils/recordings";
import { BossSummary } from "./FightSummaryPage";

type LoadState = "loading" | "error" | "not-found" | "ready";

/** One boss's uploaded recordings: failure counts per move only, since a recording does not say how often each move
 * came (CLAUDE.md sections 7.2 and 40), and the failures whose move is unsure apart. */
function RecordingsBlock({ summary, boss }: { summary: RecordingsSummary; boss: Boss | null }) {
  const { language, t } = useLanguage();
  return (
    <section className="fight-summary">
      <h3>{boss ? bossName(boss, language) : summary.boss_id}</h3>
      <p className="recording-meta">
        {t("admin.userSummary.recordingsMeta", { count: summary.recordings })}
        {summary.first_at && summary.last_at
          ? ` · ${t("summary.range", {
              first: formatUploadTime(summary.first_at, language),
              last: formatUploadTime(summary.last_at, language),
            })}`
          : ""}
      </p>
      {summary.by_move.length > 0 && (
        <div className="table-scroll">
          <table className="failure-breakdown">
            <thead>
              <tr>
                <th scope="col">{t("report.col.move")}</th>
                <th scope="col">{t("report.stat.damage")}</th>
                <th scope="col">{t("report.stat.posture_break")}</th>
                <th scope="col">{t("report.stat.death")}</th>
                <th scope="col">{t("report.col.total")}</th>
              </tr>
            </thead>
            <tbody>
              {summary.by_move.map((m) => (
                <tr key={m.move_id}>
                  <td>
                    <MoveName bossId={summary.boss_id} moveId={m.move_id} boss={boss} />
                  </td>
                  <td>{m.damage}</td>
                  <td>{m.posture_break}</td>
                  <td>{m.death}</td>
                  <td>{m.total}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {summary.uncertain > 0 && <p>{t("report.byMove.uncertain", { count: summary.uncertain })}</p>}
    </section>
  );
}

/** One user's data, read-only, for the admin (owner, 2026-12-01): their companion-app fights summed as on their own
 * Summary page, and apart from them their uploaded recordings, which give failure counts only. The two are never merged
 * into one number per move. Anyone but an admin gets the page-not-found message, as on the other admin pages. */
export default function AdminUserSummaryPage() {
  const { userId } = useParams<{ userId: string }>();
  const { status: authStatus, user } = useAuth();
  const { t } = useLanguage();
  const [summary, setSummary] = useState<AdminUserSummary | null>(null);
  const [bosses, setBosses] = useState<Record<string, Boss>>({});
  const [state, setState] = useState<LoadState>("loading");
  const isAdmin = user?.is_admin === true;

  useEffect(() => {
    if (!isAdmin || !userId) return;
    let cancelled = false;
    setState("loading");
    getAdminUserSummary(userId)
      .then((data) => {
        if (cancelled) return;
        setSummary(data);
        setState("ready");
        const ids = new Set([...data.fights.map((f) => f.boss_id), ...data.recordings.map((r) => r.boss_id)]);
        for (const id of ids) {
          getBossById(id)
            .then((boss) => !cancelled && setBosses((b) => ({ ...b, [id]: boss })))
            .catch(() => undefined);
        }
      })
      .catch((err) => {
        if (!cancelled) setState(err instanceof ApiError && err.status === 404 ? "not-found" : "error");
      });
    return () => {
      cancelled = true;
    };
  }, [isAdmin, userId]);

  if (authStatus === "loading" || (isAdmin && state === "loading")) {
    return (
      <main className="page">
        <p>{t("loading")}</p>
      </main>
    );
  }

  if (!isAdmin || state === "not-found") {
    return (
      <main className="page">
        <p role="alert">{t("admin.notFound")}</p>
      </main>
    );
  }

  if (state === "error" || !summary) {
    return (
      <main className="page">
        <Link to="/admin" className="back-link">
          {t("admin.userSummary.back")}
        </Link>
        <p role="alert">{t("admin.userSummary.loadError")}</p>
      </main>
    );
  }

  return (
    <main className="page">
      <Link to="/admin" className="back-link">
        {t("admin.userSummary.back")}
      </Link>
      <h1>{t("admin.userSummary.title", { user: summary.username })}</h1>
      <p>{t("admin.userSummary.intro")}</p>

      <section className="admin-user-fights">
        <h2>{t("admin.userSummary.fights")}</h2>
        {summary.fights.length === 0 ? (
          <p>{t("admin.userSummary.noFights")}</p>
        ) : (
          summary.fights.map((s) => <BossSummary key={s.boss_id} summary={s} boss={bosses[s.boss_id] ?? null} />)
        )}
      </section>

      <section className="admin-user-recordings">
        <h2>{t("admin.userSummary.recordings")}</h2>
        <p className="recording-meta">{t("admin.userSummary.recordingsNote")}</p>
        {summary.recordings.length === 0 ? (
          <p>{t("admin.userSummary.noRecordings")}</p>
        ) : (
          summary.recordings.map((r) => <RecordingsBlock key={r.boss_id} summary={r} boss={bosses[r.boss_id] ?? null} />)
        )}
      </section>
    </main>
  );
}
