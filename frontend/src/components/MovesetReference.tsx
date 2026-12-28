import { useContext, useEffect, useState } from "react";
import { moveClipUrl } from "../api/bosses";
import { AuthContext } from "../auth/authContext";
import { moveName, moveText, phaseName } from "../i18n/content";
import { useLanguage } from "../i18n/language";
import type { Boss, BossMove } from "../types";
import { moveAnchor } from "../utils/moves";

function MoveTitle({ move }: { move: BossMove }) {
  const { language, t } = useLanguage();
  const name = moveName(move, language);

  // In Chinese, a name taken from a Chinese wiki links to that page.
  if (language === "zh" && move.name_zh_source === "wiki" && move.name_zh_source_url) {
    return (
      <strong>
        <a href={move.name_zh_source_url} target="_blank" rel="noopener noreferrer" title={t("moveset.wikiNameTitle")}>
          {name}
        </a>
      </strong>
    );
  }
  return <strong>{name}</strong>;
}

/** A move's clip (owner, 2026-12-27): game footage from the owner's own recordings, for a logged-in user only during the
 * private test, muted. It loads only when opened, and loops so the move can be watched again. A move that shows another
 * move's clip says so (Tomoe Genichiro's moves are castle Genichiro's phase 3). */
function MoveClip({ bossId, move }: { bossId: string; move: BossMove }) {
  const { t } = useLanguage();
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  return (
    <div className="move-clip">
      <button type="button" className="move-clip-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? t("moveset.clip.hide") : t("moveset.clip.watch")}
      </button>
      {move.clip_same_as && <span className="move-clip-note">{t("moveset.clip.sameAsCastlePhase3")}</span>}
      {open &&
        (failed ? (
          <p className="move-clip-error">{t("moveset.clip.error")}</p>
        ) : (
          <video
            src={moveClipUrl(bossId, move.id)}
            muted
            loop
            autoPlay
            playsInline
            controls
            preload="auto"
            onError={() => setFailed(true)}
          />
        ))}
    </div>
  );
}

export default function MovesetReference({ boss }: { boss: Boss }) {
  const { language, t } = useLanguage();
  const [target, setTarget] = useState<string | null>(null);
  // the clips are for logged-in users only; the moveset itself is for everyone (and renders without an AuthProvider)
  const loggedIn = useContext(AuthContext)?.user != null;

  // a link to one move (a fight report's, /bosses/<boss>/moves#move-<id>) scrolls to it and marks it for a moment
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.replace(/^#/, ""));
    if (!id.startsWith("move-")) return;
    const el = document.getElementById(id);
    if (!el) return;
    el.scrollIntoView?.({ block: "start" });
    setTarget(id);
    const timer = window.setTimeout(() => setTarget(null), 3000);
    return () => window.clearTimeout(timer);
  }, [boss]);

  const anchored = new Set<string>();

  return (
    <section className="moveset-reference">
      <h2>{t("moveset.heading")}</h2>
      {language === "zh" && <p className="moveset-note">{t("moveset.translationNote")}</p>}

      {boss.phases.map((phase) => (
        <div key={phase.phase_number} className="moveset-phase">
          <h3>{phaseName(phase, language)}</h3>
          <ul>
            {phase.moves.map((move) => {
              const description = moveText(move, "description", language);
              const telegraph = moveText(move, "telegraph", language);
              const counter = moveText(move, "counter", language);
              const mistakes = moveText(move, "common_mistakes", language);
              return (
                <li
                  key={move.id}
                  id={anchored.has(move.id) ? undefined : (anchored.add(move.id), moveAnchor(move.id))}
                  className={target === moveAnchor(move.id) ? "moveset-target" : undefined}
                >
                  <MoveTitle move={move} />
                  {loggedIn && move.has_clip && <MoveClip bossId={boss.id} move={move} />}
                  {description && <p>{description}</p>}
                  {telegraph && <p className="telegraph">{t("moveset.telegraph", { text: telegraph })}</p>}
                  {counter && <p className="counter">{t("moveset.counter", { text: counter })}</p>}
                  {mistakes && <p className="common-mistakes">{t("moveset.commonMistake", { text: mistakes })}</p>}
                  {move.source_url && (
                    <p className="moveset-source">
                      {t("moveset.moveSource")}{" "}
                      <a href={move.source_url} target="_blank" rel="noopener noreferrer">
                        {move.source_name ?? move.source_url}
                      </a>
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ))}

      {boss.source_url && (
        <p className="moveset-source">
          {t("moveset.source")}{" "}
          <a href={boss.source_url} target="_blank" rel="noopener noreferrer">
            {boss.source_name ?? boss.source_url}
          </a>
        </p>
      )}
    </section>
  );
}
