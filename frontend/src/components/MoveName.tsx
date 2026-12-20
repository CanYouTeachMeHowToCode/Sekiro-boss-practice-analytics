import { Link } from "react-router-dom";
import { useLanguage } from "../i18n/language";
import type { Boss } from "../types";
import { moveLabel, moveLink } from "../utils/moves";

/** A move's name, linking to where the boss's moveset explains it. */
export default function MoveName({ bossId, moveId, boss }: { bossId: string; moveId: string; boss: Boss | null }) {
  const { language, t } = useLanguage();
  const name = moveLabel(boss, moveId, language);
  return (
    <Link to={moveLink(bossId, moveId)} title={t("fight.moveLink", { move: name })}>
      {name}
    </Link>
  );
}
