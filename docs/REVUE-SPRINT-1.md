# 🔁 Revue de sprint — Équipe 06 (Climature) — Sprint n° 1

> **SAÉ 3.01 « Climat & Cultures »** — une fiche par revue (J3 et J4). À conserver dans le dépôt Git.

- **Période :** du 09/11/2026 (semaine 46) au 01/12/2026 (fin prévue en semaine 48, rendu décalé au 01/12)
- **Présents :**  [5] 
  - pôle DEV : Sabrinah, Hakîm 
  - pôle DATA : Arthy, Amir, Jade 
  - Aaron a quitté le BUT en cours de projet, ne fait plus partie de l'équipe

## 1. Objectifs prévus pour ce sprint
- **Pôle DEV :**
  - mettre en place le squelette de l'application Flask (architecture MVC) et la connexion à la base MySQL d'AlwaysData ;
  - réaliser le client de l'API Open-Meteo conforme au contrat d'interface (partie A), avec son cache ;
  - tester le client API selon le plan de tests de la conception DEV ;
  - déployer l'application sur AlwaysData.
- **Pôle DATA :**
  - réaliser le module de calcul des indicateurs conforme au contrat d'interface (partie C), avec ses tests ;
  - écrire le script de création de la base (schéma en étoile) et enregistrer les résultats dans `Fact_Indicateur` ;
  - rédiger la conception RGPD ;
  - fournir à DEV la ligne d'appel du module de calcul.
- **En commun :** on choisit une commune → on voit un indicateur réel, en ligne. DEV intègre le module de calcul de DATA ; MVP déployé sur AlwaysData ; fiche de revue de sprint ; tag `jalon-3`.

## 2. Réalisé

**💻 Pôle DEV**
- Fait :
  - **Squelette Flask MVC** : `app.py` (point d'entrée), `config.py` (paramètres lus dans `.env`), `wsgi.py` (déploiement), connexion SQLAlchemy/PyMySQL à la base `sae_301` (`models/db.py`). Fichier `.env.example` fourni à l'équipe, `.env` exclu de Git.
  - **Client API Open-Meteo** (`models/client_api.py`) :
    - vérification des entrées (code INSEE, modèle, horizon) avant tout appel réseau ;
    - 7 modèles climatiques et 4 horizons (référence 1991-2020, 2030, 2040, 2050) ;
    - lecture des coordonnées de la commune dans `Dim_Commune` ;
    - délai maximal de 20 s et 2 nouvelles tentatives (seulement sur délai dépassé, coupure réseau, HTTP 429 ou 5xx) ;
    - conversion au format du contrat (partie A) : une valeur manquante reste `null`, jamais 0 ; pluie négative et dates en double rejetées ;
    - message clair à l'utilisateur en cas d'indisponibilité.
  - **Cache des séries** (`models/cache.py`) : fichiers JSON gardés 24 h, taille plafonnée à 20 Mo (suppression des plus anciens), clés vérifiées (pas de nom de fichier dangereux), écriture atomique (jamais de JSON à moitié écrit). Données publiques uniquement, donc non concerné par le RGPD.
  - **Tests** :
    - `tests/test_client_api.py` : 12 cas avec réponses simulées, sans réseau ni base, tous réussis ;
    - `tests/test_cache.py` : 7 cas (cache vide, lecture et écriture, code INSEE commençant par 0, expiration, fichier abîmé, clés invalides, plafond de taille), tous réussis ;
    - `scripts/essai_client_reel.py` : essai avec le vrai réseau et mesure de la durée.
  - **Échantillon de données** : `scripts/export_echantillon.py` produit une série de Reims (51454), 7 jours d'avril 2049, modèle `MRI_AGCM3_2_S`, au format du contrat (dossier `echantillons/`).
  - **Identifiant de session anonyme** : 32 caractères, cookie signé, HttpOnly, SameSite=Lax, 30 jours (`models/identite.py`, 4 tests).
  - **Écran de sélection** (`controllers/carte.py`) : commune, culture et horizon lus en base (10 communes, 6 cultures, 4 horizons), validation des choix, mise en page d'après les maquettes (`static/css/design.css`).
  - **Intégration de bout en bout** : série (client API et cache) → calcul de DATA → enregistrement → affichage d'un verdict global et de 4 indicateurs.
  - **Déploiement** : application redéployée le 30/11 sur le compte AlwaysData de l'équipe (sae.alwaysdata.net, Python WSGI) ; la page d'accueil s'affiche.
  - **Organisation du dépôt** : tests rangés dans `tests/`, scripts utilitaires dans `scripts/` ; branche `dev` remise à jour à partir de `main`.
- En cours / non fait :
  - redéploiement de la dernière version de `main` sur AlwaysData et essai du parcours complet en ligne ;
  - pages « Connexion » et « Tableau » : « Page en construction ».

**📊 Pôle DATA**
- Fait :
  - **Module de calcul des indicateurs** (`data/calcul_indicateurs.py`), conforme au contrat d'interface v1.4 :
    - 4 indicateurs : jours de gel, degrés-jours de croissance (GDD), jours de stress thermique, bilan hydrique ; et un verdict global de viabilité (le pire des 4 verdicts) ;
    - aucun seuil écrit dans le code : tous lus en base (`Dim_Culture`, `Dim_Commune`, `Dim_Modele`) ;
    - fenêtre du 1ᵉʳ avril au 31 octobre, 4 horizons (référence 1991-2020, 2030, 2040, 2050) ; la valeur est la moyenne par an sur la période ;
    - évapotranspiration calculée par la méthode de Hargreaves-Samani (FAO-56) à partir de la latitude de la commune ;
    - valeurs manquantes ignorées, et erreur `DONNEES_INSUFFISANTES` au-delà de 50 % de jours manquants ; valeurs aberrantes (`t_max` inférieure à `t_min`) ignorées ;
    - les 9 codes d'erreur du contrat, renvoyés sous la forme `{"erreur", "message"}`.
  - **Tests du module** (`data/test_calcul_indicateurs.py`) : 31 tests, tous réussis (code de sortie 0) : cas du contrat avec valeurs calculées à la main, frontières exactes des verdicts, conformité au contrat (champs, types, unités, codes d'erreur).
  - **Preuve de mutation** (`data/preuve_mutation.py`, résultat dans `data/preuve_mutation.txt`) : 13 règles cassées volontairement, 13 détectées par les tests.
  - **Lecture des seuils en base** (`data/acces_base.py`, `data/test_seuils_base.py`) : connexion à la base AlwaysData (identifiants lus dans `.env`) ; 6 tests réussis sur la vraie base, dont « changer un seuil en base change le résultat ».
  - **Chaîne calcul + enregistrement** (`data/chaine.py`, `data/test_chaine.py`) : calcule les 5 résultats d'une série et les enregistre dans `Fact_Indicateur` ; un résultat en erreur n'est jamais enregistré ; 11 tests, et 6 erreurs volontaires sur 6 détectées.
  - **Base de données** (`sql/Script_v3.sql`, `models/db.py`) : schéma en étoile (`Fact_Indicateur`, 6 cultures, 10 communes, 7 modèles et 4 horizons dans les dimensions) ; enregistrement transactionnel (suppression puis insertion en une seule transaction).
  - **Requête en étoile** (`sql/requete_etoile.sql`) : jointure de `Fact_Indicateur` avec `Dim_Commune`, `Dim_Culture`, `Dim_Modele` et `Dim_Temps` (requête 1, exemple Reims / vigne / MRI_AGCM3_2_S) puis synthèse des verdicts par commune, culture, modèle et horizon (requête 2) ; exécutées sur la base AlwaysData le 05/12/2026 : la requête 1 renvoie les 5 lignes de Reims / vigne / 2050 (bilan hydrique, GDD, jours de gel, stress thermique, viabilité).
  - **Contrat d'interface** (`docs/CONTRAT-INTERFACE.md`) : séries (partie A), résultat (B), appel et règles de calcul (C), erreurs (D), structure de `Fact_Indicateur` et RGPD (E), jeu de tests de référence (F) ; versions successives jusqu'à la v1.4 (05/12/2026).
  - **Ligne d'appel pour DEV** (`docs/LIGNE-APPEL-DATA.md`) : le code exact à placer dans `controllers/carte.py`, appliqué par DEV.
  - **Conception RGPD** : données réellement collectées (identifiant de session, choix et résultats), cookie, durées de conservation, droits, CNIL ; mise en accord avec ce que l'application fait.
  - **Plan de continuité et contrôle de l'archive** (`docs/PLAN-CONTINUITE.md`, `scripts/verifier_archive.py`) : avant le tag, le script vérifie qu'aucun secret ni traceur d'adresses web n'est dans le dépôt et que les fichiers cités existent.
- En cours / non fait :
  - conception RGPD : adresse e-mail de contact à renseigner.

**👥 Intégration commune**
- Le client API produit des séries au format du contrat d'interface rédigé par le pôle DATA (mêmes colonnes, même ordre, `null` conservé).
- L'application déployée se connecte à la base MySQL partagée `sae_301`.
- La chaîne complète fonctionne en local : choix d'une commune, d'une culture et d'un horizon → série Open-Meteo (ou cache) → calcul DATA → enregistrement dans `Fact_Indicateur` → affichage.
- Parcours complet vérifié en ligne le 01/12/2026 pendant la démonstration (essai réel sur Reims).

## 3. Démonstration
- Ce qui a été montré : application en ligne sur sae.alwaysdata.net ; lancement des tests ; essai réel sur Reims avec la durée de réponse ; fichier échantillon JSON ; 
- Retour / remarques : application fonctionnelle mais bien évidemment encore à améliorer.

## 4. Obstacles & décisions
- Obstacles rencontrés :
  - changement dans la composition de l'équipe : Aaron (pôle DEV) a quitté le BUT en cours de projet. Le pôle DEV est passé de trois à deux personnes et les tâches ont été redistribuées ;
  - deux mois de blocus : les membres de l'équipe ne se sont pas toujours vus ; la coordination aurait été plus facile en présentiel, mais elle a tout de même été assurée par des appels ;
  - ancien déploiement AlwaysData sur le compte de l'étudiant parti : redéploiement nécessaire sur le compte de l'équipe ;
  - base AlwaysData injoignable depuis les PC de DEV pendant une partie du sprint : résolu, les tests utilisent maintenant la vraie base ;
  - espace disque AlwaysData limité (offre gratuite de 100 Mo, environnement Python du serveur ≈ 52 Mo) ;
  - branches Git désynchronisées (travail poussé sur `main` au lieu de `dev`), avec un conflit de fusion dans `models/db.py`, corrigé ;
  - réponses HTTP 429 d'Open-Meteo depuis le Wi-Fi de l'IUT (toute la promotion partage la même adresse IP) : le test complet a été bloqué ;
  - délai de 5 s trop court : mesuré à 4,1 s (horizon 2050) et 7,6 s (référence 1991-2020) ;
  - le blé tendre sort « non viable » à Bordeaux : la fenêtre unique du 1ᵉʳ avril au 31 octobre compte des chaleurs qui ne le concernent plus ;
  - nom de la base faux dans les fichiers `.env` (`sae_db` au lieu de `sae_301`) ;
  - le contrat v1.3 n'était plus en accord avec le script SQL v3 et le code (type de `id_utilisateur`, chaîne d'enregistrement, effet de la clé de `Fact_Indicateur` sans `id_session`) : repris dans le contrat v1.4 le 05/12.
- Décisions prises :
  - répartition DEV : tâches indépendantes et moins critiques confiées au 2ᵉ développeur ;
  - tests du client API avec des réponses simulées (fonctions injectées en paramètre), pour tester sans réseau ni base ;
  - cache plafonné en taille pour respecter l'espace disque, gardé 24 h : il protège aussi du quota d'Open-Meteo ; pas d'installation superflue sur le serveur ; tests hors du Wi-Fi de l'IUT ;
  - délai de l'API passé à 20 s ;
  - contenu de `dev` remplacé par celui de `main` (ancien travail abandonné retiré) : on code désormais sur `dev` ;
  - rangement du dépôt (`tests/`, `scripts/`) ; scripts lancés depuis la racine avec `python -m ...` ;
  - une seule fenêtre de calcul pour ce sprint ; une fenêtre par culture au sprint 2 ;
  - contrat passé en v1.4 le 05/12 pour décrire le code et la base tels qu'ils sont (à valider avec DEV) ;
  - compte utilisateur : adresse e-mail et mot de passe seulement ; décrit dans la conception RGPD, à coder plus tard.

## 5. Indicateurs
- Avancement vs prévu : pôle DEV : 70 % (estimation du pôle) ; pôle DATA : 80 % (estimation du pôle ; reste l'adresse e-mail de contact de la conception RGPD)
- 🌱 Usage IA sur le sprint : pôle DEV : non mesurable ; pôle DATA : non mesurable (≈ tokens consommés / budget restant non affichés par l'outil ; les usages sont déclarés dans les journaux individuels)

## 6. Plan du prochain sprint
- Priorités (plan du J4, trois semaines S49 à S51) :
  - **S49 · J4.1 « Enrichir et fiabiliser »** — **DATA** : plusieurs indicateurs (GDD, stress thermique, bilan hydrique P − ET0, ET0 par Hargreaves), déjà en place, complétés par une fenêtre de calcul par culture (avec mise à jour du contrat d'interface) ; **DEV** : robustesse (gestion fine des erreurs de l'API, cache, performance) et sécurité (authentification avec e-mail et mot de passe, validation des entrées) ;
  - **S50 · J4.2 « Restituer »** — **DATA** : préparation des données pour la visualisation avancée (courbes d'évolution, cartes), comparaison d'au moins 2 modèles climatiques pour établir la fourchette (incertitude), contrôle qualité des données ; **DEV** : ergonomie et accessibilité (pages « Connexion » et « Tableau » conformes aux maquettes), affichage des graphiques et visualisation de l'incertitude (une fourchette plutôt qu'un chiffre unique) ;
  - **S51 · J4.3 « Effet waouh et RGPD »** — **DATA** : mesures RGPD (anonymisation, consentement, requêtes d'isolation et d'effacement des résultats), puis décalage des zones de culture d'ici 2050 ; **DEV** : finitions fonctionnelles, effacement et sécurité côté application, application prête pour une démonstration sans filet ;
  - **en commun** : fiche de revue de sprint, journal d'usage de l'IA, tag `jalon-4` ; revoir la durée du cache ; surveiller l'espace disque.
- Répartition DEV / DATA : celle du plan du J4 ci-dessus. **DATA** prépare les données et calcule (indicateurs, comparaison de modèles, décalage des zones, requêtes d'identité et d'effacement) ; **DEV** les affiche et sécurise l'application.

## 7. Point d'équipe
- Ce qui a bien marché :
  - le contrat d'interface : DEV a pu brancher le calcul de DATA sans changer le format des données ;
  - les tests à valeurs calculées à la main, avec réponses simulées côté DEV, et la preuve de mutation côté DATA ;
  - la réaction rapide au blocage 429 : message clair pour l'utilisateur, cache, test depuis un autre réseau.
- À améliorer (collaboration, méthode) :
  - travailler sur `dev` ou sur des branches feature, pas directement sur `main`, et fusionner plus souvent ;
  - aligner les documents de conception sur l'état réel du code à chaque livraison.
