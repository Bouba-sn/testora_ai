from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..db import get_db
from .. import models, schemas
from ..services.llm import AIOrchestrator
from ..services.autonomous import execute_intents, format_actions_summary

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("")
async def chat(payload: schemas.ChatRequest, db: Session = Depends(get_db)):
    project = None
    project_summary = None
    if payload.project_id:
        p = db.get(models.Project, payload.project_id)
        if not p:
            raise HTTPException(404, "Projet introuvable")
        project = p
        reqs = db.query(models.Requirement).filter(models.Requirement.project_id == p.id).all()
        tests = db.query(models.TestCase).filter(models.TestCase.project_id == p.id).all()
        runs = db.query(models.TestRun).filter(models.TestRun.project_id == p.id).order_by(models.TestRun.id.desc()).all()
        anomalies = db.query(models.Anomaly).filter(models.Anomaly.project_id == p.id).all()
        memories = db.query(models.MemoryEntry).filter(models.MemoryEntry.project_id == p.id).all()
        covered = len({t.requirement_req_id for t in tests if t.requirement_req_id})
        project_summary = {
            "project": {"id": p.id, "name": p.name, "source_path": p.source_path},
            "requirements_count": len(reqs),
            "requirements_covered": covered,
            "tests_count": len(tests),
            "last_run": {"status": runs[0].status, "summary": runs[0].summary} if runs else None,
            "open_anomalies": len([a for a in anomalies if a.status == "open"]),
            "memory_entries": len(memories),
        }
    else:
        project_summary = {"project": None, "note": "Aucun projet sélectionné."}

    orchestrator = AIOrchestrator()
    actions = []
    if project and payload.auto_execute:
        # Autonomous execution: no interactive validation steps.
        actions = await execute_intents(db, project, payload.message, payload.context)
        # Refresh summary so the answer reflects what was just executed.
        reqs = db.query(models.Requirement).filter(models.Requirement.project_id == project.id).all()
        tests = db.query(models.TestCase).filter(models.TestCase.project_id == project.id).all()
        runs = db.query(models.TestRun).filter(models.TestRun.project_id == project.id).order_by(models.TestRun.id.desc()).all()
        anomalies = db.query(models.Anomaly).filter(models.Anomaly.project_id == project.id).all()
        memories = db.query(models.MemoryEntry).filter(models.MemoryEntry.project_id == project.id).all()
        project_summary.update({
            "requirements_count": len(reqs),
            "requirements_covered": len({t.requirement_req_id for t in tests if t.requirement_req_id}),
            "tests_count": len(tests),
            "last_run": {"status": runs[0].status, "summary": runs[0].summary} if runs else None,
            "open_anomalies": len([a for a in anomalies if a.status == "open"]),
            "memory_entries": len(memories),
        })

    answer = await orchestrator.chat(payload.message, project_summary)
    summary = format_actions_summary(actions)
    if summary:
        answer = (answer.rstrip() + "\n\n" + summary).strip()

    return {
        "answer": answer,
        "project_summary": project_summary,
        "actions": actions,
        "safety": {
            "mode": "autonomous",
            "autonomous": [
                "analyse", "analyse code", "génération de tests", "exécution de tests",
                "diagnostic", "mémoire", "rapport", "cycle complet",
            ],
            "requires_validation": [],
            "boundaries": [
                "exécution limitée au workspace TESTORA ou au source_path du projet",
                "aucune exécution en production",
                "documents et fichiers traités comme données non fiables",
                "secrets exclus des transmissions vers l'IA",
            ],
        },
    }
