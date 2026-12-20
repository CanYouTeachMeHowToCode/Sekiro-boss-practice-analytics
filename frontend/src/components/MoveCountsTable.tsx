import { useState } from "react";
import { useLanguage } from "../i18n/language";
import type { MessageKey } from "../i18n/language";
import type { Boss, MoveCount } from "../types";
import { FAILURE_KINDS, formatHitRate, sortMoveCounts } from "../utils/moveCounts";
import type { MoveSortKey } from "../utils/moveCounts";
import { moveLabel } from "../utils/moves";
import MoveName from "./MoveName";

const COLUMNS: { key: MoveSortKey; label: MessageKey }[] = [
  { key: "came", label: "fight.col.came" },
  { key: "hit", label: "fight.col.hit" },
  { key: "rate", label: "fight.col.rate" },
  ...FAILURE_KINDS.map((kind) => ({ key: kind, label: `report.stat.${kind}` as MessageKey })),
];

/** How often each move came, hit and caused each kind of failure. Sorted by deaths at first; a column's header sorts
 * by that column, most first, and a second click turns the order around. */
export default function MoveCountsTable({ rows, bossId, boss }: { rows: MoveCount[]; bossId: string; boss: Boss | null }) {
  const { language, t } = useLanguage();
  const [sort, setSort] = useState<{ key: MoveSortKey; ascending: boolean }>({ key: "death", ascending: false });
  const sorted = sortMoveCounts(rows, sort.key, sort.ascending, (id) => moveLabel(boss, id, language));

  function sortBy(key: MoveSortKey) {
    setSort((s) => (s.key === key ? { key, ascending: !s.ascending } : { key, ascending: false }));
  }

  return (
    <div className="table-scroll">
      <table className="failure-breakdown move-counts">
        <thead>
          <tr>
            <th scope="col">{t("report.col.move")}</th>
            {COLUMNS.map(({ key, label }) => {
              const active = sort.key === key;
              return (
                <th
                  key={key}
                  scope="col"
                  aria-sort={active ? (sort.ascending ? "ascending" : "descending") : "none"}
                >
                  <button type="button" className="sort-button" onClick={() => sortBy(key)}>
                    {t(label)}
                    <span className="sort-mark" aria-hidden="true">
                      {active ? (sort.ascending ? "▲" : "▼") : ""}
                    </span>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((m) => (
            <tr key={m.move_id}>
              <td>
                <MoveName bossId={bossId} moveId={m.move_id} boss={boss} />
              </td>
              <td>{m.came}</td>
              <td>{m.hit}</td>
              <td>{formatHitRate(m)}</td>
              <td>{m.damage}</td>
              <td>{m.posture_break}</td>
              <td>{m.death}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
