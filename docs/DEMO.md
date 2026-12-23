# Demo TESTORA (2-3 min)

## Préparation
- Sur Windows, vérifier WSL 2 (`wsl --status`) et redémarrer Windows si son installation est requise; Docker Desktop doit pouvoir exécuter `docker run --rm hello-world`
- Démarrer Docker Desktop puis construire l'image sandbox (`docker build -t testora-python-sandbox:latest -f sandbox/Dockerfile sandbox` depuis `backend/`)
- Démarrer backend (`py -m uvicorn app.main:app --host 127.0.0.1 --port 8000` depuis `backend/`) et web (`npm run dev` depuis `web/`)
- API sur http://127.0.0.1:8000, Web sur http://localhost:3000
- (Optionnel) configurer `GEMINI_API_KEY` et démarrer Ollama pour disposer du repli local (voir `docs/FREE_MODEL.md`)

## Script jury
1. Web > Mes projets: créer "Demo Inscription" avec source_path = <repo>/samples/demo_project
2. Web > Analyse des exigences: coller `samples/demo_project/spec.txt` -> Analyser
3. Web > Code Intelligence: analyser le projet
4. Web > Laboratoire de tests: Générer scénarios + script Pytest, puis Exécuter les tests
5. Montrer l'échec sur email invalide + Diagnostics (cause probable + suggestion)
6. Montrer Mémoire IA (erreur enregistrée, solution proposée et statut non vérifié)
7. Générer Rapport qualité (exigences couvertes, tests, anomalies)
8. Assistant: « Exécute un cycle complet en autonomie » → tout s'enchaîne sans validation
9. IDE: ouvrir le dossier samples/demo_project, lancer "TESTORA: Cycle autonome complet" ou "Analyser le fichier/projet" et afficher diagnostics

## Point clé à dire au jury
- TESTORA = agent IA autonome (pas juste chatbot)
- Aucune validation intermédiaire : analyse, génération, exécution, diagnostic, mémoire et rapport en un seul cycle
- Aucune modification du code source du projet ; tests exécutés sur une copie isolée sans accès réseau
- Mémoire persistante des erreurs; les suggestions restent non vérifiées jusqu'à validation explicite
- Diagnostic de traces multi-technologies; l'exécution automatique est actuellement centrée sur Pytest/Python
- Les scénarios générés qui ne vérifient pas un comportement réel restent ignorés/non vérifiés
- Même moteur pour Web + IDE
