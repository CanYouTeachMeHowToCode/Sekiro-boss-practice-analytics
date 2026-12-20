import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getBossById } from "../api/bosses";
import { ApiError } from "../api/client";
import BossCrest from "../components/BossCrest";
import MovesetReference from "../components/MovesetReference";
import { bossLocation, bossName } from "../i18n/content";
import { useLanguage } from "../i18n/language";
import type { Boss } from "../types";

type LoadState = "loading" | "error" | "not-found" | "ready";

/** A boss's moves and nothing else: how each one looks and how to deal with it, with no one's records (owner,
 * 2026-11-30: the boss page's hand-recorded attempts did not match the companion app's fights). The companion app's
 * Moveset button and the move names in fight reports link here. Boss content is public, so no login is needed. */
export default function MovesetPage() {
  const { bossId } = useParams<{ bossId: string }>();
  const { language, t } = useLanguage();
  const [boss, setBoss] = useState<Boss | null>(null);
  const [state, setState] = useState<LoadState>("loading");

  useEffect(() => {
    if (!bossId) return;
    let cancelled = false;
    setState("loading");
    getBossById(bossId)
      .then((b) => {
        if (cancelled) return;
        setBoss(b);
        setState("ready");
      })
      .catch((err) => {
        if (!cancelled) setState(err instanceof ApiError && err.status === 404 ? "not-found" : "error");
      });
    return () => {
      cancelled = true;
    };
  }, [bossId]);

  if (state === "loading") {
    return (
      <main className="page">
        <p>{t("loading")}</p>
      </main>
    );
  }

  if (state === "not-found") {
    return (
      <main className="page">
        <p>{t("boss.notFound")}</p>
        <Link to="/bosses">{t("boss.backToSelection")}</Link>
      </main>
    );
  }

  if (state === "error" || !boss) {
    return (
      <main className="page">
        <p role="alert">{t("moveset.loadError")}</p>
      </main>
    );
  }

  return (
    <main className="page">
      <Link to="/bosses" className="back-link">
        {t("boss.back")}
      </Link>
      <div className="boss-title">
        <BossCrest crest={boss.crest} size={52} />
        <div>
          <h1>{bossName(boss, language)}</h1>
          <p>{bossLocation(boss, language)}</p>
        </div>
      </div>
      <MovesetReference boss={boss} />
    </main>
  );
}
