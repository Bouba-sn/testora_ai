# TESTORA — Agent IA d'assurance qualité logicielle

**Codez avec confiance. Testez avec intelligence.**

TESTORA part de vos **exigences** (cahier des charges) plutôt que de recopier votre code, afin de détecter les vrais défauts et d'éviter les faux « tout va bien ».

## Fonctionnalités principales
- **Analyse de fichier & de projet** : détection des erreurs de syntaxe, risques et fonctions non testées (AST Python) directement dans l'éditeur.
- **Génération de vrais tests exécutables** : conçoit des tests `pytest` à partir des exigences et des signatures de fonctions seules (validation AST avant exécution).
- **Exécution & couverture honnête en 3 états** : distingue clairement les exigences *vérifiées*, *en échec* et *non vérifiées*.
- **Diagnostics en français** : explications claires des causes probables et recommandations exploitables.
- **Correctifs prouvés sur copie isolée** : vérifie une correction avant/après sans jamais modifier votre projet original.
- **Mémoire IA persistante** : capitalise les erreurs récurrentes et ne valide une solution qu'après preuve ou validation humaine.
- **Assistant & cycle autonome** : pilotez analyse, génération, exécution, diagnostic et rapport qualité depuis le panneau latéral.

## Prérequis
L'extension se connecte au moteur central TESTORA (configurable via `testora.apiUrl`, par défaut `http://127.0.0.1:8000`).
- Démarrez le backend TESTORA localement ou pointez vers votre instance déployée.
- Configurez `testora.projectId` (optionnel : sinon l'extension détecte le premier projet de votre compte).

## Commandes disponibles
- `TESTORA: Ouvrir l'assistant`
- `TESTORA: Cycle autonome complet`
- `TESTORA: Analyser le fichier` / `Analyser le projet`
- `TESTORA: Générer des tests` / `Exécuter les tests`
- `TESTORA: Diagnostiquer les erreurs`
- `TESTORA: Consulter la mémoire`
- `TESTORA: Générer un rapport`
- `TESTORA: Synchroniser le projet`
