import re
import secrets

from flask import session


_CLE_ID_SESSION = "id_session"
_FORMAT_ID_SESSION = re.compile(r"[0-9a-fA-F]{32}\Z")


def obtenir_id_session() -> str:
    """Renvoie l'identifiant anonyme valide du visiteur, ou en crée un."""
    id_session = session.get(_CLE_ID_SESSION)
    if not isinstance(id_session, str) or not _FORMAT_ID_SESSION.fullmatch(id_session):
        id_session = secrets.token_hex(16)
        session[_CLE_ID_SESSION] = id_session

    session.permanent = True
    return id_session