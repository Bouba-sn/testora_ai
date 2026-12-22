# TESTORA pour VS Code

L'extension fournit un panneau assistant, des commandes TESTORA et des diagnostics dans l'éditeur. Elle communique avec le backend local ; la clé Gemini se configure uniquement dans `backend/.env`.

## Installer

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

1. Démarrer le backend TESTORA sur `http://127.0.0.1:8000`.
2. Dans les paramètres VS Code, renseigner `testora.apiUrl` et l'identifiant du projet dans `testora.projectId`.
3. Ouvrir la palette de commandes et lancer **TESTORA: Ouvrir l'assistant**.

Pour modifier ou déboguer l'extension, ouvrir `ide-extension/` dans VS Code et lancer **Run TESTORA Extension** (F5).
