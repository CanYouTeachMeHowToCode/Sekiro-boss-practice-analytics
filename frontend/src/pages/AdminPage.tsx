import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { companionLogUrl, listAdminFights, listAdminRecordings, listAdminUsers, listCompanionLogs } from "../api/admin";
import { useAuth } from "../auth/authContext";
import { useLanguage } from "../i18n/language";
import type { AdminCompanionLog, AdminFight, AdminRecording, AdminUser } from "../types";
import { fightChecks, fightName, fightOutcome, fightRejectReason, fightStatusLabel } from "../utils/fights";
import { useBosses } from "../utils/useBosses";
import { LIST_POLL_MS, formatDuration, formatUploadTime, rejectReason, statusLabel } from "../utils/recordings";

/** The read-only admin view of every user's recordings (owner decision, 2026-11-18) and of the fights the companion
 * app sent (2026-11-30). It checks for new uploads and progress every few seconds. For anyone but an admin it is a
 * page that does not exist. */
export default function AdminPage() {
  const { status: authStatus, user } = useAuth();
  const { language, t } = useLanguage();
  const [recordings, setRecordings] = useState<AdminRecording[] | null>(null);
  const [fights, setFights] = useState<AdminFight[] | null>(null);
  const [logs, setLogs] = useState<AdminCompanionLog[] | null>(null);
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const bosses = useBosses(user?.is_admin === true);
  const isAdmin = user?.is_admin === true;

  useEffect(() => {
    if (!isAdmin) return;
    let cancelled = false;
    let timer: number | undefined;
    let loaded = false;
    const load = () => {
      Promise.all([listAdminRecordings(), listAdminFights(), listCompanionLogs(), listAdminUsers()])
        .then(([recordingRows, fightRows, logRows, userRows]) => {
          if (cancelled) return;
          loaded = true;
          setRecordings(recordingRows);
          setFights(fightRows);
          setLogs(logRows);
          setUsers(userRows);
          setLoadFailed(false);
          timer = window.setTimeout(load, LIST_POLL_MS);
        })
        .catch(() => {
          if (cancelled) return;
          // a failed refresh keeps the lists it has and tries again; a failed first load is an error
          if (loaded) timer = window.setTimeout(load, LIST_POLL_MS);
          else setLoadFailed(true);
        });
    };
    load();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [isAdmin]);

  if (authStatus === "loading") {
    return (
      <main className="page">
        <p>{t("loading")}</p>
      </main>
    );
  }

  if (!isAdmin) {
    return (
      <main className="page">
        <p role="alert">{t("admin.notFound")}</p>
      </main>
    );
  }

  function video(r: AdminRecording): string {
    return [
      r.width !== null && r.height !== null ? `${r.width}×${r.height}` : null,
      r.duration_s !== null ? formatDuration(r.duration_s) : null,
      r.fps !== null ? `${Math.round(r.fps)} fps` : null,
    ]
      .filter(Boolean)
      .join(" · ");
  }

  function problem(r: AdminRecording): string {
    if (r.status === "rejected") return rejectReason(r.reject_code, t);
    if (r.status === "failed") return r.error ?? "";
    return "";
  }

  function fightProblem(f: AdminFight): string {
    if (f.status === "rejected") return fightRejectReason(f.reject_code, t);
    if (f.status === "failed") return f.error ?? "";
    return "";
  }

  return (
    <main className="page page-wide">
      <h1>{t("admin.heading")}</h1>
      <p>{t("admin.intro")}</p>
      {loadFailed ? (
        <p role="alert">{t("admin.loadError")}</p>
      ) : recordings === null ? (
        <p>{t("loading")}</p>
      ) : recordings.length === 0 ? (
        <p>{t("admin.empty")}</p>
      ) : (
        <div className="table-scroll">
          <table className="admin-recordings">
            <thead>
              <tr>
                <th scope="col">{t("admin.col.owner")}</th>
                <th scope="col">{t("admin.col.file")}</th>
                <th scope="col">{t("admin.col.status")}</th>
                <th scope="col">{t("admin.col.video")}</th>
                <th scope="col">{t("admin.col.uploaded")}</th>
                <th scope="col">{t("admin.col.finished")}</th>
                <th scope="col">{t("admin.col.problem")}</th>
              </tr>
            </thead>
            <tbody>
              {recordings.map((r) => (
                <tr key={r.id} className={`status-${r.status}`}>
                  <td>{r.owner}</td>
                  <td>
                    <Link to={`/admin/recordings/${r.id}`}>{r.filename}</Link>
                  </td>
                  <td>{statusLabel(r, t)}</td>
                  <td>{video(r)}</td>
                  <td>{formatUploadTime(r.created_at, language)}</td>
                  <td>{r.processed_at ? formatUploadTime(r.processed_at, language) : ""}</td>
                  <td>{problem(r)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!loadFailed && fights !== null && (
        <section className="admin-fights">
          <h2>{t("admin.fights.heading")}</h2>
          <p>{t("admin.fights.intro")}</p>
          {fights.length === 0 ? (
            <p>{t("admin.fights.empty")}</p>
          ) : (
            <div className="table-scroll">
              <table className="admin-recordings">
                <thead>
                  <tr>
                    <th scope="col">{t("admin.col.owner")}</th>
                    <th scope="col">{t("admin.col.fight")}</th>
                    <th scope="col">{t("admin.col.status")}</th>
                    <th scope="col">{t("admin.col.result")}</th>
                    <th scope="col">{t("admin.col.uploaded")}</th>
                    <th scope="col">{t("admin.col.finished")}</th>
                    <th scope="col">{t("admin.col.checks")}</th>
                    <th scope="col">{t("admin.col.problem")}</th>
                  </tr>
                </thead>
                <tbody>
                  {fights.map((f) => (
                    <tr key={f.id} className={`status-${f.status}`}>
                      <td>{f.owner}</td>
                      <td>
                        <Link to={`/admin/fights/${f.id}`}>{fightName(f, language, t, bosses[f.boss_id])}</Link>
                      </td>
                      <td>{fightStatusLabel(f, t)}</td>
                      <td>
                        {[f.duration_s !== null ? formatDuration(f.duration_s) : null, fightOutcome(f, t)]
                          .filter(Boolean)
                          .join(" · ")}
                      </td>
                      <td>{formatUploadTime(f.created_at, language)}</td>
                      <td>{f.processed_at ? formatUploadTime(f.processed_at, language) : ""}</td>
                      <td className={f.chain_mismatches ? "admin-check-warn" : undefined}>{fightChecks(f, t)}</td>
                      <td>{fightProblem(f)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {!loadFailed && users !== null && (
        <section className="admin-users">
          <h2>{t("admin.users.heading")}</h2>
          <p>{t("admin.users.intro")}</p>
          {users.length === 0 ? (
            <p>{t("admin.users.empty")}</p>
          ) : (
            <div className="table-scroll">
              <table className="admin-recordings">
                <thead>
                  <tr>
                    <th scope="col">{t("admin.col.owner")}</th>
                    <th scope="col">{t("admin.users.col.fights")}</th>
                    <th scope="col">{t("admin.users.col.recordings")}</th>
                    <th scope="col">{t("admin.users.summary")}</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td>
                        {u.username}
                        {u.is_admin ? ` (${t("admin.users.admin")})` : ""}
                      </td>
                      <td>{u.fights}</td>
                      <td>{u.recordings}</td>
                      <td>
                        <Link to={`/admin/users/${encodeURIComponent(u.id)}/summary`}>{t("admin.users.summary")}</Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {!loadFailed && logs !== null && (
        <section className="admin-logs">
          <h2>{t("admin.logs.heading")}</h2>
          <p>{t("admin.logs.intro")}</p>
          {logs.length === 0 ? (
            <p>{t("admin.logs.empty")}</p>
          ) : (
            <div className="table-scroll">
              <table className="admin-recordings">
                <thead>
                  <tr>
                    <th scope="col">{t("admin.logs.col.number")}</th>
                    <th scope="col">{t("admin.col.owner")}</th>
                    <th scope="col">{t("admin.logs.col.app")}</th>
                    <th scope="col">{t("admin.logs.col.sent")}</th>
                    <th scope="col">{t("admin.logs.col.size")}</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((l) => (
                    <tr key={l.id}>
                      <td>
                        <a href={companionLogUrl(l.id)} target="_blank" rel="noreferrer">
                          #{l.id}
                        </a>
                      </td>
                      <td>{l.owner}</td>
                      <td>{l.app_version}</td>
                      <td>{formatUploadTime(l.created_at, language)}</td>
                      <td>{t("admin.logs.size", { kb: Math.max(1, Math.round(l.size_bytes / 1024)) })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </main>
  );
}
