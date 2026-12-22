# CAHIER DES CHARGES OFFICIEL — TESTORA (v1.0)

## Agent intelligent multiplateforme d'assurance qualité logicielle

**Version :** 1.0 — Document de référence  
**Statut :** Projet proposé pour un hackathon, avec ambition de développement professionnel  
**Domaine :** Génie logiciel — Intelligence artificielle — Assurance qualité logicielle  
**Type de solution :** Agent IA autonome à autonomie contrôlée  
**Plateformes :** Application Web + Extensions IDE  
**Éditeurs ciblés :** Visual Studio Code et VSCodium  
**Langage principal :** Python  
**Langage de développement des extensions :** TypeScript

> **Évolution fonctionnelle (demande utilisateur) :** l'agent fonctionne désormais en **mode autonome complet**, sans demander de validations interactives à l'utilisateur. Les clauses « autonomie contrôlée / validation humaine » ci-dessous sont remplacées par : exécution automatique de l'analyse, de la génération/exécution des tests, du diagnostic multi-technologies, de la mémoire auto-validée et du rapport. Les garde-fous techniques restent en vigueur : aucun changement du code source du projet, exécution cantonnée au workspace TESTORA ou au `source_path`, jamais en production, secrets exclus et fichiers traités comme données non fiables.

---

## 1. PRÉSENTATION GÉNÉRALE

### 1.1. Nom du projet
TESTORA.

### 1.2. Description du projet
TESTORA est un agent intelligent spécialisé dans l'assurance qualité logicielle (Software Quality Assurance).

Sa mission est d'accompagner les étudiants, développeurs et équipes informatiques dans la conception, l'analyse, la vérification et l'amélioration de leurs applications.

Grâce à l'intelligence artificielle, TESTORA est capable de comprendre un cahier des charges, d'analyser les exigences fonctionnelles et non fonctionnelles, d'examiner le code source, d'identifier les risques, de concevoir des scénarios de tests, de générer des scripts de tests compatibles avec les technologies utilisées et de les exécuter dans un environnement contrôlé.

L'agent dispose également d'une mémoire technique persistante qui lui permet de conserver les erreurs rencontrées, de reconnaître les problèmes récurrentes et de réutiliser les solutions précédemment validées.

TESTORA est accessible depuis deux environnements complémentaires :
- Une plateforme Web permettant de gérer les projets, consulter les analyses, administrer les tests et suivre la qualité des applications.
- Des extensions intégrées directement dans les éditeurs Visual Studio Code et VSCodium permettant au développeur d'interagir avec l'agent sans quitter son environnement de programmation.

Les deux environnements reposent sur un moteur intelligent commun.

### 1.3. Vision
Faire de TESTORA un compagnon intelligent de référence pour l'assurance qualité logicielle, capable d'accompagner les développeurs tout au long du cycle de développement de leurs applications.

### 1.4. Mission
Rendre les tests logiciels plus intelligents, accessibles, automatisés, compréhensibles et continuellement améliorés grâce à l'intelligence artificielle.

### 1.5. Signature proposée
**TESTORA — Codez avec confiance. Testez avec intelligence.**

---

## 2. PROBLÉMATIQUE

Difficultés ciblées :
1. Les tests sont parfois négligés par manque de temps.
2. La conception des scénarios de tests nécessite des connaissances spécifiques.
3. Certaines erreurs passent inaperçues pendant le développement.
4. Les développeurs rencontrent régulièrement les mêmes problèmes.
5. L'analyse des résultats des tests peut être difficile pour les débutants.
6. Les outils classiques ne relient pas toujours les exigences du cahier des charges aux tests réalisés.
7. Les développeurs doivent souvent quitter leur environnement de programmation pour utiliser différents outils de vérification.
8. Les équipes ont parfois du mal à suivre l'évolution de la qualité de leurs applications.

### 2.1. Solution proposée
TESTORA centralise les principales opérations d'assurance qualité logicielle via un agent IA capable de planifier, utiliser des outils spécialisés, exécuter des vérifications autorisées, interpréter les résultats et conserver les connaissances acquises.

---

## 3. OBJECTIFS DU PROJET

### 3.1. Objectif général
Développer un agent intelligent multiplateforme capable d'automatiser et d'améliorer les processus de conception et de vérification des tests logiciels.

### 3.2. Objectifs spécifiques
- Analyser automatiquement les cahiers des charges.
- Identifier les exigences fonctionnelles et non fonctionnelles.
- Comprendre la structure des projets informatiques.
- Examiner le code source.
- Détecter les anomalies potentielles.
- Identifier les risques liés aux fonctionnalités.
- Générer des scénarios de tests pertinents.
- Générer des scripts de tests compatibles avec les projets.
- Exécuter les tests dans des environnements contrôlés.
- Diagnostiquer les erreurs détectées.
- Proposer des corrections explicables.
- Conserver une mémoire technique des erreurs récurrentes.
- Relier les exigences aux tests et aux résultats.
- Produire des rapports de qualité.
- Permettre une interaction directe avec l'agent depuis les éditeurs de code.
- Synchroniser les projets et les historiques entre TESTORA Web et TESTORA IDE.

---

## 4. ARCHITECTURE GÉNÉRALE DU PRODUIT

### 4.1. TESTORA Web
Plateforme centrale de gestion et supervision : projets, cahiers des charges, fichiers sources, analyses, scénarios, exécutions, diagnostics, mémoire technique, rapports, permissions, historique.

### 4.2. TESTORA IDE
Extension pour VS Code et VSCodium : dialogue agent, analyse projet/fichier, diagnostics dans l'éditeur, génération/exécution tests, corrections proposées (avec validation), mémoire, rapports, synchronisation Web.

### 4.3. TESTORA Central Engine
Cerveau du produit : orchestrateur IA, analyse exigences, analyse code, planification tests, génération tests, exécution, diagnostic, mémoire intelligente, gestion projets, rapports. Services communs aux deux interfaces.

### 4.4. TESTORA Local Bridge
Service local sécurisé entre extensions IDE et ressources locales : accès aux fichiers autorisés, transmission contexte, exécution locale, récupération résultats, permissions, communications locales sécurisées.

---

## 5. MODULES FONCTIONNELS

### MODULE 1 — TESTORA ANALYST
Analyse cahiers des charges (PDF/DOCX/TXT/MD), extraction exigences fonctionnelles/non fonctionnelles, fonctionnalités, contraintes, ambiguïtés, manques, contradictions, structuration et IDs uniques. Demande des précisions si incomplet.

### MODULE 2 — TESTORA CODE INTELLIGENCE
Analyse structure, langages/frameworks, fonctions/composants, AST, erreurs potentielles, mauvaises pratiques, zones peu testées, dépendances, comparaison exigences/code. Distingue erreur certaine / risque / recommandation.

### MODULE 3 — TESTORA TEST DESIGNER
Tests : fonctionnels, unitaires, intégration, négatifs, validation données, valeurs limites, régression, compatibilité, sécurité de 1er niveau, performance adaptée.
Chaque scénario : ID, nom, exigence, fonctionnalité, préconditions, données, étapes, résultat attendu, priorité, statut.

### MODULE 4 — TESTORA EXECUTOR
Détection outils, exécution (unitaires/intégration/web), collecte résultats/traces, comparaison attendu/obtenu, gestion statuts, historique. Technologies initiales : Pytest, Playwright. Exécution en environnement contrôlé (restrictions fichiers/réseau/ressources/durée). Aucune exécution en prod sans autorisation explicite.

### MODULE 5 — TESTORA DIAGNOSTIC
Analyse erreurs/traces, fichiers concernés, causes probables, classification, gravité (Critique/Élevée/Moyenne/Faible/Information), explication pédagogique, propositions/correctifs consultables, comparaison avant/après. Signale clairement les hypothèses.

### MODULE 6 — TESTORA MEMORY
Mémoire technique persistante : erreurs, contexte, fichiers, solutions proposées/validées, reconnaissance similarités, récurrences, recherche, recommandations, mémoire par projet.
Entrée : ID, type, description, langage, fichier, contexte, cause, solution proposée, validée ou non, occurrences, dates, historique.
Règle : une correction n'est validée qu'après approbation et vérification.

### MODULE 7 — TESTORA QUALITY REPORT
Indicateurs : exigences identifiées/couvertes, tests générés/exécutés/réussis/échoués/non exécutés, anomalies par gravité, historique, évolution couverture. Tableau de bord, rapports détaillés, export PDF, comparaison versions. Couverture calculée sur exigences liées à des tests.

### MODULE 8 — TESTORA COPILOT
Interface conversationnelle contextuelle (analyse projet/module, génération tests, diagnostic, mémoire, comparaison versions, rapport, explications pédagogiques).

---

## 6. FONCTIONNALITÉS SPÉCIFIQUES À TESTORA IDE
- Panneau latéral (chat, analyses, tests, diagnostics, mémoire, rapports, statut connexion).
- Analyse fichier ouvert / projet (contexte minimal nécessaire).
- Diagnostics éditeur (fichier + emplacement).
- Propositions de correction avec aperçu et diff, application uniquement après validation explicite.
- Génération tests depuis sélection (fonction/fichier/module).
- Exécution tests et affichage résultats dans l'éditeur.
- Synchronisation Web/IDE (projets, exigences, scénarios, résultats, anomalies, mémoire, rapports).
- Commandes : Ouvrir assistant, Analyser fichier/projet, Générer tests, Exécuter tests, Diagnostiquer erreurs, Consulter mémoire, Générer rapport, Synchroniser projet.

---

## 7. SYSTÈME D'INTELLIGENCE ARTIFICIELLE

### 7.1. Principe
Agent orchestrateur : comprendre, planifier, sélectionner outils, interpréter résultats, décider prochaines étapes autorisées (pas un simple chatbot).

### 7.2. Architecture agentique
Outils/compétences : analyse documentaire, analyse syntaxique, lecture projet, génération scénarios/scripts, exécution tests, diagnostic, recherche/enregistrement mémoire, génération rapports. Composants séparés possibles, sans obligation d'agents autonomes multiples.

### 7.3. Cycle opérationnel
1. Réception demande 2. Compréhension contexte 3. Collecte infos autorisées 4. Identification objectif 5. Plan 6. Sélection outils 7. Exécution autorisée 8. Analyse résultats 9. Adaptation 10. Enregistrement connaissances 11. Présentation résultats (avec résumé explicable).

### 7.4. Modèle IA
Gemini API pour v1, avec couche d'abstraction pour autres fournisseurs.

### 7.5. Limites IA
Distinguer : erreurs confirmées, anomalies probables, risques, recommandations, informations insuffisantes. Ne jamais présenter une supposition comme certitude.

---

## 8. AUTONOMIE ET CONTRÔLE HUMAIN (autonomie contrôlée)

### Actions autonomes autorisées
Lecture fichiers autorisés, analyse code/exigences, génération scénarios/scripts (espace dédié), consultation mémoire, diagnostic, rapports, exécution tests en environnement préalablement autorisé.

### Actions soumises à validation
Modification code existant, application correctif, suppression fichiers, modification configs sensibles, installation dépendances, opérations DB réelles, services externes, opérations à risque.

**Principe : TESTORA peut recommander et préparer une correction, mais le développeur reste maître de son code.**

---

## 9. ARCHITECTURE TECHNIQUE

| Composant | Technologie |
|---|---|
| Langage principal agent | Python |
| Backend | FastAPI |
| Frontend Web | Next.js |
| Langage frontend | TypeScript |
| Extensions IDE | TypeScript |
| IA | Gemini API |
| Analyse syntaxique | AST et Tree-sitter |
| Tests Python | Pytest |
| Tests Web | Playwright |
| Base de données MVP | SQLite |
| Base de données évolutive | PostgreSQL |
| Communication | REST API et WebSocket |
| Exécution isolée | Docker |
| Gestion des versions | Git |

Couches : Interfaces (Web/VS Code/VSCodium) → Communication (API, sessions, auth, sync, Local Bridge) → Intelligence (orchestrateur + modules) → Exécution (runner, isolation, résultats, permissions) → Stockage (projets, exigences, tests, résultats, anomalies, mémoire, historique).

Principe : logique métier centralisée dans le moteur; Local Bridge pour accès poste dev.

---

## 10. SÉCURITÉ ET CONFIDENTIALITÉ
Auth, permissions, protection clés API, chiffrement communications, contrôle fichiers accessibles, protection accès non autorisés, isolation exécution, limitation ressources, journalisation, protection injections d'instructions, exclusion secrets des transmissions IA, suppression données projet. Documents/fichiers traités comme données non fiables. Configuration confidentialité pour données envoyées au fournisseur IA externe.

---

## 11. EXPÉRIENCE UTILISATEUR ET INTERFACE
Palette : Bleu nuit (principal), Bleu électrique (IA/interaction), Blanc, Gris, Vert (succès), Rouge (critique), Orange (avertissements).
Navigation Web : Tableau de bord, Mes projets, Analyse des exigences, Code Intelligence, Laboratoire de tests, Diagnostics, Mémoire IA, Rapports, Assistant TESTORA, Paramètres.
IDE : interface compacte, claire, diagnostics non intrusifs.

---

## 12. GESTION DES UTILISATEURS
Profils MVP : Étudiant, Développeur, Équipe projet, Administrateur. Collaboration avancée/rôles détaillés après MVP.

---

## 13. EXIGENCES NON FONCTIONNELLES
Performance (réponse rapide, async, progression), Fiabilité (cohérence, gestion erreurs, historique, reprise), Maintenabilité (modulaire, documenté, tests auto), Évolutivité (langages, éditeurs, fournisseurs IA, moteurs tests), Accessibilité (compréhensible, pédagogique, cohérence Web/IDE).

---

## 14. PÉRIMÈTRE MVP (HACKATHON)
P0 : création projet, import cahier des charges, analyse exigences IA, import projet code, analyse fichiers Python, génération scénarios, génération scripts Pytest, exécution réelle tests, diagnostic échecs, mémoire persistante erreurs, rapports, interface conversationnelle, plateforme Web, extension VS Code, compatibilité VSCodium, synchronisation Web/IDE.
P2 (plus tard) : sécurité avancée, nombreux langages, CI/CD, collaboration avancée.

Limites MVP : Python en profondeur, Pytest premier moteur, Playwright optionnel, base extension commune VS Code/VSCodium, modifications code sous validation humaine.

---

## 15. SCÉNARIO OFFICIEL DE DÉMONSTRATION
1. Création projet + import CDC sur Web → extraction exigences.
2. Ouverture projet dans VS Code/VSCodium → connexion moteur.
3. Demande génération tests module inscription → scénarios liés aux exigences.
4. Génération scripts + exécution autorisée → résultats réels.
5. Échec test → diagnostic + cause probable + proposition correction.
6. Mémoire retrouve erreur similaire → solution validée précédente.
7. Synchronisation Web → résultats/anomalies/historique visibles.
8. Rapport final (couverture exigences, tests, anomalies, risques).

---

## 16. INDICATEURS DE RÉUSSITE
Extraction exigences correcte (cas de référence), pertinence scénarios, exécution réelle tests, précision diagnostics, rappel erreurs enregistrées, cohérence Web/IDE, stabilité extensions, sécurité opérations, clarté rapports. Évaluation IA sur cas de référence préparés.

---

## 17. FEUILLE DE ROUTE
Phase 0 Préparation ; Phase 1 TESTORA CORE (FastAPI, orchestrateur, Gemini, projets, mémoire initiale) ; Phase 2 Intelligence (doc, code Python, scénarios, scripts, diagnostic) ; Phase 3 Exécution/mémoire (Pytest, sandbox, résultats, erreurs récurrentes) ; Phase 4 Web (dashboard, projets, chat, résultats, rapports) ; Phase 5 IDE (extension TS, panneau, bridge, analyse, diagnostics, tests) ; Phase 6 Compat/sync (VS Code+VSCodium, sync, sécurité) ; Phase 7 Finalisation (E2E, fixes, doc, démo).

---

## 18. PERSPECTIVES D'ÉVOLUTION
TESTORA PRO (tests avancés, sécu approfondie, équipes, rapports pro, GitHub/GitLab). TESTORA MULTI-LANGUAGE (JS/TS/Java/PHP/C/C++/C#/Go...). TESTORA ECOSYSTEM (JetBrains, CI/CD, agents spécialisés, analyse continue, qualité centralisée, collaboration avancée).

---

## 19. PRINCIPES FONDAMENTAUX
1. Agent IA, pas simple chatbot. 2. Moteur intelligent commun. 3. Comprendre avant recommander. 4. Tests vérifiables/exécutables. 5. Mémoire = connaissances techniques utiles. 6. Reconnaissance erreurs déjà vues. 7. Modifs code sous validation humaine. 8. Résultats traçables. 9. Sécurité/confidentialité by design. 10. MVP réellement fonctionnel avant d'élargir.

---

## 20. CONCLUSION
TESTORA vise à transformer l'assurance qualité logicielle via IA + analyse code + génération/exécution tests + diagnostic explicatif + mémoire persistante, en Web et dans l'IDE. Le développeur reste maître de son code.

**TESTORA : Codez avec confiance. Testez avec intelligence.**
