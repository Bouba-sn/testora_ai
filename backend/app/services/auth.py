import hashlib
import hmac
import os
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db

PASSWORD_ITERATIONS = 600_000


class EmailDeliveryError(Exception):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if len(value) > 255 or value.count("@") != 1:
        raise HTTPException(422, "Adresse e-mail invalide.")
    local, domain = value.rsplit("@", 1)
    if not local or "." not in domain or any(char.isspace() for char in value):
        raise HTTPException(422, "Adresse e-mail invalide.")
    return value


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations, salt_hex, expected_hex = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
        return hmac.compare_digest(digest.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def hash_opaque_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def local_auth_enabled() -> bool:
    return os.getenv("AUTH_LOCAL_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}


def create_session(db: Session, user: models.User) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(48)
    expires_at = utcnow() + timedelta(days=int(os.getenv("AUTH_SESSION_DAYS", "30")))
    db.add(models.AuthSession(
        token_hash=hash_opaque_token(token),
        user_id=user.id,
        expires_at=expires_at,
    ))
    return token, expires_at


def create_action_token(db: Session, user: models.User, purpose: str, lifetime: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    db.add(models.AuthActionToken(
        token_hash=hash_opaque_token(token),
        user_id=user.id,
        purpose=purpose,
        expires_at=utcnow() + lifetime,
    ))
    return token


def claim_legacy_projects(db: Session, user: models.User) -> None:
    first_verified_user = db.query(models.User.id).filter(
        models.User.email_verified.is_(True)
    ).order_by(models.User.id).first()
    first_verified_user_id = first_verified_user[0] if first_verified_user else None
    if first_verified_user_id == user.id:
        db.query(models.Project).filter(models.Project.owner_id.is_(None)).update(
            {models.Project.owner_id: user.id},
            synchronize_session=False,
        )


def smtp_settings() -> tuple[str, int, str, str, str, bool]:
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM", "").strip()
    if not host or not sender:
        raise EmailDeliveryError("SMTP_HOST et SMTP_FROM doivent être configurés.")
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError as exc:
        raise EmailDeliveryError("SMTP_PORT doit être un nombre valide.") from exc
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    if bool(username) != bool(password):
        raise EmailDeliveryError("SMTP_USERNAME et SMTP_PASSWORD doivent être configurés ensemble.")
    starttls = os.getenv("SMTP_STARTTLS", "true").strip().lower() in {"1", "true", "yes", "on"}
    return host, port, sender, username, password, starttls


def send_auth_email(recipient: str, subject: str, body: str) -> None:
    host, port, sender, username, password, starttls = smtp_settings()

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message.set_content(body)
    try:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            if starttls:
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
            if username:
                server.login(username, password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError("Le serveur SMTP n'a pas pu envoyer le message.") from exc


def get_current_session(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> models.AuthSession:
    if not authorization:
        raise HTTPException(401, "Authentification requise.", headers={"WWW-Authenticate": "Bearer"})
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Jeton d'authentification invalide.", headers={"WWW-Authenticate": "Bearer"})
    session = db.get(models.AuthSession, hash_opaque_token(token))
    if not session or session.expires_at <= utcnow():
        raise HTTPException(401, "Session expirée ou invalide.", headers={"WWW-Authenticate": "Bearer"})
    return session


def get_current_user(
    auth_session: models.AuthSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> models.User:
    user = db.get(models.User, auth_session.user_id)
    if not user or not user.email_verified:
        raise HTTPException(401, "Compte indisponible.", headers={"WWW-Authenticate": "Bearer"})
    return user


def require_project_access(
    request: Request,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> None:
    project_id = request.path_params.get("project_id")
    if project_id is None:
        return
    try:
        project_id = int(project_id)
    except (TypeError, ValueError):
        raise HTTPException(404, "Projet introuvable")
    project = db.get(models.Project, project_id)
    if not project or project.owner_id != user.id:
        raise HTTPException(404, "Projet introuvable")
