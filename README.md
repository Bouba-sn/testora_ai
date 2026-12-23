# TESTORA

**TESTORA — Codez avec confiance. Testez avec intelligence.**

Agent IA multiplateforme d'assurance qualité logicielle (MVP hackathon).

## Ce que contient ce dépôt

- `backend/` — API FastAPI + moteur central TESTORA (analyse CDC, analyse code Python, génération scénarios/scripts Pytest, exécution, diagnostic, mémoire persistante, rapports, chat).
- `web/` — interface Web Next.js (dashboard, exigences, code intelligence, tests, diagnostics, mémoire, rapports, copilot).
- `ide-extension/` — extension VS Code / VSCodium (panneau TESTORA, commandes, diagnostics éditeur).
- `local-bridge/` — service local sécurisé (pont IDE ↔ fichiers locaux ↔ moteur).
- `samples/demo_project/` — mini projet Python pour la démo.
- `CAHIER_DES_CHARGES_TESTORA.md` — cahier des charges.

## Démarrage rapide (MVP)

> **Windows :** utilisez le lanceur `py` (ex. `py -3`), `python` pouvant pointer vers le raccourci Microsoft Store. Vérifié avec Python 3.14.

### 1) Backend (Python)
```bash
cd backend
py -3 -m venv .venv
# Windows: .venv\Scripts\activate
py -m pip install -r requirements.txt
# Construire l'image d'exécution isolée des tests (depuis backend/)
docker build -t testora-python-sandbox:latest -f sandbox/Dockerfile sandbox
# optionnel: connecter Gemini avec Ollama en repli — voir docs/FREE_MODEL.md
py -m uvicorn app.main:app --host 127.0.0.1 --reload --port 8000
```
API: http://127.0.0.1:8000 (docs: http://127.0.0.1:8000/docs, santé: /health)
> Sur Windows, `127.0.0.1` évite les conflits avec un autre service écoutant sur `::1:8000`.
> Docker Desktop doit être démarré avec un moteur Linux fonctionnel. Sur Windows, installez/activez WSL 2 si demandé par Docker Desktop (puis redémarrez Windows); vérifiez avec `wsl --status` et `docker run --rm hello-world`. Le runner recherche aussi le CLI dans les emplacements standards Windows; pour construire l'image, assurez-vous que `docker` est dans le PATH ou utilisez son chemin complet. Si l'image n'est pas construite, l'exécution des tests échoue explicitement; elle ne bascule pas en exécution locale.
> L'image inclut Python 3.12, Pytest et `pytest-json-report`; les dépendances propres au projet testé ne sont pas installées automatiquement. Utiliser une image de sandbox personnalisée et fiable via `TESTORA_SANDBOX_IMAGE` si nécessaire.

Tests automatisés : `py -m pytest backend/tests -q` (depuis la racine).

### 2) Web (Next.js)
```bash
cd web
npm install
npm run dev
```
Web: http://localhost:3000

### 3) Extension IDE (VS Code / VSCodium)
```bash
cd ide-extension
npm install
npm run compile
npm run package
```
Le fichier `testora-ide-0.1.0.vsix` peut être installé avec `code --install-extension testora-ide-0.1.0.vsix`, ou depuis la palette de commandes avec « Extensions: Install from VSIX... ». Pour le développement, ouvrir `ide-extension/` dans VS Code/VSCodium et lancer « Run Extension » (F5).

Le backend doit être démarré. Dans les paramètres VS Code, définir `testora.apiUrl` sur `http://127.0.0.1:8000` et `testora.projectId` sur l'identifiant du projet TESTORA. La clé Gemini reste dans `backend/.env` et ne doit pas être ajoutée aux paramètres VS Code ni commitée.

### 4) Local Bridge (optionnel pour exécution locale depuis IDE)
```bash
cd local-bridge
py -3 -m venv .venv
# Windows: .venv\Scripts\activate
py -m pip install -r requirements.txt
# TESTORA_ALLOW_ROOTS="<chemin autorisé 1>;<chemin autorisé 2>"
py bridge.py
```

## Scénario démo (jury)
1. Créer un projet (Web) et coller/importer le cahier des charges → exigences extraites.
2. Renseigner `source_path` vers `samples/demo_project`.
3. Lancer l'analyse code + génération des tests + exécution Pytest.
4. Voir l'échec, le diagnostic et la proposition de correction.
5. Relancer → la mémoire enregistre l'occurrence; une suggestion n'est validée qu'après vérification explicite.
6. Générer le rapport qualité.
7. Mode autonome : une seule demande dans l'Assistant (« Exécute un cycle complet en autonomie ») ou la commande IDE « TESTORA: Cycle autonome complet » enchaîne les actions QA disponibles sans validation intermédiaire. Les tests générés sans vérification d'un comportement restent ignorés/non vérifiés et ne sont jamais présentés comme réussis.

## Sécurité / limites
- Agent autonome: aucune confirmation interactive requise pour les actions QA; aucune modification du code source du projet (scripts générés dans le workspace TESTORA).
- Runner Docker par défaut: snapshot du projet sans fichiers secrets connus, mounts en lecture seule, sans réseau, utilisateur non-root, limites CPU/mémoire/processus et système de fichiers du conteneur en lecture seule. La commande Docker doit être disponible.
- `TESTORA_RUNNER_MODE=local` désactive l'isolation: réservé au développement sur du code de confiance, jamais comme configuration de présentation.
- Les documents/fichiers sont traités comme données non fiables; pas d'exécution d'instructions contenues dans les documents.
- Les contenus de projet fournis à l'IA sont transmis au fournisseur configuré; retirer les secrets des documents et données analysés. Les clés de configuration du backend ne sont pas ajoutées au prompt.
- Gemini peut basculer vers Ollama local lorsque la requête distante échoue; si aucun fournisseur ne répond, la réponse heuristique est explicitement signalée. Voir `docs/FREE_MODEL.md`.

## Stack
Python, FastAPI, SQLite, Pytest, Next.js, TypeScript, VS Code Extension API, Gemini API (optionnel).
