import ast
from pathlib import Path
from typing import List, Dict, Any, Optional, Set, Tuple
from sqlalchemy.orm import Session
from .. import models
from .common import LLMService, extract_json_block
from .code_intel import extract_function_signatures


FORBIDDEN_IMPORTS: Set[str] = {
    "os", "sys", "subprocess", "socket", "shutil", "pathlib",
    "urllib", "requests", "httpx", "ctypes", "importlib", "pickle",
    "tempfile", "glob", "io",
}
FORBIDDEN_CALLS: Set[str] = {"eval", "exec", "compile", "open", "__import__"}


def _slug(name: str) -> str:
    out = "".join(c.lower() if c.isalnum() else "_" for c in name)
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_")[:50] or "case"


def validate_generated_test_code(code: str, allowed_modules: Set[str]) -> str:
    """Validate LLM-generated pytest code via AST before writing or executing it.

    Returns empty string "" if accepted, or a concise rejection reason otherwise.
    This is a guardrail (not a sandbox): execution still uses the runner isolation.
    """
    if not code or not code.strip():
        return "code vide"
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"syntaxe invalide : {exc.msg}"

    imported_modules: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_modules.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported_modules.add(node.module)
                for alias in node.names:
                    imported_modules.add(f"{node.module}.{alias.name}")

    top_imports = {m.split(".")[0] for m in imported_modules}
    forbidden_hit = top_imports & FORBIDDEN_IMPORTS
    if forbidden_hit:
        return f"import système interdit : {', '.join(sorted(forbidden_hit))}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
            return f"appel interdit : {node.func.id}()"

    if allowed_modules:
        matches_project = False
        for mod in imported_modules:
            if mod in allowed_modules:
                matches_project = True
                break
            for allowed in allowed_modules:
                if mod.startswith(allowed + ".") or allowed.startswith(mod + "."):
                    matches_project = True
                    break
                # Allow `from src import auth` when allowed contains `src.auth`
                if "." in allowed and mod == allowed.rsplit(".", 1)[0]:
                    matches_project = True
                    break
            if matches_project:
                break
        if not matches_project:
            sample = ", ".join(sorted(allowed_modules)[:4])
            return f"le test doit importer un module du projet ({sample})"

    test_funcs = [
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")
    ]
    if not test_funcs:
        return "aucune fonction test_* trouvée"

    for fn in test_funcs:
        real_asserts = [
            n for n in ast.walk(fn)
            if isinstance(n, ast.Assert) and not isinstance(n.test, ast.Constant)
        ]
        raises_calls = [
            n for n in ast.walk(fn)
            if isinstance(n, ast.Attribute) and n.attr == "raises"
        ]
        skip_calls = [
            n for n in ast.walk(fn)
            if isinstance(n, ast.Attribute) and n.attr in ("skip", "xfail")
        ]
        if skip_calls and not (real_asserts or raises_calls):
            return f"{fn.name} ignore le test au lieu de vérifier"
        if not real_asserts and not raises_calls:
            return f"{fn.name} ne vérifie rien (aucune assertion réelle ni pytest.raises)"

    return ""


async def generate_real_test_for_requirement(
    llm: LLMService,
    requirement_text: str,
    req_id: str,
    signatures: List[Dict[str, Any]],
    max_attempts: int = 3,
) -> Tuple[Optional[str], str]:
    """Generate real pytest code from the requirement + signatures ONLY (never bodies).

    Retries up to `max_attempts` feeding back the exact AST validation rejection reason.
    Returns (code, "") on success or (None, last_error_reason) on failure.
    """
    if not signatures:
        return None, "aucune signature de fonction Python trouvée"
    if not llm.enabled:
        return None, "aucun fournisseur LLM configuré"

    allowed_modules = {s["module"] for s in signatures}
    sig_block = "\n\n".join(
        f"# module: {s['module']} ({s['file']})\n{s['signature']}"
        for s in signatures[:25]
    )
    prefix = f"test_{_slug(req_id)}"
    feedback = ""

    for _ in range(max_attempts):
        prompt = (
            "Tu es un ingénieur QA expert en pytest.\n"
            "Écris des tests pytest exécutables pour vérifier cette EXIGENCE.\n"
            "RÈGLE D'OR : le résultat attendu vient UNIQUEMENT de l'EXIGENCE (jamais du code interne).\n"
            "RÈGLES ANTI-FAUSSES-ALERTES :\n"
            "- Si une fonction retourne `-> bool`, vérifie `is True` / `is False`.\n"
            "- Si une fonction ne retourne PAS `-> bool` et que l'exigence dit de « refuser », « rejeter » ou gérer une donnée invalide, utilise `with pytest.raises((ValueError, TypeError)):` (ne laisse jamais l'appel sans capture d'exception).\n"
            "- N'invente JAMAIS une valeur exacte de chaîne ou de clé de dictionnaire (ex: `result['status'] == 'success'` ou `'validation' in str(exc)`) si cette chaîne exacte n'est pas écrite dans l'EXIGENCE.\n"
            "- Couvre un cas valide, un cas invalide et si pertinent les valeurs limites.\n"
            f"Nomme chaque fonction de test en commençant par `{prefix}_`.\n"
            "N'importe AUCUN module système (os, sys, subprocess, socket, shutil, pathlib, requests, httpx).\n"
            "N'utilise PAS pytest.skip ni xfail ni `assert True`.\n"
            "Importe directement depuis le module du projet indiqué ci-dessous.\n"
            'Réponds UNIQUEMENT en JSON valide : {"code": "..."}.\n\n'
            f"EXIGENCE ({req_id}) :\n{requirement_text}\n\n"
            f"SIGNATURES DISPONIBLES (sans le corps des fonctions) :\n{sig_block}\n\n"
            f"REFUS PRÉCÉDENT : {feedback or 'aucun'}"
        )
        raw = await llm.generate(prompt)
        if not raw:
            feedback = "réponse vide du modèle IA"
            continue
        parsed = extract_json_block(raw)
        code = ""
        if isinstance(parsed, dict) and isinstance(parsed.get("code"), str):
            code = parsed["code"]
        elif isinstance(parsed, list) and parsed and isinstance(parsed[0], dict) and isinstance(parsed[0].get("code"), str):
            code = parsed[0]["code"]
        else:
            feedback = 'JSON invalide (attendu {"code": "..."})'
            continue
        reason = validate_generated_test_code(code, allowed_modules)
        if not reason:
            return code.strip(), ""
        feedback = reason

    return None, feedback or "génération échouée après 3 essais"


def generate_test_cases(
    db: Session,
    project: models.Project,
    requirements: List[models.Requirement],
    target: Optional[str] = None,
) -> List[models.TestCase]:
    created: List[models.TestCase] = []
    existing = {t.name for t in project.tests}
    n = len(project.tests) + 1

    def add_case(**kw):
        nonlocal n
        name = kw["name"]
        if name in existing:
            return
        tc = models.TestCase(project_id=project.id, test_id=f"TC-{n:03d}", **kw)
        db.add(tc)
        created.append(tc)
        existing.add(name)
        n += 1

    for req in requirements:
        base = req.title.strip() or req.req_id
        feature = base
        add_case(
            name=f"{req.req_id} - Nominal: {base}",
            type="functional" if req.type == "functional" else "non-functional",
            requirement_req_id=req.req_id,
            feature=feature,
            preconditions="Projet accessible; environnement de test prêt.",
            test_data="Données valides représentatives.",
            steps=["Préparer le contexte", f"Exécuter le comportement lié à: {base}", "Observer le résultat"],
            expected_result=f"Le comportement satisfait l'exigence {req.req_id}.",
            priority=req.priority or "medium",
            status="not_run",
        )
        add_case(
            name=f"{req.req_id} - Négatif/Erreur: {base}",
            type="negative",
            requirement_req_id=req.req_id,
            feature=feature,
            preconditions="Projet accessible; environnement de test prêt.",
            test_data="Données invalides ou manquantes.",
            steps=["Préparer une entrée invalide", f"Tenter l'action liée à: {base}", "Observer la gestion d'erreur"],
            expected_result="L'erreur est gérée proprement (message/exception/validation) sans crash incohérent.",
            priority=req.priority or "medium",
            status="not_run",
        )
        if any(k in (req.description + " " + req.title).lower() for k in ["nombre", "age", "taille", "quantité", "quantite", "limite", "max", "min", "montant"]):
            add_case(
                name=f"{req.req_id} - Valeurs limites: {base}",
                type="boundary",
                requirement_req_id=req.req_id,
                feature=feature,
                preconditions="Entrées numériques ou bornées identifiées.",
                test_data="Valeurs min, min-1, max, max+1.",
                steps=["Tester la valeur minimale", "Tester la valeur maximale", "Tester hors bornes"],
                expected_result="Les bornes sont acceptées/refusées conformément à l'exigence.",
                priority=req.priority or "medium",
                status="not_run",
            )

    if target:
        add_case(
            name=f"Cible - Vérification de base: {target}",
            type="unit",
            requirement_req_id="",
            feature=target,
            preconditions="Le module/fichier cible est importable.",
            test_data="Entrées nominales minimales.",
            steps=[f"Importer/charger {target}", "Exécuter le comportement principal", "Vérifier le résultat"],
            expected_result="Le composant ciblé s'exécute sans erreur et retourne un résultat cohérent.",
            priority="medium",
            status="not_run",
        )

    db.commit()
    for tc in created:
        db.refresh(tc)
    return created


def generate_pytest_script(
    project: models.Project,
    cases: List[models.TestCase],
    workspace: str,
    generated_blocks: Optional[Dict[str, str]] = None,
) -> str:
    """Write validated real pytest tests when available; skip unverified cases honestly."""
    project_dir = Path(workspace) / f"project_{project.id}"
    proj_dir = project_dir / "generated_tests"
    proj_dir.mkdir(parents=True, exist_ok=True)
    (Path(workspace) / "__init__.py").touch(exist_ok=True)
    (project_dir / "__init__.py").touch(exist_ok=True)
    (proj_dir / "__init__.py").touch(exist_ok=True)

    # Write real LLM-generated test files per requirement (if validated).
    real_files: List[str] = []
    covered_req_ids: Set[str] = set()
    if generated_blocks:
        for req_id, code in generated_blocks.items():
            req_file = proj_dir / f"test_{_slug(req_id)}_generated.py"
            header = (
                f'"""Tests exécutables générés par TESTORA depuis {req_id} (signatures seules, sans le corps).\n'
                'Toute assertion vérifie le cahier des charges, jamais l\'implémentation.\n'
                '"""\n'
            )
            req_file.write_text(header + code.strip() + "\n", encoding="utf-8")
            real_files.append(str(req_file))
            covered_req_ids.add(req_id)

    # Write honest skipped placeholders only for requirements without real tests yet.
    script = proj_dir / "test_testora_generated.py"
    pending_cases = [tc for tc in cases if not (tc.requirement_req_id and tc.requirement_req_id in covered_req_ids)]
    if pending_cases:
        lines: List[str] = [
            '"""',
            "Scénarios générés par TESTORA, en attente d'une implémentation vérifiable.",
            "Un scénario non relié à un appel réel du projet est explicitement ignoré, jamais réussi.",
            '"""',
            "import pytest",
            "",
        ]
        for tc in pending_cases:
            fname = f"test_{_slug(tc.test_id + '_' + tc.name)}"
            lines.append(f"def {fname}():")
            lines.append(f'    """{tc.test_id} [{tc.type}] - {tc.name}')
            lines.append(f"    Exigence: {tc.requirement_req_id or 'N/A'}")
            lines.append(f"    Résultat attendu: {tc.expected_result}")
            lines.append('    """')
            lines.append("    pytest.skip('Non généré : aucun test exécutable validé pour ce scénario.')")
            lines.append("")
        script.write_text("\n".join(lines), encoding="utf-8")
        return str(script) if not real_files else real_files[0]
    elif script.exists():
        # Remove obsolete skipped file once every requirement has real tests.
        script.unlink()
    return real_files[0] if real_files else str(script)


async def generate_tests_with_spec_verification(
    project: models.Project,
    requirements: List[models.Requirement],
    llm: Optional[LLMService] = None,
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Run spec-driven LLM test generation for all requirements.

    Returns (validated_code_by_req_id, rejection_reason_by_req_id).
    """
    if not project.source_path:
        return {}, {r.req_id: "source_path non configuré" for r in requirements}
    signatures = extract_function_signatures(project.source_path)
    if not signatures:
        return {}, {r.req_id: "aucune fonction Python publique trouvée" for r in requirements}
    service = llm or LLMService()
    if not service.enabled:
        return {}, {r.req_id: "aucun fournisseur LLM configuré" for r in requirements}

    validated: Dict[str, str] = {}
    rejected: Dict[str, str] = {}
    for req in requirements:
        req_text = f"{req.title}\n{req.description}"
        code, reason = await generate_real_test_for_requirement(service, req_text, req.req_id, signatures)
        if code:
            validated[req.req_id] = code
        else:
            rejected[req.req_id] = reason
    return validated, rejected
