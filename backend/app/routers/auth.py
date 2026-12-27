import os
import logging
import secrets
from datetime import timedelta
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from ..db import get_db
from ..services.rate_limit import enforce_rate_limit
from ..services.auth import (
    EmailDeliveryError,
    claim_legacy_projects,
    create_action_token,
    create_session,
    get_current_session,
    get_current_user,
    hash_opaque_token,
    hash_password,
    local_auth_enabled,
    normalize_email,
    send_auth_email,
    smtp_settings,
    utcnow,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)


def _web_link(path: str, token: str) -> str:
    base = os.getenv("AUTH_WEB_BASE_URL", "http://localhost:3000").rstrip("/")
    return f"{base}{path}?token={token}"


def _send_verification_email(db: Session, user: models.User) -> None:
    db.query(models.AuthActionToken).filter(
        models.AuthActionToken.user_id == user.id,
        models.AuthActionToken.purpose == "verify_email",
        models.AuthActionToken.used_at.is_(None),
    ).update({models.AuthActionToken.used_at: utcnow()}, synchronize_session=False)
    token = create_action_token(db, user, "verify_email", timedelta(hours=24))
    db.commit()
    link = _web_link("/auth/verify", token)
    send_auth_email(
        user.email,
        "Confirmez votre compte TESTORA",
        f"Pour confirmer votre adresse e-mail, ouvrez ce lien :\n{link}\n\nCe lien expire dans 24 heures.",
    )


@router.post("/register")
def register(request: Request, payload: schemas.AuthRegisterRequest, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "auth-register", max_requests=20, window_s=60)
    email = normalize_email(payload.email)
    if payload.password != payload.password_confirmation:
        raise HTTPException(422, "Les mots de passe ne correspondent pas.")
    local_mode = local_auth_enabled()
    if not local_mode:
        try:
            smtp_settings()
        except EmailDeliveryError as exc:
            raise HTTPException(503, str(exc)) from exc
    user = models.User(
        email=email,
        password_hash=hash_password(payload.password),
        email_verified=local_mode,
    )
    db.add(user)
    try:
        db.flush()
        if local_mode:
            claim_legacy_projects(db, user)
            token, expires_at = create_session(db, user)
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Un compte existe déjà avec cette adresse e-mail.") from exc
    if local_mode:
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires_at.isoformat() + "Z",
            "user": schemas.AuthUserOut.model_validate(user),
        }
    try:
        _send_verification_email(db, user)
    except EmailDeliveryError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"message": "Compte créé. Consultez votre e-mail pour confirmer l'adresse."}


@router.post("/login")
def login(request: Request, payload: schemas.AuthLoginRequest, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "auth-login", max_requests=25, window_s=60)
    email = normalize_email(payload.email)
    user = db.query(models.User).filter(models.User.email == email).first()
    if not user or not user.password_hash:
        verify_password(
            payload.password,
            "pbkdf2_sha256$600000$00000000000000000000000000000000$"
            "0000000000000000000000000000000000000000000000000000000000000000",
        )
        raise HTTPException(401, "Adresse e-mail ou mot de passe incorrect.")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Adresse e-mail ou mot de passe incorrect.")
    if not user.email_verified:
        if not local_auth_enabled():
            raise HTTPException(403, "Confirmez votre adresse e-mail avant de vous connecter.")
        user.email_verified = True
        claim_legacy_projects(db, user)
    token, expires_at = create_session(db, user)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat() + "Z",
        "user": schemas.AuthUserOut.model_validate(user),
    }


@router.post("/verify-email")
def verify_email(payload: schemas.AuthTokenRequest, db: Session = Depends(get_db)):
    action = db.get(models.AuthActionToken, hash_opaque_token(payload.token))
    if (
        not action
        or action.purpose != "verify_email"
        or action.used_at is not None
        or action.expires_at <= utcnow()
    ):
        raise HTTPException(400, "Lien de confirmation invalide ou expiré.")
    user = db.get(models.User, action.user_id)
    if not user:
        raise HTTPException(400, "Lien de confirmation invalide ou expiré.")
    action.used_at = utcnow()
    user.email_verified = True
    claim_legacy_projects(db, user)
    token, expires_at = create_session(db, user)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat() + "Z",
        "user": schemas.AuthUserOut.model_validate(user),
    }


@router.post("/verification/resend")
def resend_verification(request: Request, payload: schemas.AuthEmailRequest, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "auth-resend", max_requests=10, window_s=60)
    email = normalize_email(payload.email)
    user = db.query(models.User).filter(models.User.email == email).first()
    if user and not user.email_verified:
        try:
            _send_verification_email(db, user)
        except EmailDeliveryError as exc:
            logger.warning("Could not resend verification email for user id %s: %s", user.id, exc)
    return {"message": "Si le compte existe et n'est pas confirmé, la demande est prise en compte."}


@router.post("/password/forgot")
def forgot_password(request: Request, payload: schemas.AuthEmailRequest, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "auth-forgot", max_requests=10, window_s=60)
    email = normalize_email(payload.email)
    query = db.query(models.User).filter(models.User.email == email)
    local_mode = local_auth_enabled()
    if not local_mode:
        query = query.filter(
            models.User.email_verified.is_(True),
            models.User.password_hash.is_not(None),
        )
    user = query.first()
    if user:
        db.query(models.AuthActionToken).filter(
            models.AuthActionToken.user_id == user.id,
            models.AuthActionToken.purpose == "password_reset",
            models.AuthActionToken.used_at.is_(None),
        ).update({models.AuthActionToken.used_at: utcnow()}, synchronize_session=False)
        token = create_action_token(db, user, "password_reset", timedelta(hours=1))
        db.commit()
        if local_mode:
            return {
                "message": "Mode local : utilisez ce code pour réinitialiser le mot de passe.",
                "reset_token": token,
            }
        try:
            send_auth_email(
                user.email,
                "Réinitialisez votre mot de passe TESTORA",
                f"Pour choisir un nouveau mot de passe, ouvrez ce lien :\n{_web_link('/auth/reset', token)}\n\nCe lien expire dans une heure.",
            )
        except EmailDeliveryError as exc:
            logger.warning("Could not send password reset email for user id %s: %s", user.id, exc)
    return {"message": "Si un compte confirmé existe, la demande est prise en compte."}


@router.post("/password/reset")
def reset_password(payload: schemas.AuthPasswordResetRequest, db: Session = Depends(get_db)):
    action = db.get(models.AuthActionToken, hash_opaque_token(payload.token))
    if (
        not action
        or action.purpose != "password_reset"
        or action.used_at is not None
        or action.expires_at <= utcnow()
    ):
        raise HTTPException(400, "Lien de réinitialisation invalide ou expiré.")
    user = db.get(models.User, action.user_id)
    if not user or (not user.email_verified and not local_auth_enabled()):
        raise HTTPException(400, "Lien de réinitialisation invalide ou expiré.")
    if local_auth_enabled() and not user.email_verified:
        user.email_verified = True
        claim_legacy_projects(db, user)
    user.password_hash = hash_password(payload.password)
    action.used_at = utcnow()
    db.query(models.AuthSession).filter(models.AuthSession.user_id == user.id).delete()
    db.commit()
    return {"message": "Mot de passe modifié. Vous pouvez vous connecter."}


@router.get("/me", response_model=schemas.AuthUserOut)
def me(user: models.User = Depends(get_current_user)):
    return user


@router.post("/logout")
def logout(
    auth_session: models.AuthSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    db.delete(auth_session)
    db.commit()
    return {"message": "Déconnexion effectuée."}


@router.get("/google/start")
def google_start(
    client: Literal["web", "extension"] = Query(default="web"),
    db: Session = Depends(get_db),
):
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    redirect_uri = os.getenv(
        "GOOGLE_REDIRECT_URI",
        "http://127.0.0.1:8000/auth/google/callback",
    ).strip()
    if not client_id or not os.getenv("GOOGLE_CLIENT_SECRET", "").strip():
        raise HTTPException(503, "Google OAuth n'est pas configuré dans backend/.env.")
    state = secrets.token_urlsafe(32)
    db.add(models.AuthOAuthState(
        state_hash=hash_opaque_token(state),
        client=client,
        expires_at=utcnow() + timedelta(minutes=10),
    ))
    db.commit()
    params = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })
    return RedirectResponse(
        f"https://accounts.google.com/o/oauth2/v2/auth?{params}",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.get("/google/callback")
async def google_callback(
    state: str,
    code: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    state_record = db.get(models.AuthOAuthState, hash_opaque_token(state))
    if not state_record or state_record.used_at is not None or state_record.expires_at <= utcnow():
        raise HTTPException(400, "Session Google invalide ou expirée.")
    state_record.used_at = utcnow()
    db.commit()
    if error or not code:
        raise HTTPException(400, "Connexion Google annulée ou refusée.")

    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv(
        "GOOGLE_REDIRECT_URI",
        "http://127.0.0.1:8000/auth/google/callback",
    ).strip()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5)) as client:
            token_response = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if not token_response.is_success:
                raise HTTPException(502, "Google a refusé l'échange du code de connexion.")
            token_data = token_response.json()
            access_token = token_data.get("access_token") if isinstance(token_data, dict) else None
            if not access_token:
                raise HTTPException(502, "Google n'a pas fourni de jeton d'accès.")
            user_response = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if not user_response.is_success:
                raise HTTPException(502, "Google n'a pas fourni l'identité du compte.")
            profile = user_response.json()
    except (httpx.TimeoutException, httpx.RequestError) as exc:
        raise HTTPException(502, "Connexion à Google impossible.") from exc
    except ValueError as exc:
        raise HTTPException(502, "Réponse Google invalide.") from exc

    if (
        not isinstance(profile, dict)
        or not profile.get("sub")
        or not profile.get("email")
        or profile.get("email_verified") not in (True, "true")
    ):
        raise HTTPException(403, "Google n'a pas confirmé l'adresse e-mail.")
    email = normalize_email(profile["email"])
    user = db.query(models.User).filter(models.User.google_sub == profile["sub"]).first()
    if not user:
        user = db.query(models.User).filter(models.User.email == email).first()
        if user:
            if user.google_sub and user.google_sub != profile["sub"]:
                raise HTTPException(409, "Cette adresse e-mail est déjà liée à un autre compte Google.")
            user.google_sub = profile["sub"]
            user.email_verified = True
        else:
            user = models.User(email=email, google_sub=profile["sub"], email_verified=True)
            db.add(user)
    user.email_verified = True
    db.flush()
    claim_legacy_projects(db, user)
    db.commit()

    handoff_code = secrets.token_urlsafe(32)
    db.add(models.AuthHandoff(
        code_hash=hash_opaque_token(handoff_code),
        user_id=user.id,
        client=state_record.client,
        expires_at=utcnow() + timedelta(minutes=2),
    ))
    db.commit()

    if state_record.client == "extension":
        callback_url = os.getenv(
            "AUTH_EXTENSION_CALLBACK_URI",
            "vscode://testora.testora-ide/auth-callback",
        )
    else:
        callback_url = os.getenv(
            "AUTH_WEB_CALLBACK_URL",
            "http://localhost:3000/auth/callback",
        )
    parsed = urlparse(callback_url)
    query = dict(parse_qsl(parsed.query))
    query["code"] = handoff_code
    return RedirectResponse(
        urlunparse(parsed._replace(query=urlencode(query))),
        status_code=303,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.post("/google/exchange")
def exchange_google_handoff(
    payload: schemas.AuthGoogleExchangeRequest,
    db: Session = Depends(get_db),
):
    handoff = db.get(models.AuthHandoff, hash_opaque_token(payload.code))
    if (
        not handoff
        or handoff.client != payload.client
        or handoff.used_at is not None
        or handoff.expires_at <= utcnow()
    ):
        raise HTTPException(400, "Code Google invalide ou expiré.")
    handoff.used_at = utcnow()
    user = db.get(models.User, handoff.user_id)
    if not user or not user.email_verified:
        raise HTTPException(400, "Compte Google indisponible.")
    token, expires_at = create_session(db, user)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat() + "Z",
        "user": schemas.AuthUserOut.model_validate(user),
    }


@router.post("/extension/handoff")
def create_extension_handoff(
    payload: schemas.AuthExtensionHandoffRequest | None = None,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not user.email_verified and not local_auth_enabled():
        raise HTTPException(403, "Confirmez votre adresse e-mail avant de connecter l'extension.")
    handoff_code = secrets.token_urlsafe(32)
    db.add(models.AuthHandoff(
        code_hash=hash_opaque_token(handoff_code),
        user_id=user.id,
        client="extension",
        expires_at=utcnow() + timedelta(minutes=2),
    ))
    db.commit()
    callback_url = os.getenv(
        "AUTH_EXTENSION_CALLBACK_URI",
        "vscode://testora.testora-ide/auth-callback",
    )
    parsed = urlparse(callback_url)
    allowed_schemes = {"vscode", "vscode-insiders", "vscodium", "cursor"}
    req_scheme = (payload.scheme or "").strip().lower() if payload else ""
    scheme = req_scheme if req_scheme in allowed_schemes else parsed.scheme
    query = dict(parse_qsl(parsed.query))
    query["code"] = handoff_code
    return {
        "redirect_url": urlunparse(parsed._replace(scheme=scheme, query=urlencode(query))),
        "expires_in_seconds": 120,
    }
