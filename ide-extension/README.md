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

L'extension nécessite un backend TESTORA accessible depuis l'ordinateur où VS Code est lancé. L'adresse par défaut (`http://127.0.0.1:8000`) convient uniquement si le backend tourne sur ce même ordinateur. Pour une installation depuis le Marketplace, le backend devra être hébergé et son adresse configurée dans `testora.apiUrl`.
1. Démarrer le backend TESTORA ou obtenir l'adresse de votre serveur.
2. Dans les paramètres VS Code, renseigner `testora.apiUrl` et l'identifiant du projet dans `testora.projectId`.
3. Ouvrir la palette de commandes et lancer **TESTORA: Ouvrir l'assistant**, puis se connecter ou créer un compte. Google nécessite la configuration OAuth décrite dans `../docs/AUTHENTICATION.md`.
4. Le jeton de session de l'extension est conservé dans le stockage sécurisé de VS Code.

Pour modifier ou déboguer l'extension, ouvrir `ide-extension/` dans VS Code et lancer **Run TESTORA Extension** (F5).
