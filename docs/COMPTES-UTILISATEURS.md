# Comptes utilisateurs : partie DATA

Équipe 06 · SAÉ 3.01 « Climat & Cultures » · auteure : Arthy (pôle DATA) · à valider avec DEV et Amir (RGPD)

## Ce que fait DATA, ce que fait DEV

| DATA (`data/comptes.py`) | DEV (pages, cookies) |
| --- | --- |
| table `Utilisateur`, création de compte, vérification e-mail + mot de passe, suppression | formulaires, messages à l'écran, `session["id_utilisateur"]`, boutons « se connecter » et « se déconnecter » |

## Mise en place (une fois)

1. Lancer `sql/ajout_utilisateur.sql` dans phpMyAdmin (base `sae_301`). **Ne pas le mettre dans `Script_v3.sql`** : ce script
   commence par des `DROP TABLE` et effacerait `Fact_Indicateur`.
2. Rien à installer : `werkzeug` (calcul de l'empreinte du mot de passe) vient avec Flask.

## Les trois fonctions

```python
from data.acces_base import connecter
from data.comptes import ComptesBase, CompteErreur

connexion = connecter()
try:
    comptes = ComptesBase(connexion)

    # Inscription : renvoie l'id_utilisateur, ou lève CompteErreur (message = texte à afficher, code = pour les tests)
    id_utilisateur = comptes.creer_utilisateur(email, mot_de_passe, consentement=True)

    # Connexion : renvoie l'id_utilisateur, ou None (même réponse si l'e-mail est inconnu ou le mot de passe faux)
    id_utilisateur = comptes.verifier_connexion(email, mot_de_passe)

    # Suppression du compte (droit à l'effacement) : renvoie True si le compte existait
    comptes.supprimer_utilisateur(id_utilisateur)
finally:
    connexion.close()
```

Dans la route de connexion de DEV, après `verifier_connexion` réussi : `session["id_utilisateur"] = id_utilisateur`.
Puis, partout où l'on enregistre un résultat :
`calculer_et_enregistrer(serie, culture, horizon, modele, id_session, id_utilisateur=session.get("id_utilisateur"))`.
Un visiteur non connecté garde `id_utilisateur=None`, comme aujourd'hui.

Codes d'erreur de `creer_utilisateur` : `EMAIL_INVALIDE`, `MOT_DE_PASSE_INVALIDE` (8 à 128 caractères),
`CONSENTEMENT_REQUIS` (la case à cocher doit être vraie), `EMAIL_DEJA_UTILISE`.
Pour la connexion, afficher un seul message : « E-mail ou mot de passe incorrect ».

## Ce qui est garanti (testé dans `data/test_comptes.py`)

- Le mot de passe n'est **jamais** écrit dans la base : seulement une empreinte salée (deux comptes avec le même mot de passe
  n'ont pas la même empreinte).
- `id_utilisateur` est un nombre aléatoire de 32 caractères : c'est lui qui va dans `Fact_Indicateur`, jamais l'e-mail.
- L'e-mail est mis en minuscules et sans espaces avant tout : `Arthy@Exemple.fr` et `arthy@exemple.fr` sont le même compte.
- Requêtes paramétrées : une injection SQL (`' OR '1'='1`) est sans effet.
- `lire_utilisateur(id)` renvoie l'e-mail et la date de création, **jamais** l'empreinte.

## À régler avec l'équipe

- **Effacement** (réglé le 18/12) : `supprimer_utilisateur` supprime le compte **et** les lignes de `Fact_Indicateur` qui y sont rattachées, comme la page confidentialité le promet. C'est possible sans toucher aux autres visiteurs depuis que la clé `uq_fact_metier` contient `id_session` (décision du 10/12). Les lignes de précalcul n'ont pas d'`id_utilisateur` et ne sont jamais effacées. La procédure manuelle équivalente (visiteur sans compte ou compte) est `sql/rgpd_isolation_effacement.sql`, testée par `tests/test_rgpd_effacement.py`.
- **DEV** : une vraie `SECRET_KEY` aléatoire dans le `.env` (la valeur par défaut `dev-secret` de `config.py` permet de
  falsifier les cookies de session), et `SESSION_COOKIE_SECURE = True` une fois le site en HTTPS.
- **Contrat** : ajouter la table `Utilisateur` et ces trois fonctions au contrat d'interface (version suivante).
