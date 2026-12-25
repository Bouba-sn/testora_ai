# TESTORA pour VS Code

L'extension fournit un panneau assistant, des commandes TESTORA et des diagnostics dans l'éditeur. Elle communique avec le backend local ; la clé Gemini se configure uniquement dans `backend/.env`.

## Installer

Une fois publiée, l'extension pourra être installée en recherchant **TESTORA** dans l'onglet Extensions de VS Code.

Depuis ce dossier, exécuter :

```bash
npm install
npm run compile
npm run package
```

Installer ensuite `testora-ide-0.1.0.vsix` avec la commande :

```bash
code --install-extension testora-ide-0.1.0.vsix
```

On peut aussi utiliser la palette de commandes VS Code : **Extensions: Install from VSIX...**.

## Configurer

Le backend tourne sur l'ordinateur où VS Code est lancé. L'extension peut le démarrer et l'arrêter depuis la palette de commandes.

1. Installer les dépendances du backend dans le dépôt TESTORA :

   ```powershell
   cd backend
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Dans les paramètres VS Code, définir `testora.backendPath` sur le dossier `backend` (celui qui contient `app/main.py`). Si le dépôt TESTORA est ouvert comme workspace, le dossier est détecté automatiquement.
3. Laisser `testora.apiUrl` à `http://127.0.0.1:8000`. La palette de commandes propose **TESTORA: Démarrer le backend local** et **TESTORA: Arrêter le backend local**. Pour le démarrer à l'activation de TESTORA, activer `testora.autoStartBackend`.
4. Configurer `backend/.env` si nécessaire. Docker est requis par défaut pour exécuter les tests isolés; pour du développement sur du code de confiance uniquement, `TESTORA_RUNNER_MODE=local` peut être configuré explicitement.
5. Lancer **TESTORA: Ouvrir l'assistant**, puis se connecter ou créer un compte. Google nécessite la configuration OAuth décrite dans `../docs/AUTHENTICATION.md`.

Le processus démarré par l'extension est arrêté à la fermeture de VS Code. Un backend déjà démarré n'est pas dupliqué ni arrêté par l'extension. Le jeton de session reste dans le stockage sécurisé de VS Code.

Pour modifier ou déboguer l'extension, ouvrir `ide-extension/` dans VS Code et lancer **Run TESTORA Extension** (F5).
