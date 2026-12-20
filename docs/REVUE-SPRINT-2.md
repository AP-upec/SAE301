# 🔁 Revue de sprint — Équipe 06 (Climature) — Sprint n° 2

> **SAÉ 3.01 « Climat & Cultures »** — une fiche par revue (J3 et J4). À conserver dans le dépôt Git.

- **Période :** du 05/12/2026 (tag `jalon-3`) au 20/12/2026 (dépôt du J4) — semaines 49 à 51
- **Présents :** pôle DEV : 2 membres ; pôle DATA : 3 membres (équipe de 5 depuis le départ d'un membre du pôle DEV, signalé dans la revue du sprint 1)

## 1. Objectifs prévus pour ce sprint
Plan écrit dans la revue du sprint 1 (J4, trois semaines) :
- **Pôle DEV :**
  - **S49 · J4.1 « Enrichir et fiabiliser »** : robustesse (gestion fine des erreurs de l'API, cache, performance) et sécurité (authentification par e-mail et mot de passe, validation des entrées) ; corriger les points du retour du jalon 3 (secret dans l'archive, verdicts trop sévères avec DATA) ;
  - **S50 · J4.2 « Restituer »** : visualisation de l'incertitude (au moins 2 modèles climatiques comparés, une fourchette plutôt qu'un chiffre unique), verdict justifié, graphiques, ergonomie et accessibilité (pages « Connexion » et « Tableau ») ;
  - **S51 · J4.3 « Effet waouh et RGPD »** : finitions fonctionnelles, application qui encaisse une démonstration sans filet ; côté site, droit à l'effacement (avec les requêtes RGPD de DATA).
- **Pôle DATA :**
  - **S49 · « Enrichir et fiabiliser »** : indicateurs complétés par une fenêtre de calcul par culture (avec mise à jour du contrat d'interface) ;
  - **S50 · « Restituer »** : données pour les courbes d'évolution et les cartes, comparaison d'au moins 2 modèles climatiques pour établir une fourchette, contrôle qualité des données ;
  - **S51 · « Effet waouh et RGPD »** : mesures RGPD (anonymisation, consentement, requêtes d'isolation et d'effacement), puis décalage des zones de culture d'ici 2050.
- **En commun :** application enrichie déployée sur AlwaysData, qui affiche réellement les indicateurs de DATA et un verdict justifié ; fiche de revue de sprint ; journal d'usage de l'IA ; tag `jalon-4`.

## 2. Réalisé

**💻 Pôle DEV**
- Fait :
  - **Robustesse du client API** (`models/client_api.py`) :
    - message différent selon la cause : quota dépassé (HTTP 429) → « trop de demandes » ; panne ou délai dépassé (HTTP 5xx, réseau) → « le service ne répond pas » ; autre erreur → « données indisponibles », sans nouvel essai ;
    - respect de l'en-tête `Retry-After` d'Open-Meteo : attente si elle est courte (5 s au plus), arrêt immédiat sinon ;
    - une erreur de lecture ou d'écriture du cache (disque plein, droits) ne fait plus planter la page ;
    - option d'une clé API Open-Meteo, lue dans les variables d'environnement ; sans clé, l'API gratuite est utilisée.
  - **Sécurité** :
    - `SECRET_KEY` obligatoire en production (le site refuse de démarrer sans elle) ; cookie de session `Secure` en production, `HttpOnly`, `SameSite=Lax` ;
    - en-têtes de sécurité sur chaque réponse : `Content-Security-Policy` (aucun script ni service extérieur), `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Strict-Transport-Security` en production ;
    - mot de passe de la base changé après la fuite du `.env` dans l'archive du jalon 3 ; aucun secret dans l'historique Git (vérifié le 19/12) ;
    - pages d'erreur 404 et 500 en français, sans détail technique pour le visiteur.
  - **Comptes utilisateurs** : formulaires d'inscription et de connexion branchés sur `data/comptes.py` (DATA) : mot de passe haché, consentement obligatoire, même message que l'e-mail soit inconnu ou le mot de passe faux, déconnexion ; les résultats d'un visiteur connecté sont liés à son compte (`id_utilisateur`).
  - **Incertitude et verdict justifié** (page Carte) :
    - les séries des 2 modèles (`MRI_AGCM3_2_S` et `CMCC_CM2_VHR4`) sont demandées en parallèle, puis `calculer_fourchette` (DATA) ;
    - chaque indicateur est affiché sous forme de fourchette (« de … à … »), avec la valeur de chaque modèle ;
    - le verdict est justifié par l'indicateur responsable (« Ce verdict est dû à : … ») ;
    - un avertissement s'affiche quand les 2 modèles ne sont pas d'accord (verdict le plus défavorable retenu) ;
    - si un seul modèle répond, son résultat est affiché avec la mention « un seul modèle disponible » ; si aucun ne répond, DATA n'est pas appelé.
  - **Graphique d'évolution** (`models/graphique.py`) : pour chaque indicateur, évolution de 1991-2020 à 2050 dessinée en SVG par le serveur (sans JavaScript ni bibliothèque, pour respecter la CSP et l'espace disque) : bande d'incertitude entre les 2 modèles, une ligne par modèle, points colorés selon le verdict, texte équivalent pour les lecteurs d'écran.
  - **Pages Tableau, Confidentialité et Mentions légales** : page Tableau (résultats du visiteur, recherche, pagination, export CSV), politique de confidentialité, mentions légales, message d'attente pendant le calcul (`static/js/attente.js`, compatible avec la CSP).
  - **Droit à l'effacement (RGPD)** : page « Mes données », accessible depuis le pied de chaque page : nombre de résultats enregistrés, bouton « Effacer mes résultats » (seulement ceux du visiteur, jamais ceux des autres ni le précalcul, puis nouvel identifiant), bouton « Supprimer mon compte » (compte et résultats, avec la fonction de DATA), case de confirmation obligatoire ; testé en ligne le 20/12 (10 lignes effacées).
  - **Affichage sur téléphone** : le tableau des résultats ne dépasse plus de l'écran (vérifié sur un téléphone en 5G).
  - **Migration de la base v4** lancée par DEV le 18/12 avec le script de DATA (`id_session` obligatoire et dans la clé d'unicité, table `Ref_Bilan_Hydrique`, seuils de chaleur du blé et de la pomme de terre) ; preuve dans `docs/preuve_migration_v4.pdf`.
  - **Tests** : client API (tests 1 à 19), cache, pages d'erreur, identité, comptes (`tests/test_comptes_site.py`, base SQLite en mémoire), fourchette (`tests/test_carte_fourchette.py`), graphique (`tests/test_graphique.py`), page « Mes données » (`tests/test_rgpd.py`), tableau et pages RGPD : tous réussis ; commandes dans le `README.md`.
  - **Déploiement** : mises en ligne du 18/12 (fourchette, comptes), du 19/12 (graphique, travail de l'équipe) et du 20/12 (RGPD) ; testées depuis un autre appareil (téléphone) ; temps de réponse de 3 à 5 s pour une recherche complète ; espace disque de 73 Mo sur 100.
  - **Précalcul** des 4 horizons et des 2 modèles lancé par DEV (480 combinaisons ; fin du modèle CMCC terminée par l'équipe le 20/12 à cause de la limite horaire d'Open-Meteo) : les courbes d'évolution sont complètes.
  - **Document de conception DEV** mis à jour (versions du 11/12 et du 20/12/2026).
  - **Page Carte : période propre à chaque culture** (20/12, après un relevé de DATA) : sous la phrase « du 1er avril au 31 octobre », la page affiche la période particulière de la culture choisie quand il y en a une (par exemple, pour le blé tendre : stress thermique du 1er mai au 31 juillet). Les périodes sont lues dans le code de DATA (`FENETRES_PAR_CULTURE`), donc la page suit les règles de calcul ; un test a été ajouté dans `tests/test_carte_fourchette.py`. La variable `OPENMETEO_API_KEY` a aussi été ajoutée à `.env.example`.
  - **Page « Et en 2050 ? »** (20/12, route `/en-2050`, `controllers/en_2050.py`) : la carte de France et le décalage des zones de culture dans l'application. On choisit une culture (la vigne par défaut) ; la page affiche deux cartes, le verdict des 10 communes en 1991-2020 puis en 2041-2050, et la liste des communes classées en « se dégrade » (entourées en noir sur la carte 2050), « stable » et « s'améliore », avec une note pour celles « pas encore calculées ». Elle lit les résultats précalculés par DATA (`preparer_carte_avant_apres`), donc aucun appel à l'API pendant l'affichage. La carte est un dessin SVG sans JavaScript (`models/carte_france.py`), qui réutilise le contour et la projection de `scripts/carte_decalage.py` (DATA) ; une culture inconnue donne une erreur 400 et une base indisponible un message d'erreur (503). 5 tests dans `tests/test_en_2050.py`.
- En cours / non fait :
  - vérification d'accessibilité complète (clavier, contrastes) ;
  - tri / export PDF du tableau : reportés au jalon 5, en priorisant le RGPD, les tests et le déploiement (consigne de la feuille de route) ; la carte du site n'a ni zoom ni JavaScript ;

**📊 Pôle DATA**
- Fait :
  - **Bilan hydrique relatif à la référence** : le verdict ne juge plus la taille du manque d'eau mais son aggravation par rapport à 1991-2020, mesurée en écarts-types de la même commune et du même modèle. Table `Ref_Bilan_Hydrique` (20 lignes : 10 communes × 2 modèles), remplie par `scripts/precalculer_references.py`, 23 tests (`tests/test_reference_bilan.py`). Limites 0,75 et 1,5 écart-type : choix d'équipe, sans source.
  - **Clé de `Fact_Indicateur` avec `id_session`** : chaque visiteur a ses lignes ; migration `sql/migration_sigma_et_cle_session.sql` appliquée sur AlwaysData.
  - **Fourchette de 2 modèles** : `MRI_AGCM3_2_S` et `CMCC_CM2_VHR4` ; verdict le plus défavorable, facteur limitant, désaccord signalé (`data/chaine.py`, 26 tests).
  - **Courbes d'évolution** : `data/courbes.py` (21 tests), `docs/DONNEES-COURBES.md` ; lecture des séries en base (`models/db.py`, `tests/test_lecture_courbe.py`).
  - **Données de la carte et décalage 2050** : `data/donnees_carte.py` (23 tests) et `docs/DONNEES-CARTE.md` : un point par commune avec son verdict, et la comparaison référence → 2050 (stable, dégradé ou amélioré, avec `bascule` quand le verdict se dégrade, et un comptage pour la légende) ; `scripts/precalculer_carte.py` (précalcul de toutes les communes sous l'identifiant technique `precalcul-carte`, qui n'est celui d'aucun visiteur) ; `sql/controle_jointure_communes.sql`.
  - **Page « décalage 2050 » (effet waouh DATA)** : `scripts/carte_decalage.py` (11 tests dans `tests/test_carte_decalage.py`) produit la page autonome `docs/decalage-2050.html`. Pour chacune des 6 cultures : deux cartes de France, le verdict des 10 communes en 1991-2020 puis en 2041-2050, la liste des communes qui se dégradent, qui restent stables ou qui s'améliorent, et un tableau commune × culture du nord au sud. La page ne fait que lire les résultats précalculés. Elle ne dépend d'aucun fichier du pôle DEV.
  - **Comptes utilisateurs** : `data/comptes.py` (13 tests), table `Utilisateur`, `docs/COMPTES-UTILISATEURS.md` ; mot de passe jamais stocké (empreinte salée), identifiant sans lien avec l'e-mail.
  - **Contrôle qualité et RGPD** : `sql/controle_qualite_fact_indicateur.sql` (qui suit la nouvelle règle du gel) et `sql/rgpd_isolation_effacement.sql`. Le 20/12, le fichier d'effacement a été complété : la requête efface réellement (avec garde-fou : les lignes de précalcul ne sont jamais effacées) et la suppression d'un compte efface aussi ses résultats, comme la politique de confidentialité le promet (avant, elle se contentait de les anonymiser) ; 11 tests (`tests/test_rgpd_effacement.py`).
  - **Fin du précalcul de la carte et des courbes le 20/12** : dernière passe de 180 combinaisons (modèle CMCC, horizons 2030 à 2050), 0 échec ; puis 72 combinaisons relancées pour 3 communes lors du nettoyage décrit au § 4, 0 échec. Un second passage remplace les lignes, il ne crée pas de doublons.
  - **Contrat d'interface v3** (20/12) : `docs/CONTRAT-INTERFACE.md` décrit le code et la base tels qu'ils sont (18 décisions, comptes, session de précalcul, effacement, lectures pour la carte et les courbes). Avant, `main` contenait encore la v1.4. La règle de chaleur (décision 16) a été validée par l'auteur de l'indicateur.
  - **Plausibilité des verdicts** : outil `scripts/diagnostic_cultures.py` (15 tests) qui affiche, pour une commune, chaque indicateur et le verdict par culture et par horizon ; il a servi à corriger les règles trop sévères (voir § 4).
  - **Fiabilité** : module de calcul passé de 31 à 66 tests ; preuve de mutation : 54 règles cassées volontairement, 54 détectées ; contrôle de l'archive (`scripts/verifier_archive.py`, 25 tests) qui cherche les secrets (y compris dans les zip rangés dans l'archive) et les fichiers cités absents ; vérification des modèles climatiques (11 tests).
- En cours / non fait :
  - **Fenêtre de calcul propre à chaque culture** : faite pour 2 couples seulement (chaleur du blé, gel de l'olivier) ; les autres cultures gardent la période du 1er avril au 31 octobre.
  - **Confirmation par toute l'équipe** des décisions 15, 17 et 18 du contrat : elles sont codées et testées, mais la colonne « Validé » du contrat ne l'indique pas encore.
  - **Vérification complète des 2 modèles** : `scripts/verifier_modeles` n'a pas été relancé en entier depuis le 17/12 (64 séries sur 80 à l'époque, toutes complètes) ; le précalcul du 20/12 a ensuite reçu toutes les séries sans échec.

**👥 Intégration commune**
- La chaîne complète fonctionne : choix d'une commune, d'une culture et d'un horizon → séries des 2 modèles → calcul DATA → enregistrement → fourchette, verdict justifié et courbes affichés.
- La page « Mes données » (DEV) s'appuie sur la fonction `supprimer_utilisateur` (DATA) et applique la même règle d'isolation que `sql/rgpd_isolation_effacement.sql` : le précalcul n'est jamais touché.
- Le site en ligne (sae.alwaysdata.net) répond le 19/12. Essai du 20/12 sur le parcours Reims, vigne, 2050 (captures d'écran) : fourchette du bilan hydrique de −311,7 à −271,3 mm, verdict « viable » ; stress thermique entre 3,4 et 5,4 jours, verdict « à risque » (un des deux modèles dépasse la limite de 5 jours) ; les quatre graphiques d'évolution s'affichent avec leur bande d'incertitude.
- Le 19/12, les branches `carte`, `data/lecture-courbes`, `feature/tache-auth-tableau-rgpd` et le graphique ont été fusionnés dans `main` ; tests complets réussis après la fusion.

## 3. Démonstration
- Ce qui peut être montré : le parcours Reims → vigne → 2050 (fourchette des 2 modèles, verdict justifié par l'indicateur qui limite, désaccord entre modèles, quatre courbes d'évolution jusqu'en 2050) ; la création d'un compte et la connexion ; la page « Mes données » (effacer ses résultats, supprimer son compte) et la page de confidentialité ; la page « Et en 2050 ? » (que deviennent les cultures d'ici 2050, commune par commune) et la page autonome `docs/decalage-2050.html` (les 6 cultures sur une seule page).
- Démonstration sans filet (objectif du § 1) : faite le 20/12 depuis un téléphone, sur le site en ligne, et validée par le pôle DEV.
- Retour : aucun retour du professeur sur ce sprint à la date du dépôt (20/12). Le retour du jalon 3 a été pris en compte (voir § 4).

## 4. Obstacles & décisions
- Suite donnée au retour de la revue du sprint 1 :
  - **Secret livré** : le fichier `.env` se trouvait dans l'archive. `.env` est ignoré par Git ; `scripts/verifier_archive.py` refuse désormais une archive qui contient un secret (y compris dans un zip rangé dans l'archive, et dans l'historique Git si on le joint) ; le mot de passe de la base a été changé (pôle DEV). Le README décrit la marche à suivre si un mot de passe a été livré (le changer dans AlwaysData, puis dans le `.env` du serveur).
  - **Requête en étoile** : présente (`sql/requete_etoile.sql`).
  - **Contrat d'interface** : passé en **v3** le 20/12 (voir § 2) ; `main` contenait encore la v1.4 alors que le code citait déjà les décisions 10 à 16.
  - **« 0,1 jour de gel par an classe le maïs à Toulouse à risque »** (alerte du professeur) : corrigé, le gel est viable sous 1 jour par an (décision 15).
- Obstacles rencontrés :
  - **Pôle DEV :**
    - un `.env` avec les identifiants de la base s'était retrouvé dans l'archive du jalon 3 ;
    - pôle DEV réduit à deux personnes, avec des emplois du temps chargés ;
    - erreurs « trop de demandes » (HTTP 429) d'Open-Meteo, surtout pour l'horizon de référence (30 ans de données) ; le précalcul a atteint la limite horaire et a dû être fini par un autre membre de l'équipe ;
    - la migration SQL devait être lancée avant le nouveau code d'enregistrement, sinon l'enregistrement aurait cassé ;
    - sur téléphone, le tableau des résultats était plus large que l'écran ;
    - espace disque limité à 100 Mo sur AlwaysData.
  - **Pôle DATA :**
    - **des verdicts invraisemblables** : de très petites valeurs rendaient le verdict sévère (0,1 jour de gel par an), le maïs à Toulouse était « non viable » pour le bilan hydrique dès la référence (−299 mm), et le blé était « non viable » 29 fois sur 32 à cause de la chaleur d'août. L'outil de diagnostic nous l'a montré avant la démonstration (décisions 10, 15 et 16) ;
    - **limite de l'API gratuite** (10 000 unités par jour et par adresse IP) : le précalcul complet ne tient pas en une seule fois ; il a été fait en plusieurs fois, avec des pauses ;
    - **des branches restées longtemps hors de `main`** (carte, lecture des courbes) : fusionnées seulement le 19/12, la veille du dépôt, avec un conflit sans gravité dans `data/acces_base.py`, résolu en gardant les deux blocs. La carte ne lit que les lignes du précalcul (filtre sur la session `precalcul-carte`, avec test) ;
    - **un ancien essai de précalcul faussait la carte de la vigne** : la page « décalage 2050 » a affiché un avertissement (« pas les mêmes modèles avant et après ») pour 3 communes. Cause : 15 lignes d'un 3ᵉ modèle non retenu (`HiRAM_SIT_HR`), restées dans la session `precalcul-carte` après un essai du début (vigne, période de référence). La carte prend le plus prudent de tous les modèles présents, donc ce modèle en trop faussait le verdict de 1991-2020. Ces 15 lignes, et seulement elles, ont été supprimées le 20/12 ; le verdict de Toulouse en 1991-2020 est passé de « non viable » à « à risque ». C'est la page qui a permis de le voir ;
    - **écart entre la politique de confidentialité et le code** : la page promettait l'effacement des résultats d'un compte, le code ne faisait que les anonymiser ; corrigé le 20/12 côté DATA, et l'effacement est offert dans l'application depuis le 20/12 (page « Mes données », pôle DEV).
- Décisions prises :
  - **Pôle DEV :**
    - changement du mot de passe de la base et vérification manuelle de l'archive par chaque pôle avant chaque dépôt ;
    - pas de bibliothèque JavaScript ni de service extérieur (CSP, RGPD, espace disque) : graphique et carte en SVG dessinés par le serveur ;
    - appels aux 2 modèles en parallèle pour que l'attente ne double pas ;
    - en cas de désaccord entre les modèles, affichage du verdict le plus défavorable (décision 13 du contrat v2) ; repli sur un seul modèle si l'autre échoue (décision 14) ;
    - le graphique est un complément : s'il est indisponible, les résultats s'affichent quand même ;
    - effacement RGPD : suppression (et pas seulement anonymisation) des résultats du visiteur, possible depuis que `id_session` fait partie de la clé ; le précalcul n'est jamais touché ;
    - priorité au RGPD, aux tests et au déploiement avant la carte interactive (« effet waouh »), comme le conseille la feuille de route ;
    - répartition DEV : un des deux développeurs a pris les tâches indépendantes (formulaires, tableau, pages RGPD, message d'attente, clé API), l'autre la robustesse, la sécurité, les comptes, la fourchette, le graphique, les fusions et le déploiement.
  - **Pôle DATA :**
    - **gel** : viable en dessous de 1 jour par an, « à risque » de 1 à 3 jours, « non viable » au-delà (décision 15) ;
    - **bilan hydrique** : jugé par rapport à la référence 1991-2020, en écarts-types (décision 10) ;
    - **périodes et seuils propres à une culture** (décision 16) : blé tendre, chaleur à partir de 30 °C (au lieu de 25 °C) comptée de mai à juillet seulement ; pomme de terre, chaleur à partir de 30 °C (au lieu de 28 °C) ; olivier, gel compté de novembre à mars. Raison : à Orléans et à Dijon, le blé sortait « non viable » dès la référence parce que le mois d'août, après la récolte, comptait. Sources : revue sur le blé (MDPI, Agriculture 2022, https://mdpi.com/2077-0472/12/6/886/html) et étude INRAE AgroClim (https://agroclim.inrae.fr/Media/Files/publi-mael-aubry) ; les autres sources sont dans le contrat. Règle validée par l'auteur de l'indicateur chaleur ;
    - **deux modèles climatiques retenus** sur les sept disponibles ; en cas de désaccord, la page affiche le verdict le plus défavorable ;
    - **précalcul sous un identifiant technique** (`precalcul-carte`) : ces lignes ne sont des données personnelles d'aucun visiteur et ne sont jamais effacées par la procédure d'effacement.
- **Limites connues, dites honnêtement :**
  - La **pomme de terre** reste jugée sévèrement : « non viable » dès 2030 à Orléans à cause de la chaleur (16 jours par an au-dessus de 30 °C pour une limite de 15).
  - Les limites de **5 et 15 jours** de chaleur et de **0,75 et 1,5 écart-type** sont des choix d'équipe, sans source.
  - Seulement **deux exceptions** de période de calcul (blé, olivier) au lieu d'une fenêtre pour chaque culture. Depuis le 20/12, la page Carte affiche la période propre à la culture quand il y en a une.
  - Le **gel de l'olivier** est une moyenne sur 10 ans : elle ne voit pas un gel exceptionnel, qui peut pourtant tuer des arbres.
  - Les résultats reposent sur **2 modèles sur 7** et sur une API gratuite limitée.
  - Les courbes ne sont pas toujours régulières : chaque point est une moyenne sur 10 ans. À Reims (vigne), le bilan hydrique est « à risque » en 2030 et 2040 puis « viable » en 2050, parce que la variation naturelle d'une décennie à l'autre est du même ordre que le changement.
  - À Orléans (diagnostic du 18/12, un seul modèle) : le blé est « à risque » dès la référence (6,7 jours de chaleur pour une limite de 5).
  - La carte des communes et le décalage 2050 sont affichés par la page « Et en 2050 ? » : le contour de la France est simplifié, il n'y a pas de zoom, et les 10 communes sont les seules représentées.

## 5. Indicateurs
- Avancement vs prévu : pôle DEV : 90 % (estimation du pôle) ; pôle DATA : environ 90 % (estimation d'après les objectifs du § 1 : 5 atteints sur 6, 1 en partie : la fenêtre de calcul par culture).
- 🌱 Usage IA sur le sprint : pôle DEV : non mesurable ; pôle DATA : non mesurable (outils utilisés via une interface web, sans décompte de tokens) ; les usages sont déclarés dans les journaux individuels.

## 6. Plan du prochain sprint
- **Pôle DEV (J5) :**
  - tri et export PDF (feuille de style d'impression) du tableau ; vérification d'accessibilité ;
  - S01 : mise en production finale testée depuis une autre machine ; code documenté ; jeux d'essais ;
  - S02 : guide d'utilisation ; rapport final et journal IA ; démonstration répétée ;
  - S03 : soutenance.
- **Pôle DATA (proposition, à valider en équipe) :**
  - chercher des sources pour les limites de 5 et 15 jours de chaleur et pour les seuils du bilan hydrique, et faire valider le cas de la pomme de terre ;
  - une période de calcul pour chaque culture et chaque indicateur (la page Carte lit ces périodes dans le code de DATA : elle suivra) ;
  - relancer la vérification complète des 2 modèles et étudier un troisième modèle pour mieux mesurer l'incertitude ;
  - faire confirmer par toute l'équipe les décisions 15 à 18 du contrat.
- Répartition DEV / DATA : **DATA** : sources, périodes par culture, vérification des modèles, validation des décisions ; **DEV** : essai en ligne depuis plusieurs appareils, vérification d'accessibilité.

## 7. Point d'équipe
- Ce qui a bien marché :
  - **vu par le pôle DEV :**
    - le contrat d'interface v2 : la fourchette, le facteur limitant et les courbes de DATA se sont branchés sans changer leur format ;
    - les tests avec des données simulées : chaque fusion a été vérifiée avant d'arriver sur `dev` ;
    - le travail en branches (`feature/...`) fusionnées dans `dev`, puis `main` pour le déploiement.
  - **vu par le pôle DATA :**
    - les tests à valeurs calculées à la main et la preuve de mutation ;
    - l'outil de diagnostic, qui a permis de voir que des verdicts étaient invraisemblables avant la démonstration ;
    - le contrôle automatique de l'archive avant le dépôt ;
    - la fourchette des 2 modèles, qui rend l'incertitude visible.
- À améliorer (collaboration, méthode) :
  - **vu par le pôle DEV :**
    - prévenir plus tôt quand une branche est prête ou quand une action sur la base partagée (migration, précalcul) a été faite ;
    - passer par `dev` avant `main`, y compris pour les corrections de dernière minute ;
    - redéployer plus souvent pour tester en ligne au fil du sprint.
  - **vu par le pôle DATA :**
    - fusionner plus tôt : une grande partie des branches n'a été fusionnée que la veille du dépôt ;
    - se prévenir avant de pousser dans `main`, pour que chacun travaille sur la même version ;
    - chercher des sources pour les seuils dès le début, plutôt que de corriger les verdicts après coup ;
    - se prévenir quand un fichier utilisé par l'autre pôle change, et garder le contrat d'interface à jour à chaque livraison (il était resté en v1.4 dans `main`).
