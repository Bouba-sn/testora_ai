from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pathlib import Path
from ..db import get_db
from .. import models, schemas
from ..services.code_intel import analyze_project
from ..services.auth import require_project_access

router = APIRouter(
    prefix="/projects/{project_id}",
    tags=["code"],
    dependencies=[Depends(require_project_access)],
)

@router.get("/code/analyze")
def analyze_code(project_id: int, path: str = None, db: Session = Depends(get_db)):
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    if path:
        if not project.source_path:
            raise HTTPException(400, "Aucun chemin source configuré pour ce projet")
        if not Path(path).resolve().is_relative_to(Path(project.source_path).resolve()):
            raise HTTPException(403, "Chemin hors du source_path du projet non autorisé")
        target = path
    else:
        target = project.source_path
    if not target:
        raise HTTPException(400, "Aucun chemin source. Renseignez source_path du projet ou passez ?path=")
    result = analyze_project(target)
    # store quick memory-less summary in report-like form? no. return result.
    return result

@router.post("/code/diagnostics")
def diagnostics_for_file(project_id: int, payload: dict, db: Session = Depends(get_db)):
    """Return simple diagnostics for a file content (used by IDE)."""
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    content = payload.get("content", "")
    filename = payload.get("filename", "file.py")
    import ast
    issues = []
    try:
        ast.parse(content, filename=filename)
    except SyntaxError as e:
        issues.append({
            "severity": "critical",
            "kind": "confirmed",
            "message": f"SyntaxError: {e.msg}",
            "line": e.lineno or 1,
            "column": e.offset or 1,
            "suggestion": "Corriger la syntaxe à la ligne indiquée.",
        })
    # simple heuristics
    for i, line in enumerate(content.splitlines(), start=1):
        if "except:" in line:
            issues.append({"severity": "medium", "kind": "risk", "message": "Bare except détecté: capture trop large.", "line": i, "column": 1, "suggestion": "Attraper une exception précise (ex: ValueError)."})
        if "print(" in line and not filename.startswith("test_"):
            issues.append({"severity": "low", "kind": "recommendation", "message": "print() détecté (debug potentiel).", "line": i, "column": 1, "suggestion": "Utiliser logging ou retirer le print."})
    return {"filename": filename, "issues": issues}
