import MoveName from "./MoveName";
import { bossName } from "../i18n/content";
import { useLanguage } from "../i18n/language";
import type { MessageKey, Translate } from "../i18n/language";
import type { Boss, BossPractice, Recommendation } from "../types";
import { responseLabel } from "../utils/hits";
import { sharePercent } from "../utils/moveCounts";
import { moveCounter } from "../utils/moves";

/** "Handled 55% (6 of 11): 3 perfect, 2 guarded, 1 avoided (inferred); 5 failed": a tier only when it is not 0, so
 * every number adds up to the fraction (plan_m7.md step 3). */
function rateText(r: Recommendation, t: Translate): string {
  const parts = (pairs: [MessageKey, number][]) =>
    pairs
      .filter(([, n]) => n > 0)
      .map(([key, n]) => t(key, { n }))
      .join(t("listSeparator"));
  const success = parts([
    ["practice.rate.perfect", r.perfect],
    ["practice.rate.guarded", r.guarded],
    ["practice.rate.avoided", r.avoided],
    ["practice.rate.outOfReach", r.out_of_reach],
  ]);
  const failed = parts([
    ["practice.rate.failed", r.failed],
    ["practice.rate.unhandled", r.unhandled],
  ]);
  return t("practice.rate", {
    pct: sharePercent(r.success, r.denominator),
    success: r.success,
    denominator: r.denominator,
    parts: success ? t("practice.rate.groups", { success, failed }) : failed,
  });
}

/** One move to practise: only the sentences whose facts reached their thresholds (D4), each number traceable. */
function Suggestion({ r, bossId, boss }: { r: Recommendation; bossId: string; boss: Boss | null }) {
  const { language, t } = useLanguage();
  const counter = moveCounter(boss, r.move_id, language);
  const focus = r.focus;
  const response = r.focus_response;
  // the occurrences the rate counts, named when they are not all of them (owner, 2026-12-26)
  const came =
    r.denominator === r.occurrences
      ? t("practice.came", { n: r.occurrences, failed: r.failed })
      : t("practice.cameCounted", { n: r.occurrences, counted: r.denominator, failed: r.failed });
  return (
    <li>
      <p className="deadliest-move">
        <MoveName bossId={bossId} moveId={r.move_id} boss={boss} />
      </p>
      <p className="practice-fact">{came}</p>
      <p className="practice-fact">{rateText(r, t)}</p>
      {focus && (
        <p className="practice-fact">
          {t("practice.focus", {
            // "Strike 12" / "第 12 下" kept on one line
            position: t(focus.kind === "shot" ? "hits.shot" : "hits.strike", { n: focus.number }).replace(/ /g, "\u00a0"),
            there: focus.count,
            failed: r.failed,
          })}
        </p>
      )}
      {focus && response && (
        <p className="practice-fact">
          {t(focus.kind === "shot" ? "practice.focusResponse.shot" : "practice.focusResponse.strike", {
            response: responseLabel(response.response, t),
            source: t(`hits.source.${response.source}`),
            count: response.count,
            there: focus.count,
          })}
        </p>
      )}
      {counter && <p className="move-counter">{t("practice.counter", { text: counter })}</p>}
    </li>
  );
}

/** One boss's suggestions; null practice when none of its fights has the per-hit analysis (analysed before it). */
function BossSuggestions({ bossId, practice, boss }: { bossId: string; practice: BossPractice | null; boss: Boss | null }) {
  const { language, t } = useLanguage();
  return (
    <section className="practice-boss">
      <h3>{boss ? bossName(boss, language) : bossId}</h3>
      {practice === null ? (
        <p>{t("practice.noHits")}</p>
      ) : (
        <>
          <p className="recording-meta">
            {practice.fights === 1 ? t("practice.basis.one") : t("practice.basis", { fights: practice.fights })}
          </p>
          {practice.recommendations.length === 0 ? (
            <p>{t("practice.none")}</p>
          ) : (
            <ol>
              {practice.recommendations.map((r) => (
                <Suggestion key={r.move_id} r={r} bossId={bossId} boss={boss} />
              ))}
            </ol>
          )}
        </>
      )}
    </section>
  );
}

/** M7's practice suggestions (research/failure_attribution/plan_m7.md, steps 3 and 4): per boss the moves to practise
 * first, in the words the owner approved. An administrator's only for now (D6, D7): the pages render it for one, and the
 * API answers anyone else with a 404. `bossIds` are the summary's bosses, in its order, so a boss whose fights all
 * predate the per-hit analysis still shows, saying so. `practice` null while loading. */
export default function PracticeSuggestions({
  bossIds,
  practice,
  failed,
  bosses,
}: {
  bossIds: string[];
  practice: BossPractice[] | null;
  failed: boolean;
  bosses: Record<string, Boss>;
}) {
  const { t } = useLanguage();
  return (
    <section className="practice-suggestions">
      <h2>{t("practice.heading")}</h2>
      {failed ? (
        <p role="alert">{t("practice.loadError")}</p>
      ) : practice === null ? (
        <p>{t("practice.loading")}</p>
      ) : (
        <>
          <p>{t("practice.intro")}</p>
          {bossIds.map((id) => (
            <BossSuggestions
              key={id}
              bossId={id}
              practice={practice.find((p) => p.boss_id === id) ?? null}
              boss={bosses[id] ?? null}
            />
          ))}
        </>
      )}
    </section>
  );
}
