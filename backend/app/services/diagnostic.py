from typing import Dict, Any, List
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from .. import models
from .llm import AIOrchestrator
from .common import make_fingerprint, normalize_error_message
from .llm import detect_technology


async def diagnose_failures(db: Session, project: models.Project, run: models.TestRun, failures: List[Dict[str, Any]]) -> List[models.Anomaly]:
    orchestrator = AIOrchestrator()
    anomalies: List[models.Anomaly] = []
    for f in failures:
        msg = f.get("raw_message") or f.get("message") or "Échec de test"
        similar = find_similar_memories(db, project.id, msg, limit=2)
        mem_hint = ""
        if similar:
            top = similar[0]
            known = top.validated_solution if top.is_validated else top.proposed_solution
            label = "solution validée" if top.is_validated else "piste précédente"
            mem_hint = f" mémoire({label}): {known[:300]}"
        diag = await orchestrator.diagnose(
            msg,
            context=f"test={f.get('test_name')} file={f.get('file_path')}{mem_hint}",
        )
        anomaly = models.Anomaly(
            project_id=project.id,
            run_id=run.id,
            test_name=f.get("test_name", "unknown"),
            severity=diag.get("severity", "medium"),
            kind="confirmed" if f.get("outcome") == "error" and diag.get("confidence") == "confirmed" else "probable",
            message=normalize_error_message(msg)[:1000],
            file_path=str(f.get("file_path") or ""),
            line=f.get("line"),
            probable_cause=diag.get("probable_cause", ""),
            suggestion=diag.get("suggestion", ""),
            confidence=diag.get("confidence", "probable"),
            status="open",
            detected_technology=str(diag.get("technology") or detect_technology(msg)).strip().lower(),
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        db.add(anomaly)
        anomalies.append(anomaly)
        # memory upsert
        _upsert_memory(db, project, anomaly, raw_message=msg, language=anomaly.detected_technology)

    db.commit()
    for a in anomalies:
        db.refresh(a)
    return anomalies


async def diagnose_freeform(
    db: Session,
    project: models.Project,
    message: str,
    technology: str = "",
    source: str = "",
    file_path: str = "",
) -> models.Anomaly:
    """Diagnose any error/log from any technology (not limited to Pytest)."""
    orchestrator = AIOrchestrator()
    similar = find_similar_memories(db, project.id, message, limit=2)
    mem_hint = ""
    if similar:
        top = similar[0]
        known = top.validated_solution if top.is_validated else top.proposed_solution
        label = "solution validée" if top.is_validated else "piste précédente"
        mem_hint = f" mémoire({label}): {known[:300]}"
    diag = await orchestrator.diagnose(message, context=f"technology={technology} source={source} file={file_path}{mem_hint}")
    lang = str((technology or "").strip() or diag.get("technology") or detect_technology(message)).strip().lower()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    anomaly = models.Anomaly(
        project_id=project.id,
        run_id=None,
        test_name=(source or "Diagnostic libre")[:200],
        severity=diag.get("severity", "medium"),
        kind="freeform",
        message=normalize_error_message(message)[:1000],
        file_path=file_path[:500],
        line=None,
        probable_cause=diag.get("probable_cause", ""),
        suggestion=diag.get("suggestion", ""),
        confidence=diag.get("confidence", "probable"),
        status="open",
        detected_technology=lang,
        created_at=now,
    )
    db.add(anomaly)
    db.flush()
    _upsert_memory(db, project, anomaly, raw_message=message, language=lang)
    db.commit()
    db.refresh(anomaly)
    return anomaly


def _upsert_memory(db: Session, project: models.Project, anomaly: models.Anomaly, raw_message: str, language: str = "multi-technologie") -> models.MemoryEntry:
    fp = make_fingerprint(anomaly.test_name, anomaly.message, anomaly.file_path)
    existing = (
        db.query(models.MemoryEntry)
        .filter(models.MemoryEntry.project_id == project.id, models.MemoryEntry.fingerprint == fp)
        .first()
    )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if existing:
        existing.occurrences += 1
        existing.last_seen = now
        existing.description = anomaly.message
        existing.proposed_solution = anomaly.suggestion or existing.proposed_solution
        existing.cause = anomaly.probable_cause or existing.cause
        if existing.language in ("", "python", "multi-technologie") and language and language != "multi-technologie":
            existing.language = language
        hist = list(existing.history or [])
        hist.append({"at": now.isoformat() + "Z", "event": "seen_again", "run_id": anomaly.run_id, "test": anomaly.test_name})
        existing.history = hist[-50:]
        db.add(existing)
        return existing

    entry = models.MemoryEntry(
        project_id=project.id,
        fingerprint=fp,
        error_type=anomaly.kind or "failure",
        description=anomaly.message,
        language=language or "multi-technologie",
        file_path=anomaly.file_path or "",
        context=f"test={anomaly.test_name}",
        cause=anomaly.probable_cause or "",
        proposed_solution=anomaly.suggestion or "",
        validated_solution="",
        is_validated=False,
        occurrences=1,
        first_seen=now,
        last_seen=now,
        history=[
            {"at": now.isoformat() + "Z", "event": "first_seen", "run_id": anomaly.run_id, "test": anomaly.test_name},
        ],
    )
    # store inferred error type in description prefix context
    db.add(entry)
    return entry


def find_similar_memories(db: Session, project_id: int, message: str, limit: int = 5) -> List[models.MemoryEntry]:
    norm = normalize_error_message(message)
    fp = make_fingerprint("", norm, "")
    # simple strategy: same fingerprint prefix OR token overlap
    entries = db.query(models.MemoryEntry).filter(models.MemoryEntry.project_id == project_id).all()
    scored = []
    tokens = set(norm.lower().split())
    for e in entries:
        e_tokens = set((e.description or "").lower().split())
        overlap = len(tokens & e_tokens)
        score = overlap
        if e.fingerprint == fp:
            score += 100
        if score > 0:
            scored.append((score, e))
    scored.sort(key=lambda x: (x[0], x[1].occurrences), reverse=True)
    return [e for _, e in scored[:limit]]
