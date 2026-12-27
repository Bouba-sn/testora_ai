"""Autonomous QA orchestration with sandboxed execution and untrusted inputs."""
import inspect
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..routers import analyst as analyst_router
from ..routers import code as code_router
from ..routers import diagnostics as diagnostics_router
from ..routers import reports as reports_router
from ..routers import tests as tests_router
from .common import LLMService, extract_json_block
from .code_intel import extract_function_signatures, read_function_source
from .diagnostic import find_similar_memories
from .patcher import propose_and_verify_patch


AGENT_TOOLS: List[Dict[str, Any]] = [
    {"name": "lire_exigences", "description": "Lire les exigences du cahier des charges du projet actif.", "params": {}},
    {"name": "lire_signatures", "description": "Lire uniquement les signatures des fonctions Python (sans leur corps).", "params": {}},
    {"name": "analyser_code", "description": "Analyser la structure Python (syntaxe, risques, fonctions).", "params": {}},
    {"name": "generer_tests", "description": "Générer des scénarios et tests pytest exécutables à partir des exigences et signatures.", "params": {"target": "optionnel"}},
    {"name": "executer_tests", "description": "Exécuter les tests pytest du projet actif et récupérer les résultats réels.", "params": {}},
    {"name": "lire_fonction", "description": "Lire le corps d'une fonction précise UNIQUEMENT après un échec de test pour expliquer la cause.", "params": {"file": "chemin relatif", "function": "nom"}},
    {"name": "chercher_memoire", "description": "Chercher en mémoire des erreurs similaires à partir du message d'erreur réel.", "params": {"error_message": "erreur observée"}},
    {"name": "proposer_correctif", "description": "Proposer un correctif sur une copie isolée du projet et vérifier avant/après avec les tests.", "params": {"anomaly_id": "optionnel"}},
    {"name": "generer_rapport", "description": "Créer une revue / rapport qualité du projet actif.", "params": {}},
]


async def run_agent_loop(
    db: Session,
    project: models.Project,
    message: str,
    context: Optional[Dict[str, Any]] = None,
    llm: Optional[LLMService] = None,
    max_steps: int = 8,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Optional[str]]:
    """Real LLM tool-calling agent loop (max 8 steps) with strict guardrails.

    Returns (actions, agent_trace, final_answer_or_none).
    Falls back to None answer / deterministic execute_intents if LLM is unavailable.
    """
    service = llm or LLMService()
    if not service.enabled:
        return [], [], None

    m = (message or "").lower()
    forbid_run = _forbids_action(m, "run")
    forbid_gen = _forbids_action(m, "generate")
    forbid_db = _forbids_action(m, "database_write")

    actions: List[Dict[str, Any]] = []
    trace: List[Dict[str, Any]] = []
    observations: List[str] = []
    has_failure = False
    last_error_message = ""
    has_executed_test = False
    last_anomaly_id: Optional[int] = None

    tools_desc = json.dumps(AGENT_TOOLS, ensure_ascii=False)

    for step in range(1, max_steps + 1):
        obs_text = "\n".join(observations[-6:]) or "Aucune action exécutée pour l'instant."
        prompt = (
            "Tu es TESTORA, un agent autonome d'assurance qualité logicielle.\n"
            f"PROJET ACTIF : « {project.name} » (ID {project.id}).\n"
            "Choisis UNE action à la fois parmi les outils ci-dessous, ou termine quand tu as assez de faits.\n"
            "RÈGLES STRICTES :\n"
            "- Respecte toute négation de l'utilisateur (ex: 'ne lance pas' => n'appelle pas executer_tests).\n"
            "- Pour une question théorique simple ('comment créer un test ?'), réponds directement avec done=true.\n"
            "- N'appelle `lire_fonction` QU'APRÈS un échec de test.\n"
            "- N'affirme JAMAIS qu'un test réussit si `executer_tests` n'a pas été exécuté avec succès.\n"
            "- Réponds UNIQUEMENT en JSON valide :\n"
            '  • Pour appeler un outil : {"thought": "...", "tool": "<nom>", "args": {...}}\n'
            '  • Pour conclure : {"done": true, "answer": "..."}\n\n'
            f"OUTILS DISPONIBLES :\n{tools_desc}\n\n"
            f"DEMANDE UTILISATEUR :\n{message}\n\n"
            f"OBSERVATIONS PRÉCÉDENTES (étape {step}/{max_steps}) :\n{obs_text}"
        )
        raw = await service.generate(prompt)
        decision = extract_json_block(raw)
        if isinstance(decision, list) and decision and isinstance(decision[0], dict):
            decision = decision[0]
        if not isinstance(decision, dict):
            # Could not parse a tool decision -> fall back gracefully
            return actions, trace, None

        if decision.get("done") is True:
            answer = str(decision.get("answer") or "").strip()
            trace.append({"step": step, "thought": str(decision.get("thought") or ""), "tool": "done", "observation": "Conclusion formulée."})
            if answer and not has_executed_test and any(w in answer.lower() for w in ("tous les tests passent", "les tests sont passés", "validé avec succès")):
                answer += "\n\n(Note : aucun test n'a été réellement exécuté dans cette session ; ce résultat n'est pas vérifié.)"
            return actions, trace, answer or None

        tool = str(decision.get("tool") or "").strip()
        args = decision.get("args") if isinstance(decision.get("args"), dict) else {}
        thought = str(decision.get("thought") or "").strip()
        obs = ""

        if tool == "lire_exigences":
            reqs = db.query(models.Requirement).filter(models.Requirement.project_id == project.id).all()
            data = [{"req_id": r.req_id, "title": r.title, "description": r.description[:200]} for r in reqs[:20]]
            obs = f"{len(reqs)} exigence(s) trouvée(s): {json.dumps(data, ensure_ascii=False)[:1200]}"
            actions.append({"tool": tool, "status": "executed", "result": data})

        elif tool == "lire_signatures":
            sigs = extract_function_signatures(project.source_path) if project.source_path else []
            obs = f"{len(sigs)} signature(s): {json.dumps([{'module': s['module'], 'file': s['file'], 'signature': s['signature']} for s in sigs[:15]], ensure_ascii=False)[:1200]}"
            actions.append({"tool": tool, "status": "executed", "result": sigs[:15]})

        elif tool == "analyser_code":
            if not project.source_path:
                obs = "Ignoré : source_path non configuré."
                actions.append({"tool": tool, "status": "skipped", "reason": obs})
            else:
                res = code_router.analyze_code(project_id=project.id, path=None, db=db)
                obs = f"Code analysé : {res.get('summary', {})}"
                actions.append({"tool": tool, "status": "executed", "result": res})

        elif tool == "generer_tests":
            if forbid_gen or forbid_db:
                obs = "Refusé : l'utilisateur a interdit la génération ou l'écriture."
                actions.append({"tool": tool, "status": "skipped", "reason": obs})
            else:
                try:
                    res = await tests_router.generate_tests(
                        project_id=project.id,
                        payload=schemas.GenerateTestsRequest(target=args.get("target")),
                        db=db,
                    )
                    obs = f"Tests générés : {res.get('generated_count', 0)} scénario(s), {res.get('executable_requirements_count', 0)} exigence(s) exécutable(s)."
                    actions.append({"tool": tool, "status": "executed", "result": res})
                except HTTPException as exc:
                    obs = f"Ignoré : {exc.detail}"
                    actions.append({"tool": tool, "status": "skipped", "reason": exc.detail})

        elif tool == "executer_tests":
            if forbid_run or forbid_db:
                obs = "Refusé : l'utilisateur a interdit l'exécution des tests."
                actions.append({"tool": tool, "status": "skipped", "reason": obs})
            else:
                try:
                    res = await tests_router.run_tests(
                        project_id=project.id,
                        payload=schemas.RunTestsRequest(),
                        db=db,
                    )
                    run = res.get("run")
                    run_status = _get(run, "status", "?")
                    run_summary = _get(run, "summary", {})
                    anoms = res.get("anomalies") or []
                    has_executed_test = True
                    if run_status in ("failed", "error") or anoms:
                        has_failure = True
                        if anoms:
                            last_error_message = _get(anoms[0], "message", "")
                            last_anomaly_id = _get(anoms[0], "id")
                    obs = f"Tests exécutés : statut={run_status}, résumé={run_summary}, anomalies={len(anoms)}."
                    actions.append({"tool": tool, "status": "executed", "result": res})
                except HTTPException as exc:
                    obs = f"Ignoré : {exc.detail}"
                    actions.append({"tool": tool, "status": "skipped", "reason": exc.detail})

        elif tool == "lire_fonction":
            if not has_failure:
                obs = "Refusé : lire_fonction n'est autorisé qu'après un échec de test."
                actions.append({"tool": tool, "status": "skipped", "reason": obs})
            else:
                res = read_function_source(project.source_path, str(args.get("file") or ""), str(args.get("function") or ""))
                obs = f"Code lu : {json.dumps(res, ensure_ascii=False)[:1200]}"
                actions.append({"tool": tool, "status": "executed", "result": res})

        elif tool == "chercher_memoire":
            query = str(args.get("error_message") or last_error_message or "").strip()
            if not query:
                obs = "Aucune erreur observée à rechercher en mémoire."
                actions.append({"tool": tool, "status": "skipped", "reason": obs})
            else:
                mems = find_similar_memories(db, project.id, query, limit=5)
                payload_mem = [
                    {
                        "description": e.description,
                        "cause": e.cause,
                        "solution": e.validated_solution if e.is_validated else e.proposed_solution,
                        "solution_status": "validated" if e.is_validated else "proposed",
                    }
                    for e in mems
                ]
                obs = f"Mémoire ({len(payload_mem)} entrée(s)) : {json.dumps(payload_mem, ensure_ascii=False)[:900]}"
                actions.append({"tool": tool, "status": "executed", "result": payload_mem})

        elif tool == "proposer_correctif":
            if forbid_db:
                obs = "Refusé : mode lecture seule demandé."
                actions.append({"tool": tool, "status": "skipped", "reason": obs})
            else:
                anom_id = args.get("anomaly_id") or last_anomaly_id
                anomaly = db.get(models.Anomaly, int(anom_id)) if anom_id else (
                    db.query(models.Anomaly)
                    .filter(models.Anomaly.project_id == project.id, models.Anomaly.status == "open")
                    .order_by(models.Anomaly.id.desc())
                    .first()
                )
                if not anomaly or anomaly.project_id != project.id:
                    obs = "Aucune anomalie ouverte trouvée pour proposer un correctif."
                    actions.append({"tool": tool, "status": "skipped", "reason": obs})
                else:
                    res = await propose_and_verify_patch(db, project, anomaly, llm=service)
                    obs = f"Correctif testé sur copie isolée : proven={res.get('proven')}, fichier={res.get('target_file')}, erreur={res.get('error', '')}"
                    actions.append({"tool": tool, "status": "executed", "result": res})

        elif tool == "generer_rapport":
            if forbid_db:
                obs = "Refusé : mode lecture seule demandé."
                actions.append({"tool": tool, "status": "skipped", "reason": obs})
            else:
                rep = reports_router.create_report(project_id=project.id, db=db)
                cov = (rep.content or {}).get("requirements", {})
                obs = f"Rapport créé : {rep.title} (couverture vérifiée {cov.get('coverage_percent', 0)}%)."
                actions.append({"tool": tool, "status": "executed", "result": rep})

        else:
            obs = f"Outil inconnu : {tool}."

        trace.append({"step": step, "thought": thought, "tool": tool, "args": args, "observation": obs})
        observations.append(f"Étape {step} ({tool}) => {obs}")

    return actions, trace, None


FULL_CYCLE_WORDS = (
    "autonom", "cycle complet", "tout le cycle", "bout en bout", "pipeline complet",
    "tout en autonomie", "cycle de test", "cycle de tests", "cycle test",
    "lance le cycle", "fais le cycle", "execute le cycle", "exécute le cycle",
)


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
        try:
            gen_res = tests_router.generate_tests(
                project_id=project.id, payload=schemas.GenerateTestsRequest(target=target), db=db
            )
            if inspect.isawaitable(gen_res):
                gen_res = await gen_res
            actions.append({"tool": "generate-tests", "status": "executed", "result": gen_res})
        except HTTPException as e:
            actions.append({"tool": "generate-tests", "status": "skipped", "reason": e.detail})
        except Exception as e:
            actions.append({"tool": "generate-tests", "status": "error", "reason": str(e)[:300]})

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
        if tool in ("analyze-code", "analyser_code"):
            s = _get(res, "summary") or {}
            if not isinstance(s, dict):
                s = {}
            lines.append(f"- {tool}: {s.get('python_files_count', '?')} fichiers analysés, {len(_get(res, 'risks') or [])} risque(s), {len(_get(res, 'syntax_errors') or [])} erreur(s) de syntaxe")
        elif tool in ("generate-tests", "generer_tests"):
            lines.append(f"- {tool}: {_get(res, 'generated_count', 0)} scénario(s) → {_get(res, 'script_path', '')}")
        elif tool in ("run-tests", "executer_tests"):
            run = _get(res, "run") or {}
            lines.append(f"- {tool}: {_get(run, 'status', '?')} {_get(run, 'summary', {})}, {len(_get(res, 'anomalies') or [])} anomalie(s) diagnostiquée(s)")
        elif tool == "analyze-spec":
            lines.append(f"- {tool}: {len(_get(res, 'requirements') or [])} exigence(s)")
        elif tool == "diagnose":
            lines.append(f"- {tool}: {_get(res, 'severity', '?')} — {_get(res, 'probable_cause', '')}")
        elif tool == "proposer_correctif":
            lines.append(f"- {tool}: {'prouvé' if _get(res, 'proven') else 'non prouvé'} ({_get(res, 'target_file', '')})")
        elif tool in ("report", "generer_rapport"):
            c = _get(_get(res, "content"), "requirements") or {}
            lines.append(f"- {tool}: généré (couverture vérifiée {c.get('coverage_percent', 0)}%)")
        elif tool in ("memory", "chercher_memoire") and isinstance(res, list):
            lines.append(f"- {tool}: {len(res)} entrée(s) similaire(s)")
        else:
            lines.append(f"- {tool}: terminé")
    return "Actions exécutées automatiquement :\n" + "\n".join(lines) if lines else ""
