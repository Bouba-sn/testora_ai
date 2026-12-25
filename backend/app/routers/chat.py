from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from ..db import get_db
from .. import models, schemas
from ..services.llm import AIOrchestrator
from ..services.autonomous import execute_intents, format_actions_summary, run_agent_loop
from ..services.auth import get_current_user
from ..services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("")
async def chat(
    request: Request,
    payload: schemas.ChatRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "chat", max_requests=40, window_s=60)
    project = None
    project_summary = None
    if payload.project_id:
        p = db.get(models.Project, payload.project_id)
        if not p or p.owner_id != user.id:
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
    agent_trace = []
    loop_answer = None
    if project and payload.auto_execute:
        # Prefer the real LLM tool-calling loop when an AI provider is configured;
        # fall back to the deterministic pipeline if the loop fails or no LLM exists.
        if orchestrator.llm.enabled:
            actions, agent_trace, loop_answer = await run_agent_loop(
                db, project, payload.message, payload.context, llm=orchestrator.llm, max_steps=8
            )
        if not agent_trace:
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

    answer = loop_answer or await orchestrator.chat(payload.message, project_summary)
    summary = format_actions_summary(actions)
    if summary:
        answer = (answer.rstrip() + "\n\n" + summary).strip()
    llm_status = orchestrator.llm.status()
    if llm_status["failures"]:
        failures = "; ".join(
            f"{failure['provider']}: {failure['error']}"
            for failure in llm_status["failures"]
        )
        if llm_status["active_provider"] == "local-heuristic":
            notice = f"⚠️ Modèle distant indisponible; réponse de secours locale. Détail: {failures}"
        else:
            notice = (
                f"ℹ️ Fournisseur actif: {llm_status['active_provider']} "
                f"(repli après erreur: {failures})."
            )
        answer = (answer.rstrip() + "\n\n" + notice).strip()
    elif llm_status["active_provider"] == "local-heuristic":
        answer = (answer.rstrip() + "\n\nℹ️ Réponse produite par le moteur heuristique local.").strip()

    return {
        "answer": answer,
        "llm": llm_status,
        "project_summary": project_summary,
        "actions": actions,
        "agent_trace": agent_trace,
        "safety": {
            "mode": "autonomous",
            "autonomous": [
                "analyse", "analyse code", "génération de tests", "exécution de tests",
                "diagnostic", "mémoire", "rapport", "cycle complet",
            ],
            "requires_validation": [],
            "boundaries": [
                "tests exécutés par défaut dans un conteneur Docker isolé, sans réseau, avec limites de ressources",
                "source du projet et tests montés en lecture seule; clés du backend non transmises au conteneur",
                "le mode local explicite est réservé au développement de confiance",
                "documents et fichiers traités comme données non fiables",
                "les contenus fournis à l'IA sont transmis au fournisseur configuré; retirer les secrets avant analyse",
            ],
        },
    }
