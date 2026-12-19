"""
Comptes utilisateurs : partie DATA — SAÉ 3.01 « Climat & Cultures » (Arthy)

Ce module s'occupe de la BASE seulement : créer un compte, vérifier une connexion, supprimer un compte.
Les pages, formulaires et cookies de session restent au pôle DEV (voir docs/COMPTES-UTILISATEURS.md).

Règles de sécurité appliquées ici :
  - le mot de passe n'est JAMAIS enregistré : seule son empreinte (hash salé, werkzeug.security) l'est ;
  - toutes les requêtes sont paramétrées (pas d'injection SQL) ;
  - la connexion renvoie le même résultat (None) que l'e-mail soit inconnu ou le mot de passe faux ;
  - l'identifiant écrit dans Fact_Indicateur est un nombre aléatoire, jamais l'e-mail (RGPD).

Utilisation :
    from data.acces_base import connecter
    from data.comptes import ComptesBase, CompteErreur

    connexion = connecter()
    try:
        comptes = ComptesBase(connexion)
        id_utilisateur = comptes.verifier_connexion(email, mot_de_passe)      # None si refusé
    finally:
        connexion.close()
"""
import re
import secrets

from werkzeug.security import check_password_hash, generate_password_hash

LONGUEUR_MIN_MDP = 8
LONGUEUR_MAX_MDP = 128           # évite d'envoyer un texte géant à calculer (déni de service)
LONGUEUR_MAX_EMAIL = 254
FORMAT_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+\Z")

# Empreinte « leurre » : si l'e-mail est inconnu, on fait quand même un calcul de vérification,
# pour qu'on ne puisse pas deviner quels e-mails existent d'après le temps de réponse.
_HASH_LEURRE = generate_password_hash(secrets.token_hex(16))


class CompteErreur(Exception):
    """Erreur prévue : `message` est le texte à afficher à l'utilisateur, `code` sert aux tests et aux logs."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def normaliser_email(email):
    return (email or "").strip().lower()


class ComptesBase:
    def __init__(self, connexion, marqueur=None):
        self.connexion = connexion
        # MySQL écrit %s pour les paramètres ; SQLite (tests sans MySQL) écrit ?
        if marqueur is None:
            marqueur = "?" if type(connexion).__module__.startswith("sqlite3") else "%s"
        self.marqueur = marqueur

    # -- outils internes ---------------------------------------------------------------------
    def _lire_une_ligne(self, requete, parametres):
        curseur = self.connexion.cursor()
        try:
            curseur.execute(requete, parametres)
            ligne = curseur.fetchone()
            noms = [c[0] for c in curseur.description] if curseur.description else []
        finally:
            curseur.close()
        return None if ligne is None else dict(zip(noms, ligne))

    def _ecrire(self, requete, parametres):
        """Exécute une écriture et renvoie le nombre de lignes touchées. Ne valide pas (commit fait par l'appelant)."""
        curseur = self.connexion.cursor()
        try:
            curseur.execute(requete, parametres)
            return curseur.rowcount
        finally:
            curseur.close()

    # -- API ---------------------------------------------------------------------------------
    def creer_utilisateur(self, email, mot_de_passe, consentement):
        """Crée un compte et renvoie son id_utilisateur (texte aléatoire de 32 caractères).
        Lève CompteErreur (EMAIL_INVALIDE, MOT_DE_PASSE_INVALIDE, CONSENTEMENT_REQUIS, EMAIL_DEJA_UTILISE)."""
        m = self.marqueur
        email = normaliser_email(email)
        if len(email) > LONGUEUR_MAX_EMAIL or not FORMAT_EMAIL.fullmatch(email):
            raise CompteErreur("EMAIL_INVALIDE", "Adresse e-mail invalide.")
        if not isinstance(mot_de_passe, str) or not (LONGUEUR_MIN_MDP <= len(mot_de_passe) <= LONGUEUR_MAX_MDP):
            raise CompteErreur("MOT_DE_PASSE_INVALIDE",
                               f"Le mot de passe doit faire entre {LONGUEUR_MIN_MDP} et {LONGUEUR_MAX_MDP} caractères.")
        if consentement is not True:
            raise CompteErreur("CONSENTEMENT_REQUIS",
                               "Il faut accepter la politique de confidentialité pour créer un compte.")
        if self._lire_une_ligne(f"SELECT 1 FROM Utilisateur WHERE email = {m} LIMIT 1", (email,)) is not None:
            raise CompteErreur("EMAIL_DEJA_UTILISE", "Un compte existe déjà avec cette adresse e-mail.")

        id_utilisateur = secrets.token_hex(16)
        try:
            self._ecrire(f"INSERT INTO Utilisateur (id_utilisateur, email, mot_de_passe_hash, consentement_le) "
                         f"VALUES ({m}, {m}, {m}, CURRENT_TIMESTAMP)",
                         (id_utilisateur, email, generate_password_hash(mot_de_passe)))
            self.connexion.commit()
        except Exception as erreur:
            self.connexion.rollback()
            if "IntegrityError" in type(erreur).__name__:      # deux inscriptions simultanées avec le même e-mail
                raise CompteErreur("EMAIL_DEJA_UTILISE", "Un compte existe déjà avec cette adresse e-mail.") from erreur
            raise
        return id_utilisateur

    def verifier_connexion(self, email, mot_de_passe):
        """Renvoie l'id_utilisateur si l'e-mail et le mot de passe sont bons, sinon None
        (même réponse si l'e-mail est inconnu : on ne dit pas lequel des deux est faux)."""
        if not isinstance(mot_de_passe, str) or len(mot_de_passe) > LONGUEUR_MAX_MDP:
            return None
        ligne = self._lire_une_ligne(
            f"SELECT id_utilisateur, mot_de_passe_hash FROM Utilisateur WHERE email = {self.marqueur} LIMIT 1",
            (normaliser_email(email),))
        if ligne is None:
            check_password_hash(_HASH_LEURRE, mot_de_passe)
            return None
        return ligne["id_utilisateur"] if check_password_hash(ligne["mot_de_passe_hash"], mot_de_passe) else None

    def lire_utilisateur(self, id_utilisateur):
        """{'id_utilisateur', 'email', 'date_creation'} ou None. Ne renvoie JAMAIS l'empreinte du mot de passe."""
        return self._lire_une_ligne(
            f"SELECT id_utilisateur, email, date_creation FROM Utilisateur WHERE id_utilisateur = {self.marqueur} LIMIT 1",
            (id_utilisateur,))

    def supprimer_utilisateur(self, id_utilisateur):
        """Droit à l'effacement : supprime le compte ET les résultats qui y sont rattachés, comme la page
        confidentialité le promet. Depuis la décision du 10/12/2026, la clé uq_fact_metier contient id_session :
        chaque visiteur a ses propres lignes, les supprimer ne touche donc pas les autres visiteurs. Les lignes de
        précalcul (carte, courbes) n'ont pas d'id_utilisateur et ne sont jamais concernées.
        Même effet que la partie 3 de sql/rgpd_isolation_effacement.sql. Renvoie True si le compte existait."""
        m = self.marqueur
        try:
            self._ecrire(f"DELETE FROM Fact_Indicateur WHERE id_utilisateur = {m}", (id_utilisateur,))
            supprimes = self._ecrire(f"DELETE FROM Utilisateur WHERE id_utilisateur = {m}", (id_utilisateur,))
            self.connexion.commit()
        except Exception:
            self.connexion.rollback()
            raise
        return supprimes > 0
