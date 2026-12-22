from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime, timezone

from ..db import get_db
from .. import models, schemas

router = APIRouter(prefix="/projects/{project_id}", tags=["reports"])


def _build_report(db: Session, project: models.Project) -> dict:
    reqs = db.query(models.Requirement).filter(models.Requirement.project_id == project.id).all()
    tests = db.query(models.TestCase).filter(models.TestCase.project_id == project.id).all()
    runs = db.query(models.TestRun).filter(models.TestRun.project_id == project.id).all()
    anomalies = db.query(models.Anomaly).filter(models.Anomaly.project_id == project.id).all()
    covered_req_ids = sorted({t.requirement_req_id for t in tests if t.requirement_req_id})
    req_total = len(reqs)
    req_covered = len([r for r in reqs if r.req_id in covered_req_ids])
    coverage_pct = round((req_covered / req_total * 100), 1) if req_total else 0.0

    by_severity = {}
    for a in anomalies:
        by_severity[a.severity] = by_severity.get(a.severity, 0) + 1

    last_run = runs[-1] if runs else None
    return {
        "project": {"id": project.id, "name": project.name, "source_path": project.source_path},
        "generated_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z",
        "requirements": {
            "total": req_total,
            "covered_by_tests": req_covered,
            "coverage_percent": coverage_pct,
            "covered_req_ids": covered_req_ids,
            "note": "Couverture calculée sur les exigences liées à des tests (pas une couverture de code).",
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
    return report
