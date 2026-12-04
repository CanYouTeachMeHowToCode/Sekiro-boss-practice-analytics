import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { deleteFight, listFights } from "../api/companion";
import { deleteRecording, listRecordings } from "../api/recordings";
import { useAuth } from "../auth/authContext";
import LoginPrompt from "../components/LoginPrompt";
import { bossName } from "../i18n/content";
import { useLanguage } from "../i18n/language";
import type { BossSummary, Fight, Recording } from "../types";
import { fightName, fightOutcome, fightStatusLabel, isFightPending } from "../utils/fights";
import { useBosses } from "../utils/useBosses";
import { LIST_POLL_MS, formatDuration, formatUploadTime, isPending, statusLabel } from "../utils/recordings";

type Item = { kind: "recording"; recording: Recording } | { kind: "fight"; fight: Fight };

const createdAt = (item: Item) => (item.kind === "recording" ? item.recording.created_at : item.fight.created_at);

/** The user's uploaded recordings and the fights the companion app sent, newest first, with where each one is. */
export default function RecordingsPage() {
  const { status: authStatus, user } = useAuth();
  const { language, t } = useLanguage();
  const [items, setItems] = useState<Item[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [deleteFailed, setDeleteFailed] = useState(false);
  const bosses = useBosses(user !== null);

  /** An uploaded recording by its boss and when it was uploaded (its file name is on the line below); the file name
   * alone until the bosses load. */
  function recordingName(recording: Recording, boss: BossSummary | undefined): string {
    if (!boss) return recording.filename;
    return t("recordings.recordingName", {
      boss: bossName(boss, language),
      time: formatUploadTime(recording.created_at, language),
    });
  }

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    let timer: number | undefined;
    let loaded = false;
    const load = () => {
      Promise.all([listRecordings(), listFights()])
        .then(([recordings, fights]) => {
          if (cancelled) return;
          loaded = true;
          const merged: Item[] = [
            ...recordings.map((recording) => ({ kind: "recording" as const, recording })),
            ...fights.map((fight) => ({ kind: "fight" as const, fight })),
          ];
          merged.sort((a, b) => createdAt(b).localeCompare(createdAt(a)));
          setItems(merged);
          setLoadFailed(false);
          if (recordings.some((r) => isPending(r.status)) || fights.some((f) => isFightPending(f.status)))
            timer = window.setTimeout(load, LIST_POLL_MS);
        })
        .catch(() => {
          if (cancelled) return;
          // a failed refresh keeps the list it has and tries again; a failed first load is an error
          if (loaded) timer = window.setTimeout(load, LIST_POLL_MS);
          else setLoadFailed(true);
        });
    };
    load();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [user]);

  async function handleDeleteRecording(recording: Recording) {
    if (!window.confirm(t("recordings.deleteConfirm", { file: recording.filename }))) return;
    setDeleteFailed(false);
    try {
      await deleteRecording(recording.id);
      setItems((rows) => rows?.filter((r) => !(r.kind === "recording" && r.recording.id === recording.id)) ?? null);
    } catch {
      setDeleteFailed(true);
    }
  }

  async function handleDeleteFight(fight: Fight) {
    if (!window.confirm(t("fight.deleteConfirm"))) return;
    setDeleteFailed(false);
    try {
      await deleteFight(fight.id);
      setItems((rows) => rows?.filter((r) => !(r.kind === "fight" && r.fight.id === fight.id)) ?? null);
    } catch {
      setDeleteFailed(true);
    }
  }

  if (authStatus === "loading") {
    return (
      <main className="page">
        <p>{t("loading")}</p>
      </main>
    );
  }

  return (
    <main className="page">
      <h1>{t("recordings.heading")}</h1>
      <p>{t("recordings.intro")}</p>
      {!user ? (
        <LoginPrompt rest="recordings.loginPrompt" />
      ) : (
        <>
          <div className="form-actions">
            <Link to="/recordings/upload" className="btn btn-primary">
              {t("recordings.upload")}
            </Link>
            <Link to="/companion" className="btn">
              {t("recordings.companionLink")}
            </Link>
            {items?.some((item) => item.kind === "fight" && item.fight.status === "done") && (
              <Link to="/fights/summary" className="btn">
                {t("fight.summaryLink")}
              </Link>
            )}
          </div>
          {deleteFailed && <p role="alert">{t("recordings.deleteError")}</p>}
          {loadFailed ? (
            <p role="alert">{t("recordings.loadError")}</p>
          ) : items === null ? (
            <p>{t("loading")}</p>
          ) : items.length === 0 ? (
            <p className="recordings-empty">{t("recordings.empty")}</p>
          ) : (
            <ul className="recording-list">
              {items.map((item) =>
                item.kind === "recording" ? (
                  <li key={`r${item.recording.id}`} className={`recording-item status-${item.recording.status}`}>
                    <div className="recording-main">
                      <Link to={`/recordings/${item.recording.id}`} className="recording-name">
                        {recordingName(item.recording, bosses[item.recording.boss_id])}
                      </Link>
                      <p className="recording-meta">
                        {[
                          t("recordings.fromUpload"),
                          item.recording.filename,
                          item.recording.duration_s !== null ? formatDuration(item.recording.duration_s) : null,
                          item.recording.height !== null
                            ? t("recordings.resolution", { height: item.recording.height })
                            : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    </div>
                    <span className="recording-status">{statusLabel(item.recording, t)}</span>
                    <button type="button" className="btn btn-small" onClick={() => handleDeleteRecording(item.recording)}>
                      {t("recordings.delete")}
                    </button>
                  </li>
                ) : (
                  <li key={`f${item.fight.id}`} className={`recording-item fight-item status-${item.fight.status}`}>
                    <div className="recording-main">
                      <Link to={`/fights/${item.fight.id}`} className="recording-name">
                        {fightName(item.fight, language, t, bosses[item.fight.boss_id])}
                      </Link>
                      <p className="recording-meta">
                        {[
                          t("recordings.fromCompanion"),
                          item.fight.duration_s !== null ? formatDuration(item.fight.duration_s) : null,
                          fightOutcome(item.fight, t),
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    </div>
                    <span className="recording-status">{fightStatusLabel(item.fight, t)}</span>
                    <button type="button" className="btn btn-small" onClick={() => handleDeleteFight(item.fight)}>
                      {t("recordings.delete")}
                    </button>
                  </li>
                )
              )}
            </ul>
          )}
        </>
      )}
    </main>
  );
}
