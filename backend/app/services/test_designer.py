import os
from pathlib import Path
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from .. import models


def _slug(name: str) -> str:
    out = "".join(c.lower() if c.isalnum() else "_" for c in name)
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_")[:50] or "case"


def generate_test_cases(db: Session, project: models.Project, requirements: List[models.Requirement], target: Optional[str] = None) -> List[models.TestCase]:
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

    # Requirement-based scenarios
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
        # boundary hint for data-related requirements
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

    # Target-based generic case (file/function hint)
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


def generate_pytest_script(project: models.Project, cases: List[models.TestCase], workspace: str) -> str:
    """Generate a safe pytest skeleton (no project code modification)."""
    proj_dir = Path(workspace) / f"project_{project.id}" / "generated_tests"
    proj_dir.mkdir(parents=True, exist_ok=True)
    script = proj_dir / "test_testora_generated.py"

    lines: List[str] = []
    lines.append('"""')
    lines.append("Tests générés par TESTORA (MVP).")
    lines.append("Ces tests sont des squelettes à adapter: ils vérifient la traçabilité exigence/test.")
    lines.append("TESTORA ne modifie pas le code source du projet; les scripts sont générés et exécutés automatiquement dans le workspace dédié.")
    lines.append('"""')
    lines.append("import pytest")
    lines.append("")

    for tc in cases:
        fname = f"test_{_slug(tc.test_id + '_' + tc.name)}"
        lines.append(f"@pytest.mark.xfail(reason='Squelette généré par TESTORA - à compléter/adapter au projet', strict=False)")
        lines.append(f"def {fname}():")
        lines.append(f"    \"\"\"{tc.test_id} [{tc.type}] - {tc.name}")
        lines.append(f"    Exigence: {tc.requirement_req_id or 'N/A'}")
        lines.append(f"    Préconditions: {tc.preconditions}")
        lines.append(f"    Données: {tc.test_data}")
        lines.append(f"    Étapes: {' | '.join(tc.steps) if isinstance(tc.steps, list) else tc.steps}")
        lines.append(f"    Résultat attendu: {tc.expected_result}")
        lines.append("    \"\"\"")
        lines.append("    # TODO: remplacer par un appel réel au code du projet et une assertion concrète.")
        lines.append("    assert True, 'Squelette TESTORA: compléter ce test avec le comportement réel.'")
        lines.append("")

    script.write_text("\n".join(lines), encoding="utf-8")
    return str(script)
