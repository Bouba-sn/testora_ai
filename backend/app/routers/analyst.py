from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from ..db import get_db
from .. import models, schemas
from ..services.analyst import analyze_spec_text
from ..services.auth import require_project_access

router = APIRouter(
    prefix="/projects/{project_id}",
    tags=["analyst"],
    dependencies=[Depends(require_project_access)],
)
MAX_SPEC_UPLOAD_BYTES = 10 * 1024 * 1024

@router.get("/requirements", response_model=list[schemas.RequirementOut])
def list_requirements(project_id: int, db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    return db.query(models.Requirement).filter(models.Requirement.project_id == project_id).order_by(models.Requirement.id).all()

@router.post("/analyze-spec")
async def analyze_spec(project_id: int, payload: schemas.AnalyzeSpecRequest, db: Session = Depends(get_db)):
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    if not payload.text.strip():
        raise HTTPException(400, "Texte du cahier des charges vide")
    return await analyze_spec_text(db, project, payload.text)

@router.post("/analyze-spec/upload")
async def analyze_spec_upload(project_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    content = await file.read(MAX_SPEC_UPLOAD_BYTES + 1)
    if len(content) > MAX_SPEC_UPLOAD_BYTES:
        raise HTTPException(413, "Document trop volumineux (max 10 Mo)")
    name = (file.filename or "").lower()
    text = ""
    if name.endswith(('.txt', '.md', '.markdown')):
        text = content.decode('utf-8', errors='ignore')
    elif name.endswith('.pdf'):
        try:
            from pypdf import PdfReader  # optional
            import io
            reader = PdfReader(io.BytesIO(content))
            text = "\n".join((p.extract_text() or '') for p in reader.pages)
        except Exception:
            text = content.decode('utf-8', errors='ignore')
    elif name.endswith('.docx'):
        try:
            import docx, io
            doc = docx.Document(io.BytesIO(content))
            text = "\n".join(p.text for p in doc.paragraphs)
        except Exception:
            raise HTTPException(400, "Document DOCX invalide ou impossible à lire.")
    else:
        # best effort
        try:
            text = content.decode('utf-8')
        except Exception:
            raise HTTPException(400, "Format non supporté. Utilisez TXT, MD, PDF ou DOCX.")
    if not text.strip():
        raise HTTPException(400, "Aucun texte extrait du document")
    result = await analyze_spec_text(db, project, text)
    result['filename'] = file.filename
    return result
