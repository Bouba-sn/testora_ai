from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from pathlib import Path
from typing import List
import io
import os
import re
import zipfile

from ..db import get_db
from .. import models, schemas
from ..services.auth import claim_legacy_projects, get_current_user, local_auth_enabled, require_project_access

router = APIRouter(
    prefix="/projects",
    tags=["projects"],
    dependencies=[Depends(require_project_access)],
)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 80 * 1024 * 1024
MAX_ENTRIES = 800

SKIP_DIRS = ("__MACOSX/", ".git/", "node_modules/", ".venv/", "venv/", "__pycache__/", ".next/")
SECRET_NAMES = {".env", ".npmrc", ".pypirc", "id_rsa", "id_ed25519", "credentials.json", "service-account.json"}
SECRET_SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".secret")


def _safe_zip_name(name: str) -> Path | None:
    clean = name.replace("\\", "/")
    if not clean or clean.startswith("/") or clean.startswith("..") or re.match(r"^[A-Za-z]:", clean):
        return None
    parts = [p for p in clean.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        return None
    rel = Path(*parts)
    low = rel.as_posix().lower()
    if any(low.startswith(d) or ("/" + d) in low for d in SKIP_DIRS):
        return None
    if rel.name.lower() in SECRET_NAMES or rel.name.lower().endswith(SECRET_SUFFIXES):
        return None
    return rel


@router.post("/upload", response_model=schemas.ProjectOut)
async def upload_project(
    file: UploadFile = File(...),
    name: str = Form(""),
    description: str = Form(""),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Import a project from a .zip archive into the dedicated TESTORA workspace."""
    filename = Path(file.filename or "").name
    if not filename.lower().endswith(".zip"):
        raise HTTPException(400, "Veuillez importer une archive .zip")

    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Archive trop volumineuse (max 25 Mo)")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(400, "Archive .zip invalide")

    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise HTTPException(400, f"Trop de fichiers dans l'archive (max {MAX_ENTRIES})")

    safe_entries = []
    total_size = 0
    try:
        for info in infos:
            if info.flag_bits & 0x1:
                raise HTTPException(400, "Archives chiffrées non prises en charge")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:  # symlink
                continue
            rel = _safe_zip_name(info.filename)
            if rel is None:
                continue
            if info.file_size > 10 * 1024 * 1024:
                raise HTTPException(413, "Fichier trop volumineux dans l'archive (max 10 Mo)")
            total_size += info.file_size
            if total_size > MAX_UNCOMPRESSED_BYTES:
                raise HTTPException(413, "Archive décompressée trop volumineuse (max 80 Mo)")
            if not info.is_dir():
                safe_entries.append((info, rel))
    finally:
        zf.close()

    zf = zipfile.ZipFile(io.BytesIO(raw))

    first_parts = {rel.parts[0] for _, rel in safe_entries}
    strip_root = (
        next(iter(first_parts))
        if len(first_parts) == 1 and safe_entries and all(len(rel.parts) > 1 for _, rel in safe_entries)
        else None
    )

    project_name = (name or "").strip()[:80] or Path(filename).stem[:80] or "Projet importé"
    if not project_name:
        raise HTTPException(400, "Nom du projet requis")

    workspace = Path(os.getenv("TESTORA_WORKSPACE", "./workspace"))
    p = models.Project(
        owner_id=user.id,
        name=project_name,
        description=(description or "").strip(),
        source_path="",
    )
    db.add(p)
    db.commit()
    db.refresh(p)

    dest = workspace / f"project_{p.id}" / "source"
    try:
        dest.mkdir(parents=True, exist_ok=True)
        resolved_dest = dest.resolve()
        with zf:
            extracted_size = 0
            for info, rel in safe_entries:
                relative_path = Path(*rel.parts[1:]) if strip_root else rel
                target = (resolved_dest / relative_path).resolve()
                if not target.is_relative_to(resolved_dest):
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as out:
                    file_size = 0
                    while True:
                        chunk = src.read(64 * 1024)
                        if not chunk:
                            break
                        file_size += len(chunk)
                        extracted_size += len(chunk)
                        if file_size > 10 * 1024 * 1024 or extracted_size > MAX_UNCOMPRESSED_BYTES:
                            raise HTTPException(413, "Archive décompressée trop volumineuse")
                        out.write(chunk)
    except HTTPException:
        db.delete(p)
        db.commit()
        raise
    except (OSError, RuntimeError, EOFError, zipfile.BadZipFile):
        db.delete(p)
        db.commit()
        raise HTTPException(500, "Impossible d'extraire l'archive")

    p.source_path = str(dest.resolve())
    db.commit()
    db.refresh(p)
    return p


def _validate_source_path(raw_path: str) -> str:
    """Block arbitrary server paths unless in local dev mode or explicitly allowlisted."""
    cleaned = (raw_path or "").strip()
    if not cleaned:
        return ""
    allow_roots_raw = os.getenv("TESTORA_ALLOW_SOURCE_ROOTS", "").strip()
    if allow_roots_raw:
        roots = [Path(p).resolve() for p in allow_roots_raw.split(";") if p.strip()]
        target = Path(cleaned).resolve()
        if not any(target.is_relative_to(root) for root in roots):
            raise HTTPException(
                403,
                "Chemin source refusé : hors des répertoires autorisés (TESTORA_ALLOW_SOURCE_ROOTS).",
            )
        return str(target)
    if not local_auth_enabled():
        raise HTTPException(
            403,
            "En mode multi-utilisateurs, importez une archive .zip (ou configurez TESTORA_ALLOW_SOURCE_ROOTS).",
        )
    return cleaned


@router.post("", response_model=schemas.ProjectOut)
def create_project(
    payload: schemas.ProjectCreate,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    validated_path = _validate_source_path(payload.source_path)
    p = models.Project(
        owner_id=user.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        source_path=validated_path,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.patch("/{project_id}", response_model=schemas.ProjectOut)
def update_project(
    project_id: int,
    payload: schemas.ProjectUpdate,
    db: Session = Depends(get_db),
):
    p = db.get(models.Project, project_id)
    if not p:
        raise HTTPException(404, "Projet introuvable")
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(422, "Le nom du projet ne peut pas être vide.")
        p.name = name[:80]
    if payload.description is not None:
        p.description = payload.description.strip()
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/{project_id}")
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
):
    p = db.get(models.Project, project_id)
    if not p:
        raise HTTPException(404, "Projet introuvable")
    # Clean anomalies attached directly by project_id before deleting the project.
    db.query(models.Anomaly).filter(models.Anomaly.project_id == project_id).delete(synchronize_session=False)
    db.delete(p)
    db.commit()
    return {"deleted": True, "id": project_id}

@router.get("", response_model=List[schemas.ProjectOut])
def list_projects(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(models.Project).filter(
        models.Project.owner_id == user.id
    ).order_by(models.Project.created_at.desc()).all()

@router.get("/{project_id}", response_model=schemas.ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db)):
    p = db.get(models.Project, project_id)
    if not p:
        raise HTTPException(404, "Projet introuvable")
    return p

@router.get("/{project_id}/summary")
def project_summary(project_id: int, db: Session = Depends(get_db)):
    p = db.get(models.Project, project_id)
    if not p:
        raise HTTPException(404, "Projet introuvable")
    reqs = db.query(models.Requirement).filter(models.Requirement.project_id == project_id).all()
    tests = db.query(models.TestCase).filter(models.TestCase.project_id == project_id).all()
    runs = db.query(models.TestRun).filter(models.TestRun.project_id == project_id).all()
    anomalies = db.query(models.Anomaly).filter(models.Anomaly.project_id == project_id).all()
    memories = db.query(models.MemoryEntry).filter(models.MemoryEntry.project_id == project_id).all()
    from .tests import compute_requirement_coverage

    cov = compute_requirement_coverage(reqs, tests)
    return {
        "project": {"id": p.id, "name": p.name, "source_path": p.source_path},
        "counts": {
            "requirements": cov["total"],
            "requirements_covered": cov["linked"],
            "requirements_verified": cov["verified"],
            "requirements_failed": cov["failed"],
            "requirements_unverified": cov["unverified"],
            "verified_coverage_percent": cov["verified_coverage_percent"],
            "tests": len(tests),
            "runs": len(runs),
            "anomalies_open": len([a for a in anomalies if a.status == "open"]),
            "memory_entries": len(memories),
        },
        "last_run": {
            "id": runs[-1].id,
            "status": runs[-1].status,
            "summary": runs[-1].summary,
            "created_at": runs[-1].created_at.isoformat() if runs[-1] else None,
        } if runs else None,
    }
