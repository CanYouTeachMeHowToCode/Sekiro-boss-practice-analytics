import { useEffect, useState } from "react";
import {
  connectionCode,
  createCompanionToken,
  getCompanionVersion,
  listCompanionTokens,
  revokeCompanionToken,
} from "../api/companion";
import { useAuth } from "../auth/authContext";
import LoginPrompt from "../components/LoginPrompt";
import { useLanguage } from "../i18n/language";
import type { CompanionToken, CompanionVersion } from "../types";
import { inCompanionApp } from "../utils/companionApp";
import { formatUploadTime } from "../utils/recordings";

/** The companion app (V4 M5): what it reads and what it does not, where to download it, and the connection codes that
 * let it send the user's fights (shown once; the site keeps only a hash) with the user's connections to revoke. Inside
 * the app's window (0.2.0), which connects with the page's login by itself, there is no download or code to create: only
 * what it reads and the connections. */
export default function CompanionPage() {
  const { status: authStatus, user } = useAuth();
  const { language, t } = useLanguage();
  const [version, setVersion] = useState<CompanionVersion | null>(null);
  const [tokens, setTokens] = useState<CompanionToken[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [code, setCode] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<"create" | "revoke" | null>(null);
  const [busy, setBusy] = useState(false);
  const inApp = inCompanionApp();

  useEffect(() => {
    let cancelled = false;
    getCompanionVersion()
      .then((v) => {
        if (!cancelled) setVersion(v);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    listCompanionTokens()
      .then((rows) => {
        if (!cancelled) setTokens(rows);
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [user]);

  async function handleCreate() {
    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      const created = await createCompanionToken();
      setCode(connectionCode(created.token));
      const listed: CompanionToken = {
        id: created.id,
        created_at: created.created_at,
        last_used_at: created.last_used_at,
        revoked: created.revoked,
      };
      setTokens((rows) => [listed, ...(rows ?? [])]);
    } catch {
      setError("create");
    } finally {
      setBusy(false);
    }
  }

  async function handleCopy() {
    if (!code) return;
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      // no clipboard access: the code stays selectable in the box
    }
  }

  async function handleRevoke(token: CompanionToken) {
    if (!window.confirm(t("companion.connections.revokeConfirm"))) return;
    setError(null);
    try {
      await revokeCompanionToken(token.id);
      setTokens((rows) => rows?.map((r) => (r.id === token.id ? { ...r, revoked: true } : r)) ?? null);
    } catch {
      setError("revoke");
    }
  }

  const connections = (
    <>
      <h3>{t("companion.connections")}</h3>
      {error === "revoke" && <p role="alert">{t("companion.connections.revokeError")}</p>}
      {loadFailed ? (
        <p role="alert">{t("companion.connections.loadError")}</p>
      ) : tokens === null ? (
        <p>{t("loading")}</p>
      ) : tokens.length === 0 ? (
        <p>{t("companion.connections.empty")}</p>
      ) : (
        <ul className="connection-list">
          {tokens.map((tok) => (
            <li key={tok.id} className={tok.revoked ? "revoked" : undefined}>
              <span>
                {[
                  t("companion.connections.created", { time: formatUploadTime(tok.created_at, language) }),
                  tok.last_used_at
                    ? t("companion.connections.lastUsed", { time: formatUploadTime(tok.last_used_at, language) })
                    : t("companion.connections.neverUsed"),
                ].join(" · ")}
              </span>
              {tok.revoked ? (
                <span className="connection-revoked">{t("companion.connections.revoked")}</span>
              ) : (
                <button type="button" className="btn btn-small" onClick={() => handleRevoke(tok)}>
                  {t("companion.connections.revoke")}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );

  if (inApp) {
    return (
      <main className="page companion-page">
        <h1>{t("companion.heading")}</h1>
        <section>
          <h2>{t("companion.inApp.heading")}</h2>
          <p>{t("companion.inApp.text")}</p>
        </section>
        <section>
          <h2>{t("companion.what.heading")}</h2>
          <ul className="companion-facts">
            <li>{t("companion.what.readOnly")}</li>
            <li>{t("companion.what.numbers")}</li>
            <li>{t("companion.what.version")}</li>
            <li>{t("companion.what.uninstall")}</li>
          </ul>
        </section>
        <section>
          {authStatus === "loading" ? (
            <p>{t("loading")}</p>
          ) : user ? (
            connections
          ) : (
            <LoginPrompt rest="companion.connect.loginPrompt" />
          )}
        </section>
      </main>
    );
  }

  return (
    <main className="page companion-page">
      <h1>{t("companion.heading")}</h1>
      <p>{t("companion.intro")}</p>

      <section>
        <h2>{t("companion.what.heading")}</h2>
        <ul className="companion-facts">
          <li>{t("companion.what.readOnly")}</li>
          <li>{t("companion.what.numbers")}</li>
          <li>{t("companion.what.version")}</li>
          <li>{t("companion.what.uninstall")}</li>
        </ul>
      </section>

      <section>
        <h2>{t("companion.download.heading")}</h2>
        {version?.download_url ? (
          <a className="btn btn-primary" href={version.download_url}>
            {t("companion.download.link")}
          </a>
        ) : (
          <p>{t("companion.download.notReady")}</p>
        )}
        <p className="notice">{t("companion.download.unsigned")}</p>
      </section>

      <section>
        <h2>{t("companion.connect.heading")}</h2>
        <p>{t("companion.connect.intro")}</p>
        {authStatus === "loading" ? (
          <p>{t("loading")}</p>
        ) : !user ? (
          <LoginPrompt rest="companion.connect.loginPrompt" />
        ) : (
          <>
            <button type="button" className="btn btn-primary" onClick={handleCreate} disabled={busy}>
              {t("companion.connect.create")}
            </button>
            {error === "create" && <p role="alert">{t("companion.connect.createError")}</p>}
            {code && (
              <div className="connection-code">
                <label htmlFor="connection-code">{t("companion.connect.created")}</label>
                <div className="connection-code-row">
                  <input
                    id="connection-code"
                    readOnly
                    value={code}
                    onFocus={(e) => e.currentTarget.select()}
                    spellCheck={false}
                  />
                  <button type="button" className="btn btn-small" onClick={handleCopy}>
                    {copied ? t("companion.connect.copied") : t("companion.connect.copy")}
                  </button>
                </div>
              </div>
            )}

            {connections}
          </>
        )}
      </section>

      <section>
        <h2>{t("companion.use.heading")}</h2>
        <p>{t("companion.use.text")}</p>
      </section>
    </main>
  );
}
