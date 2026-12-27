"use client";

import React, { FormEvent, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { API_BASE, api, getAuthToken, setAuthToken } from "../lib/api";

type AuthUser = { id: number; email: string; email_verified: boolean };
type AuthResponse = { access_token: string; user: AuthUser };
type HandoffResponse = { redirect_url: string; expires_in_seconds: number };
type Mode = "login" | "register" | "forgot" | "reset";

const EXT_AUTH_KEY = "testora.extensionAuth";
const EXT_SCHEME_KEY = "testora.extensionScheme";
const ALLOWED_SCHEMES = new Set(["vscode", "vscode-insiders", "vscodium", "cursor"]);

function readExtensionIntent(): { isExt: boolean; scheme: string } {
  if (typeof window === "undefined") return { isExt: false, scheme: "vscode" };
  const params = new URLSearchParams(window.location.search);
  const clientParam = params.get("client");
  const schemeParam = (params.get("scheme") || "").trim().toLowerCase();
  if (clientParam === "extension") {
    const scheme = ALLOWED_SCHEMES.has(schemeParam) ? schemeParam : "vscode";
    window.sessionStorage.setItem(EXT_AUTH_KEY, "1");
    window.sessionStorage.setItem(EXT_SCHEME_KEY, scheme);
    return { isExt: true, scheme };
  }
  const stored = window.sessionStorage.getItem(EXT_AUTH_KEY) === "1";
  const storedScheme = window.sessionStorage.getItem(EXT_SCHEME_KEY) || "vscode";
  return { isExt: stored, scheme: ALLOWED_SCHEMES.has(storedScheme) ? storedScheme : "vscode" };
}

function clearExtensionIntent(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(EXT_AUTH_KEY);
  window.sessionStorage.removeItem(EXT_SCHEME_KEY);
}
type PasswordFieldProps = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  minLength: number;
  hint?: string;
};

function PasswordField({ label, value, onChange, autoComplete, minLength, hint }: PasswordFieldProps) {
  const [visible, setVisible] = useState(false);
  return (
    <label className="auth-field">
      {label}
      <span className="auth-password-wrap">
        <input
          type={visible ? "text" : "password"}
          autoComplete={autoComplete}
          minLength={minLength}
          required
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
        <button
          className="auth-eye"
          type="button"
          aria-label={visible ? "Masquer le mot de passe" : "Afficher le mot de passe"}
          title={visible ? "Masquer le mot de passe" : "Afficher le mot de passe"}
          onClick={() => setVisible((current) => !current)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
            <circle cx="12" cy="12" r="3" />
            {visible && <path d="m3 3 18 18" />}
          </svg>
        </button>
      </span>
      {hint && <small>{hint}</small>}
    </label>
  );
}

function errorMessage(error: unknown): string {
  const text = error instanceof Error ? error.message : String(error);
  try {
    const parsed = JSON.parse(text);
    return parsed.detail || text;
  } catch {
    return text;
  }
}

export default function AuthScreen({ onAuthenticated }: { onAuthenticated: (user: AuthUser) => void }) {
  const pathname = usePathname();
  const [mode, setMode] = useState<Mode>(pathname === "/auth/register" ? "register" : "login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirmation, setPasswordConfirmation] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [extRedirectUrl, setExtRedirectUrl] = useState("");

  async function completeAuthRedirect(user: AuthUser, token: string): Promise<void> {
    setAuthToken(token);
    onAuthenticated(user);
    const { isExt, scheme } = readExtensionIntent();
    if (isExt) {
      const handoff = await api<HandoffResponse>("/auth/extension/handoff", {
        method: "POST",
        body: JSON.stringify({ scheme }),
      });
      clearExtensionIntent();
      setExtRedirectUrl(handoff.redirect_url);
      setMessage("Connexion réussie. Redirection vers votre éditeur…");
      window.location.assign(handoff.redirect_url);
      return;
    }
    if (pathname?.startsWith("/auth/")) window.location.replace("/");
  }

  useEffect(() => {
    if (pathname === "/auth/register") {
      setMode("register");
      readExtensionIntent();
      return;
    }
    if (pathname === "/auth/login") {
      setMode("login");
      const { isExt, scheme } = readExtensionIntent();
      const existingToken = getAuthToken();
      if (isExt && existingToken) {
        setBusy(true);
        api<AuthUser>("/auth/me")
          .then(async (user) => {
            await completeAuthRedirect(user, existingToken);
          })
          .catch(() => {
            // Session expired or invalid — stay on login form
            window.sessionStorage.setItem(EXT_AUTH_KEY, "1");
            window.sessionStorage.setItem(EXT_SCHEME_KEY, scheme);
          })
          .finally(() => setBusy(false));
      }
      return;
    }
    const params = new URLSearchParams(window.location.search);
    const token = params.get("token");
    if (pathname === "/auth/reset") {
      setResetToken(token || "");
      setMode("reset");
      if (!token) setError("Le lien de réinitialisation est incomplet.");
      return;
    }

    const finish = async () => {
      setBusy(true);
      try {
        let result: AuthResponse;
        if (pathname === "/auth/verify" && token) {
          result = await api<AuthResponse>("/auth/verify-email", {
            method: "POST",
            body: JSON.stringify({ token }),
          });
        } else if (pathname === "/auth/callback" && params.get("code")) {
          result = await api<AuthResponse>("/auth/google/exchange", {
            method: "POST",
            body: JSON.stringify({ code: params.get("code"), client: "web" }),
          });
        } else {
          setError(pathname === "/auth/verify"
            ? "Le lien de confirmation est incomplet."
            : "Le code de connexion Google est manquant.");
          return;
        }
        await completeAuthRedirect(result.user, result.access_token);
      } catch (reason) {
        setError(errorMessage(reason));
      } finally {
        setBusy(false);
      }
    };
    if (pathname === "/auth/verify" || pathname === "/auth/callback") void finish();
  }, [onAuthenticated, pathname]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setMessage("");
    if (mode === "register" && password !== passwordConfirmation) {
      setError("Les mots de passe ne correspondent pas.");
      return;
    }
    setBusy(true);
    try {
      if (mode === "forgot") {
        const result = await api<{ message: string; reset_token?: string }>("/auth/password/forgot", {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        setMessage(result.message);
        if (result.reset_token) {
          setResetToken(result.reset_token);
          setPassword("");
          setMode("reset");
        }
        return;
      }
      if (mode === "reset") {
        const result = await api<{ message: string }>("/auth/password/reset", {
          method: "POST",
          body: JSON.stringify({ token: resetToken, password }),
        });
        setMessage(result.message);
        setPassword("");
        setMode("login");
        return;
      }
      if (mode === "register") {
        const result = await api<{ message?: string; access_token?: string; user?: AuthUser }>("/auth/register", {
          method: "POST",
          body: JSON.stringify({ email, password, password_confirmation: passwordConfirmation }),
        });
        if (result.access_token && result.user) {
          await completeAuthRedirect(result.user, result.access_token);
        } else {
          setMessage(result.message || "Consultez votre e-mail pour confirmer votre compte.");
          setMode("login");
        }
        return;
      }
      const result = await api<AuthResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      await completeAuthRedirect(result.user, result.access_token);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function resendVerification() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api<{ message: string }>("/auth/verification/resend", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(result.message);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  const title = mode === "register" ? "Créer un compte"
    : mode === "forgot" ? "Mot de passe oublié"
      : mode === "reset" ? "Choisir un nouveau mot de passe"
        : "Connexion";

  return (
    <main className="auth-screen">
      <section className="auth-card">
        <div className="auth-logo-wrap">
          <img src="/testora-logo.png" alt="TESTORA" className="auth-logo" />
        </div>
        <h1>{pathname === "/auth/callback" || pathname === "/auth/verify" ? "Connexion sécurisée" : title}</h1>

        {extRedirectUrl ? (
          <div>
            <p className="auth-message" role="status">{message || "Connexion réussie. Redirection vers votre éditeur…"}</p>
            <button className="auth-primary" type="button" onClick={() => window.location.assign(extRedirectUrl)}>
              Ouvrir dans l’éditeur
            </button>
            <p className="auth-switch">
              <button type="button" onClick={() => window.location.replace("/")}>Continuer sur le Web</button>
            </p>
          </div>
        ) : busy && (pathname === "/auth/callback" || pathname === "/auth/verify") ? (
          <p className="auth-message">Vérification en cours…</p>
        ) : (
          <form onSubmit={submit}>
            {(mode === "login" || mode === "register" || mode === "forgot") && (
              <label className="auth-field">
                Adresse e-mail
                <input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
              </label>
            )}
            {(mode === "login" || mode === "register" || mode === "reset") && (
              <PasswordField
                label={mode === "reset" ? "Nouveau mot de passe" : "Mot de passe"}
                autoComplete={mode === "register" || mode === "reset" ? "new-password" : "current-password"}
                minLength={mode === "register" || mode === "reset" ? 12 : 1}
                hint={mode === "register" || mode === "reset" ? "12 caractères minimum." : undefined}
                value={password}
                onChange={setPassword}
              />
            )}
            {mode === "register" && (
              <PasswordField
                label="Confirmer le mot de passe"
                autoComplete="new-password"
                minLength={12}
                value={passwordConfirmation}
                onChange={setPasswordConfirmation}
              />
            )}
            {error && <p className="auth-error" role="alert">{error}</p>}
            {message && <p className="auth-message" role="status">{message}</p>}
            <button className="auth-primary" type="submit" disabled={busy}>
              {busy ? "Patientez…" : title}
            </button>
          </form>
        )}

        {!extRedirectUrl && mode === "login" && (
          <>
            <button className="auth-google" type="button" onClick={() => window.location.assign(`${API_BASE}/auth/google/start?client=web`)}>
              Continuer avec Google
            </button>
            <div className="auth-links">
              <button type="button" onClick={() => { setMode("forgot"); setError(""); setMessage(""); }}>Mot de passe oublié ?</button>
              <button type="button" onClick={resendVerification} disabled={busy || !email}>Renvoyer l’e-mail de confirmation</button>
            </div>
          </>
        )}
        {!extRedirectUrl && (mode === "login" || mode === "register") && (
          <p className="auth-switch">
            {mode === "login" ? "Pas encore de compte ?" : "Vous avez déjà un compte ?"}{" "}
            <button type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); setPasswordConfirmation(""); setError(""); setMessage(""); }}>
              {mode === "login" ? "Créer un compte" : "Se connecter"}
            </button>
          </p>
        )}
        {!extRedirectUrl && (mode === "forgot" || mode === "reset") && (
          <p className="auth-switch">
            <button type="button" onClick={() => { setMode("login"); setError(""); setMessage(""); }}>Retour à la connexion</button>
          </p>
        )}
      </section>
    </main>
  );
}
