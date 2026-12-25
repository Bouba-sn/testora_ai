"use client";

import React, { FormEvent, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { API_BASE, api, setAuthToken } from "../lib/api";

type AuthUser = { id: number; email: string; email_verified: boolean };
type AuthResponse = { access_token: string; user: AuthUser };
type Mode = "login" | "register" | "forgot" | "reset";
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

  useEffect(() => {
    if (pathname === "/auth/register") {
      setMode("register");
      return;
    }
    if (pathname === "/auth/login") {
      setMode("login");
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
        setAuthToken(result.access_token);
        onAuthenticated(result.user);
        window.location.replace("/");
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
          setAuthToken(result.access_token);
          onAuthenticated(result.user);
          if (pathname?.startsWith("/auth/")) window.location.replace("/");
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
      setAuthToken(result.access_token);
      onAuthenticated(result.user);
      if (pathname?.startsWith("/auth/")) window.location.replace("/");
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
        <div className="auth-brand">TEST<span>ORA</span></div>
        <p className="auth-subtitle">Codez avec confiance. Testez avec intelligence.</p>
        <h1>{pathname === "/auth/callback" || pathname === "/auth/verify" ? "Connexion sécurisée" : title}</h1>

        {busy && (pathname === "/auth/callback" || pathname === "/auth/verify") ? (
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

        {mode === "login" && (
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
        {(mode === "login" || mode === "register") && (
          <p className="auth-switch">
            {mode === "login" ? "Pas encore de compte ?" : "Vous avez déjà un compte ?"}{" "}
            <button type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); setPasswordConfirmation(""); setError(""); setMessage(""); }}>
              {mode === "login" ? "Créer un compte" : "Se connecter"}
            </button>
          </p>
        )}
        {(mode === "forgot" || mode === "reset") && (
          <p className="auth-switch">
            <button type="button" onClick={() => { setMode("login"); setError(""); setMessage(""); }}>Retour à la connexion</button>
          </p>
        )}
      </section>
    </main>
  );
}
