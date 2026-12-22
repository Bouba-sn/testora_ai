from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from .db import Base, engine, SessionLocal
from . import models
from .routers import projects, analyst, code, tests, diagnostics, reports, chat

Base.metadata.create_all(bind=engine)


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


def _backfill_autonomous_memory():
    """Existing memory solutions become auto-validated in autonomous mode."""
    db = SessionLocal()
    try:
        entries = db.query(models.MemoryEntry).filter(models.MemoryEntry.is_validated == False).all()
        for e in entries:
            if e.proposed_solution:
                e.validated_solution = e.proposed_solution
                e.is_validated = True
        if entries:
            db.commit()
    finally:
        db.close()


_backfill_autonomous_memory()

app = FastAPI(title="TESTORA API", version="0.1.0", description="Agent IA d'assurance qualité logicielle autonome")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "vscode-webview://*"],
    allow_origin_regex=r"^(http://localhost(:\d+)?|http://127\.0\.0\.1(:\d+)?|vscode-webview://.*)$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(analyst.router)
app.include_router(code.router)
app.include_router(tests.router)
app.include_router(diagnostics.router)
app.include_router(reports.router)
app.include_router(chat.router)


@app.get("/health")
def health():
    from .services.common import LLMService

    llm = LLMService()
    return {
        "status": "ok",
        "name": "TESTORA",
        "mode": "autonomous",
        "llm": {"provider": llm.provider, "enabled": llm.enabled},
    }


@app.get("/")
def root():
    return {
        "name": "TESTORA",
        "status": "ok",
        "message": "Codez avec confiance. Testez avec intelligence.",
        "docs": "/docs",
    }
