# TESTORA — Notes d'architecture (MVP)

## Vue d'ensemble
- **TESTORA Web (Next.js)** et **TESTORA IDE (extension VS Code/VSCodium)** utilisent le même backend.
- **Backend FastAPI** = moteur central (orchestrateur + modules).
- **SQLite** = persistance MVP (projets, exigences, tests, runs, anomalies, mémoire, rapports).
- **Local Bridge** = service local optionnel pour accès fichiers locaux / exécution locale contrôlée depuis IDE.

## Modules implémentés (MVP)
- ANALYST: extraction d'exigences depuis texte (Gemini si clé, sinon heuristique) + ambiguïtés/manques.
- CODE INTELLIGENCE: analyse Python (AST) -> fonctions/classes, erreurs syntaxe, risques simples, fonctions potentiellement non testées.
- TEST DESIGNER: génération de scénarios (nominal/négatif/bornes) + squelette Pytest dans `workspace/`.
- EXECUTOR: exécution Pytest avec résumé (json-report si dispo, fallback parsing).
- DIAGNOSTIC: classification heuristique/LLM + cause probable + suggestion (confiance/hypothèse).
- MEMORY: enregistrement des échecs, déduplication par fingerprint, compteur d'occurrences, validation automatique de la solution proposée.
- QUALITY REPORT: agrégation couverture exigences↔tests, runs, anomalies, risques restants.
- COPILOT: chat contextuel basé sur résumé projet + règles de sécurité.

## Sécurité (MVP)
- Pas de modification automatique du code source.
- Exécution tests limitée au `workspace TESTORA` ou au `source_path` du projet.
- Pas d'exécution prod.
- CORS restreint aux origines locales/dev.
- Secrets (.env) côté backend uniquement.
- Données (spec/code) traitées comme non fiables.

## Limites MVP assumées
- Génération Pytest = squelettes traçables (à compléter selon projet réel) pour éviter les faux tests "verts".
- Couverture = exigences liées à des tests, pas couverture de code.
- Playwright/Tree-sitter/Docker prévus par l'architecture mais pas activés en profondeur dans ce MVP.
