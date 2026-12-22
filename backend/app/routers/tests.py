from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pathlib import Path
from typing import List
import os

from ..db import get_db
from .. import models, schemas
from ..services.test_designer import generate_test_cases, generate_pytest_script
from ..services.runner import run_pytest
from ..services.diagnostic import diagnose_failures

router = APIRouter(prefix="/projects/{project_id}", tags=["tests"])


@router.get("/tests", response_model=List[schemas.TestCaseOut])
def list_tests(project_id: int, db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    return db.query(models.TestCase).filter(models.TestCase.project_id == project_id).order_by(models.TestCase.id).all()


@router.post("/tests/generate")
def generate_tests(project_id: int, payload: schemas.GenerateTestsRequest, db: Session = Depends(get_db)):
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    q = db.query(models.Requirement).filter(models.Requirement.project_id == project_id)
    if payload.requirement_ids:
        q = q.filter(models.Requirement.id.in_(payload.requirement_ids))
    reqs = q.order_by(models.Requirement.id).all()
    if not reqs and not payload.target:
        raise HTTPException(400, "Aucune exigence trouvée. Analysez d'abord le cahier des charges ou précisez une cible.")
    cases = generate_test_cases(db, project, reqs, target=payload.target)
    workspace = os.getenv("TESTORA_WORKSPACE", "./workspace")
    script_path = generate_pytest_script(project, db.query(models.TestCase).filter(models.TestCase.project_id == project_id).all(), workspace)
    for c in cases:
        c.script_path = script_path
        db.add(c)
    db.commit()
    return {
        "project_id": project_id,
        "generated_count": len(cases),
        "script_path": script_path,
        "cases": [{"test_id": c.test_id, "name": c.name, "requirement_req_id": c.requirement_req_id} for c in cases],
        "note": "Scripts générés dans un espace de travail dédié TESTORA. Aucune modification du code source projet.",
    }


@router.post("/tests/run")
async def run_tests(project_id: int, payload: schemas.RunTestsRequest, db: Session = Depends(get_db)):
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    workspace = os.getenv("TESTORA_WORKSPACE", "./workspace")

    # Default target: project tests if present, else generated workspace tests
    if payload.test_path:
        target = payload.test_path
    else:
        candidates = []
        if project.source_path:
            candidates.append(Path(project.source_path) / "tests")
            candidates.append(Path(project.source_path))
        candidates.append(Path(workspace) / f"project_{project_id}" / "generated_tests")
        target = None
        for c in candidates:
            if c.exists():
                # prefer a tests dir that contains test files
                if c.is_dir():
                    has_tests = any(c.rglob("test_*.py")) or any(c.rglob("*_test.py"))
                    if has_tests:
                        target = str(c)
                        break
                else:
                    target = str(c)
                    break
        if not target:
            target = str(Path(workspace) / f"project_{project_id}" / "generated_tests")

    # Security/safety: only allow running inside workspace or inside project source_path
    target_resolved = str(Path(target).resolve())
    workspace_resolved = str(Path(workspace).resolve())
    source_resolved = str(Path(project.source_path).resolve()) if project.source_path else ""
    allowed = target_resolved.startswith(workspace_resolved) or (source_resolved and target_resolved.startswith(source_resolved))
    if not allowed:
        raise HTTPException(403, "Chemin de test non autorisé. Autorisés: workspace TESTORA ou source_path du projet.")

    result = run_pytest(target, cwd=project.source_path or None)
    run = models.TestRun(
        project_id=project_id,
        status=result["status"],
        tool="pytest",
        command=result.get("command", ""),
        stdout=result.get("stdout", ""),
        stderr=result.get("stderr", ""),
        summary=result.get("summary", {}),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    anomalies = []
    if result.get("failures"):
        anomalies = await diagnose_failures(db, project, run, result["failures"])

    # best-effort status update by matching test_id slug in output
    all_cases = db.query(models.TestCase).filter(models.TestCase.project_id == project_id).all()
    out = ((result.get("stdout", "") or "") + "\n" + (result.get("stderr", "") or "")).lower()
    for tc in all_cases:
        slug = tc.test_id.lower().replace('-', '_')
        if slug and slug in out:
            if "passed" in out or "xfail" in out:
                tc.status = "failed" if ("failed" in out and slug in out) else tc.status
            # leave as-is when ambiguous; real mapping needs nodeid mapping

    db.commit()

    return {
        "run": schemas.TestRunOut.model_validate(run),
        "anomalies": [schemas.AnomalyOut.model_validate(a) for a in anomalies],
        "target": target,
        "note": "Exécution réalisée en local (MVP). Aucun test lancé en production. Pour isolation renforcée, utiliser le mode Docker (évolution).",
    }


@router.get("/runs", response_model=List[schemas.TestRunOut])
def list_runs(project_id: int, db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    return db.query(models.TestRun).filter(models.TestRun.project_id == project_id).order_by(models.TestRun.id.desc()).all()
