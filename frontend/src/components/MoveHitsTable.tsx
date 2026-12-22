import { useLanguage } from "../i18n/language";
import type { Boss, MoveHitCount } from "../types";
import { OUTCOMES, RESPONSES, distributionText, outcomeLabel, responseLabel } from "../utils/hits";
import MoveName from "./MoveName";

/** The strikes of each move's occurrences (M8): how many, the player's responses, their outcomes, and the failures they
 * fall to, each counted once. Apart from MoveCountsTable, whose "hit you" counts occurrences, not strikes. The moves
 * that are not certain come last, as one row. */
export default function MoveHitsTable({ rows, bossId, boss }: { rows: MoveHitCount[]; bossId: string; boss: Boss | null }) {
  const { t } = useLanguage();
  return (
    <div className="table-scroll">
      <table className="failure-breakdown move-hits">
        <thead>
          <tr>
            <th scope="col">{t("report.col.move")}</th>
            <th scope="col">{t("hits.col.hits")}</th>
            <th scope="col">{t("hits.col.failures")}</th>
            <th scope="col">{t("hits.col.responses")}</th>
            <th scope="col">{t("hits.col.outcomes")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((m) => (
            <tr key={m.move_id ?? "uncertain"}>
              <td>
                {m.move_id ? <MoveName bossId={bossId} moveId={m.move_id} boss={boss} /> : t("hits.uncertainMove")}
              </td>
              <td>{m.hits}</td>
              <td>{m.failures}</td>
              <td>{distributionText(m.responses, RESPONSES, responseLabel, t)}</td>
              <td>{distributionText(m.outcomes, OUTCOMES, outcomeLabel, t)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
