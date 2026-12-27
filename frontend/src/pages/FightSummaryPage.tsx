import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getBossById } from "../api/bosses";
import { getFightSummary, getPractice } from "../api/companion";
import { useAuth } from "../auth/authContext";
import FailureBars from "../components/FailureBars";
import LoginPrompt from "../components/LoginPrompt";
import MoveCountsTable from "../components/MoveCountsTable";
import MoveHitsTable from "../components/MoveHitsTable";
import MoveName from "../components/MoveName";
import PracticeSuggestions from "../components/PracticeSuggestions";
import { bossName } from "../i18n/content";
import { useLanguage } from "../i18n/language";
import type { Boss, BossPractice, FightSummary } from "../types";
import { someInferred } from "../utils/hits";
import { FAILURE_KINDS, cameHitText, failuresOf, sharePercent } from "../utils/moveCounts";
import { moveCounter } from "../utils/moves";
import { formatUploadTime } from "../utils/recordings";

/** How many of the moves that killed the player most the summary names, each with how to deal with it. */
const DEADLIEST = 3;

/** One boss's fights summed up; also the admin's view of one user (AdminUserSummaryPage). */
export function BossSummary({ summary, boss }: { summary: FightSummary; boss: Boss | null }) {
  const { language, t } = useLanguage();
  const bossId = summary.boss_id;
  const total = (kind: (typeof FAILURE_KINDS)[number]) =>
    summary.uncertain_failures[kind] + summary.by_move.reduce((sum, m) => sum + m[kind], 0);
  const deaths = total("death");
  const deadliest = summary.by_move
    .filter((m) => m.death > 0)
    .sort((a, b) => b.death - a.death || failuresOf(b, "all") - failuresOf(a, "all") || b.hit - a.hit)
    .slice(0, DEADLIEST);

  return (
    <section className="fight-summary">
      <h2>{boss ? bossName(boss, language) : bossId}</h2>
      {summary.first_at && summary.last_at && (
        <p className="recording-meta">
          {t("summary.range", {
            first: formatUploadTime(summary.first_at, language),
            last: formatUploadTime(summary.last_at, language),
          })}
        </p>
      )}
      <div className="stat-grid">
        <div>
          <h3>{t("summary.stat.fights")}</h3>
          <p>{summary.fights}</p>
        </div>
        <div>
          <h3>{t("summary.stat.won")}</h3>
          <p>{summary.won}</p>
        </div>
        {[...FAILURE_KINDS].reverse().map((kind) => (
          <div key={kind}>
            <h3>{t(`report.stat.${kind}`)}</h3>
            <p>{total(kind)}</p>
          </div>
        ))}
      </div>

      <section className="deadliest">
        <h3>{t("summary.deadliest")}</h3>
        {deadliest.length === 0 ? (
          <p>{t("summary.deadliest.none")}</p>
        ) : (
          <ol>
            {deadliest.map((m) => {
              const counter = moveCounter(boss, m.move_id, language);
              return (
                <li key={m.move_id}>
                  <p className="deadliest-move">
                    <MoveName bossId={bossId} moveId={m.move_id} boss={boss} />
                  </p>
                  <p className="recording-meta">
                    <span className="keep-together">
                      {t("summary.deadliest.deaths", { deaths: m.death, share: sharePercent(m.death, deaths) })}
                    </span>
                    {" · "}
                    <span className="keep-together">{cameHitText(m, t)}</span>
                  </p>
                  {counter && <p className="move-counter">{t("moveset.counter", { text: counter })}</p>}
                </li>
              );
            })}
          </ol>
        )}
      </section>

      <section>
        <h3>{t("chart.heading")}</h3>
        <FailureBars rows={summary.by_move} uncertain={summary.uncertain_failures} boss={boss} />
      </section>

      <section>
        <h3>{t("fight.byMove")}</h3>
        <p>{t("summary.byMove.intro")}</p>
        <MoveCountsTable rows={summary.by_move} bossId={bossId} boss={boss} />
        {summary.uncertain_occurrences > 0 && (
          <p>{t("fight.byMove.uncertain", { count: summary.uncertain_occurrences })}</p>
        )}
      </section>

      <section className="hits-by-move">
        <h3>{t("hits.heading")}</h3>
        {summary.hits_fights === 0 ? (
          <p>{t("summary.hits.none")}</p>
        ) : (
          <>
            <p>{t("summary.hits.intro")}</p>
            {someInferred([], summary.by_move_hits) && <p>{t("summary.hits.inferred")}</p>}
            {summary.hits_fights < summary.fights && (
              <p className="recording-meta">{t("summary.hits.coverage", { n: summary.hits_fights, m: summary.fights })}</p>
            )}
            <MoveHitsTable rows={summary.by_move_hits} bossId={bossId} boss={boss} />
          </>
        )}
      </section>
    </section>
  );
}

/** All of the user's analysed fights added up, per boss: which moves kill them most and how to deal with those, a chart
 * of the failures by move, and every move's counts (owner, 2026-11-30). Only the companion app's fights: an uploaded
 * recording does not know how often each move came. An administrator also gets M7's practice suggestions on their own
 * fights first (research/failure_attribution/plan_m7.md, D6); nobody else asks for them. */
export default function FightSummaryPage() {
  const { status: authStatus, user } = useAuth();
  const { t } = useLanguage();
  const [summaries, setSummaries] = useState<FightSummary[] | null>(null);
  const [bosses, setBosses] = useState<Record<string, Boss>>({});
  const [failed, setFailed] = useState(false);
  const [practice, setPractice] = useState<BossPractice[] | null>(null);
  const [practiceFailed, setPracticeFailed] = useState(false);
  const isAdmin = user?.is_admin === true;

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    getFightSummary()
      .then((data) => {
        if (cancelled) return;
        setSummaries(data);
        for (const s of data) {
          getBossById(s.boss_id)
            .then((boss) => !cancelled && setBosses((b) => ({ ...b, [s.boss_id]: boss })))
            .catch(() => undefined);
        }
      })
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [user]);

  useEffect(() => {
    if (!isAdmin) return;
    let cancelled = false;
    setPractice(null);
    setPracticeFailed(false);
    getPractice()
      .then((data) => !cancelled && setPractice(data))
      .catch(() => !cancelled && setPracticeFailed(true));
    return () => {
      cancelled = true;
    };
  }, [isAdmin, user]);

  return (
    <main className="page">
      <Link to="/recordings" className="back-link">
        {t("report.back")}
      </Link>
      <h1>{t("summary.title")}</h1>
      <p>{t("summary.intro")}</p>
      {authStatus === "loading" ? (
        <p>{t("loading")}</p>
      ) : !user ? (
        <LoginPrompt rest="recordings.loginPrompt" />
      ) : failed ? (
        <p role="alert">{t("summary.loadError")}</p>
      ) : summaries === null ? (
        <p>{t("loading")}</p>
      ) : summaries.length === 0 ? (
        <p>
          {t("summary.empty")} <Link to="/companion">{t("summary.companionLink")}</Link>
        </p>
      ) : (
        <>
          {isAdmin && (
            <PracticeSuggestions
              bossIds={summaries.map((s) => s.boss_id)}
              practice={practice}
              failed={practiceFailed}
              bosses={bosses}
            />
          )}
          {summaries.map((s) => (
            <BossSummary key={s.boss_id} summary={s} boss={bosses[s.boss_id] ?? null} />
          ))}
        </>
      )}
    </main>
  );
}
