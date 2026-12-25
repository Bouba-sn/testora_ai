import asyncio
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pathlib import Path
from typing import Dict, List
import os

from ..db import get_db
from .. import models, schemas
from ..services.test_designer import (
    generate_test_cases,
    generate_pytest_script,
    generate_tests_with_spec_verification,
)
from ..services.runner import run_pytest
from ..services.php_runner import run_php_project
from ..services.project_language import detect_primary_language
from ..services.diagnostic import diagnose_failures
from ..services.common import LLMService
from ..services.auth import require_project_access

router = APIRouter(
    prefix="/projects/{project_id}",
    tags=["tests"],
    dependencies=[Depends(require_project_access)],
)


def _is_within(path: str, parent: str) -> bool:
    try:
        return Path(path).resolve().is_relative_to(Path(parent).resolve())
    except (OSError, ValueError):
        return False


def compute_requirement_coverage(
    requirements: List[models.Requirement],
    tests: List[models.TestCase],
) -> Dict[str, object]:
    """Compute honest 3-state requirement coverage (never counting skipped as verified)."""
    by_req: Dict[str, List[str]] = {}
    for tc in tests:
        if tc.requirement_req_id:
            by_req.setdefault(tc.requirement_req_id, []).append(tc.status)

    verified_ids: List[str] = []
    failed_ids: List[str] = []
    unverified_ids: List[str] = []
    for req in requirements:
        statuses = by_req.get(req.req_id, [])
        if any(s in ("failed", "error") for s in statuses):
            failed_ids.append(req.req_id)
        elif statuses and all(s == "passed" for s in statuses):
            verified_ids.append(req.req_id)
        elif any(s == "passed" for s in statuses) and all(s in ("passed", "not_run", "skipped") for s in statuses):
            verified_ids.append(req.req_id)
        else:
            unverified_ids.append(req.req_id)

    total = len(requirements)
    verified_pct = round((len(verified_ids) / total) * 100, 1) if total else 0.0
    linked_count = len([r for r in requirements if r.req_id in by_req])
    return {
        "total": total,
        "linked": linked_count,
        "verified": len(verified_ids),
        "failed": len(failed_ids),
        "unverified": len(unverified_ids),
        "verified_ids": verified_ids,
        "failed_ids": failed_ids,
        "unverified_ids": unverified_ids,
        "verified_coverage_percent": verified_pct,
    }


def _apply_test_outcomes(cases: List[models.TestCase], test_outcomes: Dict[str, str]) -> None:
    """Map pytest nodeid outcomes back to each TestCase accurately."""
    if not test_outcomes:
        return
    normalized = {nodeid.lower(): outcome for nodeid, outcome in test_outcomes.items()}
    for tc in cases:
        tc_slug = tc.test_id.lower().replace("-", "_")
        req_slug = (tc.requirement_req_id or "").lower().replace("-", "_")
        # Prefer exact test_id match first (e.g. test_tc_001_...)
        exact_matches = [out for nid, out in normalized.items() if f"test_{tc_slug}" in nid or f"::{tc_slug}" in nid]
        matches = exact_matches
        if not matches and req_slug:
            # Match requirement-scoped real LLM tests (e.g. test_req_003_...)
            matches = [out for nid, out in normalized.items() if f"test_{req_slug}_" in nid or f"test_{req_slug}_generated.py" in nid]
        if not matches:
            continue
        if any(m in ("failed", "error") for m in matches):
            tc.status = "failed"
        elif any(m == "passed" for m in matches):
            tc.status = "passed"
        elif all(m == "skipped" for m in matches):
            tc.status = "not_run"


@router.get("/tests", response_model=List[schemas.TestCaseOut])
def list_tests(project_id: int, db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    return db.query(models.TestCase).filter(models.TestCase.project_id == project_id).order_by(models.TestCase.id).all()


@router.post("/tests/generate")
async def generate_tests(project_id: int, payload: schemas.GenerateTestsRequest, db: Session = Depends(get_db)):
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
    generated_real: Dict[str, str] = {}
    rejected_real: Dict[str, str] = {}
    llm_status = None
    if not is_php_project:
        llm = LLMService()
        if llm.enabled and reqs:
            generated_real, rejected_real = await generate_tests_with_spec_verification(project, reqs, llm=llm)
            llm_status = llm.status()
        script_path = generate_pytest_script(
            project,
            db.query(models.TestCase).filter(models.TestCase.project_id == project_id).all(),
            workspace,
            generated_blocks=generated_real or None,
        )
    for c in cases:
        c.script_path = script_path
        db.add(c)
    db.commit()
    return {
        "project_id": project_id,
        "generated_count": len(cases),
        "executable_requirements_count": len(generated_real),
        "not_generated_requirements": rejected_real,
        "script_path": script_path or None,
        "llm": llm_status,
        "cases": [{"test_id": c.test_id, "name": c.name, "requirement_req_id": c.requirement_req_id} for c in cases],
        "note": (
            "Projet PHP détecté : aucun script Python n'est généré. Les prochaines exécutions utiliseront PHPUnit/Pest si une suite existe; sinon seule la syntaxe PHP sera vérifiée."
            if is_php_project else
            f"{len(generated_real)} exigence(s) dotée(s) de tests exécutables vérifiés par AST (générés à partir des exigences et signatures seules)."
            if generated_real else
            "Scénarios générés en attente d'un modèle IA actif (aucune assertion fictive : les scénarios non vérifiables seront ignorés)."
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
        result = await asyncio.to_thread(run_php_project, project.source_path, target if payload.test_path else None)
    else:
        if payload.test_path:
            target = payload.test_path
        else:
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

        target_resolved = str(Path(target).resolve())
        workspace_resolved = str(Path(workspace).resolve())
        source_resolved = str(Path(project.source_path).resolve()) if project.source_path else ""
        allowed = _is_within(target_resolved, workspace_resolved) or (
            source_resolved and _is_within(target_resolved, source_resolved)
        )
        if not allowed:
            raise HTTPException(403, "Chemin de test non autorisé. Autorisés: workspace TESTORA ou source_path du projet.")

        result = await asyncio.to_thread(
            run_pytest,
            target_resolved,
            project.source_path or None,
            120,
            project.source_path or None,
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

    all_cases = db.query(models.TestCase).filter(models.TestCase.project_id == project_id).all()
    _apply_test_outcomes(all_cases, result.get("test_outcomes") or {})
    db.commit()

    reqs = db.query(models.Requirement).filter(models.Requirement.project_id == project_id).all()
    coverage = compute_requirement_coverage(reqs, all_cases)

    return {
        "run": schemas.TestRunOut.model_validate(run),
        "anomalies": [schemas.AnomalyOut.model_validate(a) for a in anomalies],
        "target": target_resolved,
        "coverage": coverage,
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
