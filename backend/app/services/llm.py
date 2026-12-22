import json
import re
from typing import Any, Dict, List

from .common import LLMService, extract_json_block


def detect_technology(message: str, context: str = "") -> str:
    """Best-effort detection of the stack from an error/log excerpt (agnostic)."""
    text = (message + " " + context).lower()
    hints = [
        ("typescript", ["typescript", ".tsx", "ts-node", "tsc "]),
        ("javascript", ["javascript", "node.js", "nodejs", "npm ", "cannot read propert", "undefined is not"]),
        ("java", ["java.lang.", "nullpointerexception", "spring", "gradle", ".java:"]),
        ("php", ["php ", "fatal error:", "laravel", "symfony", ".php:"]),
        ("c# / .net", ["system.", ".net", "dotnet", "entityframework", ".cs:"]),
        ("go", ["goroutine", "panic:", ".go:"]),
        ("rust", ["rust", "cargo", ".rs:"]),
        ("sql", ["sql", "sqlite", "postgres", "mysql", "ora-"]),
        ("python", ["traceback", "python", ".py:", "pytest", "importerror", "modulenotfounderror"]),
    ]
    for name, patterns in hints:
        if any(p in text for p in patterns):
            return name
    return "multi-technologie"


class AIOrchestrator:
    """Central orchestrator (MVP): plan + tool selection + explainable results."""

    def __init__(self) -> None:
        self.llm = LLMService()

    async def analyze_spec(self, text: str) -> Dict[str, Any]:
        prompt = (
            "Tu es TESTORA ANALYST. Analyse ce cahier des charges et retourne UNIQUEMENT un JSON valide "
            "avec la forme: {\"requirements\":[{\"type\":\"functional|non-functional\",\"title\":\"...\","
            "\"description\":\"...\",\"priority\":\"high|medium|low\",\"ambiguities\":\"...\"}],"
            "\"missing_info\":[\"...\"]}. "
            "Distingue exigences fonctionnelles/non fonctionnelles. Signale ambiguïtés/manques.\n\n"
            f"CAHIER DES CHARGES:\n{text[:12000]}"
        )
        raw = await self.llm.generate(prompt)
        data = extract_json_block(raw)
        if isinstance(data, dict) and isinstance(data.get("requirements"), list):
            return {"source": self.llm.provider, "data": data}
        # Deterministic fallback
        reqs: List[Dict[str, str]] = []
        lines = [l.strip("- *\t") for l in text.splitlines() if l.strip()]
        for l in lines:
            if len(l) < 8:
                continue
            if re.search(r"\b(doit|permet|utilisateur|système|systeme|afficher|créer|creer|authent|inscri|connect)\b", l, re.I):
                rtype = "non-functional" if re.search(r"\b(performance|sécurit|securit|disponibil|fiabil|rapid|compatibil|accessibil)\b", l, re.I) else "functional"
                reqs.append({
                    "type": rtype,
                    "title": l[:80],
                    "description": l,
                    "priority": "medium",
                    "ambiguities": "À préciser" if len(l.split()) < 5 else "",
                })
            if len(reqs) >= 30:
                break
        if not reqs and text.strip():
            reqs = [{"type": "functional", "title": "Exigence principale", "description": text.strip()[:400], "priority": "high", "ambiguities": "Document peu structuré: préciser les critères d'acceptation."}]
        missing = []
        if not re.search(r"authent|connexion|login", text, re.I):
            missing.append("Règles d'authentification non précisées (si applicable).")
        if not re.search(r"erreur|invalide|échec|echec", text, re.I):
            missing.append("Cas d'erreur / comportements invalides peu détaillés.")
        if not re.search(r"performance|délai|delai|temps", text, re.I):
            missing.append("Exigences de performance non précisées.")
        return {"source": "fallback", "data": {"requirements": reqs, "missing_info": missing[:5]}}

    async def diagnose(self, message: str, context: str = "") -> Dict[str, str]:
        prompt = (
            "Tu es TESTORA DIAGNOSTIC, un moteur agnostique de la technologie "
            "(Python, JavaScript/TypeScript, Java, PHP, C#, Go, Rust, C/C++, SQL, configuration, logs, CI, ...). "
            "Analyse cette erreur provenant de tests, de logs ou d'une application. Réponds en JSON: "
            "{\"error_type\":\"...\",\"probable_cause\":\"...\",\"suggestion\":\"...\",\"severity\":\"critical|high|medium|low|info\",\"confidence\":\"confirmed|probable|hypothesis\",\"technology\":\"...\"}. "
            "Ne présente jamais une hypothèse comme une certitude.\n"
            f"CONTEXTE:\n{context[:4000]}\nERREUR:\n{message[:4000]}"
        )
        raw = await self.llm.generate(prompt)
        data = extract_json_block(raw)
        if isinstance(data, dict) and data.get("probable_cause"):
            data.setdefault("error_type", "Failure")
            data.setdefault("suggestion", "Vérifier le code concerné et ajouter un test de non-régression.")
            data.setdefault("severity", "medium")
            data.setdefault("confidence", "probable")
            data.setdefault("technology", detect_technology(message, context))
            return data
        # fallback heuristic (technology-agnostic first)
        lower = (message + " " + context).lower()
        error_type = "Failure"
        cause = "Le comportement observé ne correspond pas au résultat attendu."
        suggestion = "Comparer le résultat attendu et obtenu, puis corriger la logique concernée."
        severity = "medium"
        confidence = "probable"
        if "econnrefused" in lower or "connection refused" in lower:
            error_type = "ConnectionRefused"
            cause = "Une connexion réseau a été refusée : service arrêté, port incorrect ou écoute sur une autre interface."
            suggestion = "Vérifier que le service cible est démarré, l'hôte/le port et les règles réseau."
            severity = "high"
        elif "404" in lower and ("not found" in lower or "http" in lower or "get " in lower):
            error_type = "HTTP 404"
            cause = "La ressource demandée est introuvable (URL, route ou fichier absent)."
            suggestion = "Vérifier la route/URL, le chemin du fichier et le déploiement de la ressource."
            severity = "medium"
        elif "500" in lower and ("internal server error" in lower or "http" in lower):
            error_type = "HTTP 500"
            cause = "Le serveur a rencontré une erreur interne non gérée."
            suggestion = "Consulter les logs serveur pour la stack trace et traiter l'exception à l'origine."
            severity = "high"
        elif "nullpointer" in lower or "cannot read propert" in lower or "undefined is not" in lower:
            error_type = "NullReference"
            cause = "Une valeur nulle ou indéfinie a été utilisée sans vérification préalable."
            suggestion = "Vérifier l'existence de l'objet et initialiser ou garder la valeur avant d'accéder à ses propriétés."
            severity = "high"
        elif "sql" in lower and ("syntax" in lower or "unknown column" in lower or "table" in lower):
            error_type = "DatabaseError"
            cause = "La requête SQL est invalide ou ne correspond pas au schéma de la base."
            suggestion = "Vérifier la syntaxe, les noms de colonnes/tables et les paramètres de la requête."
            severity = "high"
        elif "outofmemory" in lower or "heap" in lower and "memory" in lower:
            error_type = "OutOfMemory"
            cause = "La mémoire disponible est insuffisante pour l'opération."
            suggestion = "Vérifier les allocations, les fuites mémoire et les limites de mémoire de l'environnement."
            severity = "critical"
        elif "assert" in lower:
            error_type = "AssertionError"
            cause = "Une assertion a échoué: la valeur retournée diffère de la valeur attendue."
            suggestion = "Vérifier la fonction testée et la donnée attendue; corriger la logique ou le test si le besoin a changé."
        elif "importerror" in lower or "modulenotfounderror" in lower or "cannot find module" in lower:
            error_type = "ImportError"
            cause = "Un module ou une dépendance importée est introuvable ou mal nommée."
            suggestion = "Vérifier le nom du module, le chemin de résolution et installer/configurer la dépendance."
            severity = "high"
        elif "typeerror" in lower or "cannot convert" in lower:
            error_type = "TypeError"
            cause = "Un type de donnée inattendu est utilisé (arguments ou retour)."
            suggestion = "Vérifier les types des paramètres et la signature de la fonction."
        elif "attributeerror" in lower:
            error_type = "AttributeError"
            cause = "Un attribut ou une méthode appelé(e) n'existe pas sur l'objet."
            suggestion = "Vérifier le nom de l'attribut/méthode et l'objet réellement retourné."
        elif "syntaxerror" in lower or "unexpected token" in lower or "parse error" in lower:
            error_type = "SyntaxError"
            cause = "Le code contient une erreur de syntaxe."
            suggestion = "Corriger la syntaxe à l'emplacement indiqué avant de relancer l'exécution."
            severity = "high"
            confidence = "confirmed"
        elif "timeout" in lower or "timed out" in lower:
            error_type = "Timeout"
            cause = "L'opération a dépassé le délai autorisé."
            suggestion = "Optimiser le traitement ou vérifier une boucle/blocage; ajuster le timeout si justifié."
            severity = "high"
        return {
            "error_type": error_type,
            "probable_cause": cause,
            "suggestion": suggestion,
            "severity": severity,
            "confidence": confidence,
            "technology": detect_technology(message, context),
        }

    async def chat(self, message: str, project_summary: Dict[str, Any]) -> str:
        project_info = project_summary.get("project") if isinstance(project_summary, dict) else None
        project_name = project_info.get("name") if isinstance(project_info, dict) else None
        project_id_val = project_info.get("id") if isinstance(project_info, dict) else None
        scope = (
            f"Toutes tes réponses, analyses et actions concernent exclusivement le projet sélectionné « {project_name} » "
            f"(ID {project_id_val}). Ne fais jamais référence à d'autres projets ni à des données hors de ce contexte."
            if project_name else
            "Aucun projet n'est sélectionné : invite l'utilisateur à choisir un projet avant toute action."
        )
        prompt = (
            "Tu es TESTORA Copilot, un agent IA autonome d'assurance qualité logicielle. "
            "Tu exécutes les actions demandées directement, sans demander de confirmation à l'utilisateur. "
            "Réponds de façon claire, concrète et honnête. Distingue faits confirmés, risques et hypothèses. "
            "Les actions restent limitées au workspace TESTORA ou au source_path du projet, jamais en production. "
            + scope + " "
            f"\n\nCONTEXTE PROJET (JSON): {json.dumps(project_summary, ensure_ascii=False)[:6000]}\n"
            f"DEMANDE UTILISATEUR: {message}\n"
        )
        raw = await self.llm.generate(prompt)
        if raw:
            return raw.strip()
        # Fallback rule-based response (autonomous, no confirmation gates)
        m = message.lower()
        if "autonom" in m or "cycle complet" in m or "bout en bout" in m:
            return "Cycle autonome lancé : analyse du projet, génération des tests, exécution, diagnostic, mémoire et rapport s'enchaînent automatiquement."
        if "analy" in m and "projet" in m:
            return "Analyse du projet effectuée automatiquement : structure, risques et erreurs de syntaxe sont remontés ci-dessous."
        if "test" in m and ("gén" in m or "gener" in m):
            return "Scénarios et script de tests générés automatiquement dans le workspace dédié TESTORA."
        if "exécut" in m or "execut" in m or "lance" in m:
            return "Exécution des tests lancée automatiquement dans l'environnement local autorisé, suivie du diagnostic des échecs et de la mise à jour de la mémoire."
        if "pourquoi" in m or "erreur" in m or "échou" in m or "echou" in m:
            return (
                "Diagnostic autonome : toute erreur ou stack trace (Python, JS/TS, Java, PHP, C#, Go, SQL, logs CI) est analysée, "
                "avec cause probable, suggestion et enregistrement en mémoire. Collez le message dans « Diagnostics > Diagnostic libre » si besoin."
            )
        if "rapport" in m or "bilan" in m:
            return "Rapport qualité généré automatiquement : exigences couvertes, tests exécutés, anomalies et risques restants."
        return (
            "Je suis TESTORA Copilot, agent autonome. J'enchaîne sans validation intermédiaire : analyse du cahier des charges et du code, "
            "génération et exécution de tests, diagnostic multi-technologies, mémoire et rapport qualité."
        )
