from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime, timezone

from ..db import get_db
from .. import models, schemas
from ..services.auth import require_project_access

router = APIRouter(
    prefix="/projects/{project_id}",
    tags=["reports"],
    dependencies=[Depends(require_project_access)],
)


def _build_report_details(db: Session, project_id: int, as_of: datetime) -> dict:
    if as_of.tzinfo is not None:
        as_of = as_of.replace(tzinfo=None)

    requirements = (
        db.query(models.Requirement)
        .filter(models.Requirement.project_id == project_id)
        .order_by(models.Requirement.id)
        .all()
    )
    tests = (
        db.query(models.TestCase)
        .filter(models.TestCase.project_id == project_id)
        .order_by(models.TestCase.id)
        .all()
    )
    runs = (
        db.query(models.TestRun)
        .filter(models.TestRun.project_id == project_id, models.TestRun.created_at <= as_of)
        .order_by(models.TestRun.id)
        .all()
    )
    anomalies = (
        db.query(models.Anomaly)
        .filter(models.Anomaly.project_id == project_id, models.Anomaly.created_at <= as_of)
        .order_by(models.Anomaly.id)
        .all()
    )

    tests_by_requirement = {}
    for test in tests:
        if test.requirement_req_id:
            tests_by_requirement.setdefault(test.requirement_req_id, []).append(test.test_id)

    return {
        "requirement_details": [
            {
                "req_id": requirement.req_id,
                "title": requirement.title,
                "type": requirement.type,
                "description": requirement.description,
                "priority": requirement.priority,
                "status": requirement.status,
                "ambiguities": requirement.ambiguities,
                "tests": tests_by_requirement.get(requirement.req_id, []),
            }
            for requirement in requirements
        ],
        "test_cases": [
            {
                "test_id": test.test_id,
                "name": test.name,
                "type": test.type,
                "requirement_req_id": test.requirement_req_id,
                "feature": test.feature,
                "preconditions": test.preconditions,
                "test_data": test.test_data,
                "steps": test.steps or [],
                "expected_result": test.expected_result,
                "priority": test.priority,
                "status": test.status,
            }
            for test in tests
        ],
        "execution_history": [
            {
                "id": run.id,
                "status": run.status,
                "tool": run.tool,
                "command": run.command,
                "summary": run.summary or {},
                "created_at": run.created_at.isoformat() + "Z",
            }
            for run in runs
        ],
        "anomaly_details": [
            {
                "id": anomaly.id,
                "run_id": anomaly.run_id,
                "test_name": anomaly.test_name,
                "severity": anomaly.severity,
                "kind": anomaly.kind,
                "message": anomaly.message,
                "file_path": anomaly.file_path,
                "line": anomaly.line,
                "probable_cause": anomaly.probable_cause,
                "suggestion": anomaly.suggestion,
                "confidence": anomaly.confidence,
                "status": anomaly.status,
                "detected_technology": anomaly.detected_technology,
                "created_at": anomaly.created_at.isoformat() + "Z",
            }
            for anomaly in anomalies
        ],
    }


def _build_report(db: Session, project: models.Project) -> dict:
    reqs = db.query(models.Requirement).filter(models.Requirement.project_id == project.id).all()
    tests = db.query(models.TestCase).filter(models.TestCase.project_id == project.id).all()
    runs = db.query(models.TestRun).filter(models.TestRun.project_id == project.id).all()
    anomalies = db.query(models.Anomaly).filter(models.Anomaly.project_id == project.id).all()
    from .tests import compute_requirement_coverage

    cov = compute_requirement_coverage(reqs, tests)
    covered_req_ids = sorted({t.requirement_req_id for t in tests if t.requirement_req_id})
    req_total = cov["total"]
    req_covered = cov["linked"]
    coverage_pct = cov["verified_coverage_percent"]

    by_severity = {}
    for a in anomalies:
        by_severity[a.severity] = by_severity.get(a.severity, 0) + 1

    last_run = runs[-1] if runs else None
    generated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    return {
        "project": {"id": project.id, "name": project.name, "source_path": project.source_path},
        "generated_at": generated_at.isoformat() + "Z",
        "requirements": {
            "total": req_total,
            "covered_by_tests": req_covered,
            "verified": cov["verified"],
            "failed": cov["failed"],
            "unverified": cov["unverified"],
            "verified_ids": cov["verified_ids"],
            "failed_ids": cov["failed_ids"],
            "unverified_ids": cov["unverified_ids"],
            "coverage_percent": coverage_pct,
            "covered_req_ids": covered_req_ids,
            "note": "Couverture calculée sur les exigences réellement vérifiées par un test réussi (3 états : vérifiée, en échec, non vérifiée).",
        },
        "tests": {
            "total": len(tests),
            "passed": len([t for t in tests if t.status == "passed"]),
            "failed": len([t for t in tests if t.status == "failed"]),
            "not_run": len([t for t in tests if t.status == "not_run"]),
        },
        "executions": {
            "total_runs": len(runs),
            "last_run": {
                "id": last_run.id,
                "status": last_run.status,
                "summary": last_run.summary,
                "created_at": last_run.created_at.isoformat() + "Z",
            } if last_run else None,
        },
        "anomalies": {
            "total": len(anomalies),
            "open": len([a for a in anomalies if a.status == "open"]),
            "by_severity": by_severity,
        },
        "risks_remaining": [
            a.message for a in anomalies if a.status == "open" and a.severity in ("critical", "high")
        ][:20],
        "traceability": [
            {
                "req_id": r.req_id,
                "title": r.title,
                "tests": [t.test_id for t in tests if t.requirement_req_id == r.req_id],
            }
            for r in reqs
        ],
        **_build_report_details(db, project.id, generated_at),
    }


@router.post("/reports", response_model=schemas.ReportOut)
def create_report(project_id: int, db: Session = Depends(get_db)):
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    content = _build_report(db, project)
    count = db.query(models.Report).filter(models.Report.project_id == project_id).count()
    report = models.Report(project_id=project_id, title=f"Revue #{count + 1} — {project.name}", content=content)
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@router.get("/reports", response_model=List[schemas.ReportOut])
def list_reports(project_id: int, db: Session = Depends(get_db)):
    if not db.get(models.Project, project_id):
        raise HTTPException(404, "Projet introuvable")
    return db.query(models.Report).filter(models.Report.project_id == project_id).order_by(models.Report.id.desc()).all()


@router.get("/reports/latest")
def latest_report(project_id: int, db: Session = Depends(get_db)):
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(404, "Projet introuvable")
    report = db.query(models.Report).filter(models.Report.project_id == project_id).order_by(models.Report.id.desc()).first()
    if not report:
        return _build_report(db, project)
    return report.content


@router.get("/reports/{report_id}", response_model=schemas.ReportOut)
def get_report(project_id: int, report_id: int, db: Session = Depends(get_db)):
    report = db.query(models.Report).filter(
        models.Report.id == report_id, models.Report.project_id == project_id
    ).first()
    if not report:
        raise HTTPException(404, "Revue introuvable")
    content = dict(report.content or {})
    missing_details = {
        key: value
        for key, value in _build_report_details(db, project_id, report.created_at).items()
        if key not in content
    }
    content.update(missing_details)
    return {
        "id": report.id,
        "project_id": report.project_id,
        "title": report.title,
        "content": content,
        "created_at": report.created_at,
    }
