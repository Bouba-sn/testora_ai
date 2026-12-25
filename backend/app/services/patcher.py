"""Isolated patch proposal & proof runner (never modifies the original project)."""
import asyncio
import difflib
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from .. import models
from .common import LLMService, extract_json_block, make_fingerprint
from .runner import run_pytest


def _select_test_target(project: models.Project, staged_root: Path) -> Optional[Path]:
    workspace = Path(os.getenv("TESTORA_WORKSPACE", "./workspace"))
    gen_dir = workspace / f"project_{project.id}" / "generated_tests"
    if gen_dir.is_dir() and (any(gen_dir.rglob("test_*.py")) or any(gen_dir.rglob("*_test.py"))):
        return gen_dir.resolve()
    tests_dir = staged_root / "tests"
    if tests_dir.is_dir() and (any(tests_dir.rglob("test_*.py")) or any(tests_dir.rglob("*_test.py"))):
        return tests_dir.resolve()
    return None


def _resolve_target_file(source_root: Path, anomaly: models.Anomaly, explicit_file: str = "") -> Optional[Path]:
    candidates = []
    if explicit_file:
        candidates.append(explicit_file)
    if anomaly.file_path:
        candidates.append(anomaly.file_path)
    # Try locating a Python source file referenced in anomaly metadata
    for cand in candidates:
        p = Path(cand)
        resolved = p.resolve() if p.is_absolute() else (source_root / p).resolve()
        if resolved.is_relative_to(source_root) and resolved.is_file() and resolved.suffix == ".py":
            # Never patch a test file when fixing product code unless explicitly asked
            if not explicit_file and (resolved.name.startswith("test_") or "tests" in resolved.parts):
                continue
            return resolved
    # Fallback: first non-test Python file in the project
    skip = {".venv", "venv", "__pycache__", "node_modules", ".git", "tests", "workspace"}
    for p in sorted(source_root.rglob("*.py")):
        if any(part in skip for part in p.parts):
            continue
        if p.name == "__init__.py" or p.name.startswith("test_"):
            continue
        return p.resolve()
    return None


def _has_human_validation(entry: models.MemoryEntry) -> bool:
    history = list(entry.history or [])
    return any(isinstance(h, dict) and h.get("event") == "validated" for h in history)


def _record_proven_memory(
    db: Session,
    project: models.Project,
    anomaly: models.Anomaly,
    explanation: str,
    diff_text: str,
) -> None:
    fp = make_fingerprint(anomaly.test_name, anomaly.message, anomaly.file_path)
    entry = (
        db.query(models.MemoryEntry)
        .filter(models.MemoryEntry.project_id == project.id, models.MemoryEntry.fingerprint == fp)
        .first()
    )
    if not entry:
        return
    # Never overwrite a solution explicitly validated by a human!
    if _has_human_validation(entry):
        return
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    solution_text = explanation.strip() or (diff_text[:400] if diff_text else entry.proposed_solution)
    entry.validated_solution = solution_text
    entry.is_validated = True
    entry.last_seen = now
    hist = list(entry.history or [])
    hist.append({
        "at": now.isoformat() + "Z",
        "event": "proven_by_tests",
        "solution": solution_text[:500],
    })
    entry.history = hist[-50:]
    db.add(entry)
    anomaly.status = "resolved"
    db.add(anomaly)
    db.commit()


async def propose_and_verify_patch(
    db: Session,
    project: models.Project,
    anomaly: models.Anomaly,
    llm: Optional[LLMService] = None,
    patched_code: Optional[str] = None,
    target_file_rel: str = "",
) -> Dict[str, Any]:
    """Apply a proposed patch on an isolated temp copy, rerun tests, and prove before/after.

    The original project directory is NEVER modified.
    """
    if not project.source_path:
        return {"proven": False, "error": "source_path non configuré pour ce projet.", "original_modified": False}
    source_root = Path(project.source_path).resolve()
    if not source_root.is_dir():
        return {"proven": False, "error": f"Dossier source introuvable: {source_root}", "original_modified": False}

    target_src = _resolve_target_file(source_root, anomaly, explicit_file=target_file_rel)
    if not target_src:
        return {"proven": False, "error": "Aucun fichier Python source identifiable à corriger.", "original_modified": False}

    rel_path = target_src.relative_to(source_root)
    original_code = target_src.read_text(encoding="utf-8", errors="ignore")
    explanation = "Correctif appliqué sur une copie isolée."

    if patched_code is None:
        service = llm or LLMService()
        if not service.enabled:
            return {
                "proven": False,
                "error": "Aucun modèle IA configuré pour proposer un correctif automatiquement.",
                "target_file": rel_path.as_posix(),
                "original_modified": False,
            }
        reqs = db.query(models.Requirement).filter(models.Requirement.project_id == project.id).all()
        req_text = "\n".join(f"- {r.req_id}: {r.title} — {r.description}" for r in reqs[:12]) or "Non précisées"
        prompt = (
            "Tu es un ingénieur logiciel senior. Propose la correction minimale pour résoudre l'anomalie ci-dessous.\n"
            "Ne casse pas les autres fonctionnalités et respecte les exigences.\n"
            "Rédige `explanation` EXCLUSIVEMENT en français simple et clair.\n"
            'Réponds UNIQUEMENT en JSON valide : {"explanation": "...", "code": "<contenu complet du fichier corrigé>"}.\n\n'
            f"EXIGENCES :\n{req_text}\n\n"
            f"ANOMALIE :\n- Source : {anomaly.test_name}\n- Message : {anomaly.message}\n"
            f"- Cause probable : {anomaly.probable_cause}\n\n"
            f"FICHIER ({rel_path.as_posix()}) :\n{original_code[:8000]}"
        )
        raw = await service.generate(prompt)
        parsed = extract_json_block(raw)
        if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
            parsed = parsed[0]
        if not isinstance(parsed, dict) or not isinstance(parsed.get("code"), str):
            return {
                "proven": False,
                "error": "Le modèle IA n'a pas renvoyé un correctif JSON exploitable.",
                "target_file": rel_path.as_posix(),
                "original_modified": False,
            }
        patched_code = parsed["code"]
        explanation = str(parsed.get("explanation") or explanation).strip()

    diff_lines = list(
        difflib.unified_diff(
            original_code.splitlines(keepends=True),
            patched_code.splitlines(keepends=True),
            fromfile=f"avant/{rel_path.as_posix()}",
            tofile=f"apres/{rel_path.as_posix()}",
        )
    )
    diff_text = "".join(diff_lines)
    if not diff_text.strip():
        return {
            "proven": False,
            "error": "Aucune modification proposée par rapport au fichier original.",
            "target_file": rel_path.as_posix(),
            "diff": "",
            "original_modified": False,
        }

    # Copy project to isolated temp directory and run pytest BEFORE and AFTER
    with tempfile.TemporaryDirectory(prefix="testora-patch-") as tmp_dir:
        staged = Path(tmp_dir) / "project"
        ignore = shutil.ignore_patterns(".git", ".venv", "venv", "__pycache__", "node_modules", ".next", ".env*")
        shutil.copytree(source_root, staged, ignore=ignore)

        test_target = _select_test_target(project, staged)
        if not test_target:
            return {
                "proven": False,
                "error": "Aucun test exécutable trouvé pour prouver le correctif.",
                "target_file": rel_path.as_posix(),
                "diff": diff_text,
                "explanation": explanation,
                "original_modified": False,
            }

        before_res = await asyncio.to_thread(run_pytest, str(test_target), str(staged), 90, str(staged))
        staged_file = staged / rel_path
        staged_file.write_text(patched_code, encoding="utf-8")
        after_res = await asyncio.to_thread(run_pytest, str(test_target), str(staged), 90, str(staged))

    after_sum = after_res.get("summary") or {}
    proven = bool(
        after_res.get("status") == "passed"
        and int(after_sum.get("passed", 0) or 0) > 0
        and int(after_sum.get("failed", 0) or 0) == 0
        and int(after_sum.get("errors", 0) or 0) == 0
    )

    if proven:
        _record_proven_memory(db, project, anomaly, explanation, diff_text)

    return {
        "target_file": rel_path.as_posix(),
        "explanation": explanation,
        "diff": diff_text,
        "before": {"status": before_res.get("status"), "summary": before_res.get("summary")},
        "after": {"status": after_res.get("status"), "summary": after_res.get("summary")},
        "proven": proven,
        "original_modified": False,
    }
