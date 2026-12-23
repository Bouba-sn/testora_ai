# TESTORA — Notes d'architecture (MVP)

## Vue d'ensemble
- **TESTORA Web (Next.js)** et **TESTORA IDE (extension VS Code/VSCodium)** utilisent le même backend.
- **Backend FastAPI** = moteur central (orchestrateur + modules).
- **SQLite** = persistance MVP (projets, exigences, tests, runs, anomalies, mémoire, rapports).
- **Local Bridge** = service local optionnel pour accès fichiers locaux / exécution locale contrôlée depuis IDE.

## Modules implémentés (MVP)
- ANALYST: extraction d'exigences depuis texte (Gemini si clé, sinon heuristique) + ambiguïtés/manques.
- CODE INTELLIGENCE: analyse Python (AST) -> fonctions/classes, erreurs syntaxe, risques simples, fonctions potentiellement non testées.
- TEST DESIGNER: génération de scénarios (nominal/négatif/bornes) + Pytest traçables dans `workspace/`; les scénarios sans appel vérifiable au projet sont ignorés, jamais réussis.
- EXECUTOR: exécution Pytest avec résumé (json-report si dispo, fallback parsing); une exécution sans test réussi est marquée non vérifiée.
- DIAGNOSTIC: classification heuristique/LLM + cause probable + suggestion (confiance/hypothèse).
- MEMORY: enregistrement des échecs, déduplication par fingerprint, compteur d'occurrences; une solution proposée n'est pas considérée validée avant vérification explicite.
- QUALITY REPORT: agrégation couverture exigences↔tests, runs, anomalies, risques restants.
- COPILOT: chat contextuel basé sur résumé projet + règles de sécurité.

## Sécurité (MVP)
- Pas de modification automatique du code source.
- Exécution tests limitée au `workspace TESTORA` ou au `source_path` du projet.
- Runner Docker par défaut: copie temporaire filtrée (fichiers sensibles connus omis), mounts en lecture seule, réseau désactivé, utilisateur non-root, capacités supprimées, système de fichiers du conteneur en lecture seule et limites CPU/mémoire/processus. Échec explicite si Docker ou l'image ne sont pas disponibles; aucun repli silencieux vers l'hôte. L'image de base fournit Python 3.12 et Pytest; les dépendances spécifiques au projet doivent être préinstallées dans une image personnalisée de confiance.
- `TESTORA_RUNNER_MODE=local` est un mode de développement non isolé pour code de confiance uniquement.
- CORS restreint aux origines locales/dev.
- Secrets (.env) côté backend uniquement.
- Données (spec/code) traitées comme non fiables.
- Les textes fournis à l'IA sont transmis au fournisseur sélectionné; les contenus sensibles doivent être retirés manuellement. Gemini → Ollama local → fournisseur compatible sont les solutions de repli lorsqu'une clé Gemini est configurée.

## Limites MVP assumées
- Génération Pytest = scénarios traçables; sans association à un comportement réel, ils sont marqués ignorés/non vérifiés au lieu de produire des réussites artificielles.
- Couverture = exigences liées à des tests, pas couverture de code.
- Le runner Docker sandboxe l'exécution Pytest, mais ne constitue pas une garantie contre toute vulnérabilité du moteur de conteneur ou du noyau hôte; l'image doit être construite et Docker doit être actif.
- Les dépendances arbitraires du projet ne sont pas installées à partir de fichiers non fiables; une image personnalisée est nécessaire pour les projets qui en dépendent.
- La génération Pytest reste limitée aux comportements qu'elle peut réellement vérifier; les scénarios sans assertion comportementale restent ignorés.
