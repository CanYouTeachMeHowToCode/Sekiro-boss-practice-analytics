import { useState } from "react";
import { useLanguage } from "../i18n/language";
import type { MessageKey } from "../i18n/language";
import type { Boss, FailureTypeCounts, MoveCount } from "../types";
import { failuresOf, sharePercent } from "../utils/moveCounts";
import type { FailureMetric } from "../utils/moveCounts";
import { moveLabel } from "../utils/moves";

const METRICS: { metric: FailureMetric; label: MessageKey }[] = [
  { metric: "death", label: "report.stat.death" },
  { metric: "posture_break", label: "report.stat.posture_break" },
  { metric: "damage", label: "report.stat.damage" },
  { metric: "all", label: "chart.metric.all" },
];

interface Bar {
  key: string;
  name: string;
  count: number;
  // how often the move came and hit you; none for the failures whose move is not certain
  move: MoveCount | null;
}

/** Which moves caused the failures, one horizontal bar per move, most first (owner, 2026-11-30): deaths at first, or
 * every failure when there was no death; the failures whose move is not certain get a grey bar of their own, last.
 * Each bar shows its count and its share; hovering or focusing it adds how often the move came and hit. The table
 * beside the chart has every number, so nothing is only in the chart. */
export default function FailureBars({
  rows,
  uncertain,
  boss,
}: {
  rows: MoveCount[];
  uncertain: FailureTypeCounts;
  boss: Boss | null;
}) {
  const { language, t } = useLanguage();
  const anyDeath = uncertain.death + rows.reduce((sum, m) => sum + m.death, 0) > 0;
  const [metric, setMetric] = useState<FailureMetric>(anyDeath ? "death" : "all");
  const metricLabel = t(METRICS.find((m) => m.metric === metric)!.label);

  const bars: Bar[] = rows
    .map((m) => ({ key: m.move_id, name: moveLabel(boss, m.move_id, language), count: failuresOf(m, metric), move: m }))
    .filter((b) => b.count > 0)
    .sort((a, b) => b.count - a.count || b.move.death - a.move.death || a.name.localeCompare(b.name));
  const unsure = failuresOf(uncertain, metric);
  if (unsure > 0) bars.push({ key: "uncertain", name: t("report.stat.uncertain"), count: unsure, move: null });
  const total = bars.reduce((sum, b) => sum + b.count, 0);
  const max = Math.max(1, ...bars.map((b) => b.count));

  return (
    <figure className="failure-chart">
      <div className="chart-controls" role="radiogroup" aria-label={t("chart.metric")}>
        {METRICS.map((m) => (
          <button
            key={m.metric}
            type="button"
            role="radio"
            aria-checked={metric === m.metric}
            className={metric === m.metric ? "chart-control selected" : "chart-control"}
            onClick={() => setMetric(m.metric)}
          >
            {t(m.label)}
          </button>
        ))}
      </div>
      {total === 0 ? (
        <p className="chart-empty">{t("chart.empty", { what: metricLabel })}</p>
      ) : (
        <ol className="bar-list">
          {bars.map((b) => {
            const share = sharePercent(b.count, total);
            const value = t("chart.value", { count: b.count, share });
            const detail = b.move ? t("chart.cameHit", { came: b.move.came, hit: b.move.hit }) : t("chart.unsureDetail");
            return (
              <li
                key={b.key}
                className={b.move ? "bar-row" : "bar-row uncertain"}
                tabIndex={0}
                aria-label={`${b.name}: ${metricLabel} ${value}. ${detail}`}
              >
                <span className="bar-name">{b.name}</span>
                <span className="bar-track">
                  <span className="bar-fill" style={{ width: `${(b.count / max) * 100}%` }} />
                </span>
                <span className="bar-value">{value}</span>
                <span className="bar-tooltip" aria-hidden="true">
                  <strong>
                    {metricLabel} {value}
                  </strong>
                  <span>{detail}</span>
                </span>
              </li>
            );
          })}
        </ol>
      )}
      <figcaption>{t("chart.caption", { what: metricLabel, count: total })}</figcaption>
    </figure>
  );
}
