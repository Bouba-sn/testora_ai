import re
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402
from app import models  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.routers import auth as auth_router  # noqa: E402
from app.services.auth import hash_password  # noqa: E402


@pytest.fixture
def auth_client(monkeypatch):
    existing_overrides = app.dependency_overrides.copy()
    app.dependency_overrides.clear()
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_FROM", "testora@example.test")
    monkeypatch.setenv("AUTH_LOCAL_MODE", "false")
    sent_messages = []
    monkeypatch.setattr(
        auth_router,
        "send_auth_email",
        lambda recipient, subject, body: sent_messages.append((recipient, subject, body)),
    )
    try:
        yield TestClient(app), sent_messages
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(existing_overrides)


def _register_and_verify(client, sent_messages, email):
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "a-very-secure-password",
            "password_confirmation": "a-very-secure-password",
        },
    )
    assert response.status_code == 200, response.text
    token = re.search(r"token=([A-Za-z0-9_-]+)", sent_messages[-1][2]).group(1)
    response = client.post("/auth/verify-email", json={"token": token})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_authentication_and_project_ownership(auth_client):
    client, sent_messages = auth_client
    email_suffix = uuid.uuid4().hex

    assert client.get("/projects").status_code == 401
    mismatch = client.post(
        "/auth/register",
        json={
            "email": f"mismatch-{email_suffix}@example.test",
            "password": "a-very-secure-password",
            "password_confirmation": "a-different-secure-password",
        },
    )
    assert mismatch.status_code == 422
    first_token = _register_and_verify(
        client, sent_messages, f"first-{email_suffix}@example.test"
    )
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {first_token}"}).status_code == 200

    created = client.post(
        "/projects",
        headers={"Authorization": f"Bearer {first_token}"},
        json={"name": "Privé"},
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["id"]

    second_token = _register_and_verify(
        client, sent_messages, f"second-{email_suffix}@example.test"
    )
    second_headers = {"Authorization": f"Bearer {second_token}"}
    assert client.get("/projects", headers=second_headers).json() == []
    assert client.get(f"/projects/{project_id}", headers=second_headers).status_code == 404
    assert client.get(f"/projects/{project_id}", headers={"Authorization": f"Bearer {first_token}"}).status_code == 200

    login = client.post(
        "/auth/login",
        json={"email": f"first-{email_suffix}@example.test", "password": "a-very-secure-password"},
    )
    assert login.status_code == 200, login.text


def test_password_reset_revokes_existing_sessions(auth_client):
    client, sent_messages = auth_client
    email = f"reset-{uuid.uuid4().hex}@example.test"
    access_token = _register_and_verify(client, sent_messages, email)

    response = client.post("/auth/password/forgot", json={"email": email})
    assert response.status_code == 200
    token = re.search(r"token=([A-Za-z0-9_-]+)", sent_messages[-1][2]).group(1)
    response = client.post(
        "/auth/password/reset",
        json={"token": token, "password": "a-different-secure-password"},
    )
    assert response.status_code == 200, response.text
    assert client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    ).status_code == 401
    assert client.post(
        "/auth/login",
        json={"email": email, "password": "a-different-secure-password"},
    ).status_code == 200


def test_registration_reports_email_delivery_failure_and_can_resend(auth_client, monkeypatch):
    client, sent_messages = auth_client
    email = f"smtp-{uuid.uuid4().hex}@example.test"

    def fail_delivery(*_args):
        raise auth_router.EmailDeliveryError("SMTP_HOST et SMTP_FROM doivent être configurés.")

    monkeypatch.setattr(auth_router, "send_auth_email", fail_delivery)
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "a-very-secure-password",
            "password_confirmation": "a-very-secure-password",
        },
    )
    assert response.status_code == 503
    assert "SMTP_HOST" in response.json()["detail"]

    monkeypatch.setattr(
        auth_router,
        "send_auth_email",
        lambda recipient, subject, body: sent_messages.append((recipient, subject, body)),
    )
    response = client.post("/auth/verification/resend", json={"email": email})
    assert response.status_code == 200
    assert sent_messages[-1][0] == email


def test_registration_does_not_create_account_without_smtp(auth_client, monkeypatch):
    client, _ = auth_client
    email = f"no-smtp-{uuid.uuid4().hex}@example.test"
    monkeypatch.delenv("SMTP_HOST")
    monkeypatch.delenv("SMTP_FROM")

    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "a-very-secure-password",
            "password_confirmation": "a-very-secure-password",
        },
    )
    assert response.status_code == 503

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_FROM", "testora@example.test")
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "a-very-secure-password",
            "password_confirmation": "a-very-secure-password",
        },
    )
    assert response.status_code == 200, response.text


def test_local_registration_verifies_and_logs_in_without_smtp(auth_client, monkeypatch):
    client, sent_messages = auth_client
    email = f"local-{uuid.uuid4().hex}@example.test"
    monkeypatch.setenv("AUTH_LOCAL_MODE", "true")
    monkeypatch.delenv("SMTP_HOST")
    monkeypatch.delenv("SMTP_FROM")

    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "a-very-secure-password",
            "password_confirmation": "a-very-secure-password",
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["user"]["email_verified"] is True
    assert sent_messages == []

    headers = {"Authorization": f"Bearer {result['access_token']}"}
    assert client.get("/auth/me", headers=headers).json()["email"] == email
    login = client.post(
        "/auth/login",
        json={"email": email, "password": "a-very-secure-password"},
    )
    assert login.status_code == 200, login.text


def test_local_login_verifies_an_existing_unverified_account(auth_client, monkeypatch):
    client, _ = auth_client
    email = f"legacy-local-{uuid.uuid4().hex}@example.test"
    monkeypatch.setenv("AUTH_LOCAL_MODE", "true")
    with SessionLocal() as db:
        db.add(models.User(
            email=email,
            password_hash=hash_password("a-very-secure-password"),
            email_verified=False,
        ))
        db.commit()

    response = client.post(
        "/auth/login",
        json={"email": email, "password": "a-very-secure-password"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["user"]["email_verified"] is True


def test_local_password_reset_returns_a_code_without_smtp(auth_client, monkeypatch):
    client, _ = auth_client
    email = f"local-reset-{uuid.uuid4().hex}@example.test"
    monkeypatch.setenv("AUTH_LOCAL_MODE", "true")
    monkeypatch.delenv("SMTP_HOST")
    monkeypatch.delenv("SMTP_FROM")
    registered = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "a-very-secure-password",
            "password_confirmation": "a-very-secure-password",
        },
    )
    assert registered.status_code == 200, registered.text

    forgot = client.post("/auth/password/forgot", json={"email": email})
    assert forgot.status_code == 200
    reset_token = forgot.json()["reset_token"]
    reset = client.post(
        "/auth/password/reset",
        json={"token": reset_token, "password": "a-new-secure-password"},
    )
    assert reset.status_code == 200, reset.text
    login = client.post(
        "/auth/login",
        json={"email": email, "password": "a-new-secure-password"},
    )
    assert login.status_code == 200, login.text
