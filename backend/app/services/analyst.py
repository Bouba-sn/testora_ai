import re
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from .. import models
from .llm import AIOrchestrator


async def analyze_spec_text(db: Session, project: models.Project, text: str) -> Dict[str, Any]:
    orchestrator = AIOrchestrator()
    result = await orchestrator.analyze_spec(text)
    data = result.get("data", {})
    requirements = data.get("requirements", []) or []
    missing_info = data.get("missing_info", []) or []

    created: List[models.Requirement] = []
    # remove previous requirements for MVP simplicity? keep and append; but avoid duplicates by title
    existing_titles = {r.title.strip().lower() for r in project.requirements}
    next_n = len(project.requirements) + 1
    for item in requirements:
        title = (item.get("title") or "Exigence").strip()
        if not title or title.lower() in existing_titles:
            continue
        clean_title = title if len(title) <= 200 else (title[:200].rsplit(" ", 1)[0].rstrip(" ,;:-'") + "…")
        req = models.Requirement(
            project_id=project.id,
            req_id=f"REQ-{next_n:03d}",
            type=(item.get("type") or "functional").strip().lower(),
            title=clean_title,
            description=(item.get("description") or title).strip(),
            priority=(item.get("priority") or "medium").strip().lower(),
            status="identified",
            ambiguities=(item.get("ambiguities") or "").strip(),
        )
        db.add(req)
        created.append(req)
        existing_titles.add(title.lower())
        next_n += 1

    # store missing info as a special requirement note if present
    notes = []
    for m in missing_info:
        if isinstance(m, str) and m.strip():
            notes.append(m.strip())
    db.commit()
    for r in created:
        db.refresh(r)
    return {
        "project_id": project.id,
        "source": result.get("source", "fallback"),
        "created_requirements": [r.req_id for r in created],
        "missing_info": notes,
        "count": len(created),
    }
