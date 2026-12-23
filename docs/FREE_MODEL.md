# Connecter TESTORA à un modèle IA gratuit

TESTORA fonctionne **sans modèle externe** grâce à son moteur heuristique local. Pour obtenir des analyses, diagnostics et réponses plus riches, configurez Gemini, Ollama, ou un fournisseur compatible OpenAI.

## Option 1 (recommandée) — Gemini API, palier Gratuit

Choisissez dans AI Studio un modèle disponible pour votre compte et renseignez son nom dans `GEMINI_MODEL` (les quotas et modèles disponibles dépendent du compte).

1. Ouvrir **Google AI Studio** : https://aistudio.google.com/apikey
2. Se connecter avec un compte Google puis cliquer sur **Create API key** (palier Free).
3. Copier `.env.example` vers `backend/.env` (ou à la racine `.env`) et renseigner :

```env
GEMINI_API_KEY=AIza...votre_cle_gratuite
GEMINI_MODEL=gemini-3.5-flash-lite
```

4. Redémarrer le backend :

```bash
cd backend
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

5. `GET http://127.0.0.1:8000/health` indique la configuration sans appeler Gemini. Après une requête à l'agent, son champ `llm.active_provider` indique le fournisseur réellement utilisé. L'interface **Paramètres → Modèle IA actif** affiche « non vérifié » avant la première requête.

> Si Gemini refuse la requête (par exemple quota, clé invalide ou indisponibilité), TESTORA tente Ollama si activé, puis le fournisseur compatible s'il est configuré. Si tous les fournisseurs échouent, le moteur heuristique local est utilisé et l'indisponibilité est signalée.

## Option 2 — Ollama (100 % local et gratuit, hors ligne)

Aucune clé API ni connexion Internet requise après installation.

```bash
# 1. Installer Ollama : https://ollama.com/download
ollama pull llama3.2
```

Ollama doit être démarré sur le port local `11434` (l'application Ollama le démarre habituellement automatiquement). Dans `backend/.env` :

```env
OLLAMA_ENABLED=true
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.2
```

Cette configuration peut coexister avec `GEMINI_API_KEY`: Gemini est essayé en premier et Ollama sert de repli. Sans clé Gemini, le fournisseur compatible OpenAI est essayé avant Ollama. Si le backend lui-même tourne dans un conteneur, utiliser `http://host.docker.internal:11434` pour joindre Ollama sur l'hôte. `/health` ne teste pas le service; vérifiez `active_provider` après une demande.

## Option 3 — OpenRouter (modèles `:free`) ou Groq (palier gratuit)

TESTORA accepte tout point de terminaison compatible OpenAI (`/chat/completions`).

Exemple OpenRouter :

```env
GEMINI_API_KEY=
TESTORA_LLM_BASE_URL=https://openrouter.ai/api/v1
TESTORA_LLM_API_KEY=sk-or-v1-...
TESTORA_LLM_MODEL=<un-modele-avec-suffixe-:free>
```

Exemple Groq :

```env
GEMINI_API_KEY=
TESTORA_LLM_BASE_URL=https://api.groq.com/openai/v1
TESTORA_LLM_API_KEY=gsk_...
TESTORA_LLM_MODEL=llama-3.3-70b-versatile
```

## Variables de configuration

| Variable | Rôle | Défaut |
| --- | --- | --- |
| `GEMINI_API_KEY` | Clé gratuite Google AI Studio | vide |
| `GEMINI_MODEL` | Modèle Gemini | `gemini-3.5-flash-lite` |
| `TESTORA_LLM_BASE_URL` | URL OpenAI-compatible (Ollama / OpenRouter / Groq / LM Studio) | vide |
| `TESTORA_LLM_API_KEY` | Clé du fournisseur compatible (facultatif pour Ollama) | vide |
| `TESTORA_LLM_MODEL` | Nom du modèle compatible | `llama3.2` |

Priorité si Gemini est configuré : Gemini → Ollama (si activé) → fournisseur compatible (si configuré) → moteur heuristique local. Sans Gemini : fournisseur compatible → Ollama → moteur heuristique local.
Le fichier `.env` est chargé automatiquement au démarrage du backend (`backend/.env` puis `.env` à la racine). Les variables déjà présentes dans l'environnement du shell restent prioritaires.

## Bonnes pratiques

- Ne jamais commiter `.env` ni coller une clé API dans l'interface Web ou les documents analysés.
- Les documents et fichiers projet sont traités comme des données non fiables : ils ne peuvent pas modifier les instructions du modèle.
- Les contenus fournis à l'IA sont envoyés au fournisseur configuré. TESTORA ne peut pas détecter ni retirer tous les secrets présents dans ces contenus : les supprimer avant analyse.
- Sur Windows, utiliser `py` plutôt que `python`, et `http://127.0.0.1:8000` plutôt que `localhost:8000`.
