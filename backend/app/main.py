import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from .db import Base, engine, SessionLocal
from . import models
from .routers import projects, analyst, code, tests, diagnostics, reports, chat, auth

Base.metadata.create_all(bind=engine)


def _migrate_project_owner():
    """Add project ownership to existing SQLite databases without dropping data."""
    insp = inspect(engine)
    if "projects" not in insp.get_table_names():
        return
    columns = {c["name"] for c in insp.get_columns("projects")}
    with engine.begin() as conn:
        if "owner_id" not in columns:
            conn.execute(text("ALTER TABLE projects ADD COLUMN owner_id INTEGER REFERENCES users(id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_projects_owner_id ON projects(owner_id)"))
        if "users" in insp.get_table_names():
            first_user = conn.execute(text(
                "SELECT id FROM users WHERE email_verified = 1 ORDER BY id LIMIT 1"
            )).scalar()
            if first_user is not None:
                conn.execute(
                    text("UPDATE projects SET owner_id = :user_id WHERE owner_id IS NULL"),
                    {"user_id": first_user},
                )


_migrate_project_owner()


def _migrate_anomaly_technology():
    """Add detected_technology to existing SQLite databases without dropping data."""
    insp = inspect(engine)
    if "anomalies" not in insp.get_table_names():
        return
    columns = {c["name"] for c in insp.get_columns("anomalies")}
    if "detected_technology" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE anomalies ADD COLUMN detected_technology VARCHAR DEFAULT 'multi-technologie'"))
    db = SessionLocal()
    try:
        from .services.llm import detect_technology

        rows = db.query(models.Anomaly).filter(
            (models.Anomaly.detected_technology.is_(None))
            | (models.Anomaly.detected_technology == "")
            | (models.Anomaly.detected_technology == "multi-technologie")
        ).all()
        for a in rows:
            guess = detect_technology(a.message or "")
            if guess != "multi-technologie":
                a.detected_technology = guess
        if rows:
            db.commit()
    finally:
        db.close()


_migrate_anomaly_technology()


def _correct_unverified_memory():
    """Undo legacy auto-validation for suggestions without an explicit validation event."""
    db = SessionLocal()
    try:
        entries = db.query(models.MemoryEntry).filter(models.MemoryEntry.is_validated == True).all()
        for e in entries:
            history = list(e.history or [])
            if any(item.get("event") == "validated" for item in history if isinstance(item, dict)):
                continue
            if e.validated_solution and not e.proposed_solution:
                e.proposed_solution = e.validated_solution
            e.validated_solution = ""
            e.is_validated = False
            history.append({"event": "validation_corrected", "reason": "suggestion_not_verified"})
            e.history = history[-50:]
        if entries:
            db.commit()
    finally:
        db.close()


_correct_unverified_memory()


def _purge_expired_auth_records():
    """Remove expired authentication sessions, tokens, OAuth states, and handoffs."""
    from .services.auth import utcnow

    now = utcnow()
    db = SessionLocal()
    try:
        db.query(models.AuthSession).filter(models.AuthSession.expires_at <= now).delete(synchronize_session=False)
        db.query(models.AuthActionToken).filter(models.AuthActionToken.expires_at <= now).delete(synchronize_session=False)
        db.query(models.AuthOAuthState).filter(models.AuthOAuthState.expires_at <= now).delete(synchronize_session=False)
        db.query(models.AuthHandoff).filter(models.AuthHandoff.expires_at <= now).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


_purge_expired_auth_records()

app = FastAPI(title="TESTORA API", version="0.1.0", description="Agent IA d'assurance qualité logicielle autonome")

_default_origins = ["http://localhost:3000", "http://127.0.0.1:3000", "vscode-webview://*"]
_extra_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOW_ORIGINS", "").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(_default_origins + _extra_origins)),
    allow_origin_regex=r"^(http://localhost(:\d+)?|http://127\.0\.0\.1(:\d+)?|vscode-webview://.*)$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(auth.router)
app.include_router(analyst.router)
app.include_router(code.router)
app.include_router(tests.router)
app.include_router(diagnostics.router)
app.include_router(reports.router)
app.include_router(chat.router)


@app.get("/health")
async def health(probe: bool = False):
    from .services.common import LLMService

    llm = LLMService()
    if probe and llm.enabled:
        await llm.generate("Réponds uniquement par: OK")
    return {
        "status": "ok",
        "name": "TESTORA",
        "mode": "autonomous",
        "llm": llm.status(),
    }


@app.get("/")
def root():
    return {
        "name": "TESTORA",
        "status": "ok",
        "message": "Codez avec confiance. Testez avec intelligence.",
        "docs": "/docs",
    }
