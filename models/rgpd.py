"""Droit à l'effacement (RGPD) : effacer les résultats d'un visiteur, ou supprimer son compte.

Les requêtes visent UNIQUEMENT les lignes du visiteur (son id_session ou son id_utilisateur).
Les résultats précalculés pour la carte et les courbes (session technique « precalcul-carte ») ne sont jamais
touchés : un identifiant de visiteur fait toujours 32 caractères hexadécimaux, ce qui exclut « precalcul-carte ».
Marche avec MySQL (%s) comme avec SQLite pour les tests (?), comme data/comptes.py.
"""
import re

from data.comptes import ComptesBase

FORMAT_ID = re.compile(r"[0-9a-fA-F]{32}\Z")


def _verifier_identifiant(identifiant):
    if not isinstance(identifiant, str) or not FORMAT_ID.fullmatch(identifiant):
        raise ValueError("identifiant invalide")


class EffacementBase:
    def __init__(self, connexion):
        self.connexion = connexion
        self.marqueur = "?" if type(connexion).__module__.startswith("sqlite3") else "%s"

    def _executer(self, requete, parametres):
        curseur = self.connexion.cursor()
        try:
            curseur.execute(requete, parametres)
            return curseur.fetchone() if requete.lstrip().upper().startswith("SELECT") else curseur.rowcount
        finally:
            curseur.close()

    def compter_resultats_session(self, id_session):
        """Nombre de résultats enregistrés pour ce visiteur (affiché sur la page « Mes données »)."""
        _verifier_identifiant(id_session)
        ligne = self._executer(f"SELECT COUNT(*) FROM Fact_Indicateur WHERE id_session = {self.marqueur}",
                               (id_session,))
        return ligne[0]

    def effacer_resultats_session(self, id_session):
        """Supprime tous les résultats de ce visiteur. Renvoie le nombre de lignes supprimées."""
        _verifier_identifiant(id_session)
        try:
            nb = self._executer(f"DELETE FROM Fact_Indicateur WHERE id_session = {self.marqueur}", (id_session,))
            self.connexion.commit()
        except Exception:
            self.connexion.rollback()
            raise
        return nb

    def supprimer_compte(self, id_utilisateur):
        """Supprime les résultats liés au compte PUIS le compte (fonction de DATA), en une seule transaction :
        si une étape échoue, rien n'est effacé. Renvoie le nombre de résultats supprimés."""
        _verifier_identifiant(id_utilisateur)
        try:
            nb = self._executer(f"DELETE FROM Fact_Indicateur WHERE id_utilisateur = {self.marqueur}",
                                (id_utilisateur,))
            ComptesBase(self.connexion).supprimer_utilisateur(id_utilisateur)   # valide (commit) les 2 étapes
        except Exception:
            self.connexion.rollback()
            raise
        return nb
