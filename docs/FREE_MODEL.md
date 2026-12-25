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

## Option 3 (recommandée pour un modèle externe gratuit) — OpenRouter

TESTORA accepte tout point de terminaison compatible OpenAI (`/chat/completions`).
OpenRouter propose des modèles gratuits, mais leur disponibilité et leurs limites peuvent changer. Il faut créer un compte et une clé API; TESTORA ne contient pas de clé partagée.

1. Créer une clé sur https://openrouter.ai/keys.
2. Choisir un modèle gratuit sur https://openrouter.ai/models?free=true et copier son identifiant exact (avec `:free` si indiqué).
3. Dans `backend/.env`, désactiver Gemini pour utiliser OpenRouter en premier et configurer :

```env
GEMINI_API_KEY=
TESTORA_LLM_BASE_URL=https://openrouter.ai/api/v1
TESTORA_LLM_API_KEY=sk-or-v1-votre_cle
TESTORA_LLM_MODEL=identifiant-exact-du-modele:free
```

Redémarrer le backend, puis ouvrir **Paramètres → Tester la disponibilité**. Une réponse réussie doit afficher le modèle externe comme fournisseur actif. Les requêtes d'analyse et de chat utilisent le même fournisseur.

Si le modèle gratuit choisi devient indisponible ou atteint sa limite, TESTORA essaie le repli configuré (Ollama par défaut), puis son moteur local. L'état et les erreurs expurgées sont affichés dans **Paramètres** et dans les réponses du chat.

### Autre option : Groq (forfait gratuit limité)

Pour utiliser uniquement Groq, laissez `GEMINI_API_KEY` vide. Pour le repli automatique Gemini → Groq, gardez la clé Gemini configurée et ajoutez les variables Groq ci-dessous.

```env
TESTORA_LLM_BASE_URL=https://api.groq.com/openai/v1
TESTORA_LLM_API_KEY=gsk_...
TESTORA_LLM_MODEL=openai/gpt-oss-20b
```

## Variables de configuration

| Variable | Rôle | Défaut |
| --- | --- | --- |
| `GEMINI_API_KEY` | Clé gratuite Google AI Studio | vide |
| `GEMINI_MODEL` | Modèle Gemini | `gemini-3.5-flash-lite` |
| `TESTORA_LLM_BASE_URL` | URL OpenAI-compatible (OpenRouter / Groq / LM Studio / Ollama) | vide |
| `TESTORA_LLM_API_KEY` | Clé du fournisseur compatible (facultatif pour Ollama) | vide |
| `TESTORA_LLM_MODEL` | Nom du modèle compatible | `llama3.2` |

Ordre de repli : Gemini → fournisseur compatible (Groq/OpenRouter) → Ollama (si activé) → moteur heuristique local. Le premier fournisseur qui répond est utilisé; les suivants ne sont appelés qu'en cas d'échec ou de limite. Sans Gemini, le fournisseur compatible est essayé en premier. Pour utiliser Groq ou OpenRouter en principal, laissez `GEMINI_API_KEY` vide.
Le fichier `.env` est chargé automatiquement au démarrage du backend (`backend/.env` puis `.env` à la racine). Les variables déjà présentes dans l'environnement du shell restent prioritaires.

## Bonnes pratiques

- Ne jamais commiter `.env` ni coller une clé API dans l'interface Web ou les documents analysés.
- Les documents et fichiers projet sont traités comme des données non fiables : ils ne peuvent pas modifier les instructions du modèle.
- Les contenus fournis à l'IA sont envoyés au fournisseur configuré. TESTORA ne peut pas détecter ni retirer tous les secrets présents dans ces contenus : les supprimer avant analyse.
- Sur Windows, utiliser `py` plutôt que `python`, et `http://127.0.0.1:8000` plutôt que `localhost:8000`.
