# 🔁 Revue de sprint — Équipe 06 (Climature) — Sprint n° 2

> **SAÉ 3.01 « Climat & Cultures »** — une fiche par revue (J3 et J4). À conserver dans le dépôt Git.

- **Période :** du 05/12/2026 (tag `jalon-3`) au 20/12/2026 (dépôt du J4) — semaines 49 à 51
- **Présents :** pôle DEV : 2 membres ; pôle DATA : 3 membres (équipe de 5 depuis le départ d'un membre du pôle DEV, signalé dans la revue du sprint 1)

## 1. Objectifs prévus pour ce sprint
Plan écrit dans la revue du sprint 1 (J4, trois semaines) :
- **S49 · « Enrichir et fiabiliser »** — DATA : indicateurs complétés par une fenêtre de calcul par culture (avec mise à jour du contrat d'interface) ; DEV : robustesse (erreurs de l'API, cache) et sécurité (authentification e-mail + mot de passe, validation des entrées).
- **S50 · « Restituer »** — DATA : données pour les courbes d'évolution et les cartes, comparaison d'au moins 2 modèles climatiques pour établir une fourchette, contrôle qualité des données ; DEV : pages « Connexion » et « Tableau », affichage des graphiques et de l'incertitude (une fourchette plutôt qu'un chiffre).
- **S51 · « Effet waouh et RGPD »** — DATA : mesures RGPD (anonymisation, consentement, requêtes d'isolation et d'effacement), puis décalage des zones de culture d'ici 2050 ; DEV : finitions fonctionnelles, effacement et sécurité côté application, application prête pour la démonstration.
- **En commun :** fiche de revue de sprint, journal d'usage de l'IA, tag `jalon-4`.

## 2. Réalisé

**💻 Pôle DEV** *(liste établie d'après l'historique Git du dépôt)*
- Fait :
  - **Robustesse et sécurité** (10 au 11/12) : une erreur du cache ne fait plus planter la page ; messages d'erreur précis de l'API ; pages d'erreur 404 et 500 avec tests ; clé secrète obligatoire en production, cookie `Secure`, en-têtes de sécurité.
  - **Pages « Connexion » et « Tableau »** (le tableau peut être exporté en CSV), politique de confidentialité et message d'attente (16/12).
  - **Comptes utilisateurs** : inscription, connexion et déconnexion branchées sur `data/comptes.py` ; résultats liés au compte (18/12).
  - **Fourchette de 2 modèles** : les 2 modèles sont interrogés en parallèle, la page affiche la fourchette, le désaccord entre modèles et le verdict justifié (indicateur qui limite), avec repli sur un seul modèle si l'autre est indisponible (18/12).
  - **Mobile** : le tableau des résultats ne dépasse plus de l'écran, noms courts des modèles (18/12).
  - **Graphique d'évolution** de chaque indicateur jusqu'en 2050, en SVG, avec la bande d'incertitude des 2 modèles et tests (19/12).
  - **Clé de l'API Open-Meteo** : prise en charge d'une clé facultative lue dans le `.env` (19/12).
  - **Migration de la base** (v4) avec preuve ; README à jour avec tous les tests (18/12).
  - **Page « Mes données » (RGPD, 20/12)** : un visiteur voit combien de résultats sont enregistrés, peut les effacer, et un utilisateur connecté peut supprimer son compte (avec case de confirmation). Le code ne touche que les lignes du visiteur, jamais celles du précalcul (`controllers/rgpd.py`, `models/rgpd.py`, 6 tests dans `tests/test_rgpd.py`). La politique de confidentialité renvoie vers cette page.
- En cours / non fait :
  - **Mise en ligne de la page « Mes données »** : le code est dans `main` depuis le 20/12 ; qu'elle fonctionne sur https://sae.alwaysdata.net reste à vérifier.
  - **Affichage de la carte des communes** : non branché dans l'application (voir pôle DATA).
  - **Phrase de la page Carte** : elle écrit « du 1er avril au 31 octobre » pour toutes les cultures, alors que la chaleur du blé (mai à juillet) et le gel de l'olivier (novembre à mars) ont une période propre.
  - **`.env.example`** : la variable facultative `OPENMETEO_API_KEY` n'y figure pas encore.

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
  - **Précalcul de la carte et des courbes terminé le 20/12** (10 communes × 6 cultures × 4 horizons × 2 modèles = 480 combinaisons ; dernière passe : 180 combinaisons, 0 échec). Il se relance sans créer de doublons.
  - **Contrat d'interface v3** (20/12) : `docs/CONTRAT-INTERFACE.md` décrit le code et la base tels qu'ils sont (18 décisions, comptes, session de précalcul, effacement, lectures pour la carte et les courbes). Avant, `main` contenait encore la v1.4. La règle de chaleur (décision 16) a été validée par l'auteur de l'indicateur.
  - **Plausibilité des verdicts** : outil `scripts/diagnostic_cultures.py` (15 tests) qui affiche, pour une commune, chaque indicateur et le verdict par culture et par horizon ; il a servi à corriger les règles trop sévères (voir § 4).
  - **Fiabilité** : module de calcul passé de 31 à 66 tests ; preuve de mutation : 54 règles cassées volontairement, 54 détectées ; contrôle de l'archive (`scripts/verifier_archive.py`, 17 tests) qui cherche les secrets et les fichiers cités absents ; vérification des modèles climatiques (11 tests).
- En cours / non fait :
  - **Fenêtre de calcul propre à chaque culture** : faite pour 2 couples seulement (chaleur du blé, gel de l'olivier) ; les autres cultures gardent la période du 1er avril au 31 octobre.
  - **Affichage de la carte dans l'application** : le calcul et la page autonome `docs/decalage-2050.html` existent, mais aucune page de l'application ne montre la carte ni le décalage.
  - **Confirmation par toute l'équipe** des décisions 15, 17 et 18 du contrat : elles sont codées et testées, mais la colonne « Validé » du contrat ne l'indique pas encore.
  - **Vérification complète des 2 modèles** : `scripts/verifier_modeles` n'a pas été relancé en entier depuis le 17/12 (64 séries sur 80 à l'époque, toutes complètes) ; le précalcul du 20/12 a ensuite reçu toutes les séries sans échec.

**👥 Intégration commune**
- La chaîne complète fonctionne : choix d'une commune, d'une culture et d'un horizon → séries des 2 modèles → calcul DATA → enregistrement → fourchette, verdict justifié et courbes affichés.
- Le site en ligne (sae.alwaysdata.net) répond le 19/12. Essai du 20/12 sur le parcours Reims, vigne, 2050 (captures d'écran) : fourchette du bilan hydrique de −311,7 à −271,3 mm, verdict « viable » ; stress thermique entre 3,4 et 5,4 jours, verdict « à risque » (un des deux modèles dépasse la limite de 5 jours) ; les quatre graphiques d'évolution s'affichent avec leur bande d'incertitude.
- Le 19/12, les branches `carte`, `data/lecture-courbes`, `feature/tache-auth-tableau-rgpd` et le graphique ont été fusionnés dans `main` ; tests complets réussis après la fusion.

## 3. Démonstration
- Ce qui peut être montré : le parcours Reims → vigne → 2050 (fourchette des 2 modèles, verdict justifié par l'indicateur qui limite, désaccord entre modèles, quatre courbes d'évolution jusqu'en 2050) ; la création d'un compte et la connexion ; la page de confidentialité ; la page `docs/decalage-2050.html` (que deviennent les 6 cultures d'ici 2050, commune par commune).
- Retour : aucun retour du professeur sur ce sprint à la date du dépôt (20/12). Le retour du jalon 3 a été pris en compte (voir § 4).

## 4. Obstacles & décisions
- Suite donnée au retour de la revue du sprint 1 :
  - **Secret livré** : le fichier `.env` se trouvait dans l'archive. `.env` est ignoré par Git ; `scripts/verifier_archive.py` refuse désormais une archive qui contient un secret (y compris dans l'historique Git si on le joint). Le README décrit la marche à suivre si un mot de passe a été livré (le changer dans AlwaysData, puis dans le `.env` du serveur).
  - **Requête en étoile** : présente (`sql/requete_etoile.sql`).
  - **Contrat d'interface** : passé en **v3** le 20/12 (voir § 2) ; `main` contenait encore la v1.4 alors que le code citait déjà les décisions 10 à 16.
  - **« 0,1 jour de gel par an classe le maïs à Toulouse à risque »** (alerte du professeur) : corrigé, le gel est viable sous 1 jour par an (décision 15).
- Obstacles rencontrés :
  - **Des verdicts invraisemblables** : de très petites valeurs rendaient le verdict sévère (0,1 jour de gel par an), le maïs à Toulouse était « non viable » pour le bilan hydrique dès la référence (−299 mm), et le blé était « non viable » 29 fois sur 32 à cause de la chaleur d'août. L'outil de diagnostic nous l'a montré avant la démonstration (décisions 10, 15 et 16).
  - **Limite de l'API gratuite** (10 000 unités par jour et par adresse IP) : le précalcul complet ne tient pas en une seule fois ; il est fait en plusieurs fois, avec des pauses, et le pôle DEV a ajouté la prise en charge d'une clé d'API facultative.
  - **Des branches restées longtemps hors de `main`** (carte, lecture des courbes) : fusionnées seulement le 19/12, la veille du dépôt, avec un conflit sans gravité dans `data/acces_base.py`, résolu en gardant les deux blocs. La carte ne lit que les lignes du précalcul (filtre sur la session `precalcul-carte`, avec test).
  - **Un ancien essai de précalcul faussait la carte de la vigne** : la page « décalage 2050 » a affiché un avertissement (« pas les mêmes modèles avant et après ») pour 3 communes. Cause : 15 lignes d'un 3ᵉ modèle non retenu (`HiRAM_SIT_HR`), restées dans la session `precalcul-carte` après un essai du début (vigne, période de référence). La carte prend le plus prudent de tous les modèles présents, donc ce modèle en trop faussait le verdict de 1991-2020. Ces 15 lignes, et seulement elles, ont été supprimées le 20/12 ; le verdict de Toulouse en 1991-2020 est passé de « non viable » à « à risque ». C'est la page qui a permis de le voir.
  - **Écart entre la politique de confidentialité et le code** : la page promettait l'effacement des résultats d'un compte, le code ne faisait que les anonymiser ; corrigé le 20/12 côté DATA, et l'effacement est offert dans l'application depuis le 20/12 (page « Mes données », pôle DEV).
- Décisions prises :
  - **Gel** : viable en dessous de 1 jour par an, « à risque » de 1 à 3 jours, « non viable » au-delà (décision 15).
  - **Bilan hydrique** : jugé par rapport à la référence 1991-2020, en écarts-types (décision 10).
  - **Périodes et seuils propres à une culture** (décision 16) : blé tendre, chaleur à partir de 30 °C (au lieu de 25 °C) comptée de mai à juillet seulement ; pomme de terre, chaleur à partir de 30 °C (au lieu de 28 °C) ; olivier, gel compté de novembre à mars. Raison : à Orléans et à Dijon, le blé sortait « non viable » dès la référence parce que le mois d'août, après la récolte, comptait. Sources : revue sur le blé (MDPI, Agriculture 2022, https://mdpi.com/2077-0472/12/6/886/html) et étude INRAE AgroClim (https://agroclim.inrae.fr/Media/Files/publi-mael-aubry) ; les autres sources sont dans le contrat. Règle validée par l'auteur de l'indicateur chaleur.
  - **Deux modèles climatiques retenus** sur les sept disponibles ; en cas de désaccord, la page affiche le verdict le plus défavorable.
  - **Précalcul sous un identifiant technique** (`precalcul-carte`) : ces lignes ne sont des données personnelles d'aucun visiteur et ne sont jamais effacées par la procédure d'effacement.
- **Limites connues, dites honnêtement :**
  - La **pomme de terre** reste jugée sévèrement : « non viable » dès 2030 à Orléans à cause de la chaleur (16 jours par an au-dessus de 30 °C pour une limite de 15).
  - Les limites de **5 et 15 jours** de chaleur et de **0,75 et 1,5 écart-type** sont des choix d'équipe, sans source.
  - Seulement **deux exceptions** de période de calcul (blé, olivier) au lieu d'une fenêtre pour chaque culture. La page Carte écrit encore « du 1er avril au 31 octobre » pour toutes les cultures ; signalé au pôle DEV.
  - Le **gel de l'olivier** est une moyenne sur 10 ans : elle ne voit pas un gel exceptionnel, qui peut pourtant tuer des arbres.
  - Les résultats reposent sur **2 modèles sur 7** et sur une API gratuite limitée.
  - Les courbes ne sont pas toujours régulières : chaque point est une moyenne sur 10 ans. À Reims (vigne), le bilan hydrique est « à risque » en 2030 et 2040 puis « viable » en 2050, parce que la variation naturelle d'une décennie à l'autre est du même ordre que le changement.
  - À Orléans (diagnostic du 18/12, un seul modèle) : le blé est « à risque » dès la référence (6,7 jours de chaleur pour une limite de 5).
  - La carte des communes et le décalage 2050 ne sont pas affichés dans l'application ; ils le sont dans la page autonome `docs/decalage-2050.html`, dont le contour de la France est simplifié.

## 5. Indicateurs
- Avancement vs prévu (estimation faite d'après les objectifs du § 1) : pôle DEV : environ 85 % (5 objectifs sur 6 atteints : robustesse, comptes, pages Connexion et Tableau, graphiques et fourchette, effacement dans l'application ; la démonstration « sans filet » n'a pas été vérifiée par le pôle DATA) ; pôle DATA : environ 90 % (5 objectifs sur 6 atteints, 1 en partie : la fenêtre de calcul par culture).
- 🌱 Usage IA sur le sprint : non mesurable (outils utilisés via une interface web, sans décompte de tokens) ; les usages sont déclarés dans les journaux individuels.

## 6. Plan du prochain sprint
- Priorités (proposition de DATA, à valider en équipe) :
  - chercher des sources pour les limites de 5 et 15 jours de chaleur et pour les seuils du bilan hydrique, et faire valider le cas de la pomme de terre ;
  - une période de calcul pour chaque culture et chaque indicateur, et corriger la phrase de la page Carte ;
  - afficher la carte des communes et le décalage 2050 dans l'application ;
  - relancer la vérification complète des 2 modèles et étudier un troisième modèle pour mieux mesurer l'incertitude ;
  - faire confirmer par toute l'équipe les décisions 15 à 18 du contrat.
- Répartition DEV / DATA : **DATA** : sources, périodes par culture, vérification des modèles, validation des décisions ; **DEV** : affichage de la carte et du décalage, correction de la page, essai en ligne depuis plusieurs appareils (dont la page « Mes données »).

## 7. Point d'équipe
- Ce qui a bien marché :
  - les tests à valeurs calculées à la main et la preuve de mutation côté DATA ;
  - l'outil de diagnostic, qui a permis de voir que des verdicts étaient invraisemblables avant la démonstration ;
  - le contrôle automatique de l'archive avant le dépôt ;
  - la fourchette des 2 modèles, qui rend l'incertitude visible.
- À améliorer (collaboration, méthode) :
  - fusionner plus tôt : une grande partie des branches n'a été fusionnée que la veille du dépôt ;
  - se prévenir avant de pousser dans `main`, pour que chacun travaille sur la même version ;
  - chercher des sources pour les seuils dès le début, plutôt que de corriger les verdicts après coup ;
  - se prévenir quand un fichier utilisé par l'autre pôle change, et garder le contrat d'interface à jour à chaque livraison (il était resté en v1.4 dans `main`).
