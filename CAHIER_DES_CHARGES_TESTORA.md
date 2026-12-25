# CAHIER DES CHARGES OFFICIEL — TESTORA (v1.1)

## Agent intelligent multiplateforme d'assurance qualité logicielle

**Version :** 1.1 — Mise à jour de référence  
**Statut :** MVP fonctionnel (hackathon), en préparation de démonstration et d'exposition externe  
**Domaine :** Génie logiciel — Intelligence artificielle — Assurance qualité logicielle  
**Type de solution :** Agent IA autonome avec garde-fous techniques et preuve par exécution  
**Plateformes :** Application Web + Extensions IDE (VS Code / VSCodium)  
**Langage principal :** Python (FastAPI, Pytest, AST)  
**Langage Web & Extensions :** TypeScript (Next.js 15, React 18, VS Code Extension API)

> **Principe directeur :** *« Les autres outils demandent au code s'il a raison. TESTORA le demande au cahier des charges. »*  
> Les tests exécutables sont générés à partir des exigences et des **signatures seules** (jamais du corps des fonctions). Aucun succès n'est affiché sans exécution réelle, et aucune solution n'est marquée « validée » sans preuve par les tests ou validation explicite d'un humain.

---

## 1. PRÉSENTATION GÉNÉRALE

### 1.1. Nom du projet
**TESTORA** — *Codez avec confiance. Testez avec intelligence.*

### 1.2. Description
TESTORA est un agent intelligent d'assurance qualité logicielle destiné aux étudiants, développeurs et équipes informatiques.

Il comprend un cahier des charges, extrait des exigences structurées, inspecte le code source, conçoit et génère de **vrais tests exécutables** à partir des exigences et signatures seules, les exécute dans un environnement contrôlé, diagnostique les échecs **en français**, capitalise les erreurs en mémoire, propose des **correctifs prouvés sur copie isolée** et produit des revues qualité complètes.

Il est accessible depuis :
- Une **plateforme Web** multi-utilisateurs (avec authentification et isolation des projets par compte).
- Une **extension IDE** pour Visual Studio Code et VSCodium.

Les deux reposent sur un moteur central commun (`backend/`).

---

## 2. PROBLÉMATIQUE & SOLUTION

Difficultés ciblées :
1. Les tests sont souvent négligés par manque de temps ou de méthode.
2. Les générateurs classiques partent du code existant et risquent de valider un bug déjà présent.
3. Les faux « tout va bien » (tests vides ou ignorés comptés comme réussis) masquent des défauts réels.
4. Les messages d'erreur techniques sont difficiles à interpréter pour les débutants et rarement en français.
5. Les mêmes erreurs réapparaissent d'un run à l'autre sans capitalisation.
6. Les exigences du cahier des charges sont rarement reliées de bout en bout aux tests et aux revues.

TESTORA répond à ces enjeux par un agent outillé qui relie **Exigences ↔ Signatures ↔ Tests réels ↔ Exécution ↔ Diagnostic en français ↔ Correctif prouvé ↔ Mémoire ↔ Revue détaillée**.

---

## 3. ARCHITECTURE GÉNÉRALE

| Composant | Rôle |
|---|---|
| **TESTORA Central Engine** (`backend/`) | API FastAPI, authentification, orchestrateur IA avec appel d'outils, analyse CDC/AST, génération/exécution de tests, diagnostic, mémoire, correctifs isolés, rapports. |
| **TESTORA Web** (`web/`) | Interface Next.js : connexion, tableau de bord analytique, projets (import `.zip`), exigences, code intelligence, laboratoire de tests, diagnostics, mémoire, revues détaillées, assistant avec journal d'agent, paramètres. |
| **TESTORA IDE** (`ide-extension/`) | Extension VS Code / VSCodium connectée au moteur central avec authentification par jeton sécurisé. |
| **TESTORA Local Bridge** (`local-bridge/`) | Pont local optionnel pour relier l'IDE aux fichiers autorisés. |

---

## 4. MODULES FONCTIONNELS (ÉTAT v1.1)

### MODULE 1 — TESTORA AUTH (Authentification & isolation)
- Inscription et connexion par **e-mail et mot de passe** (hachage `PBKDF2-SHA256`, 600 000 itérations, mot de passe ≥ 12 caractères avec confirmation).
- Confirmation d'e-mail et réinitialisation de mot de passe (via **SMTP** en production, ou mode local explicite `AUTH_LOCAL_MODE=true` pour le développement sans SMTP).
- **Connexion Google OAuth 2.0** (flux `state` + code d'échange éphémère à usage unique pour Web et IDE).
- **Isolation stricte des projets** : chaque projet possède un `owner_id` ; un utilisateur ne voit et ne manipule que ses propres projets. Les projets historiques sans propriétaire sont rattachés au premier compte vérifié.

### MODULE 2 — TESTORA ANALYST (Analyse des exigences)
- Formats supportés : **TXT, MD, PDF et DOCX** (`python-docx`).
- Extraction structurée (`REQ-001`, type fonctionnel / non fonctionnel, titre complet sans coupure en milieu de mot, description, priorité, ambiguïtés, informations manquantes).
- Réponses demandées exclusivement en **français**.

### MODULE 3 — TESTORA CODE INTELLIGENCE
- Analyse statique AST Python : fichiers, fonctions, classes, erreurs de syntaxe, risques (`bare except`, `print` debug, `TODO/FIXME`), fonctions potentiellement non testées.
- Extraction des **signatures publiques sans le corps des fonctions** (`extract_function_signatures`) pour empêcher le générateur de tests de recopier un bug.
- Lecture ciblée d'une fonction (`read_function_source`) autorisée **uniquement après un échec de test** pour expliquer la cause racine.
- Contrôle strict de périmètre via `Path.is_relative_to`.

### MODULE 4 — TESTORA TEST DESIGNER (Tests réels pilotés par l'exigence)
- Création des scénarios traçables (`TC-001`… : nominal, cas d'erreur, valeurs limites) reliés aux exigences.
- Génération IA de fichiers `pytest` exécutables à partir de l'exigence et des signatures seules.
- **Validation AST avant écriture/exécution** :
  - refuse syntaxe invalide, absence d'import d'un module du projet, imports système/réseau interdits (`os`, `sys`, `subprocess`, `socket`, `shutil`, `pathlib`, `urllib`, `requests`, `httpx`, `ctypes`, `importlib`, `pickle`, …), appels interdits (`open`, `eval`, `exec`, `compile`, `__import__`), `assert True` et `pytest.skip`/`xfail` sans assertion réelle.
  - jusqu'à **3 essais** avec retour précis du motif de refus au modèle IA.
- En cas d'échec de génération, le scénario est honnêtement marqué *non généré* / ignoré (`pytest.skip`), jamais déclaré réussi.

### MODULE 5 — TESTORA EXECUTOR
- Exécution réelle via **Pytest** (et runner **PHP** pour PHPUnit/Pest/syntaxe) dans un thread dédié (`asyncio.to_thread`) pour garder l'API réactive.
- **Mode Docker par défaut** : instantané sans secrets, montage en lecture seule, `--network=none`, `--read-only`, utilisateur non-root, limites CPU/mémoire/processus.
- Mode local (`TESTORA_RUNNER_MODE=local`) disponible uniquement sur configuration explicite pour le développement sur du code de confiance, avec `PYTHONPATH` pointant vers le projet et environnement expurgé des secrets.
- Les erreurs d'infrastructure Docker sont signalées comme `runner_error` et ne sont **jamais** enregistrées comme anomalies de code.
- **Mapping exact** des résultats `pytest` (`nodeid`) vers chaque scénario et calcul de la **couverture en 3 états** :
  - **Vérifiée** : au moins un test réel réussi, aucun échec.
  - **En échec** : au moins un test en échec ou en erreur.
  - **Non vérifiée** : aucun test exécuté avec succès (scénarios en attente ou ignorés).

### MODULE 6 — TESTORA DIAGNOSTIC & CORRECTIF PROUVÉ
- Diagnostic automatique du projet (sans source ni message d'erreur obligatoire) **ou** diagnostic libre d'une erreur/stack trace multi-technologies.
- Explications (`probable_cause`) et recommandations (`suggestion`) rédigées **en français clair**.
- Regroupement des anomalies identiques dans l'interface (`×N`) pour éviter les répétitions.
- **Correctif prouvé sur copie isolée** (`POST /projects/{id}/anomalies/{anomaly_id}/propose-fix`) :
  - copie temporaire du projet (l'original n'est **jamais** modifié),
  - application du correctif proposé, ré-exécution de `pytest` avant et après,
  - affichage du diff unifié et du verdict (`prouvé` uniquement si `passed > 0`, `failed == 0`, `errors == 0`).

### MODULE 7 — TESTORA MEMORY
- Base de connaissances persistante par projet (empreinte, type, langage, occurrences, cause, solution proposée, solution validée, historique).
- Consultée **à partir du message d'erreur réel** pendant le diagnostic.
- Règle stricte : une suggestion n'est marquée `validée` qu'après **validation humaine explicite** ou **preuve par les tests** (une validation humaine n'est jamais écrasée).

### MODULE 8 — TESTORA QUALITY REPORT (Revues détaillées)
- Historique des revues (`Revue #1`, `Revue #2`, …), chaque entrée ouvrant sa vue détaillée (`/reports/[id]`).
- Vue structurée sans répétition : indicateurs clés (couverture en 3 états), exigences et tests liés, anomalies regroupées (`×N`), scénarios, historique des exécutions, export JSON.

### MODULE 9 — TESTORA COPILOT (Boucle d'agent autonome)
- Catalogue d'outils `AGENT_TOOLS` : `lire_exigences`, `lire_signatures`, `analyser_code`, `generer_tests`, `executer_tests`, `lire_fonction`, `chercher_memoire`, `proposer_correctif`, `generer_rapport`.
- Boucle LLM limitée à **8 étapes** avec garde-fous codés :
  - respect strict des négations (*« n'exécute pas les tests »*),
  - `lire_fonction` bloqué avant tout échec réel,
  - interdiction d'affirmer un succès sans exécution réelle,
  - **journal des étapes de l'agent** visible dans l'interface Assistant,
  - repli vers l'orchestrateur déterministe si le LLM est indisponible.
- Historique de conversation strictement **cloisonné par projet sélectionné**.

---

## 5. INTELLIGENCE ARTIFICIELLE & TRANSPARENCE

- **Couche multi-fournisseurs** (`services/common.py`) : Google Gemini (`gemini-3.5-flash-lite` par défaut), repli Ollama local (`llama3.2`) et endpoint OpenAI-compatible (Groq, OpenRouter, LM Studio).
- **Visibilité d'état** : `GET /health` rapporte la configuration sans appel facturable ; `GET /health?probe=true` (bouton *« Tester la disponibilité »* dans **Paramètres**) effectue un appel réel et affiche le modèle actif, le mode local ou l'erreur assainie (sans jamais exposer de clé API).
- **Tolérance JSON** : les réponses LLM renvoyées sous forme de liste JSON sont gérées sans erreur.
- **Benchmark de fiabilité** : corpus de 15 programmes Python (10 bogués, 5 corrects) dans `backend/benchmark/`.

---

## 6. EXPÉRIENCE UTILISATEUR & INTERFACE WEB

- **Direction artistique** : thème sombre **obsidienne / charbon** (`#0c0f0e` / `#151a17`), contrastes **blanc cassé** (`#eef2ef`) et accent **vert menthe** (`#43e096`).
- **Navigation** : Tableau de bord, Mes projets, Analyse des exigences, Code Intelligence, Laboratoire de tests, Diagnostics, Mémoire IA, Rapports, Assistant TESTORA, Paramètres.
- **Tableau de bord** :
  - 6 cartes indicateurs cliquables (chacune ouvre directement son espace de gestion),
  - graphique combiné de tendance des exécutions, anneau de répartition des tests, barres de couverture et gravités,
  - liste des dernières revues cliquables et accès rapide 2×2,
  - **icône flottante** de l'Assistant TESTORA en bas à droite.
- **Simplicité & clarté** : suppression des blocs techniques destinés au développeur de l'agent, regroupement des doublons (`×N`), textes en français clair, import de projet `.zip` par glisser-déposer.

---

## 7. SÉCURITÉ, CONFIDENTIALITÉ & CONFORMITÉ

- Authentification par session opaque hachée (SHA-256) et isolation des projets par propriétaire (`owner_id`).
- Mots de passe hachés (`PBKDF2-SHA256`), vérification d'e-mail requise hors mode local.
- Contrôle d'accès aux chemins par `Path.is_relative_to`.
- Exécution isolée Docker par défaut (sans réseau, sans secrets, lecture seule, limites ressources).
- Import `.zip` sécurisé (taille et nombre d'entrées limités, retrait du dossier racine unique, exclusion `.env`/clés/liens symboliques).
- Tests automatisés isolés en mémoire et workspace temporaire (`backend/tests/conftest.py`).
- Pour une mise en ligne publique : désactiver `AUTH_LOCAL_MODE`, configurer SMTP et Google OAuth, activer Docker (`TESTORA_RUNNER_MODE=docker`), restreindre CORS au domaine public et utiliser HTTPS.

---

## 8. STACK TECHNIQUE

| Couche | Technologies |
|---|---|
| Backend / Agent | Python 3.14, FastAPI, SQLAlchemy, httpx, pypdf, python-docx |
| Exécution & isolation | Pytest, `pytest-json-report`, Docker (mode par défaut), PHPUnit/Pest (projets PHP) |
| Frontend Web | Next.js 15, React 18, TypeScript, CSS design system sur mesure |
| Extensions IDE | TypeScript, VS Code Extension API |
| Base de données | SQLite (MVP), compatible PostgreSQL |
| IA | Gemini API, Ollama local, endpoints OpenAI-compatibles |

---

## 9. VÉRIFICATION & ÉTAT DES TESTS

- Suite automatisée : `py -m pytest backend/tests -q` → **37 passed, 0 failed** (auth, isolation, e2e, AST, génération avec retry, boucle d'agent, correctif prouvé sur copie isolée, runner local/Docker, fournisseurs LLM, intentions).
- Build Web : `npm --prefix web run build` → réussi (`exit code 0`).
- **Reste à finaliser pour la mise en production / exposition externe** :
  1. Configurer SMTP (`SMTP_HOST`, `SMTP_FROM`) et désactiver `AUTH_LOCAL_MODE`.
  2. Renseigner `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` pour activer Google OAuth.
  3. Démarrer Docker en mode `TESTORA_RUNNER_MODE=docker` et configurer CORS / `NEXT_PUBLIC_API_BASE` sur le domaine public.
  4. Lancer le benchmark des 15 programmes avec un vrai modèle IA et publier les résultats mesurés dans `README.md`.

**TESTORA : Codez avec confiance. Testez avec intelligence.**
