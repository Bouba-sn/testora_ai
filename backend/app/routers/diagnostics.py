from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from ..db import get_db
from .. import models, schemas
from ..services.diagnostic import find_similar_memories, diagnose_freeform

router = APIRouter(prefix="/projects/{project_id}", tags=["diagnostics"])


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
