# Connecter TESTORA à un modèle IA gratuit

TESTORA fonctionne **sans modèle externe** grâce à son moteur heuristique local. Pour obtenir des analyses, diagnostics et réponses plus riches, connectez **un** modèle gratuit ci-dessous. Aucune carte bancaire n'est nécessaire.

## Option 1 (recommandée) — Gemini API, palier Gratuit

Le modèle `gemini-3.5-flash-lite` est disponible sur le **Free Tier** de l'API Gemini (input/output gratuits, quotas journaliers propres au compte ; consulter le tableau de bord des limites).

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

5. Vérifier : `GET http://127.0.0.1:8000/health` doit retourner
   `"llm": {"provider": "gemini:gemini-3.5-flash-lite", "enabled": true}`.
  Dans l'interface Web → **Paramètres → Modèle IA actif**, le badge affiche le modèle connecté.

> Si la clé est invalide ou le quota atteint, TESTORA bascule automatiquement sur le moteur local : aucune erreur bloquante.

## Option 2 — Ollama (100 % local et gratuit, hors ligne)

Aucune clé API ni connexion Internet requise après installation.

```bash
# 1. Installer Ollama : https://ollama.com/download
ollama pull llama3.2
ollama serve
```

Dans `backend/.env` :

```env
GEMINI_API_KEY=
TESTORA_LLM_BASE_URL=http://127.0.0.1:11434/v1
TESTORA_LLM_MODEL=llama3.2
```

Redémarrer le backend. `/health` affiche `openai-compatible:llama3.2`.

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

Priorité : `GEMINI_API_KEY` > `TESTORA_LLM_BASE_URL` > moteur heuristique local.
Le fichier `.env` est chargé automatiquement au démarrage du backend (`backend/.env` puis `.env` à la racine). Les variables déjà présentes dans l'environnement du shell restent prioritaires.

## Bonnes pratiques

- Ne jamais commiter `.env` ni coller une clé API dans l'interface Web ou les documents analysés.
- Les documents et fichiers projet sont traités comme des données non fiables : ils ne peuvent pas modifier les instructions du modèle.
- Sur Windows, utiliser `py` plutôt que `python`, et `http://127.0.0.1:8000` plutôt que `localhost:8000`.
