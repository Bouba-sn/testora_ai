from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pathlib import Path
from typing import List
import os

from ..db import get_db
from .. import models, schemas
from ..services.test_designer import generate_test_cases, generate_pytest_script
from ..services.runner import run_pytest
from ..services.php_runner import run_php_project
from ..services.project_language import detect_primary_language
from ..services.diagnostic import diagnose_failures

router = APIRouter(prefix="/projects/{project_id}", tags=["tests"])


def _is_within(path: str, parent: str) -> bool:
    try:
        return os.path.normcase(os.path.commonpath((path, parent))) == os.path.normcase(parent)
    except ValueError:
        return False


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
    is_php_project = detect_primary_language(project.source_path) == "php"
    script_path = ""
    if not is_php_project:
        script_path = generate_pytest_script(
            project,
            db.query(models.TestCase).filter(models.TestCase.project_id == project_id).all(),
            workspace,
        )
    for c in cases:
        c.script_path = script_path
        db.add(c)
    db.commit()
    return {
        "project_id": project_id,
        "generated_count": len(cases),
        "script_path": script_path or None,
        "cases": [{"test_id": c.test_id, "name": c.name, "requirement_req_id": c.requirement_req_id} for c in cases],
        "note": (
            "Projet PHP détecté : aucun script Python n'est généré. Les prochaines exécutions utiliseront PHPUnit/Pest si une suite existe; sinon seule la syntaxe PHP sera vérifiée."
            if is_php_project else
            "Scénarios générés dans un espace de travail dédié TESTORA. Aucune modification du code source projet."
        ),
    }


@router.post("/tests/run")
async def run_tests(project_id: int, payload: schemas.RunTestsRequest, db: Session = Depends(get_db)):
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    workspace = os.getenv("TESTORA_WORKSPACE", "./workspace")

    language = detect_primary_language(project.source_path) if project.source_path else None
    if language == "php":
        if not project.source_path:
            raise HTTPException(400, "Aucun chemin source PHP configuré pour ce projet.")
        target = payload.test_path or project.source_path
        if payload.test_path and not Path(target).is_absolute():
            target = str(Path(project.source_path) / target)
        target_resolved = str(Path(target).resolve())
        source_resolved = str(Path(project.source_path).resolve())
        if not _is_within(target_resolved, source_resolved):
            raise HTTPException(403, "Chemin de test non autorisé. Les tests PHP doivent rester dans le source_path du projet.")
        result = run_php_project(project.source_path, target if payload.test_path else None)
    else:
        if payload.test_path:
            target = payload.test_path
        else:
            # Run TESTORA's generated scenarios by default; project tests can be selected explicitly.
            candidates = [Path(workspace) / f"project_{project_id}" / "generated_tests"]
            if project.source_path:
                candidates.append(Path(project.source_path) / "tests")
                candidates.append(Path(project.source_path))
            target = None
            for c in candidates:
                if c.exists():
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
    allowed = _is_within(target_resolved, workspace_resolved) or (
        source_resolved and _is_within(target_resolved, source_resolved)
    )
    if not allowed:
        raise HTTPException(403, "Chemin de test non autorisé. Autorisés: workspace TESTORA ou source_path du projet.")

    result = run_pytest(
        target_resolved,
        cwd=project.source_path or None,
        project_root=project.source_path or None,
    )
    run = models.TestRun(
        project_id=project_id,
        status=result["status"],
    tool=result.get("tool", "pytest"),
        command=result.get("command", ""),
        stdout=result.get("stdout", ""),
        stderr=result.get("stderr", ""),
        summary=result.get("summary", {}),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    anomalies = []
    if result.get("failures") and not result.get("runner_error"):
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
        "target": target_resolved,
        "note": result.get("note") or (
            "Aucun test PHPUnit/Pest n'a vérifié de comportement; les tests ignorés restent non vérifiés."
            if result["status"] == "not_verified" and result.get("tool") == "phpunit"
            else "Aucune assertion n'a vérifié un comportement; les tests ignorés restent non vérifiés."
            if result["status"] == "not_verified"
            else "Exécution isolée dans Docker sans accès réseau."
            if result.get("execution_mode") == "docker"
            else "Mode local non isolé, réservé au développement sur du code de confiance."
        ),
        "execution_mode": result.get("execution_mode", "unknown"),
        "tool": result.get("tool", "pytest"),
        "verification_scope": result.get("verification_scope"),
    }


@router.get("/runs", response_model=List[schemas.TestRunOut])
def list_runs(project_id: int, db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    return db.query(models.TestRun).filter(models.TestRun.project_id == project_id).order_by(models.TestRun.id.desc()).all()
