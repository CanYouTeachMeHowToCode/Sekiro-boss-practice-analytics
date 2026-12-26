import { Fragment, useState } from "react";
import type { MessageKey } from "../i18n/language";
import { useLanguage } from "../i18n/language";
import type { Boss, MoveHitCount } from "../types";
import { RESULTS, responseLabel } from "../utils/hits";
import MoveName from "./MoveName";

/** The strikes of each move's occurrences (M8; owner, 2026-12-26): one bar per move splitting all its strikes into four
 * results, from good to bad (caught, missed you, met with no HP lost, hit you), with each count and the failures they
 * caused, each failure counted once. A tester needs no response to read it. An administrator, whose rows come with
 * each response and the results of its strikes, can open a move's details. Apart from MoveCountsTable, whose "hit you"
 * counts occurrences, not strikes. The moves that are not certain come last, as one row. */
export default function MoveHitsTable({ rows, bossId, boss }: { rows: MoveHitCount[]; bossId: string; boss: Boss | null }) {
  const { t } = useLanguage();
  const [open, setOpen] = useState<string | null>(null);
  const details = rows.some((m) => m.rows.length > 0);
  const columns = 3 + RESULTS.length + (details ? 1 : 0);
  return (
    <>
      <ul className="hit-legend" aria-label={t("hits.legend")}>
        {RESULTS.map((r) => (
          <li key={r}>
            <span className={`hit-swatch hit-${r}`} aria-hidden="true" />
            {t(`hits.legend.${r}` as MessageKey)}
          </li>
        ))}
      </ul>
      <div className="table-scroll">
        <table className="failure-breakdown move-hits">
          <thead>
            <tr>
              <th scope="col">{t("report.col.move")}</th>
              <th scope="col">{t("hits.col.bar")}</th>
              {RESULTS.map((r) => (
                <th scope="col" key={r}>
                  {t(`hits.result.${r}` as MessageKey)}
                </th>
              ))}
              <th scope="col">{t("hits.col.failures")}</th>
              {details && (
                <th scope="col">
                  <span className="visually-hidden">{t("hits.details")}</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => {
              const key = m.move_id ?? "uncertain";
              const shown = open === key;
              return (
                <Fragment key={key}>
                  <tr>
                    <td>
                      {m.move_id ? <MoveName bossId={bossId} moveId={m.move_id} boss={boss} /> : t("hits.uncertainMove")}
                    </td>
                    <td>
                      <ResultBar move={m} />
                    </td>
                    {RESULTS.map((r) => (
                      <td key={r}>{m[r]}</td>
                    ))}
                    <td>{m.failures}</td>
                    {details && (
                      <td>
                        {m.rows.length > 0 && (
                          <button
                            type="button"
                            className="btn btn-small"
                            aria-expanded={shown}
                            onClick={() => setOpen(shown ? null : key)}
                          >
                            {t("hits.details")}
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                  {shown && (
                    <tr className="hit-detail">
                      <td colSpan={columns}>
                        <ResponseRows move={m} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** A thin bar of the move's strikes, each result's part as wide as its share; a result at zero draws nothing. */
function ResultBar({ move }: { move: MoveHitCount }) {
  const { t } = useLanguage();
  const label = t("hits.barLabel", {
    hits: move.hits, caught: move.caught, missed: move.missed, touched: move.touched, struck: move.struck,
  });
  return (
    <div className="hit-bar" role="img" aria-label={label} title={label}>
      {RESULTS.filter((r) => move[r] > 0).map((r) => (
        <span key={r} className={`hit-${r}`} style={{ flexGrow: move[r] }} />
      ))}
    </div>
  );
}

/** Each response among the move's strikes with the results of those strikes, marked when it is inferred or to check. */
function ResponseRows({ move }: { move: MoveHitCount }) {
  const { t } = useLanguage();
  return (
    <table className="hit-rows">
      <caption>{t("hits.detail.caption")}</caption>
      <thead>
        <tr>
          <th scope="col">{t("hits.detail.response")}</th>
          {RESULTS.map((r) => (
            <th scope="col" key={r}>
              {t(`hits.result.${r}` as MessageKey)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {move.rows.map((row) => {
          const name = responseLabel(row.response, t);
          return (
            <tr key={`${row.response}:${row.source}`}>
              <td>
                {row.source === "verdict"
                  ? name
                  : t("hits.withSource", { response: name, source: t(`hits.source.${row.source}` as MessageKey) })}
              </td>
              {RESULTS.map((r) => (
                <td key={r}>{row[r] || ""}</td>
              ))}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
