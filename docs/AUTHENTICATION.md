# TESTORA authentication setup

The API, Web app, and VS Code extension require an account. Projects are
private to their owner. The first verified account is assigned existing
projects that do not yet have an owner.

## Local development without SMTP

Set `AUTH_LOCAL_MODE=true` in `backend/.env` for local testing. New accounts are
verified immediately, registration returns a session, and no email is sent.
Existing unverified accounts are verified after a successful local login, and
password recovery displays a one-time reset code in the Web form. This setting
bypasses email verification and must remain disabled in production.

## Email and password

Account creation requires a password of at least 12 characters and its
confirmation; mismatched values are rejected by the API.

With local mode disabled, copy the authentication settings from `.env.example`
to `backend/.env`, then
configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, and, when required by the mail
provider, `SMTP_USERNAME` and `SMTP_PASSWORD`. Keep SMTP credentials out of
source control. `SMTP_STARTTLS` defaults to `true`.

`AUTH_WEB_BASE_URL` controls email verification and password-reset links.
`AUTH_SESSION_DAYS` sets the lifetime of API sessions.

## Google sign-in

Create an OAuth 2.0 web application client in Google Cloud Console. Set its
authorized redirect URI to the exact value of `GOOGLE_REDIRECT_URI`, then place
the client ID and secret in `backend/.env` as `GOOGLE_CLIENT_ID` and
`GOOGLE_CLIENT_SECRET`.

After backend changes, restart the API. Web sign-in returns to
`AUTH_WEB_CALLBACK_URL`; VS Code uses
`AUTH_EXTENSION_CALLBACK_URI`. The extension stores its session token in VS
Code's secret storage.

## Local services

Start the backend on `http://127.0.0.1:8000` and the Web app on
`http://localhost:3000`. Email verification and password-reset messages require
SMTP when local mode is disabled. Google sign-in returns a configuration error
until the OAuth client is set up.
