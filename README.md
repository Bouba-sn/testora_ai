# TESTORA

**TESTORA — Codez avec confiance. Testez avec intelligence.**

Agent IA multiplateforme d'assurance qualité logicielle qui part du cahier des charges pour vérifier réellement le code.

## Ce que contient ce dépôt

- `backend/` — API FastAPI + moteur central TESTORA :
  - **Authentification & isolation par utilisateur** (`routers/auth.py`, `services/auth.py`) : e-mail/mot de passe, confirmation par e-mail (SMTP), réinitialisation, mode local sans SMTP (`AUTH_LOCAL_MODE=true`), Google OAuth 2.0, isolation des projets par `owner_id`.
  - **Analyse des exigences** (`services/analyst.py`) : TXT, MD, PDF et DOCX (avec `python-docx`), sans coupure de titre au milieu d'un mot.
  - **Code Intelligence** (`services/code_intel.py`) : analyse AST Python, extraction des **signatures seules** (sans le corps des fonctions) et lecture ciblée `read_function_source` réservée au diagnostic après échec.
  - **Génération réelle de tests** (`services/test_designer.py`) : génère des tests `pytest` exécutables à partir de l'exigence et des signatures seules, validation AST stricte (refuse `assert True`, `pytest.skip` factice, imports système/réseau interdits et absence d'import du projet), jusqu'à 3 essais avec retour d'erreur.
  - **Exécution isolée & statuts honnêtes** (`services/runner.py`, `services/php_runner.py`) : Docker par défaut (sans réseau, lecture seule, sans secrets), mode local explicite en dev, exécution non bloquante (`asyncio.to_thread`), mapping exact scénario ↔ résultat `pytest`, couverture en **3 états** (`vérifiée`, `en échec`, `non vérifiée`).
  - **Boucle d'agent autonome** (`services/autonomous.py`, `routers/chat.py`) : catalogue d'outils `AGENT_TOOLS` piloté par le LLM (max 8 étapes), respect des négations (*« n'exécute pas »*), `lire_fonction` bloqué avant tout échec, journal des étapes affiché dans l'Assistant, repli déterministe si le LLM est indisponible.
  - **Diagnostic & mémoire persistante** (`services/diagnostic.py`) : diagnostic automatique (sans message obligatoire) ou libre en français, consultation de la mémoire à partir du message d'erreur réel, validation uniquement après preuve ou validation humaine.
  - **Correctif prouvé sur copie isolée** (`services/patcher.py`) : applique le correctif dans un dossier temporaire (l'original n'est jamais modifié), relance `pytest` avant/après et fournit le diff unifié.
  - **Revues & rapports détaillés** (`routers/reports.py`) : historique horodaté avec exigences, scénarios, exécutions, anomalies et couverture en 3 états.
  - **Benchmark de fiabilité** (`backend/benchmark/`) : corpus de 15 programmes Python (10 bogués, 5 corrects) et script d'évaluation.
- `web/` — Interface Web Next.js (thème sombre obsidienne / blanc cassé / vert menthe) :
  - Tableau de bord analytique (6 indicateurs cliquables, tendance des exécutions, donut des résultats, gravités/couverture, dernières revues, icône flottante Assistant TESTORA).
  - Pages : Mes projets (import `.zip` par glisser-déposer), Analyse des exigences, Code Intelligence, Laboratoire de tests, Diagnostics (anomalies regroupées `×N` + *Prouver un correctif*), Mémoire IA, Revues & rapports détaillés (`/reports/[id]`), Assistant TESTORA (historique isolé par projet + journal de l'agent), Paramètres (sonde IA en direct via `/health?probe=true`) et Authentification (`/auth/*`).
- `ide-extension/` — Extension VS Code / VSCodium (panneau TESTORA, commandes, diagnostics éditeur, authentification).
- `local-bridge/` — Service local sécurisé (pont IDE ↔ fichiers locaux ↔ moteur).
- `samples/demo_project/` — Mini projet Python pour la démonstration.
- `docs/AUTHENTICATION.md` & `docs/FREE_MODEL.md` — Guides de configuration authentification et modèles IA gratuits.
- `CAHIER_DES_CHARGES_TESTORA.md` — Cahier des charges mis à jour.

## Démarrage rapide

> **Windows :** utilisez le lanceur `py` (ex. `py -3`), `python` pouvant pointer vers le raccourci Microsoft Store. Vérifié avec Python 3.14.

### 1) Backend (Python)
```bash
cd backend
py -3 -m venv .venv
# Windows: .venv\Scripts\activate
py -m pip install -r requirements.txt
# Construire l'image d'exécution isolée des tests (depuis backend/)
docker build -t testora-python-sandbox:latest -f sandbox/Dockerfile sandbox
# Configurer backend/.env (modèle IA, auth locale/SMTP/Google — voir docs/FREE_MODEL.md et docs/AUTHENTICATION.md)
py -m uvicorn app.main:app --host 127.0.0.1 --reload --port 8000
```
API : http://127.0.0.1:8000 (docs : http://127.0.0.1:8000/docs, santé : `/health`, sonde IA active : `/health?probe=true`).

> **Exécution des tests** : Docker est utilisé par défaut. Si Docker Desktop n'est pas démarré pendant le développement local sur du code de confiance, définissez explicitement `TESTORA_RUNNER_MODE=local` dans `backend/.env` et redémarrez le backend. Les erreurs de connexion Docker ne sont jamais enregistrées comme anomalies de code ni basculées silencieusement en local.

Tests automatisés (base et workspace isolés via `backend/tests/conftest.py`) :
```bash
py -m pytest backend/tests -q   # 37 tests passés
```

Benchmark de fiabilité (15 programmes Python : 10 bogués, 5 corrects) :
```bash
# PowerShell
$env:TESTORA_RUNNER_MODE="local"; py backend/benchmark/run_benchmark.py
```

### Résultats du benchmark TESTORA (2026-12-25 — modèle : `gemini:gemini-3.5-flash-lite`)

- **Bugs trouvés** : 10 / 10
- **Bugs manqués** : 0 / 10
- **Fausses alertes** : 1 / 5
- **Programmes corrects validés** : 4 / 5
- **Non générés** : 0 / 15

| Programme | Attendu | Statut pytest | Verdict |
| --- | --- | --- | --- |
| `bug_01_email` | bug | `failed` | bug trouvé |
| `bug_02_discount` | bug | `failed` | bug trouvé |
| `bug_03_age_limit` | bug | `failed` | bug trouvé |
| `bug_04_password` | bug | `failed` | bug trouvé |
| `bug_05_divide` | bug | `failed` | bug trouvé |
| `bug_06_palindrome` | bug | `failed` | bug trouvé |
| `bug_07_average` | bug | `failed` | bug trouvé |
| `bug_08_withdraw` | bug | `failed` | bug trouvé |
| `bug_09_username` | bug | `failed` | bug trouvé |
| `bug_10_max_qty` | bug | `failed` | bug trouvé |
| `ok_01_add` | correct | `passed` | validé |
| `ok_02_even` | correct | `passed` | validé |
| `ok_03_celsius` | correct | `passed` | validé |
| `ok_04_clamp` | correct | `failed` | fausse alerte (failed) |
| `ok_05_discount` | correct | `passed` | validé |

### 2) Web (Next.js)
```bash
cd web
npm install
npm run dev      # ou: npm run build && npm run start
```
Web : http://localhost:3000

### 3) Extension IDE (VS Code / VSCodium)
```bash
cd ide-extension
npm install
npm run compile
npm run package
```
Installez `testora-ide-0.1.0.vsix` via `code --install-extension testora-ide-0.1.0.vsix` ou « Extensions: Install from VSIX... ». Configurez `testora.apiUrl` sur `http://127.0.0.1:8000` et `testora.projectId` sur l'ID du projet. Les clés API restent exclusivement dans `backend/.env`.
La palette de commandes permet aussi de démarrer/arrêter le backend local (`TESTORA: Démarrer le backend local` / `TESTORA: Arrêter le backend local`). Pour le lancement automatique, configurez `testora.backendPath` vers le dossier `backend` et activez `testora.autoStartBackend`.

### 4) Local Bridge (optionnel pour exécution locale depuis IDE)
```bash
cd local-bridge
py -3 -m venv .venv
# Windows: .venv\Scripts\activate
py -m pip install -r requirements.txt
# TESTORA_ALLOW_ROOTS="<chemin autorisé 1>;<chemin autorisé 2>"
py bridge.py
```

## Authentification
- En **développement local** : `AUTH_LOCAL_MODE=true` dans `backend/.env` (inscription vérifiée immédiatement sans SMTP, réinitialisation par code local).
- En **production / accès externe** : désactiver `AUTH_LOCAL_MODE=false`, configurer `SMTP_HOST` / `SMTP_FROM` (et identifiants), configurer `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REDIRECT_URI` pour Google OAuth 2.0, adapter les origines CORS dans `backend/app/main.py` et définir `NEXT_PUBLIC_API_BASE`.
- Détails complets : [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md).

## Scénario de démonstration
1. Se connecter (e-mail/mot de passe ou Google si configuré).
2. Importer un projet `.zip` (ou utiliser `samples/demo_project`) et analyser son cahier des charges.
3. Lancer les tests depuis le Laboratoire de tests ou l'Assistant TESTORA : Gemini génère des tests `pytest` exécutables à partir des exigences et des signatures seules, exécute réellement les tests et affiche la couverture en **3 états** (`vérifiée`, `en échec`, `non vérifiée`).
4. Consulter les anomalies regroupées et diagnostiquées en **français** dans **Diagnostics**, puis cliquer sur **« Prouver un correctif »** pour tester une correction sur une copie isolée (avant/après + diff).
5. Ouvrir une **Revue** dans **Rapports** pour consulter le détail complet (exigences, anomalies, scénarios, exécutions).

## Sécurité & limites actuelles
- **Isolation** : runner Docker par défaut (sans réseau, système de fichiers lecture seule, utilisateur non-root, limites CPU/mémoire/processus, sans fichiers secrets). Les chemins de projet/tests/analyse sont contrôlés par `Path.is_relative_to`.
- **Import `.zip` sécurisé** : limites de taille/nombre d'entrées, retrait automatique du dossier racine unique, exclusion des fichiers `.env` / clés / liens symboliques.
- **Honnêteté IA** : `GET /health?probe=true` vérifie réellement le fournisseur configuré ; repli Gemini → Ollama local → heuristique locale clairement signalé. Les tests non exécutés ou ignorés ne sont jamais déclarés réussis.
- **Données envoyées à l'IA** : les contenus soumis pour analyse sont transmis au fournisseur configuré ; retirez les secrets avant analyse.

## Stack
Python, FastAPI, SQLAlchemy, SQLite, Pytest, Next.js 15, React 18, TypeScript, VS Code Extension API, Docker, Gemini API / Ollama / OpenAI-compatible.
