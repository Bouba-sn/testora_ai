"""Autonomous QA orchestration with sandboxed execution and untrusted inputs."""
import re
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..routers import analyst as analyst_router
from ..routers import code as code_router
from ..routers import diagnostics as diagnostics_router
from ..routers import reports as reports_router
from ..routers import tests as tests_router
from .diagnostic import find_similar_memories


FULL_CYCLE_WORDS = ("autonom", "cycle complet", "tout le cycle", "bout en bout", "pipeline complet", "tout en autonomie")


def _wants(message: str, *words: str) -> bool:
    return any(w in message for w in words)


def _forbids_action(message: str, action: str) -> bool:
    if action == "database_write":
        patterns = (
            r"\bne\s+(?:touche|modifie|change)\s+pas\s+(?:à\s+)?(?:la\s+)?base\b",
            r"\bn['’]\s*(?:écris|ecris|modifie|change)\s+pas\s+(?:dans\s+)?(?:la\s+)?base\b",
            r"\bsans\s+(?:écrire|ecrire|modifier|changer)\s+(?:dans\s+)?(?:la\s+)?base\b",
            r"\banalyse\s+sans\s+(?:sauvegarde|enregistrement)\b",
        )
    elif action == "run":
        patterns = (
            r"\bne\s+(?:lance(?:r)?|démarre(?:r)?|execute(?:r)?|exécute(?:r)?|run)\s+(?:surtout\s+)?pas\b",
            r"\bn['’]\s*(?:execute|exécute|lance|démarre)\s+(?:surtout\s+)?pas\b",
            r"\bne\s+pas\s+(?:lancer|démarrer|executer|exécuter|run)\b",
            r"\bsans\s+(?:les\s+|aucune\s+)?(?:lancer|démarrer|executer|exécuter|faire tourner|run)\b",
            r"\bpas\s+d['’]exécution\b",
        )
    elif action == "generate":
        patterns = (
            r"\bne\s+(?:génère|generer|générer|crée|créer|écris|ecris)\s+(?:surtout\s+)?pas\b",
            r"\bsans\s+(?:les\s+)?(?:générer|generer|créer|ecrire|écrire)\b",
        )
    else:
        return False
    return any(re.search(pattern, message) for pattern in patterns)


async def execute_intents(
    db: Session,
    project: models.Project,
    message: str,
    context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Run every action requested by the user in one autonomous pass."""
    ctx = context or {}
    m = (message or "").lower()
    full = _wants(m, *FULL_CYCLE_WORDS)
    database_read_only = _forbids_action(m, "database_write")
    actions: List[Dict[str, Any]] = []

    def record(tool: str, fn):
        try:
            actions.append({"tool": tool, "status": "executed", "result": fn()})
        except HTTPException as e:
            actions.append({"tool": tool, "status": "skipped", "reason": e.detail})
        except Exception as e:  # keep the autonomous loop resilient
            actions.append({"tool": tool, "status": "error", "reason": str(e)[:300]})

    async def record_async(tool: str, coro):
        try:
            result = await coro
            actions.append({"tool": tool, "status": "executed", "result": result})
        except HTTPException as e:
            actions.append({"tool": tool, "status": "skipped", "reason": e.detail})
        except Exception as e:
            actions.append({"tool": tool, "status": "error", "reason": str(e)[:300]})

    # 1. Specification / requirements
    spec_text = (ctx.get("spec_text") or "").strip()
    if spec_text and not database_read_only:
        await record_async("analyze-spec", analyst_router.analyze_spec(
            project_id=project.id, payload=schemas.AnalyzeSpecRequest(text=spec_text), db=db
        ))

    # 2. Code / project analysis
    if full or _wants(m, "analys", "risqu", "structure", "qualité du code", "code intelligence"):
        if project.source_path:
            record("analyze-code", lambda: code_router.analyze_code(project_id=project.id, path=None, db=db))
        else:
            actions.append({"tool": "analyze-code", "status": "skipped", "reason": "source_path non configuré"})

    # 3. Generate tests
    tutorial_question = bool(re.search(
        r"\bcomment\b.{0,80}\b(?:créer|creer|écrire|ecrire|faire)\b.{0,50}\btests?\b",
        m,
    ))
    wants_generation = _wants(m, "gén", "gener", "cré", "creer", "produi", "écri", "ecri")
    if (
        not database_read_only
        and not tutorial_question
        and not _forbids_action(m, "generate")
        and (full or (wants_generation and "test" in m))
    ):
        target = None
        if ctx.get("target"):
            target = str(ctx["target"])
        record("generate-tests", lambda: tests_router.generate_tests(
            project_id=project.id, payload=schemas.GenerateTestsRequest(target=target), db=db
        ))

    # 4. Run tests (diagnoses failures and updates memory automatically)
    if (
        not database_read_only
        and not _forbids_action(m, "run")
        and (full or _wants(m, "exécut", "execut", "lance", "run ", "relance"))
    ):
        await record_async("run-tests", tests_router.run_tests(
            project_id=project.id, payload=schemas.RunTestsRequest(), db=db
        ))

    # 5. Freeform diagnosis of any error/log pasted in the message
    snippet = (ctx.get("error_message") or "").strip()
    if not snippet and _wants(m, "diagnostique cette erreur", "diagnostique l'erreur", "stack trace", "exception:"):
        snippet = message.strip()
    if snippet and not database_read_only:
        await record_async("diagnose", diagnostics_router.diagnose_error(
            project_id=project.id,
            payload=schemas.FreeDiagnoseRequest(
                message=snippet,
                technology=str(ctx.get("technology") or ""),
                source=str(ctx.get("source") or "Diagnostic libre"),
            ),
            db=db,
        ))

    # 6. Memory lookup
    if full or _wants(m, "mémoire", "memoire", "déjà rencontré", "deja rencontre", "historique"):
        record("memory", lambda: [
            {
                "description": e.description,
                "cause": e.cause,
                "solution": e.validated_solution if e.is_validated else e.proposed_solution,
                "solution_status": "validated" if e.is_validated else "proposed",
                "occurrences": e.occurrences,
                "language": e.language,
            }
            for e in find_similar_memories(db, project.id, message, limit=5)
        ])

    # 7. Quality report
    if not database_read_only and (full or _wants(m, "rapport", "bilan", "synthèse", "synthese")):
        record("report", lambda: reports_router.create_report(project_id=project.id, db=db))

    return actions


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def format_actions_summary(actions: List[Dict[str, Any]]) -> str:
    """Compact human-readable summary of actions executed autonomously."""
    lines: List[str] = []
    for a in actions:
        tool = a["tool"]
        status = a["status"]
        res = a.get("result")
        if status != "executed":
            lines.append(f"- {tool}: {status} ({a.get('reason', '')})")
            continue
        if tool == "analyze-code":
            s = _get(res, "summary") or {}
            if not isinstance(s, dict):
                s = {}
            lines.append(f"- {tool}: {s.get('python_files_count', '?')} fichiers analysés, {len(_get(res, 'risks') or [])} risque(s), {len(_get(res, 'syntax_errors') or [])} erreur(s) de syntaxe")
        elif tool == "generate-tests":
            lines.append(f"- {tool}: {_get(res, 'generated_count', 0)} scénario(s) → {_get(res, 'script_path', '')}")
        elif tool == "run-tests":
            run = _get(res, "run") or {}
            lines.append(f"- {tool}: {_get(run, 'status', '?')} {_get(run, 'summary', {})}, {len(_get(res, 'anomalies') or [])} anomalie(s) diagnostiquée(s)")
        elif tool == "analyze-spec":
            lines.append(f"- {tool}: {len(_get(res, 'requirements') or [])} exigence(s)")
        elif tool == "diagnose":
            lines.append(f"- {tool}: {_get(res, 'severity', '?')} — {_get(res, 'probable_cause', '')}")
        elif tool == "report":
            c = _get(_get(res, "content"), "requirements") or {}
            lines.append(f"- {tool}: généré (couverture exigences {c.get('coverage_percent', 0)}%)")
        elif tool == "memory" and isinstance(res, list):
            lines.append(f"- {tool}: {len(res)} entrée(s) similaire(s)")
        else:
            lines.append(f"- {tool}: terminé")
    return "Actions exécutées automatiquement :\n" + "\n".join(lines) if lines else ""
