# Climature — SAÉ 3.01 « Climat & Cultures »

Application web qui aide à savoir **si une culture sera encore viable dans une commune française** d'ici 2050, à partir de projections climatiques. On choisit une commune, une culture et un horizon ; l'application calcule des indicateurs agronomiques et donne un verdict (viable, à risque, non viable).

Projet de l'équipe 06 — BUT Informatique, IUT UPEC (deuxième année).
- **Pôle DEV** : Sabrinah, Hakîm
- **Pôle DATA** : Arthy, Amir, Jade

**Application en ligne :** https://sae.alwaysdata.net

---

## Ce que fait l'application (sprint 1)

1. L'utilisateur choisit une **commune**, une **culture** et un **horizon** sur la page « Carte ».
2. L'application récupère la série climatique quotidienne auprès de l'API **Open-Meteo** (avec un cache de 24 h).
3. Le module de calcul produit cinq résultats, enregistrés dans la table de faits `Fact_Indicateur` :
   - **jours de gel**,
   - **GDD** (degrés-jours de croissance),
   - **jours de stress thermique**,
   - **bilan hydrique** (précipitations − ET0, ET0 calculée par la formule de Hargreaves) ; son verdict juge l'**aggravation** par rapport à la référence 1991-2020, en écarts-types (σ) du bilan annuel : viable sous 0,75 σ, à risque jusqu'à 1,5 σ, non viable au-delà,
   - **viabilité** : le pire verdict des quatre autres.
4. Le résultat s'affiche à l'écran.

Périmètre actuel : 6 cultures (blé tendre, maïs grain, tournesol, vigne, pomme de terre, olivier), 10 communes, 4 horizons (référence 1991-2020, 2030, 2040, 2050). Un seul modèle climatique est utilisé pour ce sprint (`MRI_AGCM3_2_S`) ; la comparaison de plusieurs modèles est prévue au sprint 2.

## Architecture

Application **Flask** organisée en MVC, avec une base **MySQL** hébergée chez AlwaysData.

```
app.py              point d'entrée Flask
config.py           paramètres lus dans le fichier .env
wsgi.py             point d'entrée pour le déploiement
controllers/        pages : accueil, carte, tableau, à propos, connexion
models/             base (db.py), client API (client_api.py), cache, identité visiteur, référentiels
templates/ static/  vues HTML, feuilles de style, images
data/               calcul des indicateurs, chaîne calcul → base, accès base, et leurs tests
sql/                Script_v3.sql (création de la base), migration_sigma_et_cle_session.sql (mise à jour d'une base existante) et requete_etoile.sql (requêtes en étoile)
tests/              tests du client API et du cache
scripts/            outils (export d'échantillon, essai du client réel, vérification de l'archive, précalcul de la référence du bilan hydrique)
echantillons/       série climatique d'exemple (Reims)
docs/               contrat d'interface, conception, RGPD, plan de continuité, revue de sprint
```

Base de données : schéma **en étoile**. La table de faits `Fact_Indicateur` est reliée à quatre dimensions : `Dim_Commune`, `Dim_Culture`, `Dim_Modele`, `Dim_Temps`.

## Installer et lancer en local

Prérequis : Python 3 et l'accès à la base MySQL de l'équipe.

```bash
python -m venv venv
venv\Scripts\activate          # Windows cmd (Git Bash : source venv/Scripts/activate ; Linux/macOS : source venv/bin/activate)
pip install -r requirements.txt
```

Puis copier `.env.example` en `.env` et remplir les valeurs (`DB_PASSWORD`, `SECRET_KEY`) :

```bash
copy .env.example .env         # Linux/macOS : cp .env.example .env
```

> Le fichier `.env` contient des secrets : il est dans `.gitignore` et ne doit **jamais** être versionné ni envoyé.

Lancer l'application :

```bash
python app.py
```

Elle est alors disponible sur http://127.0.0.1:5000.

### Créer la base

Le script `sql/Script_v3.sql` crée les tables et remplit les dimensions (cultures, communes, modèles, horizons). **Attention : il commence par supprimer les tables existantes** (`DROP TABLE`), donc ne le rejouer que sur une base dont on accepte de perdre le contenu.

Pour **mettre à jour une base déjà en ligne sans perdre de données**, ne pas rejouer `Script_v3.sql` : lancer `sql/migration_sigma_et_cle_session.sql` (étape par étape, les consignes sont dans le fichier). Elle ajoute `id_session` à la clé d'unicité de `Fact_Indicateur` (une ligne par session et par combinaison) et crée la table `Ref_Bilan_Hydrique`.

La table `Ref_Bilan_Hydrique` contient, pour chaque commune et chaque modèle, le bilan hydrique moyen de 1991-2020 et son écart-type. Elle est vide au départ : la remplir avec

```bash
python -m scripts.precalculer_references                         # modèle MRI_AGCM3_2_S
python -m scripts.precalculer_references MRI_AGCM3_2_S CMCC_CM2_VHR4 # les 2 modèles du contrat (décision 11)
```

(5 à 15 minutes par modèle ; à relancer après chaque `Script_v3.sql`). Tant qu'une ligne manque, le bilan hydrique de cette commune et de ce modèle n'a pas de verdict.

Pour **vérifier que les 2 modèles du contrat donnent des données** pour les 10 communes et les 4 horizons (sans toucher à la base) :

```bash
python -m scripts.verifier_modeles
```

Le script affiche une ligne par commune, modèle et horizon (OK, A VERIFIER ou ECHEC) puis un résumé. Les séries reçues sont gardées dans le cache.

Les requêtes de contrôle et de synthèse sont dans `sql/requete_etoile.sql` : à lancer dans la base, après au moins un calcul depuis l'application.

## Tests

À lancer depuis la racine du projet :

```bash
python data/test_calcul_indicateurs.py     # 52 tests du module de calcul
python data/test_chaine.py                 # 26 tests de la chaîne calcul → enregistrement (dont la fourchette des 2 modèles)
python -m tests.test_reference_bilan       # 17 tests de la clé avec id_session, de la référence du bilan et du précalcul
python -m tests.test_verifier_modeles      # 10 tests du script de vérification des 2 modèles
python -m tests.test_identite             # tests de l'identifiant de session
python -m tests.test_cache                 # tests du cache
python -m tests.test_client_api            # tests du client API
python data/test_seuils_base.py            # 6 tests sur la vraie base (nécessite le .env)
python data/preuve_mutation.py             # preuve que les tests détectent une règle cassée
```

Chaque script affiche un résultat par test et se termine par un code de sortie 0 si tout est bon.

## Documentation

| Fichier | Contenu |
|---|---|
| `docs/CONTRAT-INTERFACE.md` | format des données échangées entre DEV et DATA, règles de calcul, erreurs |
| `docs/LIGNE-APPEL-DATA.md` | ligne d'appel du module de calcul à utiliser dans l'application |
| `docs/PLAN-CONTINUITE.md` | que faire si un service tombe, contrôle de l'archive avant dépôt |
| `docs/Conception_dev.pdf` | conception du pôle DEV |
| `docs/Conception-RGPD 2.pdf` | conception RGPD : données collectées, durées, droits |
| `docs/preuve_bdd_deployee_v2.pdf` | preuve de la base déployée |
| `docs/REVUE-SPRINT-1.md` | fiche de revue du sprint 1 |

## Données personnelles

L'application attribue à chaque visiteur un **identifiant de session anonyme** (cookie) et enregistre, associés à cet identifiant, les choix faits (commune, culture, horizon) et les résultats calculés. Les comptes utilisateurs (e-mail et mot de passe) sont prévus au sprint 2. Les détails (durées de conservation, droits) sont dans la conception RGPD.

## Usage de l'IA

L'usage de l'IA par chaque équipier est déclaré dans son journal individuel.
