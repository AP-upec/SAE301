import os
import secrets

from dotenv import load_dotenv

load_dotenv()

# Vrai seulement sur AlwaysData, où la variable APP_ENV=production est définie
EN_PRODUCTION = os.getenv("APP_ENV") == "production"


def lire_cle_secrete():
    """Renvoie la clé secrète de Flask (elle signe le cookie de session)."""
    cle = os.getenv("SECRET_KEY")
    if cle:
        return cle
    if EN_PRODUCTION:
        # En ligne, on refuse de démarrer plutôt que d'utiliser une clé connue de tous
        raise RuntimeError("SECRET_KEY manquante : impossible de démarrer en production sans clé secrète.")
    # En local : une clé tirée au hasard à chaque démarrage (les sessions repartent à zéro)
    return secrets.token_hex(32)


class Config:
    """Configuration de l'application."""
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_HOST = os.getenv("DB_HOST")
    DB_NAME = os.getenv("DB_NAME")
    SECRET_KEY = lire_cle_secrete()

    # En ligne (HTTPS), le cookie de session n'est jamais envoyé en clair
    SESSION_COOKIE_SECURE = EN_PRODUCTION

    @classmethod
    def db_url(cls):
        """Construit l'URL de connexion MySQL."""
        return (f"mysql+pymysql://{cls.DB_USER}:{cls.DB_PASSWORD}"f"@{cls.DB_HOST}/{cls.DB_NAME}")