from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from ..services.code_intel import analyze_python_project
from ..db import get_db
from .. import models, schemas
from ..services.diagnostic import find_similar_memories, diagnose_freeform
from ..services.patcher import propose_and_verify_patch
from ..services.auth import require_project_access

router = APIRouter(
    prefix="/projects/{project_id}",
    tags=["diagnostics"],
    dependencies=[Depends(require_project_access)],
)


@router.get("/anomalies", response_model=List[schemas.AnomalyOut])
def list_anomalies(project_id: int, db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    return db.query(models.Anomaly).filter(models.Anomaly.project_id == project_id).order_by(models.Anomaly.id.desc()).all()


@router.post("/diagnose", response_model=schemas.AnomalyOut)
async def diagnose_error(project_id: int, payload: schemas.FreeDiagnoseRequest, db: Session = Depends(get_db)):
    """Diagnose any error or log regardless of language/framework."""
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    if not payload.message.strip():
        raise HTTPException(400, "Message d'erreur requis")
    return await diagnose_freeform(
        db, project,
        message=payload.message.strip(),
        technology=payload.technology,
        source=payload.source,
        file_path=payload.file_path,
    )


@router.post("/diagnose/automatic")
async def diagnose_project_automatically(
    project_id: int,
    payload: Optional[schemas.AutomaticDiagnoseRequest] = None,
    db: Session = Depends(get_db),
):
    """Analyze the configured project source and record detected Python issues."""
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    if not project.source_path:
        raise HTTPException(400, "Aucun chemin source configuré pour ce projet")

    analysis = analyze_python_project(project.source_path)
    if not analysis.get("exists"):
        raise HTTPException(400, analysis.get("error", "Chemin source introuvable"))
    if not analysis.get("python_files"):
        raise HTTPException(400, "Aucun fichier Python détectable dans le chemin source du projet")

    findings = [
        {**issue, "kind": "confirmed"}
        for issue in analysis.get("syntax_errors", [])
    ] + [
        {
            **issue,
            "kind": {
                "confirmed": "confirmed",
                "recommendation": "recommendation",
            }.get(issue.get("confidence"), "risk"),
        }
        for issue in analysis.get("risks", [])
    ]
    anomalies = []
    source = (payload.source if payload else "").strip() or "Analyse automatique"
    for finding in findings:
        anomaly = await diagnose_freeform(
            db,
            project,
            message=finding.get("message", "Anomalie détectée par l'analyse automatique"),
            technology="python",
            source=source,
            file_path=finding.get("file", ""),
        )
        anomaly.line = finding.get("line")
        anomaly.kind = finding["kind"]
        db.add(anomaly)
        db.commit()
        db.refresh(anomaly)
        anomalies.append(schemas.AnomalyOut.model_validate(anomaly))

    return {
        "scanned_files_count": len(analysis["python_files"]),
        "anomalies": anomalies,
    }


@router.post("/anomalies/{anomaly_id}/propose-fix")
async def propose_fix_for_anomaly(
    project_id: int,
    anomaly_id: int,
    payload: Optional[schemas.ProposeFixRequest] = None,
    db: Session = Depends(get_db),
):
    """Propose a patch for an anomaly, test it on an isolated copy, and report before/after proof."""
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    anomaly = db.query(models.Anomaly).filter(
        models.Anomaly.id == anomaly_id, models.Anomaly.project_id == project_id
    ).first()
    if not anomaly:
        raise HTTPException(404, "Anomalie introuvable")
    return await propose_and_verify_patch(
        db,
        project,
        anomaly,
        patched_code=payload.patched_code if payload else None,
        target_file_rel=payload.target_file if payload else "",
    )


@router.get("/memory", response_model=List[schemas.MemoryOut])
def list_memory(project_id: int, q: str = "", db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    query = db.query(models.MemoryEntry).filter(models.MemoryEntry.project_id == project_id)
    items = query.order_by(models.MemoryEntry.last_seen.desc()).all()
    if q:
        ql = q.lower()
        items = [m for m in items if ql in (m.description or '').lower() or ql in (m.error_type or '').lower() or ql in (m.cause or '').lower()]
    return items


@router.post("/memory/search", response_model=List[schemas.MemoryOut])
def search_memory(project_id: int, payload: dict, db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    message = (payload or {}).get('message', '')
    return find_similar_memories(db, project_id, message)


@router.post("/memory/{memory_id}/validate", response_model=schemas.MemoryOut)
def validate_memory(project_id: int, memory_id: int, payload: schemas.MemoryValidateRequest, db: Session = Depends(get_db)):
    m = db.query(models.MemoryEntry).filter(models.MemoryEntry.project_id == project_id, models.MemoryEntry.id == memory_id).first()
    if not m:
        raise HTTPException(404, "Entrée mémoire introuvable")
    m.validated_solution = payload.validated_solution.strip()
    m.is_validated = True
    from datetime import datetime, timezone
    hist = list(m.history or [])
    hist.append({"at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z", "event": "validated", "solution": m.validated_solution[:500]})
    m.history = hist[-50:]
    db.add(m)
    db.commit()
    db.refresh(m)
    return m
